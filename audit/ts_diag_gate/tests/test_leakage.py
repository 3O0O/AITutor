"""Invariance tests for production code. Run via unittest from ts_diag_gate."""
import csv, inspect, json, unittest
from collections import Counter
from copy import deepcopy
import numpy as np
import pandas as pd
from src import models as m,studentbench as sb,track2 as t
from src.common import CFG,fold,inroot,frozen
from src.inference import common

def fixture():
    a,p,c,i,e=sb.fixture()
    return a,p,c,i,e
def make(a,p,c,upto=3):
    return dict(blocks=sb.causal_blocks(a,upto,c,p),id='z',sid='test',diff=3,hard=1,
                fmt='MCQ',arm='X',pre=12,group='G1',pair='3',skip=False,y=0)
def vec(row):
    return np.concatenate([a.flatten() for _,_,a in m.design([row],'ALL',['B1','B3','B5','B6','B7','M0','M1','M2','A2'])])
def predict(row):
    # Fit a deterministic readout on independent synthetic feature vectors.
    a,p,c,_,_=fixture()
    train=[make(a,p,c,i) for i in (1,3,5,7)]
    model=m.LogisticRegression(random_state=CFG['seed_model']).fit(np.array([vec(r) for r in train]),[0,1,0,1])
    return model.predict_proba([vec(row)])
def seq():
    return [dict(question=k,response=y,timestamp='2020-01-0'+str(dt)+'T14:00:00') for k,y,dt in
            [('a',0,1),('b',1,2),('a',0,2),('b',0,3),('c',1,4),('a',0,4)]]
def fcols(q):
    return q.filter(regex='^f_')
def arr(d,L='ALL'):
    return json.dumps(m.visible(d,L),sort_keys=True)
class Guardrails(unittest.TestCase):
    def setUp(self):
        self.a,self.p,self.c,self.i,self.e=fixture()
        self.r=make(self.a,self.p,self.c)
    def test_L01(self):
        ids=['u'+str(i) for i in range(160)]*2
        df=pd.DataFrame({'sid':ids,'fold':[fold(i) for i in ids],'pair':list(range(32))*10})
        for k in range(5):
            for pf in [None,0,1,2,3,4]:
                tr,va,te=m.split(df,k,pf)
                for x,y in [(tr,va),(tr,te),(va,te)]:
                    self.assertFalse(set(df.sid[x])&set(df.sid[y]))
                if pf is not None:self.assertFalse(set(df.pair[tr|va])&set(df.pair[te]))
    def test_L02(self):
        self.assertEqual(sb.verify_revision(),'304c8d63c726e72b60510bba3a44454fc0726721')
    def test_L03(self):
        b={'a':{'source_question_id':'P1'}}
        plan=[{sb.CID:'x','pretest_evidence':['a','P1']}]
        self.assertEqual(sb.canonical_evidence(plan,b,b),{'x':'a'})
        plan.append({sb.CID:'y','pretest_evidence':['P1']})
        self.assertEqual(sb.canonical_evidence(plan,b,b),{})
    def test_L04(self):
        for f in [sb.causal_blocks,m.visible,m.base_maps,m.design,sb._state]:
            self.assertNotIn('post',inspect.getsource(f).lower())
        self.assertFalse('y' in m.visible(self.r))
    def test_L05(self):
        a=deepcopy(self.a)
        for j in range(4,len(a)):
            a[j]=dict(a[2],content=str(j)+' future answer A')
        rr=make(a,self.p,self.c)
        np.testing.assert_array_equal(vec(self.r),vec(rr))
        np.testing.assert_array_equal(predict(self.r),predict(rr))
        self.assertNotEqual(vec(self.r).tolist(),vec(make(self.a[:2]+[dict(self.a[2],content='answer is A')]+self.a[3:],self.p,self.c)).tolist())
    def test_L06(self):
        for j in (1,3,5):
            x,y=[make(a,self.p,self.c,j) for a in (self.a,self.a[:j+1])]
            self.assertEqual(arr(x),arr(y));np.testing.assert_array_equal(predict(x),predict(y))
    def test_L07(self):
        x=deepcopy(self.r);x.update(y=1,posttest_score_points=27,postid='X',skip=True)
        self.assertEqual(arr(self.r),arr(x))
        np.testing.assert_array_equal(predict(self.r),predict(x))
        # All held-out Y values switched under the same train and validation partitions.
        rs=[dict(make(self.a,self.p,self.c,1+2*(j%4)),sid=str(j),id=str(j),y=j%2) for j in range(80)]
        a=m.fit(rs,models=['M2'])[0]; b=m.fit([dict(x,y=1-x['y']) if fold(x['sid'])==0 else x for x in rs],models=['M2'])[0]
        np.testing.assert_allclose(a.M2[a.fold==0],b.M2[b.fold==0],atol=1e-12)
    def test_L08(self):
        s=seq();z=t.test_probe(s)
        s[1],s[2]=s[2],s[1];s[-1],s[-2]=s[-2],s[-1]
        pd.testing.assert_frame_equal(fcols(z),fcols(t.test_probe(s)))
    def test_L09(self):
        s=seq();z=t.test_probe(s);s[1]['response']^=1
        u=t.test_probe(s)
        pd.testing.assert_frame_equal(fcols(z.iloc[:3]),fcols(u.iloc[:3]))
        self.assertFalse(fcols(z.iloc[3:]).equals(fcols(u.iloc[3:])))
    def test_L10(self):
        u=np.arange(9);q=u%2;tm=np.array([1,1,2,3,4,5,6,7,8]);y=u%2;train=u<7
        for cal in (False,True):
            def rate(yy):return t.difficulty(q,u,tm,yy,train,cal)
            p=rate(y)
            for j in range(9):
                v=y.copy();v[j]^=1; pp=rate(v)
                self.assertEqual(p[j],pp[j])
                if not train[j]:np.testing.assert_array_equal(p,pp)
                if cal:np.testing.assert_array_equal(p[tm<=tm[j]],pp[tm<=tm[j]])
    def test_L11(self):
        p=deepcopy(self.p);p['q']['correct_answer']='A';p['extra']=dict(p['w'])
        self.assertEqual(arr(self.r),arr(make(self.a,p,self.c)))
    def test_L12(self):
        z=sb.endpoint_targets(self.a,self.e,self.c,self.i,self.p)
        self.assertEqual((z['R'],z['H1a'],z['H1b']),(3,5,5))
        self.assertNotEqual(self.a[z['R']]['is_correct'],self.a[z['H1b']]['is_correct'])
        a=self.a[:5]+[dict(self.a[2],practice_problem_id='q')]+self.a[5:]
        z=sb.endpoint_targets(a,self.e,self.c,self.i,self.p)
        self.assertEqual(z['H1a'],6);self.assertIsNone(z['H1b'])
    def test_L13(self):
        for a in (self.a[:5]+self.a[6:],self.a[:5]+[dict(self.a[5],event_type=sb.SKIP)]+self.a[6:]):
            z=sb.endpoint_targets(a,self.e,self.c,self.i,self.p)
            self.assertIsNone(z['H1a']);self.assertIsNone(z['H1b'])
    def test_L14(self):
        def why(a):return sb.endpoint_targets(a,self.e,self.c,self.i,self.p)['reason']
        self.assertEqual(why(self.a[:5]),'no_answer')
        self.assertEqual(why(self.a[:5]+[dict(self.a[5],event_type=sb.SKIP)]),'next_skipped')
        self.assertEqual(sb.check_answer(self.p['q'],self.a[5]),0)
        self.assertIsNone(sb.check_answer(self.p['q'],dict(self.a[5],is_correct='')))
    def test_L15(self):
        z=deepcopy(self.r)
        for k in 'nextw nextchat strictnext signednext freshwrong nexthard allok errrate errcount postcue postmsg peer nans rightall'.split():
            z[k]=99;z['blocks'][0][k]=99
        self.assertEqual(arr(z),arr(self.r));np.testing.assert_array_equal(vec(z),vec(self.r))
    def test_L16(self):
        with self.assertRaises(AssertionError):m.fit([self.r,self.r])
        if inroot('audit/sb_rows.jsonl').exists():
            rs=[json.loads(x) for x in inroot('audit/sb_rows.jsonl').read_text().splitlines()]
            keys=[(r['section'],r['sid'],r['pair']) for r in rs if r['endpoint']=='H2']
            self.assertGreater(len(keys),0);self.assertEqual(len(set(keys)),len(keys))
    def test_L17(self):
        x=np.array([[1.],[3.],[100.],[400.]])
        np.testing.assert_array_equal(m.scale(x,[True,True,False,False]).mean_,[2.])
        self.assertIn('platt(p[va],y[va])',inspect.getsource(m.fit))
        self.assertIn('np.unique(arms[tr])',inspect.getsource(m.fit))
    def test_L18(self):
        z=make(self.a,self.p,self.c,7)['blocks'];s=m.shuffle(z,'X')
        self.assertEqual(len(s),20);self.assertTrue(any(a!=z for a in s))
        for a in s:
            self.assertEqual(Counter(map(str,z)),Counter(map(str,a)));self.assertEqual(a[-1],z[-1])
    def test_L19(self):
        d=t.test_probe(seq());d['label']='';d['split']=4
        self.assertEqual(d.terminal.sum(),2)
        for mode in ('primary','full'):
            for b in t.splits(d,mode)[:3]:self.assertFalse((d.terminal&b).any())
    def test_L20(self):
        s=seq()
        for e in s:e.update(reason='X',memory=['answer'],diagnosis='RF',strategy='S',analysis='answer')
        pd.testing.assert_frame_equal(fcols(t.test_probe(seq())),fcols(t.test_probe(s)))
        self.assertNotIn('diagnosis',inspect.getsource(t.dynamics))
    def test_L21(self):
        s=deepcopy(self.r);s.update(group='G3',order=True,strict_clean=True,skip=True,pair='test')
        self.assertEqual(arr(s),arr(self.r))
        x=[a for _,_,a in m.design([self.r,s],'ALL',m.ALL)]
        for a in x:np.testing.assert_array_equal(*np.split(a,2))
    def test_L22(self):
        plan=self.p['p']; live=dict(plan,options_json=json.dumps(plan['options']));del live['options']
        for item in [plan,live]:
            self.assertEqual(sb.check_answer(item,self.a[3]),1)
            self.assertIsNone(sb.check_answer(item,dict(self.a[3],is_correct='False')))
            self.assertTrue(sb._has_cue('The answer is A',item))
        self.assertEqual(sb.check_answer(dict(format='SPR',correct_answer='1/2'),dict(submitted_answer='0.50',is_correct='True')),1)
    def test_L23(self):
        x=make(self.a,self.p,self.c,7)
        for k in CFG['track1_windows']:
            a=m.annotate(x,k)
            self.assertEqual(a['length'],min(4,k) if isinstance(k,int) else 4)
            self.assertEqual(a['avail'],4)
        w=pd.DataFrame([m.annotate(x,1)]);v=pd.DataFrame([m.annotate(x,'ALL')])
        common(w,v);v['sid']='z'
        with self.assertRaises(AssertionError):common(w,v)
    def test_L24(self):
        frozen()
        for p in ('../outside','../../private','/etc/hosts','logs/../../oops'):
            with self.assertRaises(PermissionError):inroot(p)
        with self.assertRaises(AssertionError):t.read('other')
        self.assertIn('1_main_leaderboard_data',inspect.getsource(sb._records))
    def test_L25(self):
        self.assertEqual(set(sb.blind_fields()),set('blind_id pretest_prompt pretest_response pretest_key practice_prompt practice_key observed_prefix'.split()))
        v=sb._blind(dict(student_answer='B'),self.p['p'],self.p['p'],self.a[:4],self.c,self.p)
        self.assertNotIn('[2]',v['observed_prefix'])
        if inroot('audit/gate0_blind60.csv').exists():
            with inroot('audit/gate0_blind60.csv').open() as fh:
                z=csv.DictReader(fh);self.assertEqual(tuple(z.fieldnames),sb.blind_fields())
                self.assertEqual(len({a['blind_id'] for a in z}),60)
        s=inroot('src/health.py').read_text()
        self.assertNotIn('studentbench',s.lower());self.assertIn('Reply only OK.',s)
if __name__=='__main__':unittest.main()
