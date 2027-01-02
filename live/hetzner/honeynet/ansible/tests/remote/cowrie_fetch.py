import hashlib
import json
import sys

log_path, since, source_ip, command, url = sys.argv[1:6]

command_recorded = False
download_sha256 = None
input_sha256s = set()
with open(log_path) as log:
    for line in log:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("src_ip") != source_ip or event.get("timestamp", "") < since:
            continue
        event_id = event.get("eventid")
        if event_id == "cowrie.command.input":
            text = event.get("input", "")
            command_recorded = command_recorded or command in text
            input_sha256s.add(hashlib.sha256(text.encode()).hexdigest())
        elif event_id == "cowrie.session.file_download" and event.get("url") == url:
            download_sha256 = event.get("shasum")
print(
    json.dumps(
        {
            "command_recorded": command_recorded,
            "download_sha256": download_sha256,
            "script_input_recorded": download_sha256 in input_sha256s,
        }
    )
)
