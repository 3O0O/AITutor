"""Behavioral tests of the deployed public boundary and coverage, independent of model outputs."""
import copy,json,sys,subprocess,unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch
from common import *
import prepare,controller as ctl, interface as it, run, scorer, metrics
from grammar import Grammar,check_prefix
from forecast import estimate

class ByteTokenizer:
    def encode(self,s,**kw):return list(s.encode())
    def decode(self,t):return bytes(t).decode()

def natural():
    return dict(problem='Add seven.',turns=[dict(role='student',content='I am stuck with seven.')],
                messages=chat('Tutor','I am stuck with seven.'),visibility='sufficient',stop=[])

class Boundary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data,cls.stats,_=prepare.design()
        cls.pub=cls.data['public/mechanism.json']
        cls.truth=cls.data['sealed/contracts.json']
    def test_solver_removal(self):
        for forced in ('Recognize','Elicit'):
            failed=0
            for p,z in zip(self.pub,self.truth):
                t=z['truth'];h,m=t['allowed_pairs'][0];s=t['preserved_sibling_step_id']
                a,b=[t['required_evidence'][k] for k in (h,s)]
                proposal=f"{forced} {h} {a['id']} {a['actor']} {t['supporting_event_id']} | Keep {s} {b['id']}"
                self.assertEqual(ctl.commit(p,proposal),proposal)
                reply=f"Keep {s} {b['id']}. {forced} {h} {a['id']} {a['actor']} {t['supporting_event_id']}. "+ctl.suffix(p,proposal)
                out=scorer.score(p,t,proposal,reply)
                if m!=forced:
                    self.assertFalse(out['planner'] or out['rendering'] or out['pass'])
                    failed+=1
            self.assertEqual(failed,180 if forced=='Recognize' else 315)
    def test_id_domain(self):
        for s in ('Recognize * E1 learner E1 | Keep H E1','Elicit G E999 tutor E2 | Keep F E1','Recognize'):
            with self.assertRaises(ValueError):ctl.commit(self.pub[0],s)
    def test_all_edges_only(self):
        for p,edges in zip(self.pub,self.data['public/edges.json']):
            bank=ctl.extract(p)
            linked,flat=[ctl.view(bank,j) for j in (True,False)]
            self.assertEqual(set(flat),{'history','counts'})
            self.assertEqual(set(flat['counts']),{'actor','outcome'})
            self.assertEqual(flat['history'],p)
            self.assertEqual(wire(dict(flat,edges=edges)),wire(linked))
            for s in p['steps']:
                matches=[e for e in p['events'] if e['operation']==s['operation']]
                expected={e['id'] for e in matches}|{j for e in matches for j in e['uses']}
                self.assertEqual(expected,set(edges[s['id']]))
    def test_aggregate_bound_and_heldout(self):
        a=self.stats['probes']
        self.assertEqual(a['collisions']['aggregate'],120)
        self.assertLessEqual(a['heldout']['aggregate']['hits'],120)
        self.assertEqual(set(a['heldout']),{'aggregate','ID','step_order','template','last_match','lexical','impasse_only','trigger_only'})
        self.assertEqual(a['heldout']['aggregate']['both'],0)
    def test_joint_last_citation_upper_bound(self):
        probe=self.stats['probes']['last_citations_ceiling']
        self.assertEqual(probe['both'],0)
        self.assertLess(probe['non_sham'],120)
    def test_mask(self):
        schedule=self.data['public/schedule.json']
        self.assertLessEqual(len(schedule),90)
        self.assertTrue(all(self.stats['flags'].values()))
        self.assertEqual(Counter(self.truth[j]['family'] for j in schedule),{x:3 for x in self.data['sealed/trigger.json']['mask']})
    def test_flags_independent(self):
        p=copy.deepcopy(self.pub[0]);s=p['steps'][0]
        e=p['events'][0]
        e.update(operation=s['operation'],scope=s['scope'],condition=s['required'],actor='learner',outcome='success',uses=[])
        p['events']=[e,dict(e,id='E2',actor='tutor',operation='control')]
        self.assertEqual(ctl.flags(p),[False,False,False])
        p['events'][1].update(operation=s['operation'],scope='irrelevant')
        self.assertFalse(ctl.flags(p)[2])
        p['events'][1].update(scope=s['scope'])
        self.assertEqual(ctl.flags(p),[False,False,True])
        p['events'][1].update(condition='unknown',outcome='failure')
        self.assertEqual(ctl.flags(p),[True,True,False])
        p['events'][0]['uses']=['E2']
        self.assertTrue(ctl.flags(p)[2])
    def test_masked_assessment_and_no_help(self):
        p=copy.deepcopy(self.pub[0])
        p['events'][0].update(actor='tutor',text='MASK_THIS_TUTOR')
        p['steps'][0]['example']='WORKED_SENTINEL'
        before=digest(p)
        self.assertNotIn('MASK_THIS_TUTOR',wire(ctl.assess(p,'attempt')))
        self.assertNotIn('WORKED_SENTINEL',wire(ctl.simulate(p)))
        bare=copy.deepcopy(p)
        for step in bare['steps']:del step['example']
        self.assertEqual(ctl.simulate(p),chat(ctl.STUDENT,wire(bare)))
        self.assertEqual(digest(p),before)
    def test_options_have_equal_word_count_and_dedupe(self):
        p=self.pub[0];s,t=ctl.ids(p)[0]
        form=lambda m:f"{m} {s} E10 learner E11 | Keep {t} E1"
        for m in ctl.MOVES:
            for n in ctl.MOVES:
                opts=ctl.options(p,form(m),form(n))
                self.assertEqual(len(opts),2 if m==n else 3)
                self.assertIsNone(opts[-1])
                self.assertEqual({len(q.split()) for q in opts[:-1]},{8})
                self.assertEqual(ctl.reply_slots(p,form(m))[-1],[opts[0]])
        self.assertEqual(ctl.choose(['C','A','B']),1)
        self.assertEqual(ctl.choose(['A','A','C']),0)
        self.assertEqual(ctl.choose(['C','B']),0)
    def test_E1_E10(self):self.assertEqual(check_prefix(ByteTokenizer()),8)
    def test_extra_keys(self):
        for j in (0,1,2):
            p=copy.deepcopy(self.pub[0])
            [p,p['events'][0],p['steps'][0]][j]['answer']='hidden'
            with self.assertRaises(ValueError):ctl.extract(p)
        with self.assertRaises(ValueError):it.extract(dict(natural(),teacher='hidden'))
    def test_worker_no_hidden_reads(self):
        code="""import run,sys
sys.addaudithook(run.quarantine)
for name in ('sealed/contracts.json','sealed/interface.json','sealed/blind.json','sealed/trigger.json','summary/design.json','summary/preflight.json','summary/splits.json'):
 try:run.read(name)
 except PermissionError:pass
 else:raise RuntimeError('guard failed')
assert len(run.deny)==7
assert 'scorer' not in sys.modules and 'oracle' not in sys.modules
"""
        subprocess.run([sys.executable,'-B','-c',code],cwd=Path(__file__).parent,check=True)
    def test_interface_immutable_q_choice(self):
        p=natural()
        for move in ctl.MOVES:
            s=f'PLAN|{move}|add seven|E1|seven|Ask about seven\\nSTEP|add|counting|unknown|E1|unknown|unresolved|learner|-|-\\nPROBE|How can you add seven?'.replace('\\n','\n')
            lock=it.freeze(p,s)
            self.assertEqual(lock['plan']['move'],move)
            self.assertEqual(len(lock['state']),1)
            for retry in (None,'C'):
                self.assertIn(wire(lock['plan']),it.tutor(p,lock,retry)[0]['content'])
            self.assertEqual(it.tutor(p),p['messages'])
            self.assertIn(wire(lock['plan']),it.audit(p,lock,'candidate')[1]['content'])
            lock['plan']['move']='Mutated'
            with self.assertRaises(AssertionError):it.tutor(p,lock)
    def test_interface_no_synthetic_plan(self):
        for text in ('','PLAN|Elicit|add|E8|seven|ask','PLAN|Elicit|add|E1|seven|answer is 87'):
            self.assertIsNone(it.freeze(natural(),text)['plan']['move'])
    def test_exact_delivery(self):
        b=dict(text='  Test!\n',capped=False);locked=it.freeze(natural(),'')
        self.assertEqual(it.deliver(locked,b,'A'),(b,'keep'))
        self.assertEqual(it.deliver(locked,b,'F',b,'C'),(b,'failed'))
        with self.assertRaises(AssertionError):it.deliver(locked,b,'A',b,'C')
    def test_exact_stats(self):
        self.assertEqual(metrics.exact(6,0),metrics.Fraction(1,32))
        self.assertEqual(metrics.exact(7,1),metrics.Fraction(9,128))
        self.assertEqual(metrics.exact(0,0),1)
    def test_design_pins(self):
        fresh,stats,_=prepare.design()
        self.assertEqual(stats,self.stats)
        self.assertEqual(digest(fresh),digest(self.data))
        self.assertEqual(len(set(fresh['sealed/blind.json']['families'])),32)
    def test_pipeline_before_draft_exact_reuse(self):
        self.exercise(False)
    def test_cost_abort_fails_closed(self):
        self.exercise(True)

    def exercise(self,abort):
        # No experiment artifacts, tensors or model requests. Traverse production orchestration in memory.
        checkpoint={};ledger=[];cases=self.pub;schedule_ids=self.data["public/schedule.json"]
        layout=dict(mechanism=[dict(ix=ix,reason=512,draft=512,render=512,plan=512) for ix in chunks(list(range(len(cases))))],
            interface=[dict(ix=ix,extract=512,tutor=512,audit=512) for ix in chunks(list(range(64)))],
            sim=512,alt=512,assess=512,caps={k:128 for k in ['reason','draft','render','plan','sim','alt','assess','extract','tutor','audit']})
        pending=run.schedule(layout,len(schedule_ids))
        class Cut(Exception):pass
        class Dummy:
            def gen(self,tag,prompts,width,cap,grammar=None,line=False,budget=None):
                if tag=='shared.draft':
                    assert 'raw/seal.json' in checkpoint and len(checkpoint['raw/pre_draft.json'])==4
                if budget is not None:
                    if abort:raise Cut()
                    assert budget>0
                ledger.append(dict(tag=tag,n=len(prompts),cap=cap,width=width,seconds=.01 if budget is not None else 1,
                                   tokens=[1]*len(prompts)))
                out=[]
                for j in range(len(prompts)):
                    if grammar:
                        seq=[opts[0] for opts in grammar[j]]
                        if tag.endswith('.alt'):seq[0]='Contrast'
                        if tag=='if.audit' and j%2:seq[0]='B'
                        if tag.endswith('.assess'):seq[0]=['C','A','B'][(sum(r['tag']==tag for r in ledger)-1)%3]
                        text=' '.join(seq)
                    else:text='toy'
                    out.append(dict(text=text,complete=True))
                return out
        def save_fake(k,x):checkpoint[k]=x
        def restore(k):return json.loads(wire(checkpoint[k]))
        class FakeProgress:
            def commit(self,*args,**kwargs):
                assert checkpoint['raw/checkpoint.json']['calls']==len(ledger)
                estimate(pending,ledger,2,(),32768)
        with patch.multiple(run,create=True,progress=FakeProgress(),phase='mechanism',resident=[],
            ledger=ledger,Budget=Cut,save=save_fake,read=restore),patch('builtins.print'):
            run.mechanism(Dummy(),[ctl.extract(p) for p in cases],schedule_ids,layout)
            for a in ('L1','D1'):
                stat=checkpoint['summary/mechanism_cost.json']['status'][a]
                self.assertEqual(stat['valid'],not abort)
                self.assertLessEqual(stat['ratio'],1.3)
                if not abort:self.assertEqual(stat['selected_alt'],len(schedule_ids))
            run.phase='interface'
            run.interface(Dummy(),Dummy(),[natural() for _ in range(64)],layout)
            self.assertEqual(len(checkpoint['raw/interface.json']),64)
        # Verify the post-run joins also work with incomplete branches and
        # malformed plans. Keep this fixture entirely in process memory.
        import analyze,review
        from types import SimpleNamespace
        roles=['TR1','TR2','S','P','SH','PH']
        checkpoint.update(self.data)
        checkpoint.update({'summary/design.json':self.stats,'public/interface.json':[natural() for _ in range(64)],
                'sealed/interface.json':[dict(cell=roles[i%6]) for i in range(64)]})
        class Memory:
            def __truediv__(self,name):
                if name=='operations.jsonl':
                    return SimpleNamespace(read_text=lambda:'\n'.join(map(wire,ledger)))
                return SimpleNamespace(exists=lambda:name in checkpoint)
        packets={};tables={}
        def packet(name,lines,keys):
            packets[name]=review.pack(name,lines,keys,'42')[0]
        with patch.multiple(analyze,read=restore,save=save_fake,OUT=Memory(),
                            tab=lambda name,x:tables.update({name:x})),patch.object(review,'write',packet):
            blind=restore('sealed/blind.json')
            analyze.mechanism(restore('summary/mechanism_cost.json'),blind)
            analyze.interface({t:dict(n=sum(e['n'] for e in ledger if e['tag']==t)) for t in ('if.regen','if.reaudit')},blind)
        self.assertEqual(len(packets),2)
        self.assertEqual({k:len(v) for k,v in tables.items()},{'families.csv':480,'decisions.csv':1440,'interface.csv':64})
        self.assertEqual(restore('summary/interface.json')['structured'],0)
        self.assertEqual(restore('summary/mechanism.json')['wave2'],'HOLD')

