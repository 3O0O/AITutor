"""In-memory orchestration exercises. The production generation process never sees fixtures."""
from unittest.mock import patch
import unittest
from copy import deepcopy
from common import *
import prepare,run,analyze,extract,controller,admission
from test_pipeline import projected,natural,gen

class SyntheticCalls:
    def __init__(self,data,log):
        self.data=data;self.log=log;self.indices={}
    def gen(self,tag,ps,width,cap,grammar=None,active=None):
        panel=tag.split('.')[0]
        start=self.indices.get(tag,0)
        self.indices[tag]=start+len(ps)
        self.log.append(dict(tag=tag,n=len(ps),active=active))
        if panel=='interface':
            if tag=='interface.extract':return [natural()[2]['generation'] for _ in ps]
            if tag.endswith('audit'):return [gen('B' if tag=='interface.audit' and j%3==0 else 'A') for j in range(len(ps))]
            return [gen('  Preserved draft\n' if tag=='interface.draft' else 'Check your setup?') for _ in ps]
        output=[]
        for j,p in enumerate(ps,start):
            c=self.data['sealed/'+panel+'.json'][j]
            t=c['truth']
            if tag.endswith('extract'):value=projected(c['gold'])
            elif tag.endswith('plan'):value=' '.join(t[k] for k in ('move','focus','evidence','source','sibling','keep'))
            elif tag.endswith('render'):value=controller.ideal(t)
            else:value='What would you check next?'
            output.append(gen(value))
        return output

class Runner(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.files,_=prepare.design()
    def exercise(self,tag):
        data=dict(self.files);log=[]
        if tag=='interface':
            data['public/interface.json']=[dict(natural()[0],messages=chat('Tutor','I found 2+2=5'),stop=[],visibility='sufficient') for _ in range(64)]
        limits=dict.fromkeys(['plan','reason','render','extract','draft','free','tutor','audit'],320)
        layout={'caps':limits,tag:[dict(ix=ix,**limits) for ix in batches(len(data['public/'+tag+'.json']))]}
        q=SyntheticCalls(data,log)
        def store(k,r):data[k]=deepcopy(r)
        with patch.multiple(run,create=True,save=store,read=data.__getitem__,layout=layout,ledger=log):
            if tag=='interface':run.natural(q,q)
            else:
                run.synthetic(q,tag)
                with patch.object(analyze,'read',data.__getitem__):
                    analyze.verify_gate(tag,data['raw/'+tag+'.json'],ARMS if tag=='main' else ['L0'],log)
        return data,log
    def test_admission_only_one_draw(self):
        d,log=self.exercise('dev')
        self.assertFalse(any('retry' in x['tag'] for x in log))
        self.assertEqual(len(d['raw/dev.json']),72)
        self.assertEqual(sum(x['n'] for x in log if x['tag']=='dev.extract'),72)
    def test_all_seals_and_assignments(self):
        d,log=self.exercise('main')
        cases=d['raw/main.json'];self.assertEqual(len(cases),360)
        pos=d['raw/main_seal.json']['calls']
        self.assertTrue(all('.draft' not in r['tag'] and '.render' not in r['tag'] for r in log[:pos]))
        self.assertFalse(any('.plan' in r['tag'] or '.extract' in r['tag'] for r in log[pos:]))
        self.assertEqual(sum(x['n'] for x in log if x['tag']=='main.extract'),360)
        self.assertEqual(sum(x['n'] for x in log if x['tag'].endswith('.render')),1080)
        self.assertTrue(all(x[a]['reply'] for x in cases for a in ARMS))
    def test_slot_mask_and_verbatim(self):
        d,log=self.exercise('interface')
        self.assertEqual(len(d['raw/interface.json']),64)
        for tag in ('interface.retry','interface.reaudit'):
            calls=[x for x in log if x['tag']==tag]
            self.assertEqual(len(calls),4)
            self.assertTrue(all(x['active']==[i%3==0 for i in range(16)] for x in calls))
        for i,x in enumerate(d['raw/interface.json']):
            if i%16%3!=0:self.assertEqual(x['II'],'  Preserved draft\n')
            else:self.assertEqual(x['II'],'Check your setup?')

