import pytest

DT = "2027-01-02"
SCANNER_IP = "203.0.113.7"
SCANNER_PORT = 40000
SIGNATURE_ID = 2000001
HONEYPOT_IPS = {"honeypot-1": "10.20.0.11", "honeypot-2": "10.20.0.12"}
FLOW_IDS = {"honeypot-1": 1001, "honeypot-2": 1002}


def suricata_records(honeypot, second):
    connection = {
        "flow_id": FLOW_IDS[honeypot],
        "src_ip": SCANNER_IP,
        "src_port": SCANNER_PORT,
        "dest_ip": HONEYPOT_IPS[honeypot],
        "dest_port": 2223,
        "proto": "TCP",
    }
    return [
        {
            "timestamp": f"{DT}T12:00:{second:02}.500000+0000",
            "event_type": "alert",
            "alert": {"signature_id": SIGNATURE_ID, "rev": 1, "signature": "made-up"},
            **connection,
        },
        {
            "timestamp": f"{DT}T12:01:00.000000+0000",
            "event_type": "flow",
            "flow": {
                "start": f"{DT}T12:00:{second:02}.000000+0000",
                "end": f"{DT}T12:00:{second + 10:02}.000000+0000",
            },
            **connection,
        },
    ]


def cowrie_session(honeypot, second):
    return {
        "timestamp": f"{DT}T12:00:{second:02}.100000Z",
        "eventid": "cowrie.session.connect",
        "session": f"session-of-{honeypot}",
        "protocol": "telnet",
        "src_ip": SCANNER_IP,
        "src_port": SCANNER_PORT,
        "dst_ip": "172.18.0.2",
        "dst_port": 2223,
    }


def opencanary_event(second):
    return {
        "utc_time": f"{DT} 12:00:{second:02}.100000",
        "logtype": 2000,
        "src_host": SCANNER_IP,
        "src_port": SCANNER_PORT,
        "dst_host": "172.18.0.3",
        "dst_port": 2121,
        "logdata": {},
    }


@pytest.fixture
def scan_of_two_honeypots(open_views):
    return open_views(
        {
            ("suricata", "sensor", DT): [
                *suricata_records("honeypot-1", 1),
                *suricata_records("honeypot-2", 3),
            ],
            ("cowrie", "honeypot-1", DT): [cowrie_session("honeypot-1", 1)],
            ("cowrie", "honeypot-2", DT): [cowrie_session("honeypot-2", 3)],
            ("opencanary", "honeypot-2", DT): [opencanary_event(4)],
        }
    )


def test_flow_joins_only_sessions_of_its_honeypot(scan_of_two_honeypots):
    joined = scan_of_two_honeypots.execute(
        "SELECT flow_id, source, host FROM flow_sessions ORDER BY ALL"
    ).fetchall()
    assert joined == [
        (FLOW_IDS["honeypot-1"], "cowrie", "honeypot-1"),
        (FLOW_IDS["honeypot-2"], "cowrie", "honeypot-2"),
        (FLOW_IDS["honeypot-2"], "opencanary", "honeypot-2"),
    ]


def test_alert_joins_only_session_of_its_honeypot(scan_of_two_honeypots):
    joined = scan_of_two_honeypots.execute(
        "SELECT flow_id, session_id FROM alert_sessions ORDER BY flow_id"
    ).fetchall()
    assert joined == [
        (FLOW_IDS["honeypot-1"], "session-of-honeypot-1"),
        (FLOW_IDS["honeypot-2"], "session-of-honeypot-2"),
    ]
