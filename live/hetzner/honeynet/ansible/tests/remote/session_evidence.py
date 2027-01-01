import json
import sys

source, log_path, nonce = sys.argv[1:4]


def is_cowrie_probe(record):
    return record.get("eventid") == "cowrie.command.input" and nonce in record.get("input", "")


def is_opencanary_probe(record):
    return (record.get("logdata") or {}).get("USERNAME") == nonce


matches, time_field = {
    "cowrie": (is_cowrie_probe, "timestamp"),
    "opencanary": (is_opencanary_probe, "utc_time"),
}[source]

with open(log_path) as log:
    for raw in log:
        line = raw.rstrip("\n")
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if matches(record):
            print(json.dumps({"line": line, "dt": record[time_field][:10]}))
            break
