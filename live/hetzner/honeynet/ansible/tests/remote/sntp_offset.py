import json
import socket
import struct
import sys
import time

NTP_TO_UNIX_SECONDS = 2208988800
CLIENT_REQUEST = b"\x23" + 47 * b"\0"


def ntp_time(reply, offset):
    seconds, fraction = struct.unpack("!II", reply[offset : offset + 8])
    return seconds - NTP_TO_UNIX_SECONDS + fraction / 2**32


with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
    sock.settimeout(5)
    sent = time.time()
    sock.sendto(CLIENT_REQUEST, (sys.argv[1], 123))
    reply, _ = sock.recvfrom(48)
    received = time.time()

server_received, server_sent = ntp_time(reply, 32), ntp_time(reply, 40)
print(
    json.dumps(
        {
            "stratum": reply[1],
            "offset": ((server_received - sent) + (server_sent - received)) / 2,
        }
    )
)
