import json
import subprocess
import sys

region, method, url = sys.argv[1:4]

try:
    session = json.load(sys.stdin)
    curl_config = (
        f'aws-sigv4 = "aws:amz:{region}:s3"\n'
        f'user = "{session["AccessKeyId"]}:{session["SecretAccessKey"]}"\n'
        f'header = "x-amz-security-token: {session["SessionToken"]}"\n'
    )
except (ValueError, KeyError):
    sys.exit("the signing helper returned no Corpus session")

curl = ["curl", "--silent", "--show-error", "--fail-with-body", "--max-time", "30"]
curl += ["--config", "-"]
curl += ["--request", method]
if method == "PUT":
    curl += ["--data-binary", ""]
curl.append(url)

sys.exit(subprocess.run(curl, input=curl_config, text=True, check=False).returncode)
