import json
import sys

log_path, offset, source_ip, honeypot_ip, port = (
    sys.argv[1],
    int(sys.argv[2]),
    sys.argv[3],
    sys.argv[4],
    int(sys.argv[5]),
)

app_protos = set()
with open(log_path, "rb") as log:
    log.seek(0, 2)
    log.seek(offset if log.tell() >= offset else 0)
    for line in log:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if (
            event.get("src_ip") == source_ip
            and event.get("dest_ip") == honeypot_ip
            and event.get("dest_port") == port
            and event.get("app_proto")
        ):
            app_protos.add(event["app_proto"])
print(json.dumps(sorted(app_protos)))
