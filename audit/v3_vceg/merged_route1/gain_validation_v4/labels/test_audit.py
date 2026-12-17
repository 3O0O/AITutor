"""Independent finite checks of score and sensitivity logic."""
import importlib.util
from fractions import Fraction as F
from itertools import product
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location('label_audit', Path(__file__).resolve().with_name('audit.py'))
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def from_counts(a,b):
    x,y=F(a,16),F(b,16)
    def g(x,y):
        return 100*((y-x)/(1-x) if y>x else y-x)
    return 100*(y-x),g(x,y),g(y,x),(g(x,y)+g(y,x))/2


class TestAudit(unittest.TestCase):
    def test_agreement(self):
        for a,b in product(range(17),repeat=2):
            q=from_counts(a,b)
            self.assertEqual(q,m.score(a,b))
            for j in m.OBJECTIVES:
                self.assertEqual(m.integer_score(a,b,j)*100,q[j]*2*m.UNIT)
    def test_masks(self):
        # Check that exclusion of S1, S2 and the last four values is exact.
        for i in range(100):
            marks=['0']*100
            marks[i]='1'
            self.assertEqual(m.counts(''.join(marks)), tuple(int(i//16==t) for t in [1,2,4,5]))
    def test_number_and_absence(self):
        for s in ('+1','1.00','01'):
            self.assertEqual(m.number(s),1)
        for s in (None,'','1+1','-1/5','1e3','inf','20%','2,345'):
            self.assertIsNone(m.number(s))
        self.assertEqual([m.kind(s) for s in (None,'  ','None','X')],
                         ['null','empty','placeholder','other_text'])
    def test_exhaustive_conflicts(self):
        r=dict(published='01'*50,conflicts=[[0,17,32,64,81],[20,83,99],[48,49]])
        scores=[]
        for labels in product('01', repeat=len(r['conflicts'])):
            b=list(r['published'])
            for group,v in zip(r['conflicts'],labels):
                for i in group:
                    b[i]=v
            x=[sum(map(int,b[t:t+16])) for t in (16,32,64,80)]
            scores.append(tuple((u+v)/2 for u,v in zip(from_counts(*x[:2]),from_counts(*x[2:]))))
        self.assertEqual(m.sensitivity(r),tuple((min(v),max(v)) for v in zip(*scores)))
    def test_exhaustive_flips(self):
        # Independent direct scan of two blocks, no DP/pruning.
        a,b,c,d=15,16,7,16
        for j in [1,3]:
            options=[(x,y,m.integer_score(x,y,j)) for x,y in product(range(17),repeat=2)]
            optimum=min(abs(a-p)+abs(b-q)+abs(c-u)+abs(d-v)
                        for (p,q,g),(u,v,h) in product(options, repeat=2)
                        if 100*(g+h) <= 2*2*2*m.UNIT)
            self.assertEqual(optimum,m.minimum_flips([(a,b),(c,d)],j))
            self.assertEqual(0,m.minimum_flips([(3,3)],j))
    def test_projection(self):
        import json
        d=json.loads(m.REPORT.read_bytes())
        self.assertEqual(d,m.audit(m.LEDGER.read_bytes()))
        self.assertEqual([d['models'][k]['all']['published_hits'] for k in ('8','70')],[24947,38985])


if __name__=='__main__':
    unittest.main()
