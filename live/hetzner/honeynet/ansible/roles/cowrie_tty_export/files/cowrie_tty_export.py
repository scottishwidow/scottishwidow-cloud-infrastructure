#!/usr/bin/env python3
"""Export the frames of closed Cowrie TTY logs as NDJSON for Vector.

Cowrie deletes a closed TTY log when a log with the same input exists. A hard link to each
log, made when Cowrie creates it, keeps the data until the export.

A log goes through three directories below the export directory:

links/    The hard links to the logs that are not exported yet.
staging/  The records of one log. A complete file has the suffix .ndjson.
outbox/   The complete files that Vector reads and then removes.

Cowrie writes the session ID in the name of an SSH log, and the word None in the name of a
Telnet log. The session of a Telnet log comes from its cowrie.log.closed event.

The link goes away after the staging file is complete and before Vector can see the records.
Thus a restart at any point neither loses nor repeats a frame.
"""

from __future__ import annotations

import argparse
import base64
import ctypes
import json
import logging
import os
import re
import select
import stat
import struct
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import BinaryIO

TTY_LOG_NAME = re.compile(
    r"\d{8}-\d{6}-(?P<session>[0-9A-Za-z-]+)-(?P<channel>\d+)(?P<type>[a-z])\.log"
)
NO_SESSION = "None"
LOG_CLOSED_EVENT = "cowrie.log.closed"
# Cowrie writes the event a few milliseconds after it writes the last frame.
CLOSED_EVENT_TOLERANCE_SECONDS = 1
CLOSED_EVENT_WAIT_SECONDS = 10
FRAME_HEADER = struct.Struct("<iLiiLL")
FRAME_OPERATIONS = range(1, 5)
OPERATION_WRITE = 3
DIRECTION_OUTPUT = 2
MICROSECONDS_PER_SECOND = 1_000_000
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)

# The base64 text of one part must fit in a Vector line, 102400 bytes by default. A multiple
# of 3 bytes gives no padding, so a reader can join the base64 text of the parts.
MAXIMUM_PART_BYTES = 48 * 1024

INOTIFY_EVENT = struct.Struct("iIII")
INOTIFY_READ_BYTES = 64 * 1024
IN_CREATE = 0x00000100
IN_Q_OVERFLOW = 0x00004000
IN_IGNORED = 0x00008000

WORKER_CHECK_SECONDS = 5

log = logging.getLogger("cowrie-tty-export")


@dataclass(frozen=True)
class Frame:
    seconds: int
    microseconds: int
    direction: int
    length: int
    output: bytes | None

    @property
    def moment(self) -> datetime:
        return EPOCH + timedelta(seconds=self.seconds, microseconds=self.microseconds)

    @property
    def timestamp(self) -> str:
        return self.moment.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


@dataclass(frozen=True)
class ClosedLog:
    """The values that a TTY log and its cowrie.log.closed event share."""

    opened: float
    closed: float
    output_bytes: int

    def distance(self, other: ClosedLog) -> float:
        return max(abs(self.opened - other.opened), abs(self.closed - other.closed))


def read_frames(tty_log: BinaryIO) -> Iterator[Frame]:
    """Yield the complete frames up to the first truncated or malformed one."""
    size = os.fstat(tty_log.fileno()).st_size
    while len(header := tty_log.read(FRAME_HEADER.size)) == FRAME_HEADER.size:
        operation, _tty, length, direction, seconds, microseconds = FRAME_HEADER.unpack(header)
        end = tty_log.tell() + length
        if (
            operation not in FRAME_OPERATIONS
            or length < 0
            or end > size
            or microseconds >= MICROSECONDS_PER_SECOND
        ):
            return
        output = None
        if operation == OPERATION_WRITE and direction == DIRECTION_OUTPUT:
            output = tty_log.read(length)
        else:
            # ADR-0013: the client data never leaves the log, because it can be malware.
            tty_log.seek(end)
        yield Frame(seconds, microseconds, direction, length, output)


def describe_closed_log(frames: Iterator[Frame]) -> ClosedLog | None:
    opened = closed = None
    output_bytes = 0
    for frame in frames:
        closed = frame.moment.timestamp()
        opened = closed if opened is None else opened
        output_bytes += 0 if frame.output is None else frame.length
    return None if opened is None else ClosedLog(opened, closed, output_bytes)


class TelnetSessions:
    """Find the session of a closed Telnet TTY log in the Cowrie JSON log."""

    def __init__(self, json_log: Path) -> None:
        self._json_log = json_log
        self._offsets: dict[int, int] = {}
        self._events: list[tuple[ClosedLog, str]] = []
        self._taken: dict[str, str] = {}

    def refresh(self, oldest_close: float) -> None:
        """Read the new events. Older events than the oldest waiting log are not necessary."""
        for path in self._json_log.parent.glob(f"{self._json_log.name}*"):
            try:
                self._read_new_events(path, oldest_close)
            except FileNotFoundError:
                continue
        self._events = [
            (event, session)
            for event, session in self._events
            if event.closed >= oldest_close - CLOSED_EVENT_TOLERANCE_SECONDS
        ]

    def take(self, log_name: str, description: ClosedLog) -> str | None:
        """Return the session of the nearest event. Each event belongs to one log only."""
        if log_name in self._taken:
            return self._taken[log_name]
        candidates = [
            (distance, index)
            for index, (event, _session) in enumerate(self._events)
            if event.output_bytes == description.output_bytes
            and (distance := event.distance(description)) <= CLOSED_EVENT_TOLERANCE_SECONDS
        ]
        if not candidates:
            return None
        _event, self._taken[log_name] = self._events.pop(min(candidates)[1])
        return self._taken[log_name]

    def forget(self, log_name: str) -> None:
        self._taken.pop(log_name, None)

    def _read_new_events(self, path: Path, oldest_close: float) -> None:
        with path.open("rb") as json_log:
            status = os.fstat(json_log.fileno())
            offset = self._offsets.get(status.st_ino, 0)
            if offset > status.st_size:
                offset = 0
            if status.st_mtime < oldest_close or offset == status.st_size:
                return
            json_log.seek(offset)
            for line in json_log:
                if not line.endswith(b"\n"):
                    break
                offset += len(line)
                if LOG_CLOSED_EVENT.encode() in line:
                    self._add_event(line)
            self._offsets[status.st_ino] = offset

    def _add_event(self, line: bytes) -> None:
        try:
            event = json.loads(line)
            if event["eventid"] != LOG_CLOSED_EVENT or event["protocol"] != "telnet":
                return
            closed = datetime.fromisoformat(event["timestamp"]).timestamp()
            description = ClosedLog(closed - event["duration_ms"] / 1000, closed, event["size"])
            self._events.append((description, str(event["session"])))
        except (ValueError, KeyError, TypeError) as error:
            log.warning("No session in a %s event: %r", LOG_CLOSED_EVENT, error)


def frame_records(log_name: str, session: str | None, frames: Iterator[Frame]) -> Iterator[dict]:
    name = TTY_LOG_NAME.fullmatch(log_name)
    for seq, frame in enumerate(frames):
        record = {
            "session": session,
            "channel": int(name["channel"]),
            "type": name["type"],
            "seq": seq,
            "timestamp": frame.timestamp,
            "direction": frame.direction,
            "length": frame.length,
        }
        if frame.output is None:
            yield record
            continue
        is_split = len(frame.output) > MAXIMUM_PART_BYTES
        for part, start in enumerate(range(0, max(frame.length, 1), MAXIMUM_PART_BYTES)):
            data = frame.output[start : start + MAXIMUM_PART_BYTES]
            yield (
                record
                | ({"part": part} if is_split else {})
                | {"data": base64.b64encode(data).decode("ascii")}
            )


def open_regular_file(path: Path) -> BinaryIO | None:
    """Open a file that a compromised Cowrie container can replace with any file type."""
    if not stat.S_ISREG(path.lstat().st_mode):
        return None
    return os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb")


def sync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


class Exporter:
    def __init__(
        self,
        tty_directory: Path,
        export_directory: Path,
        json_log: Path,
        stale_seconds: float,
        outbox_max_files: int,
        outbox_max_bytes: int,
    ) -> None:
        self.tty_directory = tty_directory
        self.telnet_sessions = TelnetSessions(json_log)
        self.links = export_directory / "links"
        self.staging = export_directory / "staging"
        self.outbox = export_directory / "outbox"
        self.stale_seconds = stale_seconds
        self.outbox_max_files = outbox_max_files
        self.outbox_max_bytes = outbox_max_bytes

    def link(self, name: str) -> None:
        if not TTY_LOG_NAME.fullmatch(name):
            return
        try:
            os.link(self.tty_directory / name, self.links / name, follow_symlinks=False)
        except FileExistsError:
            pass
        except OSError as error:
            log.warning("No link to the TTY log %s: %s", name, error)

    def link_open_logs(self) -> None:
        """Link the logs that exist already. A stale log was exported before or is abandoned."""
        for entry in os.scandir(self.tty_directory):
            try:
                if not self._is_stale(entry.stat(follow_symlinks=False)):
                    self.link(entry.name)
            except FileNotFoundError:
                continue

    def export_closed_logs(self) -> None:
        # A stop or an error can leave a complete staging file behind.
        for staged in self.staging.glob("*.ndjson"):
            self._deliver(staged)
        closed_links = self._closed_links()
        telnet_closes = [
            closed for link, closed in closed_links if self._session_in_name(link) is None
        ]
        if telnet_closes:
            self.telnet_sessions.refresh(min(telnet_closes))
        for link, closed in closed_links:
            if self._outbox_is_full():
                return
            try:
                self._export(link, closed)
            except OSError as error:
                log.warning("No export of the TTY log %s: %s", link.name, error)

    def _closed_links(self) -> list[tuple[Path, float]]:
        """Return the closed logs, each with the time of its last write."""
        return [
            (link, link.lstat().st_mtime)
            for link in sorted(self.links.iterdir())
            if self._is_closed(link)
        ]

    @staticmethod
    def _session_in_name(link: Path) -> str | None:
        session = TTY_LOG_NAME.fullmatch(link.name)["session"]
        return None if session == NO_SESSION else session

    def _is_stale(self, status: os.stat_result) -> bool:
        return time.time() - status.st_mtime > self.stale_seconds

    def _is_closed(self, link: Path) -> bool:
        # Cowrie renames or deletes a log when it closes it. A log that Cowrie did not close,
        # for example after a crash, keeps its name and becomes stale.
        return not os.path.lexists(self.tty_directory / link.name) or self._is_stale(link.lstat())

    def _outbox_is_full(self) -> bool:
        files = 0
        size = 0
        for entry in os.scandir(self.outbox):
            try:
                size += entry.stat(follow_symlinks=False).st_size
            except FileNotFoundError:
                continue
            files += 1
        return files >= self.outbox_max_files or size >= self.outbox_max_bytes

    def _export(self, link: Path, closed: float) -> None:
        tty_log = open_regular_file(link)
        if tty_log is None:
            log.warning("The TTY log %s is not a regular file", link.name)
            link.unlink()
            return
        with tty_log:
            session = self._session_in_name(link) or self._telnet_session(link, tty_log)
            if session is None:
                if time.time() - closed < CLOSED_EVENT_WAIT_SECONDS:
                    return
                log.warning("The TTY log %s has no %s event", link.name, LOG_CLOSED_EVENT)
            self._write_records(link, frame_records(link.name, session, read_frames(tty_log)))
        self.telnet_sessions.forget(link.name)

    def _telnet_session(self, link: Path, tty_log: BinaryIO) -> str | None:
        description = describe_closed_log(read_frames(tty_log))
        tty_log.seek(0)
        return self.telnet_sessions.take(link.name, description) if description else None

    def _write_records(self, link: Path, records: Iterator[dict]) -> None:
        partial = self.staging / f"{link.stem}.partial"
        with partial.open("w", encoding="ascii") as output:
            for record in records:
                output.write(json.dumps(record, separators=(",", ":")) + "\n")
            output.flush()
            os.fsync(output.fileno())
            is_empty = output.tell() == 0
        if is_empty:
            # Vector never removes an empty file.
            log.warning("The TTY log %s has no complete frame", link.name)
            partial.unlink()
            link.unlink()
            return
        staged = partial.with_suffix(".ndjson")
        partial.rename(staged)
        sync_directory(self.staging)
        self._deliver(staged)

    def _deliver(self, staged: Path) -> None:
        (self.links / f"{staged.stem}.log").unlink(missing_ok=True)
        sync_directory(self.links)
        staged.rename(self.outbox / staged.name)


class DirectoryWatch:
    """Report the names that are created in one directory, through inotify."""

    def __init__(self, directory: Path) -> None:
        libc = ctypes.CDLL(None, use_errno=True)
        self._descriptor = libc.inotify_init1(os.O_CLOEXEC | os.O_NONBLOCK)
        if self._descriptor < 0:
            self._raise_error("inotify_init1")
        if libc.inotify_add_watch(self._descriptor, os.fsencode(directory), IN_CREATE) < 0:
            self._raise_error(f"inotify_add_watch {directory}")

    @staticmethod
    def _raise_error(operation: str) -> None:
        number = ctypes.get_errno()
        raise OSError(number, f"{operation}: {os.strerror(number)}")

    def wait(self, timeout: float) -> tuple[list[str], bool]:
        """Return the created names, and whether the kernel dropped events."""
        readable, _, _ = select.select([self._descriptor], [], [], timeout)
        if not readable:
            return [], False
        events = os.read(self._descriptor, INOTIFY_READ_BYTES)
        names = []
        dropped = False
        offset = 0
        while offset < len(events):
            _watch, mask, _cookie, name_length = INOTIFY_EVENT.unpack_from(events, offset)
            offset += INOTIFY_EVENT.size
            name = events[offset : offset + name_length].rstrip(b"\0")
            offset += name_length
            if mask & IN_IGNORED:
                raise FileNotFoundError("the TTY log directory does not exist any more")
            if mask & IN_Q_OVERFLOW:
                dropped = True
            elif mask & IN_CREATE:
                names.append(os.fsdecode(name))
        return names, dropped


def export_forever(exporter: Exporter, poll_seconds: float) -> None:
    while True:
        exporter.export_closed_logs()
        time.sleep(poll_seconds)


def run(exporter: Exporter, poll_seconds: float) -> None:
    # The watch starts before the scan, so that no log is created between the two.
    watch = DirectoryWatch(exporter.tty_directory)
    exporter.link_open_logs()
    # A short session closes a few milliseconds after it opens, so the links have their own
    # thread and do not wait for the export of a large log.
    worker = threading.Thread(target=export_forever, args=(exporter, poll_seconds), daemon=True)
    worker.start()
    while worker.is_alive():
        names, dropped = watch.wait(WORKER_CHECK_SECONDS)
        for name in names:
            exporter.link(name)
        if dropped:
            log.warning("inotify dropped events, scan the TTY log directory")
            exporter.link_open_logs()
    raise SystemExit("the export thread stopped")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tty-directory", type=Path, required=True)
    parser.add_argument("--export-directory", type=Path, required=True)
    parser.add_argument("--json-log", type=Path, required=True)
    parser.add_argument("--stale-seconds", type=float, required=True)
    parser.add_argument("--outbox-max-files", type=int, required=True)
    parser.add_argument("--outbox-max-bytes", type=int, required=True)
    parser.add_argument("--poll-seconds", type=float, default=1)
    arguments = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    run(
        Exporter(
            arguments.tty_directory,
            arguments.export_directory,
            arguments.json_log,
            arguments.stale_seconds,
            arguments.outbox_max_files,
            arguments.outbox_max_bytes,
        ),
        arguments.poll_seconds,
    )


if __name__ == "__main__":
    main()
