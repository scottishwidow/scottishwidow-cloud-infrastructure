import json
import sys

log_path, command = sys.argv[1:3]

sessions = []
closed = []
with open(log_path) as log:
    for raw in log:
        try:
            record = json.loads(raw)
        except ValueError:
            continue
        if record.get("eventid") == "cowrie.command.input" and record.get("input") == command:
            sessions.append(record["session"])
        elif record.get("eventid") == "cowrie.log.closed" and record["session"] in sessions:
            closed.append(
                {
                    "session": record["session"],
                    "dt": record["timestamp"][:10],
                    "duplicate": record["duplicate"],
                }
            )
print(json.dumps(closed))
