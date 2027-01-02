import base64
import gzip
import hashlib
import itertools
import json
import subprocess
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import yaml
from botocore.exceptions import ClientError
from cryptography import x509
from polling import poll

REMOTE_SCRIPTS = Path(__file__).resolve().parent / "remote"
SNTP_OFFSET_SCRIPT = REMOTE_SCRIPTS / "sntp_offset.py"
COWRIE_RECORDS_SCRIPT = REMOTE_SCRIPTS / "cowrie_records.py"
COWRIE_SESSIONS_SCRIPT = REMOTE_SCRIPTS / "cowrie_sessions.py"
SESSION_EVIDENCE_SCRIPT = REMOTE_SCRIPTS / "session_evidence.py"
VECTOR_CONFIG = "/etc/vector/vector.yaml"
MAXIMUM_CLOCK_SKEW_SECONDS = 1
SYNCHRONISED_STRATA = range(1, 16)
SESSION_LOG_TIMEOUT_SECONDS = 60
SESSION_LOG_POLL_SECONDS = 5
EVE_TIMEOUT_SECONDS = 60
EVE_POLL_SECONDS = 5
VECTOR_BUFFER_WAIT_SECONDS = 15
CORPUS_TIMEOUT_SECONDS = 60
CORPUS_POLL_SECONDS = 5
S3_CONNECTIONS = 10
COWRIE_RECORDS_MAXIMUM_AGE = timedelta(days=7)


def certificate_expiry(pem):
    return x509.load_pem_x509_certificate(pem).not_valid_after_utc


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


def read_session_record(honeypot, source, log_path, nonce):
    result = honeypot.run(
        "python3 -c %s %s %s %s", SESSION_EVIDENCE_SCRIPT.read_text(), source, log_path, nonce
    )
    return json.loads(result.stdout) if result.rc == 0 and result.stdout.strip() else None


def read_cowrie_sessions(honeypot, log_path, command):
    result = honeypot.run(
        "python3 -c %s %s %s", COWRIE_SESSIONS_SCRIPT.read_text(), log_path, command
    )
    return json.loads(result.stdout) if result.rc == 0 and result.stdout.strip() else []


def read_cowrie_record_digests(honeypot, log_path, since, until):
    result = honeypot.run(
        "python3 -c %s %s %s %s",
        COWRIE_RECORDS_SCRIPT.read_text(),
        log_path,
        since.isoformat(),
        until.isoformat(),
    )
    if result.rc != 0:
        pytest.fail(f"read the records of {log_path}: {result.stderr.strip()}")
    return sorted(tuple(line.split()) for line in result.stdout.splitlines())


def describe_gaps(records, delivered):
    gaps = []
    for is_delivered, group in itertools.groupby(records, lambda record: record[1] in delivered):
        if not is_delivered:
            timestamps = [timestamp for timestamp, _ in group]
            gaps.append(f"{len(timestamps)} from {timestamps[0]} to {timestamps[-1]}")
    return gaps


def vector_sinks(host):
    sinks = yaml.safe_load(host.file(VECTOR_CONFIG).content_string).get("sinks")
    assert sinks, f"{VECTOR_CONFIG} has no sinks"
    return sinks


def sinks_without_disk_buffer(sinks):
    return [name for name, sink in sinks.items() if sink.get("buffer", {}).get("type") != "disk"]


def read_new_corpus_objects(s3, bucket, prefix, since, checked_keys):
    def read_lines(key):
        body = s3.get_object(Bucket=bucket, Key=key)["Body"].read()
        return key, gzip.decompress(body).decode().splitlines()

    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
        new_keys = [
            entry["Key"]
            for entry in page.get("Contents", [])
            if entry["LastModified"] >= since and entry["Key"] not in checked_keys
        ]
        checked_keys.update(new_keys)
        with ThreadPoolExecutor(max_workers=S3_CONNECTIONS) as pool:
            yield from pool.map(read_lines, new_keys)


def find_corpus_object(s3, bucket, prefix, since, line, checked_keys):
    for key, lines in read_new_corpus_objects(s3, bucket, prefix, since, checked_keys):
        if line in lines:
            return key
    return None


def wait_for_corpus_object(flush_vector, s3, bucket, prefix, since, line):
    __tracebackhide__ = True
    checked_keys = set()

    def flush_and_find():
        flush_vector()
        return find_corpus_object(s3, bucket, prefix, since, line, checked_keys)

    return poll(
        flush_and_find,
        CORPUS_TIMEOUT_SECONDS,
        CORPUS_POLL_SECONDS,
        f"the record is not in the Corpus under {prefix} after {CORPUS_TIMEOUT_SECONDS} s: {line}",
    )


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


@pytest.fixture
def sntp_reply(honeypot, honeypot_vars):
    sensor = honeypot_vars["sensor_private_ip"]
    result = honeypot.run("python3 -c %s %s", SNTP_OFFSET_SCRIPT.read_text(), sensor)
    if result.rc != 0:
        pytest.fail(f"SNTP query from the Honeypot to {sensor}: {result.stderr.strip()}")
    return json.loads(result.stdout)


def test_sensor_serves_synchronised_time_to_honeypot(sntp_reply):
    assert sntp_reply["stratum"] in SYNCHRONISED_STRATA, f"SNTP reply of the Sensor: {sntp_reply}"


def test_honeypot_clock_matches_sensor(sntp_reply):
    assert abs(sntp_reply["offset"]) < MAXIMUM_CLOCK_SKEW_SECONDS, (
        f"the Honeypot clock is {sntp_reply['offset']:.3f} s from the Sensor clock"
    )


def test_honeypot_vector_sends_only_to_sensor(honeypot, honeypot_vars):
    collector = f"http://{honeypot_vars['sensor_private_ip']}:{honeypot_vars['collector_port']}"
    destinations = {
        name: (sink.get("type"), sink.get("address"))
        for name, sink in vector_sinks(honeypot).items()
    }
    assert set(destinations.values()) == {("vector", collector)}, (
        f"Honeypot Vector sinks: {destinations}"
    )


def test_honeypot_vector_sinks_have_no_credential(honeypot):
    with_auth = [name for name, sink in vector_sinks(honeypot).items() if "auth" in sink]
    assert with_auth == [], f"Honeypot Vector sinks with auth: {with_auth}"


def test_honeypot_vector_buffers_on_disk(honeypot):
    without_disk = sinks_without_disk_buffer(vector_sinks(honeypot))
    assert without_disk == [], f"Honeypot Vector sinks without a disk buffer: {without_disk}"


def test_sensor_vector_buffers_on_disk(host):
    without_disk = sinks_without_disk_buffer(vector_sinks(host))
    assert without_disk == [], f"Sensor Vector sinks without a disk buffer: {without_disk}"


@pytest.mark.timeout(400)
def test_canary_reaches_corpus_after_s3_outage(
    host,
    ansible_vars,
    operator_s3,
    workstation_ip,
    run_in_cowrie,
    read_canary_event,
    eve_offset,
    flush_vector,
    vector_cut_off,
):
    since = datetime.fromtimestamp(int(host.check_output("date +%s")), UTC)
    canary = ansible_vars["suricata_canary_rules"]["alert"]
    nonce = f"corpus-{uuid.uuid4().hex}"

    run_in_cowrie(f"echo {canary['content']} {nonce}")

    event = poll(
        lambda: read_canary_event(eve_offset, canary["sid"], "allowed"),
        EVE_TIMEOUT_SECONDS,
        EVE_POLL_SECONDS,
        f"no alert with SID {canary['sid']} from {workstation_ip} in the EVE log "
        f"after {EVE_TIMEOUT_SECONDS} s",
    )

    time.sleep(VECTOR_BUFFER_WAIT_SECONDS)
    # TODO: kill Vector with SIGKILL here when the vector role requires a release that contains
    # the fix for https://github.com/vectordotdev/vector/issues/26564. Until then, a kill loses
    # the records of the open batches.
    vector_cut_off.reconnect()

    prefix = f"source=suricata/host={event['host']}/dt={event['dt']}/"
    wait_for_corpus_object(
        flush_vector, operator_s3, ansible_vars["corpus_bucket_name"], prefix, since, event["line"]
    )


@pytest.mark.timeout(400)
@pytest.mark.parametrize(
    ("source", "directory_variable", "log_name"),
    [
        pytest.param("cowrie", "cowrie_dir", "var/log/cowrie/cowrie.json", id="cowrie"),
        pytest.param("opencanary", "opencanary_dir", "var/opencanary.log", id="opencanary"),
    ],
)
def test_session_evidence_reaches_corpus(
    honeypot,
    honeypot_vars,
    ansible_vars,
    operator_s3,
    session_evidence_probes,
    flush_vector,
    source,
    directory_variable,
    log_name,
):
    log_path = f"{honeypot_vars[directory_variable]}/{log_name}"
    nonce = session_evidence_probes.nonce
    record = poll(
        lambda: read_session_record(honeypot, source, log_path, nonce),
        SESSION_LOG_TIMEOUT_SECONDS,
        SESSION_LOG_POLL_SECONDS,
        f"no record with {nonce} in {log_path} after {SESSION_LOG_TIMEOUT_SECONDS} s",
    )

    prefix = f"source={source}/host={honeypot_vars['inventory_hostname']}/dt={record['dt']}/"
    wait_for_corpus_object(
        flush_vector,
        operator_s3,
        ansible_vars["corpus_bucket_name"],
        prefix,
        session_evidence_probes.sent_after,
        record["line"],
    )


def server_text(records):
    # A delivered record can repeat.
    frames = {
        (record["seq"], record.get("part", 0)): base64.b64decode(record["data"])
        for record in records
        if "data" in record
    }
    return b"".join(data for _, data in sorted(frames.items())).decode(errors="replace")


@pytest.mark.timeout(400)
def test_sessions_with_same_input_keep_their_own_output_in_corpus(
    honeypot, honeypot_vars, ansible_vars, operator_s3, run_in_cowrie, flush_vector
):
    epoch = int(honeypot.check_output("date +%s"))
    # The Hunt views find this traffic by corpus_views_verification_cowrie_input_pattern.
    command = f"echo session-evidence-{epoch}; date"
    replies = []
    for _ in range(2):
        probe = run_in_cowrie(command)
        assert probe.returncode == 0, f"Cowrie probe: {probe.stderr.strip()}"
        replies.append(json.loads(probe.stdout)["command_output"].replace("\r", ""))
        time.sleep(1)
    assert replies[0] != replies[1], f"the two sessions have the same output: {replies}"

    log_path = f"{honeypot_vars['cowrie_dir']}/var/log/cowrie/cowrie.json"
    sessions = poll(
        lambda: (
            found
            if len(found := read_cowrie_sessions(honeypot, log_path, command)) == len(replies)
            else None
        ),
        SESSION_LOG_TIMEOUT_SECONDS,
        SESSION_LOG_POLL_SECONDS,
        f"{log_path} does not have {len(replies)} closed sessions with {command!r} "
        f"after {SESSION_LOG_TIMEOUT_SECONDS} s",
    )
    assert sessions[1]["duplicate"], f"Cowrie kept the TTY log of each session: {sessions}"

    prefix = f"source=cowrie_tty/host={honeypot_vars['inventory_hostname']}/dt="
    since = datetime.fromtimestamp(epoch, UTC)
    checked_keys = set()
    records = {session["session"]: [] for session in sessions}

    def both_outputs_are_in_corpus():
        flush_vector()
        for dt in {session["dt"] for session in sessions}:
            for _, lines in read_new_corpus_objects(
                operator_s3,
                ansible_vars["corpus_bucket_name"],
                f"{prefix}{dt}/",
                since,
                checked_keys,
            ):
                for record in map(json.loads, lines):
                    if record["session"] in records:
                        records[record["session"]].append(record)
        return all(
            reply in server_text(records[session["session"]]).replace("\r", "")
            for session, reply in zip(sessions, replies, strict=True)
        )

    poll(
        both_outputs_are_in_corpus,
        CORPUS_TIMEOUT_SECONDS,
        CORPUS_POLL_SECONDS,
        f"the Corpus does not have the output of each session in {sessions} under {prefix} "
        f"after {CORPUS_TIMEOUT_SECONDS} s",
    )


@pytest.mark.timeout(600)
def test_corpus_has_each_cowrie_record(
    honeypot, honeypot_vars, ansible_vars, operator_s3, flush_vector
):
    name = honeypot_vars["inventory_hostname"]
    log_path = f"{honeypot_vars['cowrie_dir']}/var/log/cowrie/cowrie.json"
    until = datetime.fromtimestamp(int(honeypot.check_output("date +%s")), UTC)
    since = max(
        until - COWRIE_RECORDS_MAXIMUM_AGE,
        datetime.fromisoformat(ansible_vars["verify_cowrie_records_start"]),
    )
    records = read_cowrie_record_digests(honeypot, log_path, since, until)
    assert records, f"{log_path} of {name} has no record from {since} to {until}"

    dates = sorted({timestamp[:10] for timestamp, _ in records})
    checked_keys = set()
    delivered = set()

    def read_corpus():
        for date in dates:
            for _, lines in read_new_corpus_objects(
                operator_s3,
                ansible_vars["corpus_bucket_name"],
                f"source=cowrie/host={name}/dt={date}/",
                since,
                checked_keys,
            ):
                delivered.update(hashlib.sha256(line.encode()).hexdigest() for line in lines)

    def corpus_has_each_record():
        flush_vector()
        read_corpus()
        return not describe_gaps(records, delivered)

    def describe_loss():
        missing = sum(digest not in delivered for _, digest in records)
        gaps = "; ".join(describe_gaps(records, delivered))
        return f"the Corpus does not have {missing} of {len(records)} records of {name}: {gaps}"

    read_corpus()
    poll(corpus_has_each_record, CORPUS_TIMEOUT_SECONDS, CORPUS_POLL_SECONDS, describe_loss)
