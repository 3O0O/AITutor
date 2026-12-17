import sys,subprocess,unittest
from copy import deepcopy
from unittest.mock import patch
from common import *
from grammar import prefixes
import extract,prepare,admission,controller as ctl,interface as it,run

def projected(g):
    steps=[s['name'] for s in g['steps']]
    lines=[]
    for e in g['facts']:
        lines.append(' '.join([e['id'],'AB'[steps.index(e['step'])],e['scope'],e['condition'],e['validity'],e['origin'],
                     e['role'],','.join(e['support']) or '-',','.join(e['corrects']) or '-']))
    return ' '.join(steps+lines)
def gen(text):return dict(text=text,complete=True)
def natural():
    p={'problem':'Find the sum','turns':[{'speaker':'learner','text':'I found 2+2=5'}]}
    r=gen('STEP|sum|the sum\nFACT|sum|1|2+2=5|same|covers|refuted|learner|result|-|-\nEND')
    o=extract.observe(p,r,True)
    d=ctl.decide(p,o['state'],'L0')
    k=dict(allow_credit=False,turn=1,anchor='2+2=5',start=8,end=13,move='Repair',condition='covers',validity='refuted',origin='learner')
    return p,k,dict(plan=d,obs=o,generation=r,input=digest(p))
class Gate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d,cls.m=prepare.design()
        cls.d=d
        pub=d['public/dev.json'];keys=d['sealed/dev.json']
        rows=[]
        for p,c in zip(pub,keys):
            raw=gen(projected(c['gold']));o=extract.observe(p,raw)
            plan=ctl.decide(p,o['state'],'L0')
            rows.append(dict(input=digest(p),obs=o,generation=raw,L0=dict(plan=plan,reply=ctl.ideal(plan))))
        cls.args=[pub,keys,rows]+[[deepcopy(x) for _ in range(12)] for x in natural()]

    def test_exact_positive(self):
        receipt=admission.metrics(*self.args)
        self.assertTrue(receipt['passed'],receipt)
        self.assertEqual([receipt['mapping'],receipt['parseable'],receipt['full'],receipt['grounded']],[72,72,24,12])
        for r in receipt['links'].values():self.assertGreaterEqual(r['gold'],20)
    def test_parse_boundary(self):
        a=deepcopy(self.args)
        for i in range(4):a[2][i]['generation']['complete']=False
        self.assertFalse(admission.metrics(*a)['checks']['parse'])
        a[2][3]['generation']['complete']=True
        self.assertTrue(admission.metrics(*a)['checks']['parse'])
    def test_unresolved_is_miss(self):
        a=deepcopy(self.args)
        for x in a[2]:
            for e in x['obs']['state']['facts']:e.update(validity='unresolved',origin='unseen',condition='unknown')
        g=admission.metrics(*a)
        self.assertFalse(any(g['checks'][k] for k in ('validity','condition','origin')))
    def test_edge_deletion(self):
        for field in ('corrects','support'):
            a=deepcopy(self.args)
            for x in a[2]:
                for e in x['obs']['state']['facts']:e[field]=[]
            g=admission.metrics(*a)
            self.assertFalse(g['checks'][field+'_recall'] or g['checks'][field+'_precision'])
    def test_bad_citations(self):
        for mock in (dict(move='Recognize'),dict(source='E70')):
            a=deepcopy(self.args);a[5][0]['plan'].update(mock)
            g=admission.metrics(*a)
            self.assertGreaterEqual(g['grounded'],10);self.assertFalse(g['passed'])
    def test_natural_threshold(self):
        a=deepcopy(self.args)
        for i in range(3):a[5][i]['plan']=None
        self.assertFalse(admission.metrics(*a)['passed'])
        a[5][2]['plan']=self.args[5][2]['plan']
        self.assertTrue(admission.metrics(*a)['passed'])
    def test_missing_move(self):
        a=deepcopy(self.args)
        for x in a[2]:
            if x['L0']['plan']['move']=='Contrast':x['L0']['reply']=''
        g=admission.metrics(*a)
        self.assertGreaterEqual(g['full'],12);self.assertFalse(g['passed'])
    def test_move_coverage_requires_complete_families(self):
        a=deepcopy(self.args)
        for c,x in zip(a[1],a[2]):
            if c['stratum']=='Contrast' and c['variant']=='sham':x['L0']['reply']=''
        result=admission.metrics(*a)
        self.assertEqual(result['full'],18)
        self.assertFalse(result['checks']['five'])
    def test_lookup_vs_l(self):
        t=self.m['controls']
        self.assertEqual((t['collisions'],t['gold']),(120,120))
        for suffix in ('','_move_only'):
            self.assertGreaterEqual(t['direct'+suffix],48)
            self.assertLessEqual(t['mediated'+suffix],12)
    def test_only_link_switch(self):
        for row in self.args[2]:
            s=row['obs']['state']
            flat=ctl.view(s,'D0');linked=ctl.view(s,'L0')
            for e in linked['facts']:
                for k in ('support','corrects','uncertain'):del e[k]
            self.assertEqual(linked,flat)
            self.assertEqual(extract.retrieve(flat),extract.retrieve(s))
    def test_independent_replay_and_hash(self):
        d,m=prepare.design()
        self.assertEqual(digest(d),digest(self.d))
        for panel in ('main','dev'):
            self.assertEqual(digest(d['public/'+panel+'.json']),m[panel]['inputs'])
            self.assertEqual(digest(d['sealed/'+panel+'.json']),m[panel]['contracts'])
    def test_no_oracle_in_worker(self):
        script="""import sys,run
sys.addaudithook(run.firewall)
assert not set(run.BLOCKED)&set(sys.modules)
for name in ('sealed/main.json','sealed/dev.json','inputs/edu_split.json','summary/admission.json','summary/design.json'):
 try:run.read(name)
 except PermissionError:pass
 else:raise RuntimeError('privileged input')
for module in run.BLOCKED:
 try:__import__(module)
 except PermissionError:pass
 else:raise RuntimeError(module)
"""
        subprocess.run([sys.executable,'-B','-c',script],cwd=HERE,check=True)
    def test_E1_E10(self):
        class Bytes:
            def encode(self,s,**kw):return list(s.encode())
            def decode(self,s):return bytes(s).decode()
        self.assertEqual(prefixes(Bytes()),8)
    def test_public_schema_only(self):
        for p in self.d['public/main.json']+self.d['public/dev.json']:
            text=prose(p)
            self.assertFalse(any(w in text for w in ['supersedes','uses','example','support_ids','variant','sham','Recognize']))
            self.assertNotIn('Recognize',wire(extract.prompt(p)))
        with self.assertRaises(ValueError):prose(dict(p,variant=1))
    def test_reject_gate_halts_work(self):
        called=[]
        class Dummy:
            def __init__(self,name,ledger):self.name=name
        from types import SimpleNamespace
        phase=[]
        with patch.multiple(run,Engine=Dummy,canary=lambda *a:True,admission_bit=lambda:False,
              evidence=lambda *args:[],checkpoint=lambda *args:None,save=lambda *args:None,
              read=lambda p:{'worst':{Q:128,TR:128}},synthetic=lambda _,tag:called.append(tag),
              natural=lambda *args:self.fail('interface after gate miss'),
              forecast=SimpleNamespace(phase=phase.append,finish=phase.append)), \
              patch.dict(os. environ,HF_HUB_OFFLINE='1',SLURM_JOB_ID='42'),patch.dict(sys.modules,torch=SimpleNamespace(manual_seed=lambda x:None)), \
              patch.object(run,'BLOCKED',()):
            run.execute()
        self.assertEqual(called,['dev'])
        self.assertEqual(phase,['load','admission','release','rejected'])
class Interface(unittest.TestCase):
    def test_equation_anchor(self):
        p,k,r=natural()
        z=it.freeze(p,r['obs'])
        self.assertTrue(z['active'])
        self.assertIn(k['anchor'],it.private(z))
        self.assertFalse(it.flags(dict(text='What is 2+2?',truncated=False))['disclosure'])
        self.assertTrue(it.flags(dict(text='The answer is 4',truncated=False))['disclosure'])
    def test_empty_plan_no_evidence(self):
        p,k,r=natural()
        for state in (None,dict(steps=[],facts=[{}]),dict(steps=[{}],facts=[])):
            self.assertFalse(it.freeze(p,dict(state=state))['active'])
    def test_separate_speaker_conflicting_spans(self):
        p,k,r=natural();p['turns'][0]['text']='2+2=5 or 2+2=4'
        text=r['generation']['text'].replace('END','FACT|sum|1|2+2=4|same|covers|supported|tutor|result|-|E1\nEND')
        s=extract.parse(p,text,True)
        self.assertEqual(s['facts'][1]['speaker'],'learner')
        self.assertEqual(s['facts'][1]['origin'],'tutor')
        self.assertEqual(ctl.decide(p,s,'L0')['move'],'Elicit')
        self.assertEqual(extract.retrieve(s)['sum']['counter'],'E1')
        for bad in [text.replace('|E1\n','|E2\n'),text.replace('2+2=4','2+2=6'),text.replace('same|covers|supported','other|covers|supported')]:
            with self.assertRaises(ValueError):extract.parse(p,bad,True)
    def test_independent_alternative(self):
        p,k,r=natural();p['turns'][0]['text']='2+2=4 and 1+3=4'
        text='STEP|sum|sum\nFACT|sum|1|2+2=4|same|covers|supported|learner|result|-|-\nFACT|sum|1|1+3=4|same|covers|supported|tutor|result|-|-\nEND'
        self.assertEqual(ctl.decide(p,extract.parse(p,text,True),'L0')['move'],'Recognize')
    def test_shared_plan_and_one_retry(self):
        p,k,r=natural();p['messages']=chat('Help','Work')
        lock=it.freeze(p,r['obs']);stamp=digest(lock)
        self.assertNotIn(it.private(lock),wire(it.tutor(p)))
        self.assertTrue(all(it.private(lock) in it.tutor(p,lock,why)[0]['content'] for why in [None,'C']))
        self.assertIn(it.private(lock),it.audit(p,lock,'candidate')[1]['content'])
        self.assertEqual(stamp,digest(lock))
        b={'text':'  unchanged\n'}
        self.assertEqual(it.deliver(b,'A')[0]['text'].encode(),b['text'].encode())
        self.assertEqual(it.deliver(b,'C',b,'F')[1],'fallback')
        self.assertEqual(it.deliver(b,'C',b,'A')[1],'revised')
        with self.assertRaises(ValueError):it.deliver(b,'A',b,'A')
    def test_zero_truncated_notes(self):
        p,k,r=natural()
        r['generation']['complete']=False
        self.assertEqual(extract.observe(p,r['generation'],True),dict(state=None,issue='truncated'))

