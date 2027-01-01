import json
import sys

log_path, since, source_ip, url = sys.argv[1:5]

recorded = set()
with open(log_path) as log:
    for line in log:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("src_ip") != source_ip or event.get("timestamp", "") < since:
            continue
        event_id = event.get("eventid")
        if (event_id == "cowrie.command.input" and url in event.get("input", "")) or (
            event_id == "cowrie.session.file_download" and event.get("url") == url
        ):
            recorded.add(event_id)
print(json.dumps(sorted(recorded)))
