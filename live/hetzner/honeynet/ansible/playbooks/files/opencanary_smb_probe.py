#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import socket
import struct
import sys
import uuid

SMB2_PROTOCOL_ID = b"\xfeSMB"
SMB2_HEADER_LENGTH = 64
SMB2_COMMAND_NEGOTIATE = 0x0000
SMB2_NEGOTIATE_STRUCTURE_SIZE = 36
SMB2_NEGOTIATE_SIGNING_ENABLED = 0x0001

# SMB 3.1.1 needs negotiate contexts, so the request stops at 3.0.2.
SMB2_DIALECTS = (0x0202, 0x0210, 0x0300, 0x0302)


def build_negotiate_request() -> bytes:
    header = struct.pack(
        "<4sHHIHHIIQIIQ16s",
        SMB2_PROTOCOL_ID,
        SMB2_HEADER_LENGTH,
        0,
        0,
        SMB2_COMMAND_NEGOTIATE,
        1,
        0,
        0,
        0,
        0,
        0,
        0,
        bytes(16),
    )
    body = struct.pack(
        "<HHHHI16sQ",
        SMB2_NEGOTIATE_STRUCTURE_SIZE,
        len(SMB2_DIALECTS),
        SMB2_NEGOTIATE_SIGNING_ENABLED,
        0,
        0,
        uuid.uuid4().bytes,
        0,
    ) + struct.pack(f"<{len(SMB2_DIALECTS)}H", *SMB2_DIALECTS)
    message = header + body
    netbios_session_header = struct.pack(">I", len(message))
    return netbios_session_header + message


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Send an SMB2 Negotiate Request and print the reply as JSON."
    )
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", type=int, default=445)
    parser.add_argument("--timeout", type=float, default=10.0)
    arguments = parser.parse_args()

    try:
        with socket.create_connection(
            (arguments.host, arguments.port), timeout=arguments.timeout
        ) as connection:
            connection.sendall(build_negotiate_request())
            reply = connection.recv(4096)
            connection.shutdown(socket.SHUT_WR)
    except OSError as error:
        print(f"SMB probe failed: {error}", file=sys.stderr)
        return 1

    print(json.dumps({"reply": reply.decode("utf-8", "replace")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
