import json
import socket
import struct
import sys

host, port, opcode, file_name = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]

with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
    sock.settimeout(5)
    sock.sendto(struct.pack("!H", opcode) + file_name.encode() + b"\0octet\0", (host, port))
    try:
        reply, (_, reply_port) = sock.recvfrom(1024)
    except OSError:
        print(json.dumps(None))
    else:
        reply_opcode, code = struct.unpack("!HH", reply[:4])
        print(json.dumps({"opcode": reply_opcode, "code": code, "port": reply_port}))
