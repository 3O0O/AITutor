"""Single-writer JSONL WAL. Acknowledge only after the group reaches disk."""
from __future__ import annotations

import asyncio
import fcntl
import hashlib
import json
import os
from pathlib import Path


def _pack(row):
    body = json.dumps(row, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    checksum = hashlib.sha256(body).hexdigest().encode()
    return body[:-1] + b',"_sha256":"' + checksum + b'"}\n'


def _unpack(line):
    data, tag, expected = line.rpartition(b',"_sha256":"')
    if not tag or expected != hashlib.sha256(data + b"}").hexdigest().encode() + b'"}\n':
        raise ValueError("WAL checksum mismatch. Preserve the run for investigation.")
    return json.loads(data + b"}")


class WAL:
    """Reindex complete checksummed records and drop only a partial last line.

    Intact unacknowledged records survive restart. An in-flight GPU request that
    never reached disk has unknown cost and can execute again after failure.
    """
    def __init__(self, path, recover=None, *, interval=.025, batch=32):
        self.path, self.recover = Path(path), recover
        if interval <= 0 or batch < 1:
            raise ValueError("Expected positive group commit limits")
        self.interval, self.batch = interval, batch
        self.commits = self.tail_bytes = 0
        self._queue = asyncio.Queue()
        self._failure = self._file = self._task = None
        self._accept = False

    def _open(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_APPEND
        self._file = f = os.fdopen(os.open(self.path, flags, 0o600), "r+b")
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if os.fstat(f.fileno()).st_nlink != 1:
                raise ValueError("WAL cannot have multiple hard links")
            f.seek(0)
            while True:
                offset = f.tell()
                line = f.readline()
                if not line:
                    break
                if not line.endswith(b"\n"):
                    self.tail_bytes = len(line)
                    f.truncate(offset)
                    f.seek(offset)
                    break
                row = _unpack(line)
                if self.recover is not None:
                    self.recover(row, (offset, len(line)))
            os.fsync(f.fileno())
            directory = os.open(self.path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        except BaseException:
            f.close()
            raise

    def read(self, position):
        """Use pread off the event loop. The writer owns the stream position."""
        offset, size = position
        return _unpack(os.pread(self._file.fileno(), size, offset))

    def _commit(self, rows):
        offsets = []
        for row in rows:
            data = _pack(row)
            offsets.append((self._file.tell(), len(data)))
            if self._file.write(data) != len(data):
                raise OSError("Short write to WAL")
        self._file.flush()
        os.fsync(self._file.fileno())
        self.commits += 1
        return offsets

    async def _writer(self):
        loop = asyncio.get_running_loop()
        group = []
        try:
            closing = False
            while not closing:
                group = []
                entry = await self._queue.get()
                if entry is None:
                    break
                group.append(entry)
                deadline = loop.time() + self.interval
                while len(group) < self.batch:
                    left = deadline - loop.time()
                    if left <= 0:
                        break
                    try:
                        entry = self._queue.get_nowait()
                    except asyncio.QueueEmpty:
                        try:
                            entry = await asyncio.wait_for(self._queue.get(), left)
                        except asyncio.TimeoutError:
                            break
                    if entry is None:
                        closing = True
                        break
                    group.append(entry)
                offsets = await asyncio.to_thread(self._commit, [r for r, _ in group])
                for (_, ack), pos in zip(group, offsets):
                    if not ack.done():
                        ack.set_result(pos)
        except BaseException as exc:
            self._failure = exc
            while not self._queue.empty():
                entry = self._queue.get_nowait()
                if entry is not None:
                    group.append(entry)
            for _, ack in group:
                if not ack.done():
                    ack.set_exception(exc)

    async def append(self, row):
        if self._failure is not None:
            raise self._failure
        if not self._accept:
            raise RuntimeError("WAL is not open")
        if not isinstance(row, dict) or "_sha256" in row:
            raise ValueError("Expected a record without reserved checksum")
        ack = asyncio.get_running_loop().create_future()
        self._queue.put_nowait((row, ack))
        return await asyncio.shield(ack)

    async def __aenter__(self):
        if self._task is not None:
            raise RuntimeError("Open a fresh WAL object to resume")
        await asyncio.to_thread(self._open)
        self._task = asyncio.create_task(self._writer())
        self._accept = True
        return self

    async def __aexit__(self, *exc):
        self._accept = False
        self._queue.put_nowait(None)
        try:
            await asyncio.shield(self._task)
        finally:
            self._file.close()
        if self._failure is not None:
            raise self._failure
