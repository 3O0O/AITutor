"""CPU-only run-clock, online watchdog and progress tests. No CUDA or Slurm calls."""
from collections import deque
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch, MagicMock
import forecast as f
import watchdog as w

N = w.NS
NOW = 1234567890 * N


def measurements(core=90, t=w.CHECK, used=w.MEM):
    win = w.Window()
    recent = deque()
    for i in range(t - 1800, t + 1):
        value = core(i) if callable(core) else core
        rolling = win.update(i * N, value)
        if t - i <= 120:
            recent.append((i, value, used))
    return win, rolling, recent


def snapshot(phase='mechanism', loaded=2, memory=w.MEM, total=450):
    # One measured call and one future call, with a real handoff and
    # setup in the mechanism case. Variation comes from seconds/token.
    overhead = f.estimate({}, [], loaded, [], memory)['remaining_upper_s']
    row = dict(tag='audit',cap=100,width=1000,n=10,tokens=[100],
               seconds=(total - overhead - 5.1) / 2)
    budget = f.estimate({'audit':(2,100,1000,10)}, [row], loaded, [], memory)
    assert total == budget['remaining_upper_s']
    return dict(phase=phase, revision=7, monotonic_ns=NOW, stage='render', **budget)


def decision(core=90, t=w.CHECK, used=w.MEM, phase='mechanism', progress=None):
    window, rolling, recent = measurements(core, t, used)
    return w.guard(t, phase, 0 if phase=='mechanism' else 2000, rolling, used,
                   snapshot(phase) if progress is None else progress, window, recent, NOW)


class WatchdogTests(unittest.TestCase):
    def test_time_weighted_fractional_window(self):
        win = w.Window()
        self.assertIsNone(win.update(0, 100))
        self.assertIsNone(win.update(N // 2, 0))
        for i in range(1,1800):
            self.assertIsNone(win.update(i*N, 0))
        self.assertAlmostEqual(win.update(1800*N,80), 50/1800)
        self.assertAlmostEqual(win.update(1800*N+N//4,0), 45/1800)
        self.assertAlmostEqual(win.update(1801*N,0), 20/1800)
        self.assertEqual(win.projected_min(1800), 0)
        self.assertEqual(win.projected_min(1801), 0)

    def test_healthy_mechanism_beyond_55_minutes(self):
        for phase in ('mechanism','interface'):
            for t in (w.CHECK, 3301, 3600, 3650):
                reason, info = decision(t=t, phase=phase,
                    progress=snapshot(phase,loaded=1 if phase=='mechanism' else 2))
                self.assertIsNone(reason)
                self.assertTrue(info['safe_to_cross'])
                self.assertFalse(info['short_exit'])
                self.assertGreater(info['projected_min_core'],50)

    def test_unsafe_handoff_stop_before_minute55(self):
        plan = snapshot(loaded=1, memory=15000)
        reason, info = decision(progress=plan)
        self.assertTrue(info['handoff_pending'])
        self.assertFalse(info['safe_to_cross'])
        self.assertEqual(reason,'unsafe_or_unverified_tail')
        self.assertLess(w.CHECK + 8 + 5 + 3 + 3, 3300)

    def test_54m30_short_bound_strict_3570_and_expiry(self):
        ok = snapshot(total=299)
        self.assertIsNone(decision(20,used=1,progress=ok)[0])
        self.assertIsNotNone(decision(20,used=1,t=w.CHECK+1,progress=ok)[0])
        self.assertIsNotNone(decision(20,used=1,progress=snapshot(total=300))[0])
        self.assertIsNotNone(decision(progress={})[0])
        self.assertIsNotNone(decision(progress=dict(ok,monotonic_ns=NOW-121*N))[0])
        self.assertIsNotNone(decision(progress=dict(ok,monotonic_ns=NOW+N))[0])

    def test_bound_cannot_discard_tail_or_load(self):
        plan = snapshot(total=50)
        plan['segments']=[]
        self.assertIsNotNone(decision(progress=plan)[0])
        plan=snapshot(total=50)
        plan['loaded']=1
        self.assertIsNotNone(decision(progress=plan)[0])
        self.assertIsNotNone(decision(progress=dict(snapshot(),remaining_upper_s=10))[0])

    def test_memory_and_live_core_boundaries(self):
        self.assertIsNotNone(decision(55, progress=snapshot(total=300))[0])
        for used in (24575,24576,24577):
            reason, info=decision(90,used=used)
            self.assertEqual(reason is None,used>=24576)
            self.assertEqual(info['safe_to_cross'],used>=24576)
            self.assertEqual(decision(90,used=used,t=3600)[0],
                             'live_threshold' if used<24576 else None)
        for core in (49,50,51):
            self.assertEqual(decision(core,t=3600)[0]=='live_threshold',core<=50)
        self.assertIsNotNone(decision(progress=snapshot(memory=24575))[0])

    def test_projection_accounts_for_aging_and_idle_tail(self):
        # A good current average can hide a long idle interval after old readings expire.
        reason,info=decision(lambda t:100 if t < w.CHECK-720 else 0)
        self.assertIsNotNone(reason)
        self.assertLess(info['projected_min_core'],50)
        self.assertFalse(info['safe_to_cross'])
        # 100% now, but 900 s with zero future work gives exactly 50%.
        self.assertIsNotNone(decision(100,progress=snapshot(total=870))[0])
        self.assertIsNone(decision(100,progress=snapshot(total=869))[0])

    def test_stale_telemetry_and_nonmonotone(self):
        for t in (0,3):
            win=w.Window()
            win.update(0,70)
            with self.assertRaisesRegex(RuntimeError,'telemetry_gap'):
                win.update(t*N,90)
        win,roll,recent=measurements()
        for _ in range(5):recent.pop()
        reason,_=w.guard(w.CHECK,'mechanism',0,roll,w.MEM,snapshot(),win,recent,NOW)
        self.assertIsNotNone(reason)

    def test_projection_begins_at_45(self):
        self.assertEqual(decision(20,t=2699), (None,None))
        reason,info=decision(20,t=2700)
        self.assertIsNone(reason)
        self.assertFalse(info['safe_to_cross'])

    def test_four_hour_one_hour_five_hour_caps(self):
        for t,phase,start,expected in [(14400,'mechanism',0,'phase_limit'),
                                      (4000,'interface',400,'phase_limit'),
                                      (18000,'interface',15000,'allocation_limit')]:
            self.assertEqual(w.guard(t,phase,start,90,w.MEM,{},None,None,NOW)[0],expected)

    def test_stop_during_decode(self):
        check=f.DecodeGuard('/unused')
        tokens=[]
        with patch.object(Path,'stat',side_effect=[FileNotFoundError(),FileNotFoundError(),object()]):
            with self.assertRaises(InterruptedError):
                for i in range(2048):
                    check()
                    tokens.append(i)
        self.assertEqual(tokens,[0,1])

    def test_checkpoint_first_and_timestamped_progress(self):
        pending={'canary':(12,8,512,16),'search':(18,64,1200,16),'if.regen':(4,2048,4000,16)}
        ledger=[dict(tag='canary',cap=8,n=16,width=128,tokens=[8],seconds=0.5)]
        committed=[]
        with patch('forecast.atomic',side_effect=lambda p,t:committed.append((p.name,t))), \
            patch.object(Path,'stat',side_effect=FileNotFoundError()):
            p=f.Progress('/unused',pending)
            first=p.commit('mechanism','canary',1,12,ledger,loaded=1)
            self.assertEqual(committed[0],('phase','mechanism\n'))
            self.assertEqual(committed[1][0],'progress.json')
            self.assertEqual(json.loads(committed[1][1]),first)
            self.assertEqual(first['committed_calls'],len(ledger))
            self.assertGreater(first['timestamp_ns'],0)
            self.assertEqual([x['kind'] for x in first['segments']],
                             ['handoff','load_tr','generation','generation','generation','tail'])
            self.assertEqual([x['batches'] for x in first['segments'] if 'tag' in x],[11,18,4])
            final=p.commit('interface','done',64,64,ledger,loaded=2,done=list(pending))
            self.assertEqual(final['remaining_upper_s'],f.EXIT_S)
            self.assertGreater(final['revision'],first['revision'])
            self.assertLess(final['remaining_upper_s'],first['remaining_upper_s'])
            with self.assertRaises(ValueError):
                p.commit('mechanism','invalid',0,1,ledger)

    def test_duplicate_resident_parameters_never_counted(self):
        param=MagicMock()
        param.is_cuda=True
        param.device.index=0
        param.untyped_storage().data_ptr.return_value=7
        param.numel.return_value=16*f.MiB
        param.element_size.return_value=2
        model=MagicMock()
        model.parameters.return_value=[param,param]
        self.assertEqual(f.parameter_mib([model,model]),32)
        param.is_cuda=False
        self.assertEqual(f.parameter_mib([model]),0)

    def test_no_optimistic_admission_on_slowdown(self):
        slots={'step':(3,80,100,8)}
        row=dict(tag='step',cap=80,n=8,width=100,tokens=[40],seconds=20)
        plan=f.estimate(slots,[row],2,[],24576)
        self.assertEqual(plan['segments'][0]['per_token_s'],1)
        self.assertGreaterEqual(plan['remaining_upper_s'],2*80+f.EXIT_S)
        for d in [dict(row,tag='missing'),dict(row,width=101),dict(row,n=9)]:
            with self.assertRaises(ValueError):f.estimate(slots,[d],2,[],0)

    def test_stop_escalation_bounded(self):
        worker=MagicMock()
        worker.poll.return_value=None
        worker.pid=17
        worker.wait.side_effect=[subprocess.TimeoutExpired('sim',8),1]
        with patch('watchdog.atomic') as write, patch('os.killpg') as terminate:
            w.stop_worker(Path('/unused'),worker,'test')
            write.assert_called_once_with(Path('/unused/STOP'),'test\n')
            terminate.assert_called_once_with(17,w.signal.SIGTERM)

    def test_uuid_validation(self):
        with patch('subprocess.check_output',return_value='GPU-ok, NVIDIA H100, 81559, 24576, 51') as query:
            self.assertEqual(w.sample('GPU-ok')['used'],24576)
            self.assertEqual(query.call_args[0][0][1:3],['-i','GPU-ok'])
            with self.assertRaisesRegex(RuntimeError,'device_or_sample'):
                w.sample('GPU-wrong')

    def test_account_setup_and_no_telemetry_backfill(self):
        with patch.dict('os' + '.' + 'environ',{'SLURM_JOB_START_TIME':''}), \
                patch('subprocess.check_output',return_value=' JobId=42 RunTime=00:45:03 EndTime=...'):
            self.assertEqual(w.since_start('42'),2704)
        rows=[dict(elapsed=0.5,util=100,used=22000),dict(elapsed=1.5,util=0,used=30000)]
        got=w.stats(rows,0,2)
        self.assertEqual((got['observed_s'],got['below_24576_s'],got['mean_util_pct']),(1.5,1.0,100/1.5))


if __name__ == '__main__':
    unittest.main()
