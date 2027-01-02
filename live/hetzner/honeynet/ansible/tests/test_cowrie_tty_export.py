import base64
import hashlib
import importlib.util
import json
import os
import struct
import sys
import threading
import time
from pathlib import Path

import pytest

SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "roles"
    / "cowrie_tty_export"
    / "files"
    / "cowrie_tty_export.py"
)
VECTOR_MAXIMUM_LINE_BYTES = 102400
OPEN, CLOSE, WRITE = 1, 2, 3
INPUT, OUTPUT, EXEC_COMMAND = 1, 2, 3
SECOND = 1798848000
STALE_SECONDS = 3600
LOG_NAME = "20270102-000000-0123456789ab-0i.log"
TELNET_LOG_NAME = "20270102-000000-None-0i.log"
CLIENT_DATA = b"made-up client data"


def load_exporter_module():
    spec = importlib.util.spec_from_file_location("cowrie_tty_export", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


tty_export = load_exporter_module()


def frame(operation, direction=0, data=b"", microseconds=0):
    header = struct.pack("<iLiiLL", operation, 0, len(data), direction, SECOND, microseconds)
    return header + data


def tty_log(*frames):
    return b"".join([frame(OPEN), *frames, frame(CLOSE)])


def output_of(records):
    return b"".join(base64.b64decode(record["data"]) for record in records if "data" in record)


class Honeypot:
    def __init__(self, directory):
        self.tty = directory / "tty"
        self.export = directory / "export"
        self.links = self.export / "links"
        self.staging = self.export / "staging"
        self.outbox = self.export / "outbox"
        self.json_log = directory / "log" / "cowrie.json"
        for path in (self.tty, self.links, self.staging, self.outbox, self.json_log.parent):
            path.mkdir(parents=True)

    def exporter(self, **options):
        limits = {"outbox_max_files": 100, "outbox_max_bytes": 1 << 30} | options
        return tty_export.Exporter(self.tty, self.export, self.json_log, STALE_SECONDS, **limits)

    def close_as_cowrie(self, name, client_input):
        log = self.tty / name
        stored = self.tty / hashlib.sha256(client_input).hexdigest()
        if stored.exists():
            log.unlink()
            return True
        log.rename(stored)
        return False

    def link_closed_log(self, name, content, closed=SECOND):
        (self.links / name).write_bytes(content)
        os.utime(self.links / name, (closed, closed))

    def log_closed_event(self, session, size, **fields):
        event = {
            "eventid": "cowrie.log.closed",
            "session": session,
            "protocol": "telnet",
            "size": size,
            "duration_ms": 0,
            "timestamp": "2027-01-02T00:00:00.001000Z",
        } | fields
        with self.json_log.open("a") as json_log:
            json_log.write(json.dumps(event) + "\n")

    def export_log(self, content, name=LOG_NAME):
        exporter = self.exporter()
        (self.tty / name).write_bytes(content)
        exporter.link(name)
        self.close_as_cowrie(name, content)
        exporter.export_closed_logs()
        return self.records(name)

    def lines(self, name=LOG_NAME):
        path = self.outbox / name.replace(".log", ".ndjson")
        return path.read_text().splitlines() if path.exists() else []

    def records(self, name=LOG_NAME):
        return [json.loads(line) for line in self.lines(name)]


@pytest.fixture
def honeypot(tmp_path):
    return Honeypot(tmp_path)


def test_record_has_the_frame_fields(honeypot):
    records = honeypot.export_log(tty_log(frame(WRITE, OUTPUT, b"\xff$ ", 42)))
    assert records[1] == {
        "session": "0123456789ab",
        "channel": 0,
        "type": "i",
        "seq": 1,
        "timestamp": "2027-01-02T00:00:00.000042Z",
        "direction": OUTPUT,
        "length": 3,
        "data": base64.b64encode(b"\xff$ ").decode(),
    }
    assert [record["seq"] for record in records] == [0, 1, 2]


@pytest.mark.parametrize(
    ("direction", "log_name"),
    [
        pytest.param(INPUT, LOG_NAME, id="input"),
        pytest.param(EXEC_COMMAND, LOG_NAME.replace("i.log", "e.log"), id="exec-command"),
        pytest.param(9, LOG_NAME, id="unknown-direction"),
    ],
)
def test_client_data_is_left_out(honeypot, direction, log_name):
    records = honeypot.export_log(
        tty_log(frame(WRITE, direction, CLIENT_DATA), frame(WRITE, OUTPUT, b"reply")), log_name
    )
    assert records[1]["length"] == len(CLIENT_DATA)
    assert records[1]["direction"] == direction
    assert [record["seq"] for record in records if "data" in record] == [2]
    assert output_of(records) == b"reply"


def test_duplicate_log_keeps_its_own_output(honeypot):
    exporter = honeypot.exporter()
    names = [LOG_NAME, LOG_NAME.replace("0123456789ab", "ba9876543210")]
    duplicates = []
    for name, output in zip(names, (b"first", b"second"), strict=True):
        (honeypot.tty / name).write_bytes(
            tty_log(frame(WRITE, INPUT, CLIENT_DATA), frame(WRITE, OUTPUT, output))
        )
        exporter.link(name)
        duplicates.append(honeypot.close_as_cowrie(name, CLIENT_DATA))
    exporter.export_closed_logs()
    assert duplicates == [False, True]
    assert [output_of(honeypot.records(name)) for name in names] == [b"first", b"second"]
    assert list(honeypot.links.iterdir()) == []


@pytest.mark.parametrize(
    "tail",
    [
        pytest.param(frame(WRITE, OUTPUT, b"lost")[:-1], id="data"),
        pytest.param(frame(WRITE, OUTPUT, b"lost")[:10], id="header"),
        pytest.param(struct.pack("<iLiiLL", WRITE, 0, -1, OUTPUT, SECOND, 0), id="length"),
        pytest.param(struct.pack("<iLiiLL", 77, 0, 0, OUTPUT, SECOND, 0), id="operation"),
        pytest.param(
            struct.pack("<iLiiLL", WRITE, 0, 0, OUTPUT, SECOND, 1_000_000), id="microseconds"
        ),
    ],
)
def test_broken_log_keeps_its_complete_frames(honeypot, tail):
    records = honeypot.export_log(frame(OPEN) + frame(WRITE, OUTPUT, b"kept") + tail)
    assert output_of(records) == b"kept"
    assert len(records) == 2


def test_broken_log_does_not_stop_the_next_log(honeypot):
    exporter = honeypot.exporter()
    (honeypot.links / "20270101-000000-aaaaaaaaaaaa-0i.log").write_bytes(b"no frame")
    (honeypot.links / "20270101-000001-aaaaaaaaaaaa-0i.log").symlink_to("/etc/hostname")
    os.mkfifo(honeypot.links / "20270101-000002-aaaaaaaaaaaa-0i.log")
    (honeypot.links / LOG_NAME).write_bytes(tty_log(frame(WRITE, OUTPUT, b"next")))
    exporter.export_closed_logs()
    assert output_of(honeypot.records()) == b"next"
    assert [path.name for path in honeypot.outbox.iterdir()] == [f"{LOG_NAME[:-4]}.ndjson"]
    assert list(honeypot.links.iterdir()) == []


def test_large_frame_is_split_below_the_vector_limit(honeypot):
    output = os.urandom(3 * VECTOR_MAXIMUM_LINE_BYTES)
    records = honeypot.export_log(tty_log(frame(WRITE, OUTPUT, output)))
    parts = [record for record in records if record["seq"] == 1]
    assert max(len(line) for line in honeypot.lines()) < VECTOR_MAXIMUM_LINE_BYTES
    assert [record["part"] for record in parts] == list(range(len(parts)))
    assert {record["length"] for record in parts} == {len(output)}
    assert base64.b64decode("".join(record["data"] for record in parts)) == output


def test_telnet_session_comes_from_its_closed_event(honeypot):
    log = tty_log(frame(WRITE, OUTPUT, b"reply"))
    honeypot.link_closed_log(TELNET_LOG_NAME, log)
    honeypot.log_closed_event("ssh", 5, protocol="ssh")
    honeypot.log_closed_event("other-size", 6)
    honeypot.log_closed_event("other-time", 5, timestamp="2027-01-02T00:00:03Z")
    honeypot.log_closed_event("other-duration", 5, duration_ms=5000)
    honeypot.log_closed_event("later", 5, timestamp="2027-01-02T00:00:00.400000Z")
    honeypot.log_closed_event("match", 5)
    honeypot.exporter().export_closed_logs()
    assert {record["session"] for record in honeypot.records(TELNET_LOG_NAME)} == {"match"}


def test_simultaneous_telnet_logs_get_different_sessions(honeypot):
    names = [TELNET_LOG_NAME, TELNET_LOG_NAME.replace("-0i", "-1i")]
    for name in names:
        honeypot.link_closed_log(name, tty_log(frame(WRITE, OUTPUT, b"reply")))
    honeypot.log_closed_event("first", 5)
    honeypot.log_closed_event("second", 5)
    honeypot.exporter().export_closed_logs()
    sessions = [honeypot.records(name)[0]["session"] for name in names]
    assert sorted(sessions) == ["first", "second"]


def test_telnet_log_waits_for_an_event_in_a_rotated_log(honeypot):
    exporter = honeypot.exporter()
    now = time.time()
    seconds = int(now)
    log = struct.pack("<iLiiLL", OPEN, 0, 0, 0, seconds, 0)
    honeypot.link_closed_log(TELNET_LOG_NAME, log, now)
    honeypot.log_closed_event("earlier", 7)
    exporter.export_closed_logs()
    assert honeypot.records(TELNET_LOG_NAME) == []

    timestamp = f"{time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime(seconds))}Z"
    honeypot.log_closed_event("match", 0, timestamp=timestamp)
    honeypot.json_log.rename(honeypot.json_log.with_name("cowrie.json.2027-01-01"))
    honeypot.log_closed_event("next-day", 7)
    exporter.export_closed_logs()
    assert [record["session"] for record in honeypot.records(TELNET_LOG_NAME)] == ["match"]


def test_telnet_log_without_an_event_keeps_its_output(honeypot):
    honeypot.link_closed_log(TELNET_LOG_NAME, tty_log(frame(WRITE, OUTPUT, b"reply")))
    honeypot.exporter().export_closed_logs()
    records = honeypot.records(TELNET_LOG_NAME)
    assert output_of(records) == b"reply"
    assert {record["session"] for record in records} == {None}


def test_failed_write_keeps_the_telnet_session(honeypot, monkeypatch):
    exporter = honeypot.exporter()
    honeypot.link_closed_log(TELNET_LOG_NAME, tty_log())
    honeypot.log_closed_event("match", 0)

    def fail(_descriptor):
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", fail)
        exporter.export_closed_logs()
    assert honeypot.records(TELNET_LOG_NAME) == []
    exporter.export_closed_logs()
    assert {record["session"] for record in honeypot.records(TELNET_LOG_NAME)} == {"match"}


def test_restart_exports_the_remaining_links(honeypot):
    (honeypot.links / LOG_NAME).write_bytes(tty_log(frame(WRITE, OUTPUT, b"remained")))
    honeypot.exporter().export_closed_logs()
    assert output_of(honeypot.records()) == b"remained"


@pytest.mark.parametrize("interrupted", ["fsync", "sync_directory", "unlink", "rename"])
def test_restart_after_an_interrupted_export_writes_each_frame_once(
    honeypot, monkeypatch, interrupted
):
    class Killed(BaseException):
        pass

    def kill(*_arguments, **_options):
        raise Killed

    content = tty_log(frame(WRITE, OUTPUT, b"once"))
    (honeypot.links / LOG_NAME).write_bytes(content)
    target = {"fsync": os, "sync_directory": tty_export, "unlink": Path, "rename": Path}
    with monkeypatch.context() as patch:
        patch.setattr(target[interrupted], interrupted, kill)
        with pytest.raises(Killed):
            honeypot.exporter().export_closed_logs()
    assert list(honeypot.outbox.iterdir()) == []

    honeypot.exporter().export_closed_logs()
    lines = honeypot.lines()
    assert output_of(honeypot.records()) == b"once"
    (honeypot.outbox / f"{LOG_NAME[:-4]}.ndjson").unlink()
    restarted = honeypot.exporter()
    restarted.link_open_logs()
    restarted.export_closed_logs()
    assert len(lines) == 3
    assert list(honeypot.outbox.iterdir()) == []


def test_open_log_waits_for_its_close(honeypot):
    exporter = honeypot.exporter()
    (honeypot.tty / LOG_NAME).write_bytes(frame(OPEN) + frame(WRITE, OUTPUT, b"$ "))
    exporter.link_open_logs()
    exporter.export_closed_logs()
    assert honeypot.records() == []
    assert [path.name for path in honeypot.links.iterdir()] == [LOG_NAME]


def test_abandoned_log_is_exported_once(honeypot):
    exporter = honeypot.exporter()
    log = honeypot.tty / LOG_NAME
    log.write_bytes(frame(OPEN) + frame(WRITE, OUTPUT, b"$ "))
    exporter.link(LOG_NAME)
    abandoned_at = time.time() - STALE_SECONDS - 1
    os.utime(log, (abandoned_at, abandoned_at))
    exporter.export_closed_logs()
    assert output_of(honeypot.records()) == b"$ "
    exporter.link_open_logs()
    assert list(honeypot.links.iterdir()) == []


@pytest.mark.parametrize(
    "limit", [{"outbox_max_files": 1}, {"outbox_max_bytes": 1}], ids=["files", "bytes"]
)
def test_full_outbox_keeps_the_links(honeypot, limit):
    exporter = honeypot.exporter(**limit)
    unread = honeypot.outbox / "unread.ndjson"
    unread.write_text("{}\n")
    (honeypot.links / LOG_NAME).write_bytes(tty_log())
    exporter.export_closed_logs()
    assert [path.name for path in honeypot.links.iterdir()] == [LOG_NAME]
    unread.unlink()
    exporter.export_closed_logs()
    assert len(honeypot.records()) == 2


def test_only_tty_log_names_are_linked(honeypot):
    exporter = honeypot.exporter()
    for name in ("a" * 64, "telnet-20270102-000000.log"):
        (honeypot.tty / name).write_bytes(tty_log())
    exporter.link_open_logs()
    assert list(honeypot.links.iterdir()) == []


def test_running_exporter_keeps_the_output_of_short_sessions(honeypot):
    threading.Thread(
        target=tty_export.run, args=(honeypot.exporter(outbox_max_files=1000), 0.01), daemon=True
    ).start()
    ready = honeypot.tty / "20270101-000000-aaaaaaaaaaaa-0i.log"
    ready.write_bytes(tty_log())
    deadline = time.monotonic() + 10
    while not (honeypot.links / ready.name).exists():
        assert time.monotonic() < deadline, "the exporter does not link a log"
        time.sleep(0.01)

    names = [f"20270102-000000-{number:012x}-0i.log" for number in range(60)]
    for name in names:
        log = honeypot.tty / name
        log.write_bytes(tty_log(frame(WRITE, OUTPUT, name.encode())))
        # The shortest Cowrie session needs several network round trips.
        time.sleep(0.01)
        honeypot.close_as_cowrie(name, CLIENT_DATA)
    while not all(honeypot.records(name) for name in names):
        assert time.monotonic() < deadline + 10, "the outbox does not hold each session"
        time.sleep(0.05)
    assert [output_of(honeypot.records(name)) for name in names] == [
        name.encode() for name in names
    ]
