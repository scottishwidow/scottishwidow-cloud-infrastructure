import pytest

DT = "2027-01-02"
ATTACKER_IP = "203.0.113.7"
SENSOR_IP = "10.20.0.2"
HONEYPOT_1_IP = "10.20.0.11"
HONEYPOT_2_IP = "10.20.0.12"
LAST_HONEYPOT_IP = "10.20.0.254"
SURICATA_VIEWS = ["suricata_events", "suricata_alerts", "suricata_flows"]
VIEWS_WITH_HONEYPOT = [*SURICATA_VIEWS, "suricata_alerts_enriched"]
CONNECTION_COLUMNS = ["src_ip", "src_port", "dest_ip", "dest_port", "proto", "app_proto"]
PARTITION_COLUMNS = ["record", "host", "dt", "object_key", "verification"]
COLUMNS_BEFORE_HONEYPOT = {
    "suricata_events": [
        *["event_time", "event_type", "flow_id", "community_id", "in_iface"],
        *CONNECTION_COLUMNS,
        *PARTITION_COLUMNS,
    ],
    "suricata_alerts": [
        *["event_time", "flow_id", "community_id"],
        *CONNECTION_COLUMNS,
        *["signature_id", "signature_rev", "signature", "category", "severity", "action"],
        "mitre_technique_ids",
        *PARTITION_COLUMNS,
    ],
    "suricata_flows": [
        *["event_time", "flow_id", "community_id"],
        *CONNECTION_COLUMNS,
        *["flow_start", "flow_end", "flow_state", "flow_end_reason"],
        *["packets_to_server", "packets_to_client", "bytes_to_server", "bytes_to_client"],
        *PARTITION_COLUMNS,
    ],
}


def suricata_records(flow_id, addresses):
    connection = {"flow_id": flow_id, "src_port": 40000, "dest_port": 80, "proto": "TCP"}
    return [
        {"timestamp": f"{DT}T12:00:00.000000+0000", "event_type": event_type}
        | connection
        | addresses
        for event_type in ("alert", "flow")
    ]


@pytest.fixture
def open_connections(open_views):
    def open_database(*connections):
        records = [
            record
            for flow_id, addresses in enumerate(connections, start=1)
            for record in suricata_records(flow_id, addresses)
        ]
        return open_views(
            {
                ("suricata", "sensor", DT): records,
                # DuckDB cannot create a view on a source that has no object.
                ("cowrie", "honeypot-1", DT): [{"eventid": "made-up"}],
                ("opencanary", "honeypot-1", DT): [{"logtype": 1}],
            }
        )

    return open_database


@pytest.mark.parametrize("view", VIEWS_WITH_HONEYPOT)
def test_honeypot_filter_gives_only_records_of_that_honeypot(open_connections, view):
    views = open_connections(
        {"src_ip": ATTACKER_IP, "dest_ip": HONEYPOT_1_IP},
        {"src_ip": ATTACKER_IP, "dest_ip": HONEYPOT_2_IP},
        {"src_ip": HONEYPOT_2_IP, "dest_ip": ATTACKER_IP},
        {"src_ip": HONEYPOT_1_IP, "dest_ip": ATTACKER_IP},
        {"src_ip": ATTACKER_IP, "dest_ip": SENSOR_IP},
    )
    rows = views.execute(
        f"SELECT DISTINCT flow_id, host FROM {view} WHERE honeypot = 'honeypot-2' ORDER BY flow_id"
    ).fetchall()
    assert rows == [(2, "sensor"), (3, "sensor")]


@pytest.mark.parametrize("view", SURICATA_VIEWS)
@pytest.mark.parametrize(
    "addresses",
    [
        pytest.param({"src_ip": ATTACKER_IP, "dest_ip": "198.51.100.9"}, id="no-honeypot"),
        pytest.param({"src_ip": ATTACKER_IP, "dest_ip": SENSOR_IP}, id="sensor"),
        pytest.param({"src_ip": ATTACKER_IP, "dest_ip": "10.20.0.10"}, id="below-honeypot-1"),
        pytest.param({"src_ip": ATTACKER_IP, "dest_ip": "10.20.0.255"}, id="broadcast"),
        pytest.param({"src_ip": ATTACKER_IP, "dest_ip": "10.20.1.11"}, id="other-network"),
        pytest.param({"src_ip": "2001:db8::11", "dest_ip": "::ffff:10.20.0.11"}, id="ipv6"),
        pytest.param({}, id="missing"),
        pytest.param({"src_ip": None, "dest_ip": ""}, id="null-and-empty"),
        pytest.param({"src_ip": "10.20.0.011", "dest_ip": "10.20.0.11.5"}, id="malformed"),
        pytest.param({"src_ip": "10x20x0x11", "dest_ip": "10.20.0.99999999999"}, id="not-ipv4"),
    ],
)
def test_record_without_honeypot_has_null(open_connections, view, addresses):
    views = open_connections(addresses)
    rows = views.execute(f"SELECT DISTINCT honeypot FROM {view}").fetchall()
    assert rows == [(None,)]


@pytest.mark.parametrize("view", SURICATA_VIEWS)
def test_honeypot_column_leaves_the_other_columns_unchanged(open_connections, view):
    views = open_connections({"src_ip": ATTACKER_IP, "dest_ip": HONEYPOT_2_IP})
    result = views.execute(f"SELECT * FROM {view}")
    assert [column[0] for column in result.description] == [
        *COLUMNS_BEFORE_HONEYPOT[view],
        "honeypot",
    ]
    rows = views.execute(f"SELECT DISTINCT src_ip, dest_ip, host FROM {view}").fetchall()
    assert rows == [(ATTACKER_IP, HONEYPOT_2_IP, "sensor")]


def test_mapping_and_private_ip_are_inverses(open_connections):
    views = open_connections({})
    names = [f"honeypot-{number}" for number in range(1, 245)]
    mapped = views.execute(
        """
        SELECT name, honeypot_private_ip(name), honeypot_name(honeypot_private_ip(name))
        FROM (SELECT unnest(?) AS name)
        """,
        [names],
    ).fetchall()
    assert [name for _, _, name in mapped] == [name for name, _, _ in mapped] == names
    assert mapped[0][1] == HONEYPOT_1_IP
    assert mapped[-1][1] == LAST_HONEYPOT_IP
