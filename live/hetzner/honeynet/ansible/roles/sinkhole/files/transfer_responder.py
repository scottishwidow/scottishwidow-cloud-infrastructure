import argparse
import asyncio
import signal
import struct
from pathlib import Path

TFTP_READ_REQUEST = 1
TFTP_WRITE_REQUEST = 2
TFTP_DATA = 3
TFTP_ACK = 4
TFTP_ERROR = 5
TFTP_ACCESS_VIOLATION = 2
TFTP_ILLEGAL_OPERATION = 4
TFTP_BLOCK_BYTES = 512

FTP_IDLE_SECONDS = 60
FTP_SEND_SECONDS = 10
FTP_MAX_LINE_BYTES = 1024
FTP_REPLIES = {
    "USER": "331 Please specify the password.",
    "PASS": "230 Login successful.",
    "ACCT": "230 Login successful.",
    "SYST": "215 UNIX Type: L8",
    "TYPE": "200 Type set.",
    "MODE": "200 Mode set.",
    "STRU": "200 Structure set.",
    "NOOP": "200 OK.",
    "CWD": "250 Directory changed.",
    "CDUP": "250 Directory changed.",
    "PWD": '257 "/" is the current directory.',
    "STOR": "550 Permission denied.",
    "STOU": "550 Permission denied.",
    "APPE": "550 Permission denied.",
    "PORT": "502 Active mode is not available.",
    "EPRT": "502 Active mode is not available.",
    "QUIT": "221 Goodbye.",
}


def log(protocol, peer, text):
    print(f"{protocol} {peer[0]}:{peer[1]} {text}", flush=True)


def tftp_error(code, message):
    return struct.pack("!HH", TFTP_ERROR, code) + message.encode() + b"\0"


class TftpResponder(asyncio.DatagramProtocol):
    # Each reply depends only on the packet that it answers, and the client does the
    # retransmission. The responder thus keeps no transfer that a client can leave open.
    def __init__(self, body):
        self._body = body
        self._last_block = len(body) // TFTP_BLOCK_BYTES + 1

    def connection_made(self, transport):
        self._transport = transport

    def datagram_received(self, data, addr):
        reply = self._reply(data, addr)
        if reply is not None:
            self._transport.sendto(reply, addr)

    def _reply(self, packet, peer):
        if len(packet) < 4:
            return None
        opcode, block = struct.unpack("!HH", packet[:4])
        if opcode == TFTP_READ_REQUEST:
            name, *rest = packet[2:].split(b"\0")
            if not name or len(rest) < 2:
                return tftp_error(TFTP_ILLEGAL_OPERATION, "Illegal TFTP operation")
            log("tftp", peer, f"read {name.decode('latin-1')!r}")
            return self._data(1)
        if opcode == TFTP_WRITE_REQUEST:
            log("tftp", peer, "write refused")
            return tftp_error(TFTP_ACCESS_VIOLATION, "Access violation")
        if opcode == TFTP_ACK and block < self._last_block:
            return self._data(block + 1)
        return None

    def _data(self, block):
        start = (block - 1) * TFTP_BLOCK_BYTES
        return struct.pack("!HH", TFTP_DATA, block) + self._body[start : start + TFTP_BLOCK_BYTES]


class FtpResponder:
    def __init__(self, body, passive_address, data_port):
        self._body = body
        self._data_port = data_port
        host_and_port = [*passive_address.split("."), data_port // 256, data_port % 256]
        self._pasv_reply = (
            f"227 Entering Passive Mode ({','.join(str(part) for part in host_and_port)})."
        )

    async def serve_control(self, reader, writer):
        peer = writer.get_extra_info("peername")
        try:
            await self._send(writer, b"220 FTP server ready.\r\n")
            passive = False
            while line := await asyncio.wait_for(reader.readline(), FTP_IDLE_SECONDS):
                command, _, argument = line.decode("latin-1").strip().partition(" ")
                command = command.upper()
                if command in ("PASV", "EPSV"):
                    passive = True
                    reply = self._passive_reply(command, argument)
                elif command == "RETR":
                    log("ftp", peer, f"read {argument!r}")
                    reply = self._retrieve_reply(passive)
                    passive = False
                elif command == "SIZE":
                    reply = f"213 {len(self._body)}"
                else:
                    reply = FTP_REPLIES.get(command, "502 Command not implemented.")
                await self._send(writer, f"{reply}\r\n".encode())
                if command == "QUIT":
                    break
        except (OSError, TimeoutError, ValueError) as error:
            log("ftp", peer, f"closed after {type(error).__name__}")
        finally:
            await self._close(writer)

    # The data connection of each client gets the same body, so it needs no link to a
    # control connection. An idle client thus cannot hold the one data port.
    async def serve_data(self, _reader, writer):
        try:
            await self._send(writer, self._body)
        except (OSError, TimeoutError):
            pass
        finally:
            await self._close(writer)

    def _passive_reply(self, command, argument):
        if command == "PASV":
            return self._pasv_reply
        if argument.strip().upper() == "ALL":
            return "200 EPSV ALL OK."
        return f"229 Entering Extended Passive Mode (|||{self._data_port}|)."

    def _retrieve_reply(self, passive):
        if not passive:
            return "425 Use PASV first."
        return "150 Opening BINARY mode data connection.\r\n226 Transfer complete."

    @staticmethod
    async def _send(writer, data):
        writer.write(data)
        await asyncio.wait_for(writer.drain(), FTP_SEND_SECONDS)

    # A client that does not read keeps a closed connection open until the abort.
    @staticmethod
    async def _close(writer):
        writer.close()
        try:
            await asyncio.wait_for(writer.wait_closed(), FTP_SEND_SECONDS)
        except (OSError, TimeoutError):
            writer.transport.abort()


async def serve(arguments):
    body = arguments.body_file.read_bytes()
    loop = asyncio.get_running_loop()
    stopped = asyncio.Event()
    # Process 1 of a container ignores SIGTERM when it has no handler.
    loop.add_signal_handler(signal.SIGTERM, stopped.set)

    ftp = FtpResponder(body, arguments.passive_address, arguments.ftp_data_port)
    await loop.create_datagram_endpoint(
        lambda: TftpResponder(body), local_addr=("0.0.0.0", arguments.tftp_port)
    )
    await asyncio.start_server(
        ftp.serve_control, "0.0.0.0", arguments.ftp_port, limit=FTP_MAX_LINE_BYTES
    )
    await asyncio.start_server(ftp.serve_data, "0.0.0.0", arguments.ftp_data_port)
    await stopped.wait()


def parse_arguments():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tftp-port", type=int, required=True)
    parser.add_argument("--ftp-port", type=int, required=True)
    parser.add_argument("--ftp-data-port", type=int, required=True)
    parser.add_argument("--passive-address", required=True)
    parser.add_argument("--body-file", type=Path, required=True)
    return parser.parse_args()


if __name__ == "__main__":
    asyncio.run(serve(parse_arguments()))
