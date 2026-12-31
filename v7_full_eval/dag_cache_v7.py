"""Exact request reuse with durable, separate logical accounting."""
from __future__ import annotations

import asyncio
import hashlib
import json
from collections import defaultdict
from copy import deepcopy

if __package__:
    from .wal_v7 import WAL
else:
    from wal_v7 import WAL


def digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def request_key(endpoint_role, payload, prefix):
    """Never collapse forks even if masking subsequently hides their differences."""
    return digest(["v7.1", endpoint_role, prefix, payload])


def _counts():
    return dict(physical_calls=0, physical_tokens=0, logical_calls=0, logical_tokens=0,
                prompt_tokens=0, completion_tokens=0, cached_tokens=0, cache_reported_calls=0,
                truncated=0, invalid=0, student_retries=0, transport_errors=0)


class DAGCache:
    """Keep key/offset indexes, not full generations. Physical attribution in
    by_policy goes to first issuer. Logical costs are order independent.
    """
    def __init__(self, path):
        self.physical = {}
        self.logical = {}
        self._running = {}
        self._billing = {}
        self._totals = _counts()
        self._by_policy = defaultdict(_counts)
        self._by_role = defaultdict(_counts)
        self.wal = WAL(path, self._observe)

    def _observe(self, row, position):
        key, kind = row["key"], row["kind"]
        if kind == "physical":
            if key in self.physical:
                raise ValueError(f"Duplicate physical record {key}")
            self.physical[key] = position
        elif kind == "logical":
            logical_id = row["logical_id"]
            if logical_id in self.logical or key not in self.physical:
                raise ValueError(f"Duplicate or dangling logical record {key}")
            self.logical[logical_id] = key
        elif kind != "transport_error":
            raise ValueError(f"Unknown record type {kind}")
        for counts in (self._totals, self._by_policy[row["policy"]], self._by_role[row["role"]]):
            if kind == "transport_error":
                counts["transport_errors"] += 1
                continue
            counts[kind + "_calls"] += 1
            counts[kind + "_tokens"] += row["tokens"]
            if kind == "physical":
                for metric in ("prompt_tokens", "completion_tokens"):
                    counts[metric] += row["usage"][metric]
                if row["cached_tokens"] is not None:
                    counts["cache_reported_calls"] += 1
                    counts["cached_tokens"] += row["cached_tokens"]
                counts["invalid"] += bool(row["error"])
                counts["truncated"] += row["finish_reason"] in ("length", "max_tokens")
                counts["student_retries"] += int(row["attempt"] > 0 and row["role"] in ("student", "post_test"))

    async def _commit(self, row):
        pos = await self.wal.append(row)
        self._observe(row, pos)
        return row

    async def log_error(self, row):
        return await self._commit(dict(row, kind="transport_error"))

    async def _physical(self, key, meta, generate):
        try:
            if key in self.physical:
                return await asyncio.to_thread(self.wal.read, self.physical[key])
            result = await generate()
            return await self._commit(dict(meta, kind="physical", key=key, **result))
        finally:
            self._running.pop(key, None)

    async def _bill(self, logical_id, key, meta, generate):
        try:
            if key not in self._running:
                self._running[key] = asyncio.create_task(self._physical(key, meta, generate))
            row = await asyncio.shield(self._running[key])
            if logical_id not in self.logical:
                await self._commit(dict(meta, kind="logical", logical_id=logical_id, key=key,
                                        tokens=row["tokens"]))
            return row
        finally:
            self._billing.pop(logical_id, None)

    async def resolve(self, key, meta, generate):
        """An experiment slot cannot be silently rebound to a different request."""
        logical_id = digest(meta)
        known = self.logical.get(logical_id)
        pending = self._billing.get(logical_id)
        if (known and known != key) or (pending and pending[0] != key):
            raise ValueError("Request changed at an existing logical slot. Use a new run.")
        if not pending:
            task = asyncio.create_task(self._bill(logical_id, key, meta, generate))
            self._billing[logical_id] = (key, task)
        return await asyncio.shield(self._billing[logical_id][1])

    def summary(self):
        return deepcopy(dict(self._totals, by_policy=dict(self._by_policy),
                             by_role=dict(self._by_role), recovered_tail_bytes=self.wal.tail_bytes,
                             group_commits_this_session=self.wal.commits))

    async def __aenter__(self):
        await self.wal.__aenter__()
        return self

    async def __aexit__(self, *exc):
        # A cancelled client must not cancel a shared GPU request or tear its WAL.
        pending = [t for _, t in self._billing.values()]
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        await self.wal.__aexit__(*exc)
