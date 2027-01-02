import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import yaml

ANSIBLE_DIR = Path(__file__).resolve().parent.parent
README = ANSIBLE_DIR.parent / "README.md"
DT = (datetime.now(UTC) - timedelta(days=1)).date().isoformat()
HONEYPOT = "honeypot-1"
HONEYPOT_IP = "10.20.0.11"
ATTACKER_IP = "203.0.113.7"
OPERATOR_IP = "198.51.100.9"
VIEW_DEFAULTS = yaml.safe_load(
    (ANSIBLE_DIR / "roles" / "corpus_views" / "defaults" / "main.yml").read_text()
)
VERIFICATION_PASSWORD = VIEW_DEFAULTS["corpus_views_verification_cowrie_password"]

LOGIN_SUCCESS = {"eventid": "cowrie.login.success", "username": "root", "password": "made-up"}
LOGIN_FAILED = {"eventid": "cowrie.login.failed", "username": "root", "password": "made-up"}
VERIFICATION_LOGIN = LOGIN_FAILED | {"password": VERIFICATION_PASSWORD}
COMMAND = {"eventid": "cowrie.command.input", "input": "uname -a"}
OPENCANARY_START = {"utc_time": f"{DT} 11:00:00.000000", "logtype": 1001, "src_port": -1}

LOST_COMMANDS = {"pkts_toserver": 17, "bytes_toserver": 1260}
LOGIN_ALONE = {"pkts_toserver": 9, "bytes_toserver": 618}
LOGIN_ALONE_IN_SMALL_PACKETS = {"pkts_toserver": 44, "bytes_toserver": 2988}


def session_records(session, src_port, events, traffic, protocol="telnet", src_ip=ATTACKER_IP):
    flow = {
        "timestamp": f"{DT}T12:01:00.000000+0000",
        "event_type": "flow",
        "flow_id": src_port,
        "src_ip": src_ip,
        "src_port": src_port,
        "dest_ip": HONEYPOT_IP,
        "dest_port": 2223,
        "proto": "TCP",
        "flow": {
            "start": f"{DT}T12:00:00.000000+0000",
            "end": f"{DT}T12:00:10.000000+0000",
            **traffic,
        },
    }
    connect = {"eventid": "cowrie.session.connect", "src_port": src_port, "protocol": protocol}
    cowrie = [
        {
            "timestamp": f"{DT}T12:00:{second:02}.100000Z",
            "session": session,
            "src_ip": src_ip,
            **event,
        }
        for second, event in enumerate([connect, *events, {"eventid": "cowrie.session.closed"}])
    ]
    return flow, cowrie


@pytest.fixture
def documented_query():
    section = README.read_text().split("\n### Lost Telnet input\n", 1)[1].split("\n### ", 1)[0]
    return re.search(r"```sql\n(.*?)```", section, re.DOTALL).group(1)


@pytest.fixture
def listed_sessions(open_views, documented_query):
    def list_sessions(*sessions):
        flows, cowrie = zip(*sessions, strict=True)
        connection = open_views(
            {
                ("suricata", "sensor", DT): flows,
                ("cowrie", HONEYPOT, DT): [record for records in cowrie for record in records],
                ("opencanary", HONEYPOT, DT): [OPENCANARY_START],
            }
        )
        rows = connection.execute(
            f"SELECT session_id FROM ({documented_query.rstrip().removesuffix(';')}) ORDER BY ALL"
        ).fetchall()
        return [session_id for (session_id,) in rows]

    return list_sessions


def test_query_lists_login_with_lost_commands(listed_sessions):
    assert listed_sessions(
        session_records("lost", 40001, [LOGIN_SUCCESS], LOST_COMMANDS),
    ) == ["lost"]


@pytest.mark.parametrize(
    ("events", "traffic", "protocol"),
    [
        pytest.param([LOGIN_FAILED], LOST_COMMANDS, "telnet", id="failed-login-only"),
        pytest.param([LOGIN_SUCCESS, COMMAND], LOST_COMMANDS, "telnet", id="input"),
        pytest.param([LOGIN_SUCCESS], LOST_COMMANDS, "ssh", id="ssh"),
        pytest.param([LOGIN_SUCCESS], LOGIN_ALONE, "telnet", id="login-alone"),
        pytest.param(
            [LOGIN_SUCCESS], LOGIN_ALONE_IN_SMALL_PACKETS, "telnet", id="login-in-small-packets"
        ),
    ],
)
def test_query_omits_other_session(listed_sessions, events, traffic, protocol):
    assert listed_sessions(
        session_records("lost", 40001, [LOGIN_SUCCESS], LOST_COMMANDS),
        session_records("other", 40002, events, traffic, protocol),
    ) == ["lost"]


def test_query_omits_verification_traffic(listed_sessions):
    assert listed_sessions(
        session_records("lost", 40001, [LOGIN_SUCCESS], LOST_COMMANDS),
        session_records("marker", 40002, [VERIFICATION_LOGIN], LOGIN_ALONE, src_ip=OPERATOR_IP),
        session_records("verification", 40003, [LOGIN_SUCCESS], LOST_COMMANDS, src_ip=OPERATOR_IP),
    ) == ["lost"]
