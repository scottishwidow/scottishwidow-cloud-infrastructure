import ftplib
import json
import sys

host, commands = sys.argv[1], sys.argv[2:]

replies = {}
with ftplib.FTP(host, timeout=10) as ftp:
    ftp.login()
    for command in commands:
        try:
            replies[command] = ftp.sendcmd(command)
        except ftplib.Error as error:
            replies[command] = str(error)
print(json.dumps(replies))
