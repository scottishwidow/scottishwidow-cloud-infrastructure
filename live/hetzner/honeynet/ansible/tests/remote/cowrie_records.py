import glob
import hashlib
import json
import os
import sys
from datetime import datetime

log_path = sys.argv[1]
since, until = map(datetime.fromisoformat, sys.argv[2:4])

# Cowrie renames the log each day and adds the date to the name.
for path in glob.glob(f"{glob.escape(log_path)}*"):
    if os.path.getmtime(path) < since.timestamp():
        continue
    with open(path, "rb") as log:
        for raw in log:
            if not raw.endswith(b"\n"):
                continue
            line = raw.removesuffix(b"\n")
            timestamp = json.loads(line)["timestamp"]
            if since <= datetime.fromisoformat(timestamp) < until:
                print(timestamp, hashlib.sha256(line).hexdigest())
