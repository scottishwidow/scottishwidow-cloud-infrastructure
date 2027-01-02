import json
import sys

log_path, offset, honeypot_ip, file_name = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]


def requested_file(event):
    if event.get("event_type") == "tftp":
        return event["tftp"].get("file")
    if event.get("event_type") == "ftp" and event["ftp"].get("command") == "RETR":
        return event["ftp"].get("command_data")
    return None


event_types = set()
with open(log_path, "rb") as log:
    log.seek(0, 2)
    log.seek(offset if log.tell() >= offset else 0)
    for line in log:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("src_ip") == honeypot_ip and requested_file(event) == file_name:
            event_types.add(event["event_type"])
print(json.dumps(sorted(event_types)))
