import configparser
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import boto3
import pytest
import testinfra
import yaml
from botocore.config import Config
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from testinfra.utils.ansible_runner import AnsibleRunner

ANSIBLE_DIR = Path(__file__).resolve().parent.parent
PLAYBOOK_DIR = ANSIBLE_DIR / "playbooks"
COWRIE_TELNET_PROBE = PLAYBOOK_DIR / "files" / "cowrie_telnet_probe.py"
REMOTE_SCRIPTS = Path(__file__).resolve().parent / "remote"
EVE_LOG = "/var/log/suricata/eve.json"
VARIABLE_FILES = (
    PLAYBOOK_DIR / "group_vars" / "all.yml",
    ANSIBLE_DIR / "roles" / "corpus_credential" / "defaults" / "main.yml",
    ANSIBLE_DIR / "vars" / "sinkhole.yml",
)
HONEYPOT_VARIABLE_FILES = (
    ANSIBLE_DIR / "roles" / "opencanary" / "defaults" / "main.yml",
    PLAYBOOK_DIR / "group_vars" / "honeypots.yml",
)
JINJA_VARIABLE = re.compile(r"\{\{\s*(\w+)\s*\}\}")
S3_RETRIES = Config(retries={"mode": "standard", "total_max_attempts": 5})
PROBE_PREFIX = "verify/sensor-credential/"
ACCESS_DENIED = "<Code>AccessDenied</Code>"
SCRATCH_COMMON_NAME = "honeynet-verify-workstation"
VECTOR_RETRY_WAIT_SECONDS = 45
VECTOR_CUT_OFF_TABLE = "inet verify_corpus"
VECTOR_CUT_OFF_RULESET = f"""\
table {VECTOR_CUT_OFF_TABLE} {{
  chain output {{
    type filter hook output priority filter; policy accept;
    meta skuid "vector" tcp dport 443 reject with tcp reset
  }}
}}
"""


def pytest_configure(config):
    # testinfra ignores private_key_file in ansible.cfg.
    if config.option.ssh_identity_file is None:
        ansible_cfg = configparser.ConfigParser()
        ansible_cfg.read(ANSIBLE_DIR / "ansible.cfg")
        private_key_file = ansible_cfg.get("defaults", "private_key_file")
        config.option.ssh_identity_file = os.path.expanduser(private_key_file)


def pytest_generate_tests(metafunc):
    if "honeypot_name" not in metafunc.fixturenames:
        return
    names = AnsibleRunner.get_runner(metafunc.config.option.ansible_inventory).get_hosts(
        "honeypots"
    )
    if not names:
        raise pytest.UsageError("the inventory has no Honeypot")
    metafunc.parametrize("honeypot_name", names, scope="module")


class AnsibleVariables:
    def __init__(self, variables):
        self._variables = variables

    def __repr__(self):
        return f"AnsibleVariables({len(self._variables)} variables)"

    def __getitem__(self, name):
        return self._render(self._variables[name])

    def _render(self, value):
        if isinstance(value, str):
            rendered = JINJA_VARIABLE.sub(lambda match: str(self[match.group(1)]), value)
            if "{{" in rendered or "{%" in rendered:
                raise ValueError(f"unsupported Jinja expression in {value!r}")
            return rendered
        if isinstance(value, list):
            return [self._render(item) for item in value]
        if isinstance(value, dict):
            return {key: self._render(item) for key, item in value.items()}
        return value


@dataclass(frozen=True, repr=False)
class CorpusSession:
    access_key_id: str
    secret_access_key: str
    session_token: str

    def __repr__(self):
        return "CorpusSession(<credentials masked>)"

    @classmethod
    def from_credential_process(cls, output):
        __tracebackhide__ = True
        payload = json.loads(output)
        return cls(payload["AccessKeyId"], payload["SecretAccessKey"], payload["SessionToken"])

    @property
    def is_temporary(self):
        return self.access_key_id.startswith("ASIA") and bool(self.session_token)

    def s3_client(self, region):
        __tracebackhide__ = True
        return boto3.client(
            "s3",
            region_name=region,
            aws_access_key_id=self.access_key_id,
            aws_secret_access_key=self.secret_access_key,
            aws_session_token=self.session_token,
            config=S3_RETRIES,
        )


@dataclass(frozen=True)
class CorpusResponse:
    rc: int
    body: str
    error: str

    @property
    def access_denied(self):
        return self.rc != 0 and ACCESS_DENIED in self.body


class CorpusProbes:
    def __init__(self, s3, bucket, hostname):
        self._s3 = s3
        self._bucket = bucket
        self._hostname = hostname
        self._keys = []

    def reserve(self):
        key = f"{PROBE_PREFIX}{self._hostname}-{uuid.uuid4().hex}"
        self._keys.append(key)
        return key

    def put(self):
        key = self.reserve()
        self._s3.put_object(Bucket=self._bucket, Key=key, Body=b"")
        return key

    def remove_all(self):
        for key in self._keys:
            listing = self._s3.list_object_versions(Bucket=self._bucket, Prefix=key)
            for version in listing.get("Versions", []) + listing.get("DeleteMarkers", []):
                if version["Key"] == key:
                    self._s3.delete_object(
                        Bucket=self._bucket, Key=key, VersionId=version["VersionId"]
                    )


@dataclass(frozen=True)
class ScratchCertificate:
    common_name: str
    certificate_path: Path
    key_path: Path


@dataclass(frozen=True)
class SessionEvidenceProbes:
    nonce: str
    sent_after: datetime


class VectorCutOff:
    def __init__(self, host, since):
        self._host = host
        self._since = since
        self._connected = False

    def _upload_failed(self):
        journal = self._host.run(
            "journalctl --unit=vector.service --output=cat --since=%s", f"@{self._since}"
        )
        return journal.rc != 0 or "Retrying after error" in journal.stdout

    def reconnect(self):
        if self._connected:
            return
        result = self._host.run(f"nft delete table {VECTOR_CUT_OFF_TABLE}")
        if result.rc != 0:
            pytest.fail(f"nft delete table {VECTOR_CUT_OFF_TABLE}: {result.stderr.strip()}")
        self._connected = True
        # systemd kills Vector when a clean stop takes longer than TimeoutStopSec, and a stop
        # waits for the next retry of a failed upload.
        if self._upload_failed():
            time.sleep(VECTOR_RETRY_WAIT_SECONDS)


def load_ansible_variables(inventory_variables, variable_files):
    variables = {"playbook_dir": str(PLAYBOOK_DIR)} | inventory_variables
    for path in variable_files:
        variables |= yaml.safe_load(path.read_text())
    return AnsibleVariables(variables)


@pytest.fixture(scope="module")
def ansible_vars(host):
    return load_ansible_variables(host.ansible.get_variables(), VARIABLE_FILES)


@pytest.fixture(scope="module")
def honeypot_vars(host, honeypot_name):
    return load_ansible_variables(
        host.backend.ansible_runner.get_variables(honeypot_name),
        (
            *VARIABLE_FILES,
            *HONEYPOT_VARIABLE_FILES,
            PLAYBOOK_DIR / "host_vars" / f"{honeypot_name}.yml",
        ),
    )


@pytest.fixture(scope="module")
def honeypot_addresses(ansible_vars):
    return {
        name: forwarding["address"]
        for name, forwarding in ansible_vars["honeypot_forwarding"].items()
    }


@pytest.fixture(scope="module")
def honeypot_address(honeypot_addresses, honeypot_name):
    return honeypot_addresses[honeypot_name]


@pytest.fixture(scope="module")
def peer_private_ips(ansible_vars, honeypot_name):
    peers = {
        name: forwarding["private_ip"]
        for name, forwarding in ansible_vars["honeypot_forwarding"].items()
        if name != honeypot_name
    }
    if not peers:
        pytest.skip("the Honeynet has one Honeypot")
    return peers


@pytest.fixture(scope="module")
def honeypot(request, ansible_vars, honeypot_vars):
    # testinfra does not read the ProxyCommand in playbooks/group_vars/honeypots.yml.
    ansible_cfg = configparser.ConfigParser()
    ansible_cfg.read(ANSIBLE_DIR / "ansible.cfg")
    user = ansible_cfg.get("defaults", "remote_user")
    ssh_args = ansible_cfg.get("ssh_connection", "ssh_args")
    identity_file = request.config.option.ssh_identity_file
    address = honeypot_vars["ansible_host"]
    jump = (
        f"ssh -q {ssh_args} -i {shlex.quote(identity_file)} -p {ansible_vars['ansible_port']} "
        f"-W {address}:22 {user}@{ansible_vars['ansible_host']}"
    )
    return testinfra.get_host(
        f"ssh://{user}@{address}",
        ssh_identity_file=identity_file,
        ssh_extra_args=f"{ssh_args} -o {shlex.quote(f'ProxyCommand={jump}')}",
        sudo=True,
    )


@pytest.fixture(scope="module")
def open_cowrie_session(ansible_vars):
    def open_session(address, command, password=None, timeout=30):
        return subprocess.run(
            [
                sys.executable,
                str(COWRIE_TELNET_PROBE),
                "--host",
                address,
                "--username",
                ansible_vars["verify_cowrie_username"],
                "--password",
                password or ansible_vars["verify_cowrie_password"],
                "--command",
                command,
                "--timeout",
                str(timeout),
            ],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )

    return open_session


@pytest.fixture(scope="module")
def run_in_cowrie(open_cowrie_session, honeypot_address):
    def run(command, **options):
        return open_cowrie_session(honeypot_address, command, **options)

    return run


@pytest.fixture
def eve_offset(host):
    return int(host.check_output("stat --format %%s %s", EVE_LOG))


@pytest.fixture
def read_canary_event(host, workstation_ip, honeypot_vars):
    script = (REMOTE_SCRIPTS / "eve_canary.py").read_text()

    def read(offset, sid, action):
        result = host.run(
            "python3 -c %s %s %s %s %s %s %s",
            script,
            EVE_LOG,
            str(offset),
            workstation_ip,
            honeypot_vars["ansible_host"],
            str(sid),
            action,
        )
        return json.loads(result.stdout) if result.rc == 0 and result.stdout.strip() else None

    return read


@pytest.fixture
def containment_drops(host):
    def read():
        chain = host.check_output("nft list chain inet filter forward")
        counter = re.search(r"counter packets (\d+)", chain)
        if counter is None:
            pytest.fail(f"the forward chain has no Containment counter: {chain}")
        return int(counter.group(1))

    return read


@pytest.fixture
def connect_from_honeypot(honeypot):
    def connect(address, port, timeout=10):
        return honeypot.run(
            "timeout %s bash -c %s", str(timeout), f"exec 3<>/dev/tcp/{address}/{port}"
        )

    return connect


@pytest.fixture
def connect_to_internet(connect_from_honeypot, ansible_vars):
    def connect():
        return connect_from_honeypot(
            ansible_vars["verify_internet_host"], ansible_vars["verify_contained_port"]
        )

    return connect


@pytest.fixture
def session_evidence_probes(honeypot, honeypot_address, ansible_vars, run_in_cowrie):
    epoch = int(honeypot.check_output("date +%s"))
    # The Hunt views find this traffic by corpus_views_verification_cowrie_input_pattern,
    # which accepts only digits after the prefix.
    nonce = f"session-evidence-{epoch}"
    run_in_cowrie(f"echo {nonce}")
    subprocess.run(
        [
            "curl",
            "--silent",
            "--max-time",
            "20",
            "--user",
            f"{nonce}:{ansible_vars['verify_opencanary_password']}",
            "--output",
            "/dev/null",
            f"ftp://{honeypot_address}/",
        ],
        capture_output=True,
        timeout=60,
        check=False,
    )
    return SessionEvidenceProbes(nonce, datetime.fromtimestamp(epoch, UTC))


@pytest.fixture(scope="module")
def flush_vector(host):
    # Vector sends its open batches when it stops. Without a stop, it sends a quiet stream
    # only when the batch timer expires, 300 s after the first event.
    def flush():
        result = host.run("systemctl restart vector.service")
        if result.rc != 0:
            pytest.fail(f"systemctl restart vector.service: {result.stderr.strip()}")

    return flush


@pytest.fixture(scope="module")
def operator_s3(ansible_vars):
    return boto3.client("s3", region_name=ansible_vars["corpus_region"], config=S3_RETRIES)


@pytest.fixture(scope="module")
def workstation_ip(host):
    result = host.run("sh -c %s", (REMOTE_SCRIPTS / "ssh_connection.sh").read_text())
    if result.rc != 0:
        pytest.fail(f"read SSH_CONNECTION on the Sensor: {result.stderr.strip()}")
    return result.stdout.split()[0]


@pytest.fixture(scope="module")
def signing_helper_argv(ansible_vars):
    return [
        "runuser",
        "-u",
        "vector",
        "--",
        ansible_vars["corpus_credential_signing_helper_path"],
        *ansible_vars["corpus_credential_process_arguments"],
    ]


@pytest.fixture(scope="module")
def sensor_corpus_request(host, ansible_vars, signing_helper_argv):
    region = ansible_vars["corpus_region"]
    endpoint = f"https://{ansible_vars['corpus_bucket_name']}.s3.{region}.amazonaws.com"
    script = (REMOTE_SCRIPTS / "corpus_request.py").read_text()
    signing_helper = " ".join(["%s"] * len(signing_helper_argv))

    def request(method, path):
        result = host.run(
            f"cd / && {signing_helper} | python3 -c %s %s %s %s",
            *signing_helper_argv,
            script,
            region,
            method,
            f"{endpoint}/{path}",
        )
        return CorpusResponse(result.rc, result.stdout.strip(), result.stderr.strip())

    return request


@pytest.fixture
def sensor_session(host, signing_helper_argv):
    __tracebackhide__ = True
    signing_helper = " ".join(["%s"] * len(signing_helper_argv))
    result = host.run(f"cd / && {signing_helper}", *signing_helper_argv)
    if result.rc != 0:
        pytest.fail(
            f"the signing helper failed as vector: rc={result.rc} {result.stderr.strip()}",
            pytrace=False,
        )
    return CorpusSession.from_credential_process(result.stdout)


@pytest.fixture
def corpus_probes(operator_s3, ansible_vars):
    probes = CorpusProbes(
        operator_s3, ansible_vars["corpus_bucket_name"], ansible_vars["inventory_hostname"]
    )
    yield probes
    probes.remove_all()


@pytest.fixture
def scratch_directory():
    path = Path(tempfile.mkdtemp(suffix="-honeynet-verify"))
    yield path
    shutil.rmtree(path)


@pytest.fixture
def downloaded_signing_helper(scratch_directory, ansible_vars):
    algorithm, expected = ansible_vars["corpus_credential_signing_helper_checksum"].split(":", 1)
    url = ansible_vars["corpus_credential_signing_helper_url"].strip()
    with urllib.request.urlopen(url, timeout=60) as response:
        content = response.read()
    actual = hashlib.new(algorithm, content).hexdigest()
    if actual != expected:
        pytest.fail(f"{url} has {algorithm} {actual}, expected {expected}", pytrace=False)
    path = scratch_directory / "aws_signing_helper"
    path.touch(mode=0o700, exist_ok=False)
    path.write_bytes(content)
    yield path
    path.unlink()


@pytest.fixture
def scratch_certificate(scratch_directory, ansible_vars):
    __tracebackhide__ = True
    ca_certificate = x509.load_pem_x509_certificate(
        Path(ansible_vars["corpus_credential_ca_certificate_path"]).read_bytes()
    )
    ca_key = serialization.load_pem_private_key(
        Path(ansible_vars["corpus_credential_ca_key_path"]).read_bytes(), password=None
    )
    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.now(UTC)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, SCRATCH_COMMON_NAME)]))
        .issuer_name(ca_certificate.subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now)
        .not_valid_after(now + timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()),
            critical=False,
        )
        .sign(ca_key, hashes.SHA256())
    )
    scratch = ScratchCertificate(
        SCRATCH_COMMON_NAME, scratch_directory / "test.crt", scratch_directory / "test.key"
    )
    scratch.key_path.touch(mode=0o600, exist_ok=False)
    scratch.key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    scratch.certificate_path.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    yield scratch
    scratch.certificate_path.unlink(missing_ok=True)
    scratch.key_path.unlink()


@pytest.fixture
def vector_cut_off(host):
    since = host.check_output("date +%s")
    result = host.run("echo %s | nft -f -", VECTOR_CUT_OFF_RULESET)
    if result.rc != 0:
        pytest.fail(f"nft could not add the table {VECTOR_CUT_OFF_TABLE}: {result.stderr.strip()}")
    cut_off = VectorCutOff(host, since)
    yield cut_off
    cut_off.reconnect()
