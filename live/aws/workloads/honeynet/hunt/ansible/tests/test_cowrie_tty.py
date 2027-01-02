import base64

import pytest

DT = "2027-01-02"
NEXT_DT = "2027-01-03"
HOST = "honeypot-1"
SESSION = "0123456789ab"
ATTACKER_IP = "203.0.113.7"
OPERATOR_IP = "198.51.100.9"
INPUT, OUTPUT = 1, 2
MARKER_INPUT = "echo session-evidence-1"


def frame(seq, output=None, time="12:00:00.000000", dt=DT, **fields):
    record = {
        "session": SESSION,
        "channel": 0,
        "type": "i",
        "seq": seq,
        "timestamp": f"{dt}T{time}Z",
        "direction": INPUT if output is None else OUTPUT,
        "length": 1 if output is None else len(output),
    }
    if output is not None:
        record["data"] = base64.b64encode(output).decode()
    return record | fields


def cowrie_event(time="12:00:00.000000", dt=DT, src_ip=ATTACKER_IP, **fields):
    return {
        "timestamp": f"{dt}T{time}Z",
        "eventid": "cowrie.command.input",
        "session": SESSION,
        "src_ip": src_ip,
        "input": "uname",
    } | fields


@pytest.fixture
def open_tty_views(open_views):
    def open_database(frames, events=None):
        partitions = {
            # DuckDB cannot create a view on a source that has no object.
            ("suricata", "sensor", DT): [{"event_type": "made-up"}],
            ("opencanary", HOST, DT): [{"logtype": 1}],
        }
        for source, records in (("cowrie_tty", frames), ("cowrie", events or [cowrie_event()])):
            for record in records:
                key = (source, record.pop("host", HOST), record["timestamp"][:10])
                partitions.setdefault(key, []).append(record)
        return open_views(partitions)

    return open_database


def session_output(views):
    return views.execute("SELECT output FROM cowrie_session_output").fetchall()


def test_views_open_before_the_first_tty_record(open_tty_views):
    views = open_tty_views([])
    assert views.execute("SELECT count(*) FROM cowrie_tty_frames").fetchall() == [(0,)]
    assert session_output(views) == []


def test_frames_with_the_same_time_keep_their_order(open_tty_views):
    frames = [frame(seq, str(seq).encode()) for seq in range(12)]
    views = open_tty_views(frames[::-1])
    rows = views.execute("SELECT seq, output FROM cowrie_tty_frames").fetchall()
    assert rows == [(seq, str(seq)) for seq in range(12)]
    assert session_output(views) == [("01234567891011",)]


def test_split_frame_is_one_row(open_tty_views):
    output = bytes(range(256)) * 3
    parts = [
        frame(1, output[start : start + 255], part=part, length=len(output))
        for part, start in enumerate(range(0, len(output), 255))
    ]
    views = open_tty_views([frame(0), *parts[::-1]])
    rows = views.execute("SELECT seq, length, data FROM cowrie_tty_frames").fetchall()
    assert rows == [(0, 1, None), (1, len(output), output)]


@pytest.mark.parametrize(
    ("outputs", "expected"),
    [
        pytest.param([b"a\xffb"], "a\ufffdb", id="invalid-byte"),
        pytest.param([b"a\xe2\x82"], "a\ufffd\ufffd", id="truncated-character"),
        pytest.param([b"\xed\xa0\x80"], "\ufffd" * 3, id="surrogate"),
        pytest.param([b"\xe2\x82", b"\xac"], "\u20ac", id="character-in-two-frames"),
        pytest.param([b"\x00\x1b[4h\xf0\x9f\x98\x80"], "\x00\x1b[4h\U0001f600", id="valid"),
    ],
)
def test_output_with_any_bytes_is_text(open_tty_views, outputs, expected):
    views = open_tty_views([frame(seq, output) for seq, output in enumerate(outputs)])
    assert session_output(views) == [(expected,)]


def test_invalid_base64_does_not_fail_the_query(open_tty_views):
    views = open_tty_views([frame(0, b"x", data="!"), frame(1, b"kept")])
    assert session_output(views) == [("kept",)]


def test_tty_logs_of_one_session_follow_their_start(open_tty_views):
    views = open_tty_views(
        [
            frame(0, b"second", "12:00:05.000000", channel=0, type="e"),
            frame(0, b"first ", "12:00:01.000000", channel=1, type="e"),
            frame(1, b"log ", "12:00:06.000000", channel=1, type="e"),
        ]
    )
    rows = views.execute("SELECT output, tty_logs FROM cowrie_session_output").fetchall()
    assert rows == [("first log second", 2)]


def test_sessions_with_the_same_id_on_two_hosts_stay_apart(open_tty_views):
    views = open_tty_views([frame(0, b"one"), frame(0, b"two") | {"host": "honeypot-2"}])
    rows = views.execute(
        "SELECT host, output, src_ip FROM cowrie_session_output ORDER BY host"
    ).fetchall()
    assert rows == [(HOST, "one", ATTACKER_IP), ("honeypot-2", "two", None)]


def test_repeated_record_counts_once(open_tty_views):
    views = open_tty_views([frame(0, b"once"), frame(0, b"once")])
    assert session_output(views) == [("once",)]


def test_session_across_midnight_has_one_output_and_its_verification(open_tty_views):
    views = open_tty_views(
        [
            frame(0, b"before ", "23:59:59.900000"),
            frame(1, b"after", "00:00:00.100000", dt=NEXT_DT),
        ],
        [cowrie_event("23:59:59.800000", src_ip=OPERATOR_IP, input=MARKER_INPUT)],
    )
    rows = views.execute(
        "SELECT output, src_ip, verification, dt::VARCHAR FROM cowrie_session_output"
    ).fetchall()
    assert rows == [("before after", OPERATOR_IP, True, DT)]
    rows = views.execute("SELECT dt::VARCHAR, src_ip, verification FROM cowrie_tty_frames")
    assert rows.fetchall() == [(DT, OPERATOR_IP, True), (NEXT_DT, OPERATOR_IP, True)]


def test_session_of_an_attacker_is_not_verification(open_tty_views):
    views = open_tty_views(
        [frame(0, b"x"), frame(0, b"y", session="no-cowrie-record")],
        [cowrie_event(), cowrie_event(session="other", src_ip=OPERATOR_IP, input=MARKER_INPUT)],
    )
    rows = views.execute("SELECT verification FROM cowrie_tty_frames").fetchall()
    assert rows == [(False,), (False,)]


def test_output_follows_the_command_that_caused_it(open_tty_views):
    views = open_tty_views(
        [frame(2, b"Linux", "12:00:01.500000"), frame(5, b"root", "12:00:02.500000")],
        [cowrie_event("12:00:01.000000"), cowrie_event("12:00:02.000000", input="id")],
    )
    rows = views.execute(
        """
        SELECT text FROM (
            SELECT event_time, 'input' AS kind, input AS text, 0 AS seq FROM cowrie_events
            UNION ALL
            SELECT event_time, 'output', output, seq FROM cowrie_tty_frames WHERE direction = 2
        ) ORDER BY event_time, kind, seq
        """
    ).fetchall()
    assert rows == [("uname",), ("Linux",), ("id",), ("root",)]


def test_dt_filter_reads_only_that_partition(open_tty_views, tmp_path):
    views = open_tty_views([frame(0, b"x"), frame(0, b"y", dt=NEXT_DT)])
    (other,) = tmp_path.glob(f"*/source=cowrie_tty/*/dt={NEXT_DT}/*")
    other.write_bytes(b"not gzip")
    rows = views.execute(f"SELECT output FROM cowrie_tty_frames WHERE dt = DATE '{DT}'")
    assert rows.fetchall() == [("x",)]


def test_tty_records_leave_the_cowrie_views_unchanged(open_tty_views):
    views = open_tty_views([frame(0, b"x")])
    assert views.execute("SELECT count(*) FROM cowrie_events").fetchall() == [(1,)]
    assert views.execute("SELECT count(*) FROM honeypot_sessions").fetchall() == [(1,)]
    rows = views.execute("SELECT source, record_count FROM corpus_coverage ORDER BY source")
    assert rows.fetchall() == [("cowrie", 1), ("cowrie_tty", 1), ("opencanary", 1), ("suricata", 1)]
