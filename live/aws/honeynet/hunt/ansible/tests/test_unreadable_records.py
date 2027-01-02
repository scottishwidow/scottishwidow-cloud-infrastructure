import gzip
import json

DT = "2027-01-02"
PARTITION = ("suricata", "sensor", DT)


def flow(flow_id):
    return {
        "timestamp": f"{DT}T12:01:00.000000+0000",
        "event_type": "flow",
        "flow_id": flow_id,
        "src_ip": "203.0.113.7",
        "dest_ip": "10.20.0.11",
        "flow": {"start": f"{DT}T12:00:00.000000+0000", "end": f"{DT}T12:00:10.000000+0000"},
    }


def add_object(tmp_path, lines):
    source, host, dt = PARTITION
    (partition,) = tmp_path.glob(f"*/source={source}/host={host}/dt={dt}")
    with gzip.open(partition / "cut.log.gz", "wt") as corpus_object:
        corpus_object.writelines(f"{line}\n" for line in lines)


def test_cut_record_does_not_hide_the_other_records(open_views, tmp_path):
    connection = open_views(
        {
            PARTITION: [flow(1)],
            ("cowrie", "honeypot-1", DT): [{"eventid": "cowrie.session.connect"}],
            ("opencanary", "honeypot-1", DT): [{"logtype": 1001}],
        }
    )
    cut_record = json.dumps(flow(3))[40:]
    add_object(tmp_path, [json.dumps(flow(2)), cut_record, json.dumps(flow(4))])

    flow_ids = connection.execute("SELECT flow_id FROM suricata_flows ORDER BY flow_id").fetchall()
    unreadable = connection.execute(
        "SELECT count(*) FROM corpus_records WHERE record IS NULL"
    ).fetchone()

    assert flow_ids == [(1,), (2,), (4,)]
    assert unreadable == (1,)
