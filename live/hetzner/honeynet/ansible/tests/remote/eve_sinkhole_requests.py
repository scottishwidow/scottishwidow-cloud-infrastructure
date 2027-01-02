import json
import sys

log_path, offset, honeypot_ip, request_name = (
    sys.argv[1],
    int(sys.argv[2]),
    sys.argv[3],
    sys.argv[4],
)


def requested_names(event):
    event_type = event.get("event_type")
    if event_type == "http":
        return [event["http"].get("url", "").removeprefix("/")]
    if event_type == "tls":
        # With TLS 1.3, the basic tls event holds neither the SNI nor the certificate.
        return [str(event.get("src_port"))]
    if event_type == "dns":
        return [query.get("rrname") for query in event["dns"].get("queries", [])]
    if event_type == "tftp":
        return [event["tftp"].get("file")]
    if event_type == "ftp" and event["ftp"].get("command") == "RETR":
        return [event["ftp"].get("command_data")]
    return []


event_types = set()
with open(log_path, "rb") as log:
    log.seek(0, 2)
    log.seek(offset if log.tell() >= offset else 0)
    for line in log:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("src_ip") == honeypot_ip and request_name in requested_names(event):
            event_types.add(event["event_type"])
print(json.dumps(sorted(event_types)))
