import json
import sys

log_path, since, source_ip = sys.argv[1:4]

logtypes = set()
with open(log_path) as log:
    for line in log:
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if record.get("src_host") == source_ip and record.get("utc_time", "") >= since:
            logtypes.add(record.get("logtype"))
print(json.dumps(sorted(logtypes)))
