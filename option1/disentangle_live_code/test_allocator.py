"""No CUDA or Transformers imports needed for the E allocator unit suite."""
from io import StringIO
import json
import os
from pathlib import Path
from types import SimpleNamespace as NS
import sys
import unittest
from unittest.mock import patch

import omni
import runtime
import watch


class Ledger(StringIO):
    def __exit__(self, *args):
        return False


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.cuda = NS(memory_allocated=lambda: self.active*2**20,
                       memory_reserved=lambda: self.held*2**20,
                       mem_get_info=lambda: (self.free*2**20, 81559*2**20),
                       max_memory_reserved=lambda: 29000*2**20,
                       max_memory_allocated=lambda: 16800*2**20,
                       synchronize=lambda: None,
                       empty_cache=self.release)
        self.active, self.held, self.free = 12000, 14000, 41121
        self.releases = 0
        self.keep = 0
        self.guard = runtime.EduardoGuard()
        for env in (patch.dict(sys.modules, torch=NS(cuda=self.cuda, bool="bool")),
                    patch.object(watch,"guard"), patch.object(watch, "before_free")):
            env.start()
            self.addCleanup(env.stop)

    def release(self):
        self.releases += 1
        reclaimed = max(0, self.held-self.active-self.keep)
        self.free += reclaimed
        self.held -= reclaimed

    def test_first_then_every_sixteen_unchanged_stops(self):
        tokens = NS(shape=(16,337), new_zeros=lambda shape,dtype:[False]*shape[0])
        for _ in range(51):
            self.assertEqual(self.guard(tokens, None),[False]*16)
        self.assertEqual([x["step"] for x in self.guard.samples],[1,16,32,48])
        self.assertEqual(self.releases,0)

    def test_idle_trim_strict_threshold(self):
        self.held = self.active+10240
        self.guard.observe()
        self.assertEqual(self.releases,0)
        self.held += 1
        self.guard.observe()
        self.assertEqual(self.releases,1)
        self.assertEqual(self.guard.trims,1)
        self.assertEqual(self.held,self.active)
        self.assertEqual(self.guard.samples[-1]["spare_mib"],41121+10241)
        watch.before_free.assert_called_once_with(10241)

    def test_free_threshold(self):
        self.free = 20480
        self.guard.observe()
        self.assertEqual(self.releases,0)
        self.free -= 1
        self.guard.observe()
        self.assertEqual(self.releases,1)

    def test_trim_does_not_override_floor_check(self):
        self.free = 16384
        watch.before_free.side_effect = MemoryError("projected residency")
        with self.assertRaisesRegex(MemoryError, "residency"):
            self.guard.observe()
        self.assertEqual(self.releases,0)

    def test_insufficient_recovery_fails_closed(self):
        self.free = 7000
        self.keep = 1000
        with self.assertRaisesRegex(MemoryError,"under 8 GiB"):
            self.guard.observe()
        self.assertEqual(self.guard.samples[-1]["spare_mib"],8000)
        self.assertEqual(self.releases,1)

    def test_boundary_at_8_gib_after_trim(self):
        self.free = 6192
        self.guard.observe()
        self.assertEqual(self.guard.samples[-1]["spare_mib"],8192)
        self.assertEqual(self.releases,1)

    def test_ledger_contains_no_prompt(self):
        self.guard.steps=32
        self.guard.observe()
        stream=Ledger()
        with patch.object(Path,"open",return_value=stream):
            out=self.guard.record(["a private request"],2048,4192,43,65000*2**20,True)
        self.assertNotIn("private",stream.getvalue())
        self.assertEqual(out,json.loads(stream.getvalue()))
        self.assertEqual(out["min_spare_mib"],36000)
        self.assertEqual(out["idle_peak_mib"],2000)
        self.assertEqual(out["prompt_hashes"],[runtime.digest("a private request")])
        self.assertEqual(out["peak_allocated_mib"],16800)

    def test_allocator_prefill_ceiling(self):
        applied = []
        cuda=NS(mem_get_info=lambda _: ((81559-17000)<<20,81559<<20),
                set_per_process_memory_fraction=lambda f,d: applied.append((f,d)))
        cap = omni.constrain_allocator(cuda)
        self.assertEqual(cap,81559-17000-8192)
        self.assertEqual(applied,[(cap/81559,0)])
        cuda.mem_get_info=lambda _: (18000<<20,81559<<20)
        with self.assertRaises(ValueError):
            omni.constrain_allocator(cuda)

    def test_worker_only_allocator(self):
        with patch.dict(os. environ, PYTORCH_CUDA_ALLOC_CONF="parent"), patch.object(omni.subprocess,"Popen") as call:
            omni.Eduardo()
            self.assertEqual(call.call_args.kwargs["env"]["PYTORCH_CUDA_ALLOC_CONF"],"roundup_power2_divisions:4")
            self.assertEqual(os. environ["PYTORCH_CUDA_ALLOC_CONF"],"parent")
        self.assertIsNone(runtime.Sampler(None,None).guard)
        self.assertIsInstance(runtime.Sampler(None,None,True).guard,runtime.EduardoGuard)
