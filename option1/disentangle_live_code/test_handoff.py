"""CPU fixtures for the one-child lifecycle, physical headroom and probe replay."""
import os
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import checks
import examiner
import live
import protocol as p
import verify
import watch
from test_verify import IPC, PROMPTS


TOTAL = 81559
MIB = 2**20
CASES = [dict(idx=i,problem=f"control {i}") for i in range(4)]


def parity():
    return dict(total_mib=TOTAL, Q_baseline_mib=16200, Q_free_mib=TOTAL-16200,
                parent_allocated_mib=0, parent_reserved_mib=0, E_pid=56, student_TR={"probe":1})


class Handoff(unittest.TestCase):
    def setUp(self):
        self.e = Mock()
        self.e.worker.pid = 56
        self.e.worker.poll.return_value = None
        self.cuda = Mock()
        self.cuda.memory_reserved.return_value = 0
        self.cuda.memory_allocated.return_value = 0
        self.cuda.mem_get_info.return_value = ((TOTAL-16200)*MIB, TOTAL*MIB)
        for context in (patch.dict("sys.modules", torch=SimpleNamespace(cuda=self.cuda)),
                        patch.object(live.gc,"collect"), patch.object(live,"drop_cache"),
                        patch.object(checks,"drop_cache"), patch.object(checks,"save")):
            context.start()
            self.addCleanup(context.stop)

    def probe(self, idle=25646):
        tr = Mock()
        tr.turns.return_value = [dict(text="What did you try?",output_tokens=5)] * 4
        self.e.turns.return_value = [dict(text="Can you explain?")] * 2
        q = Mock()
        q.command.side_effect = [dict(greedy={"Q":dict(count=19)}, student_TR={"probe":1}), {"probe":1}]
        with patch.object(checks,"templates",return_value=PROMPTS), \
             patch.object(checks,"read",side_effect=[CASES, dict(indices=[92])]), \
             patch.object(checks,"Agent",return_value=tr), \
             patch.object(checks.greedy,"check",return_value=dict(count=19)), \
             patch.object(checks,"trim_cache",side_effect=[TOTAL-16200,TOTAL-idle]), \
             patch.object(checks,"Eduardo",return_value=self.e):
            return checks.pre_score(q)

    def test_single_e_survives_controls(self):
        receipt, e = self.probe()
        self.assertIs(e,self.e)
        e.ready.assert_called_once()
        e.close.assert_not_called()
        self.assertEqual((receipt["E_pid"],receipt["Q_baseline_mib"]),(56,16200))
        self.assertEqual(receipt["QE_idle_mib"],25646)
        self.assertTrue(receipt["QE_alone_safe"])
        self.assertEqual(len(receipt["E_probe_sha256"]),64)

    def test_residual_tr_rejected_before_starting_eduardo(self):
        self.cuda.memory_reserved.return_value = 14300*MIB
        with self.assertRaisesRegex(ValueError,"parity TR"):
            self.probe()
        self.e.ready.assert_not_called()

    def test_low_qe_idle_rejected(self):
        with self.assertRaisesRegex(ValueError,"Q\\+E"):
            self.probe(idle=watch.FLOOR-1)

    def test_excess_qe_idle_rejected(self):
        with self.assertRaisesRegex(ValueError,"headroom"):
            self.probe(idle=TOTAL-40960)

    def swap(self, weights=14500, overlap=40500, final=50100):
        param = SimpleNamespace(numel=lambda: weights*MIB//2,element_size=lambda:2,
                                device=SimpleNamespace(type="cuda"))
        self.cuda.memory_allocated.return_value = weights*MIB
        tr = SimpleNamespace(model=SimpleNamespace(parameters=lambda:iter([param])))
        self.order = []
        def load(tag):
            self.order.append(tag)
            return tr
        self.e.close.side_effect = lambda: self.order.append("close")
        with patch.object(live,"trim_cache",side_effect=[55913,overlap,final]) as room, \
             patch.object(live,"Agent",side_effect=load), patch.object(live,"save") as save:
            self.assertIs(live.to_tr(self.e,parity()),tr)
            self.assertEqual(room.call_args_list[0].args,(17408,))
            return save.call_args.args[1]

    def test_load_and_verify_before_e_release(self):
        stats = self.swap()
        self.assertEqual(self.order,["TR","close"])
        self.assertEqual(stats["projected_QTR_mib"],30700)
        self.assertEqual(stats["TR_free_mib"],50100)
        live.check_overlap(stats,parity())

    def test_low_overlap_headroom_prevents_e_release(self):
        with self.assertRaisesRegex(ValueError,"unsafe E release"):
            self.swap(overlap=watch.SPARE-1)
        self.e.close.assert_not_called()

    def test_unproven_qtr_floor_prevents_e_release(self):
        with self.assertRaisesRegex(ValueError,"unsafe E release"):
            self.swap(weights=8000)
        self.e.close.assert_not_called()

    def test_remeasure_after_e_exit(self):
        with self.assertRaisesRegex(ValueError,"Q\\+TR"):
            self.swap(final=TOTAL-watch.FLOOR+1)
        self.e.close.assert_called_once()

    def test_release_ack_before_student_shutdown(self):
        events = []
        q = Mock()
        q.command.side_effect = lambda action: events.append(action) or {"probe":1}
        q.close.side_effect = lambda: events.append("Q released")
        tr = Mock()
        def event(label, result=None):
            return lambda *a: events.append(label) or result
        with patch.dict(os. environ, SLURM_JOB_NAME="opt1-disentangle-live",SLURM_JOB_ID="123"), \
             patch.object(live,"Student",return_value=q), patch.object(watch,"stage"), \
             patch.object(checks,"pre_score",side_effect=event("parity",(parity(),self.e))), \
             patch.object(live,"run_panel",side_effect=lambda q,tutor,tag:events.append(tag)), \
             patch.object(live,"to_tr",side_effect=event("handoff",tr)), \
             patch.object(live,"seal",side_effect=event("seal")), patch.object(live.cost,"record"), \
             patch.object(watch,"release_barrier",side_effect=event("ack")):
            live.run()
        self.assertEqual(events,["parity","E","handoff","S","TR","seal","ack","Q released"])

    def test_student_sequence(self):
        with patch.object(examiner,"templates",return_value=PROMPTS):
            session=examiner.Session(Mock())
        self.assertEqual(session.plan,["controls","parity","E","S","TR"])

    def test_probe_and_allocator_replay(self):
        ipc = IPC()
        req = [p.chat(p.prefix(r["problem"],[p.message("student",p.OPENER+r["problem"])]),
                      PROMPTS,"teacher") for r in CASES[:2]]
        replies = ipc.turns(req,"teacher")
        receipt = dict(parity(),E_probe_sha256=p.digest(checks.probe_record(req,replies)))
        loaded = dict(transformers="5.20.2", torch="2.6.0+cu124",env=str(p.ROOT/".venv-omni"))
        header = dict(pid=56,allocator=verify.ALLOCATOR,loaded=loaded,ceiling_mib=55000)
        ledger = [header,*ipc.ledger]
        batch = dict(rows=2,pid=56,peak_reserved_mib=21121,generated=True,steps=9,cap=p.CAP["teacher"],
                     prompt_hashes=[r["prompt_sha256"] for r in replies],min_spare_mib=4100,
                     width=max(r["input_tokens"] for r in replies), seed=replies[0]["seed"])
        self.assertEqual(list(verify._eduardo(ledger,[batch],receipt,CASES,PROMPTS)),[])
        for log,rows in [(ledger+[header],[batch]),(ledger,[]),
                         (ledger,[dict(batch,min_spare_mib=4095)]),
                         ([header,dict(ledger[1],response="corrupt")],[batch])]:
            with self.assertRaises(ValueError):
                verify._eduardo(log,rows,receipt,CASES,PROMPTS)
