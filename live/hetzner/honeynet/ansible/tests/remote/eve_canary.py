import json
import socket
import sys
from datetime import UTC, datetime

log_path, offset, workstation_ip, sid = sys.argv[1], int(sys.argv[2]), sys.argv[3], int(sys.argv[4])

with open(log_path, "rb") as log:
    log.seek(0, 2)
    log.seek(offset if log.tell() >= offset else 0)
    for raw in log:
        line = raw.decode().rstrip("\n")
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if (
            event.get("event_type") == "alert"
            and event.get("src_ip") == workstation_ip
            and event["alert"].get("signature_id") == sid
        ):
            event_time = datetime.strptime(event["timestamp"], "%Y-%m-%dT%H:%M:%S.%f%z")
            print(
                json.dumps(
                    {
                        "line": line,
                        "dt": event_time.astimezone(UTC).strftime("%Y-%m-%d"),
                        "host": socket.gethostname(),
                    }
                )
            )
            break
