import gzip
import json
import subprocess
import sys
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from botocore.exceptions import ClientError
from cryptography import x509

ANSIBLE_DIR = Path(__file__).resolve().parent.parent
COWRIE_TELNET_PROBE = ANSIBLE_DIR / "playbooks" / "files" / "cowrie_telnet_probe.py"
EVE_CANARY_SCRIPT = Path(__file__).resolve().parent / "remote" / "eve_canary.py"
EVE_LOG = "/var/log/suricata/eve.json"
EVE_TIMEOUT_SECONDS = 60
EVE_POLL_SECONDS = 5
VECTOR_BUFFER_WAIT_SECONDS = 15
CORPUS_TIMEOUT_SECONDS = 420
CORPUS_POLL_SECONDS = 10


def certificate_expiry(pem):
    return x509.load_pem_x509_certificate(pem).not_valid_after_utc


def poll(check, timeout, interval, failure_message):
    __tracebackhide__ = True
    deadline = time.monotonic() + timeout
    while True:
        result = check()
        if result:
            return result
        if time.monotonic() >= deadline:
            pytest.fail(failure_message)
        time.sleep(interval)


def request_session_with_certificate(signing_helper, certificate, ansible_vars):
    __tracebackhide__ = True
    completed = subprocess.run(
        [
            str(signing_helper),
            "credential-process",
            "--certificate",
            str(certificate.certificate_path),
            "--private-key",
            str(certificate.key_path),
            "--trust-anchor-arn",
            ansible_vars["corpus_sensor_trust_anchor_arn"],
            "--profile-arn",
            ansible_vars["corpus_sensor_profile_arn"],
            "--role-arn",
            ansible_vars["corpus_sensor_role_arn"],
            "--region",
            ansible_vars["corpus_region"],
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    return completed.returncode, completed.stderr.strip()


def read_canary_event(host, offset, workstation_ip, sid):
    result = host.run(
        "python3 -c %s %s %s %s %s",
        EVE_CANARY_SCRIPT.read_text(),
        EVE_LOG,
        str(offset),
        workstation_ip,
        str(sid),
    )
    return json.loads(result.stdout) if result.rc == 0 and result.stdout.strip() else None


def find_corpus_object(s3, bucket, prefix, since, line, checked_keys):
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
        for entry in page.get("Contents", []):
            key = entry["Key"]
            if entry["LastModified"] < since or key in checked_keys:
                continue
            checked_keys.add(key)
            body = s3.get_object(Bucket=bucket, Key=key)["Body"].read()
            if line in gzip.decompress(body).decode().splitlines():
                return key
    return None


def test_sensor_certificate_stays_valid_for_minimum_days(host, ansible_vars):
    pem = host.file(ansible_vars["corpus_credential_certificate_path"]).content
    expires = certificate_expiry(pem)
    minimum_days = ansible_vars["corpus_credential_minimum_validity_days"]
    assert expires > datetime.now(UTC) + timedelta(days=minimum_days), (
        f"the Sensor certificate expires {expires:%Y-%m-%d}, "
        f"expected valid for {minimum_days} more days"
    )


def test_sensor_ca_stays_valid_for_minimum_days(ansible_vars):
    pem = Path(ansible_vars["corpus_credential_ca_certificate_path"]).read_bytes()
    expires = certificate_expiry(pem)
    minimum_days = ansible_vars["corpus_credential_minimum_validity_days"]
    assert expires > datetime.now(UTC) + timedelta(days=minimum_days), (
        f"the Sensor CA expires {expires:%Y-%m-%d}, expected valid for {minimum_days} more days"
    )


def test_vector_account_gets_corpus_session(sensor_session):
    assert sensor_session.is_temporary, "the signing helper returned no temporary credentials"


def test_sensor_session_writes_to_corpus_from_sensor(sensor_corpus_request, corpus_probes):
    key = corpus_probes.reserve()
    response = sensor_corpus_request("PUT", key)
    assert response.rc == 0, f"PUT {key} from the Sensor: {response}"


def test_sensor_session_cannot_read_from_corpus(sensor_corpus_request, corpus_probes):
    key = corpus_probes.put()
    response = sensor_corpus_request("GET", key)
    assert response.access_denied, f"GET {key} from the Sensor: {response}"


def test_sensor_session_cannot_list_corpus(sensor_corpus_request):
    response = sensor_corpus_request("GET", "?list-type=2&max-keys=1")
    assert response.access_denied, f"ListObjectsV2 from the Sensor: {response}"


def test_sensor_session_cannot_delete_from_corpus(sensor_corpus_request, corpus_probes):
    key = corpus_probes.put()
    response = sensor_corpus_request("DELETE", key)
    assert response.access_denied, f"DELETE {key} from the Sensor: {response}"


def test_sensor_session_cannot_write_from_workstation(sensor_session, ansible_vars, corpus_probes):
    key = corpus_probes.reserve()
    s3 = sensor_session.s3_client(ansible_vars["corpus_region"])
    with pytest.raises(ClientError) as denied:
        s3.put_object(Bucket=ansible_vars["corpus_bucket_name"], Key=key, Body=b"")
    assert denied.value.response["Error"]["Code"] == "AccessDenied", (
        f"PUT {key} from the workstation: {denied.value}"
    )


def test_corpus_refuses_session_for_other_common_name(
    downloaded_signing_helper, scratch_certificate, ansible_vars
):
    rc, stderr = request_session_with_certificate(
        downloaded_signing_helper, scratch_certificate, ansible_vars
    )
    refused = rc != 0 and "AccessDenied" in stderr
    assert refused, f"session for {scratch_certificate.common_name}: rc={rc} {stderr}"


@pytest.mark.timeout(900)
def test_canary_reaches_corpus_after_vector_restart(
    host, ansible_vars, operator_s3, workstation_ip, vector_cut_off
):
    eve_offset = int(host.check_output("stat --format %%s %s", EVE_LOG))
    since = datetime.fromtimestamp(int(host.check_output("date +%s")), UTC)
    canary = ansible_vars["suricata_canary_rules"]["alert"]
    nonce = f"corpus-{uuid.uuid4().hex}"

    subprocess.run(
        [
            sys.executable,
            str(COWRIE_TELNET_PROBE),
            "--host",
            ansible_vars["ansible_host"],
            "--username",
            ansible_vars["verify_cowrie_username"],
            "--password",
            ansible_vars["verify_cowrie_password"],
            "--command",
            f"echo {canary['content']} {nonce}",
        ],
        capture_output=True,
        timeout=120,
        check=False,
    )

    event = poll(
        lambda: read_canary_event(host, eve_offset, workstation_ip, canary["sid"]),
        EVE_TIMEOUT_SECONDS,
        EVE_POLL_SECONDS,
        f"no alert with SID {canary['sid']} from {workstation_ip} in {EVE_LOG} "
        f"after {EVE_TIMEOUT_SECONDS} s",
    )

    time.sleep(VECTOR_BUFFER_WAIT_SECONDS)
    restart = host.run("systemctl restart vector.service")
    if restart.rc != 0:
        pytest.fail(f"systemctl restart vector.service: {restart.stderr.strip()}")
    vector_cut_off.reconnect()

    prefix = f"source=suricata/host={event['host']}/dt={event['dt']}/"
    checked_keys = set()
    poll(
        lambda: find_corpus_object(
            operator_s3,
            ansible_vars["corpus_bucket_name"],
            prefix,
            since,
            event["line"],
            checked_keys,
        ),
        CORPUS_TIMEOUT_SECONDS,
        CORPUS_POLL_SECONDS,
        f"the canary EVE event is not in the Corpus under {prefix} "
        f"after {CORPUS_TIMEOUT_SECONDS} s",
    )
