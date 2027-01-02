import pytest

DT = "2027-01-02"
DIRECTORY_PROBES = [
    ">/var/run/.x&&cd /var/run;>/mnt/.x&&cd /mnt;",
    ">/var/.f && chmod 777 /var/.f && /var/.f && cd /var/;",
    "> /tmp/0 && chmod 777 /tmp/0 && /tmp/0 && cd /tmp/",
    "/bin/busybox echo > /tmp/.fxcat && sh /tmp/.fxcat && cd /tmp/",
]
FIREWALL_FLUSHES = [
    "iptables -F",
    "iptables --flush",
    "iptables -F INPUT",
    "/sbin/iptables -t nat -F",
]
OTHER_INPUTS = [
    "echo test > /tmp/a",
    "cd /tmp",
    "echo x > /tmp/a; cd /tmp",
    "make > /dev/null && cd /tmp",
    "ls 2>/dev/null && cd /tmp",
    "iptables -L",
    "iptables -A INPUT -j DROP",
]


@pytest.fixture
def techniques_of(open_views):
    def read_techniques(text):
        record = {
            "timestamp": f"{DT}T12:00:00.000000Z",
            "eventid": "cowrie.command.input",
            "session": "a1b2c3d4e5f6",
            "src_ip": "203.0.113.7",
            "input": text,
        }
        views = open_views(
            {
                # DuckDB cannot create a view on a source that has no object.
                ("suricata", "sensor", DT): [{"event_type": "made-up"}],
                ("cowrie", "honeypot-1", DT): [record],
                ("opencanary", "honeypot-1", DT): [{"logtype": 1}],
            }
        )
        return views.execute(
            "SELECT technique_id, technique_name, evidence FROM session_techniques"
            " WHERE technique_id IN ('T1083', 'T1562.004')"
        ).fetchall()

    return read_techniques


@pytest.mark.parametrize("text", DIRECTORY_PROBES)
def test_writable_directory_probe_gives_discovery_only(techniques_of, text):
    assert techniques_of(text) == [("T1083", "File and Directory Discovery", "pattern")]


@pytest.mark.parametrize("text", FIREWALL_FLUSHES)
def test_firewall_flush_gives_disabled_firewall_only(techniques_of, text):
    assert techniques_of(text) == [("T1562.004", "Disable or Modify System Firewall", "pattern")]


@pytest.mark.parametrize("text", OTHER_INPUTS)
def test_other_input_gives_neither_technique(techniques_of, text):
    assert techniques_of(text) == []
