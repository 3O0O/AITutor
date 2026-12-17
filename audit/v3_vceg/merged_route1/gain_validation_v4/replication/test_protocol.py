from pathlib import Path
import sys, json, unittest, math
from collections import Counter
from fractions import Fraction as F
from itertools import combinations,product
import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import paired as p
import decision as d

class TestProtocol(unittest.TestCase):
    def test_all_scores(self):
        for a,b in product(range(17),repeat=2):
            x,y=F(a,16),F(b,16)
            delta=y-x
            target=delta if delta<=0 else delta/(1-x)
            self.assertEqual(100*target,p.g(a,b))
            self.assertEqual(p.g(a,b)>=2,100*delta>=2)
            self.assertGreaterEqual(p.small(a,b),p.g(a,b))
            self.assertAlmostEqual(p.GRID[a,b,3]+p.GRID[a,b,4],p.GRID[a,b,1])
        self.assertEqual(p.baseline(31),F(375,8))
        with self.assertRaises(ValueError):p.baseline(29,12)

    def test_exact_randomization(self):
        # Direct fixed-slot allocations (16+16+68), independent of sequential draws.
        c=math.comb
        for h in range(101):
            total=keep=raw=gain=0
            for a,b in product(range(17),repeat=2):
                if not 0<=h-a-b<=68: continue
                count=c(16,a)*c(16,b)*c(68,h-a-b)
                total+=count*p.g(a,b)
                if a<=12:
                    keep+=count
                    raw+=count*F(100*(b-a),16)
                    gain+=count*p.g(a,b)
            out=p.exact(h)
            self.assertEqual([v/c(100,h) if isinstance(v,F) else F(v,c(100,h)) for v in [total,keep,raw,gain]],
                             [out[0],out[1],out[2],out[5]])
            self.assertEqual((out[3],out[-1]),(0,0))

    def test_ledger_and_paired_means(self):
        data,ids=p.load()
        labels=json.loads((p.ROOT/'labels/audit.json').read_bytes())['models']
        ledger=[json.loads(x) for x in (p.ROOT/'labels/projection.jsonl').read_bytes().splitlines()]
        for row in ledger:
            self.assertEqual(data[row['model']][row['id']]['marks'],row['published'])
        output=json.loads((HERE/'result.json').read_bytes())['panels']
        for m in ('8','70'):
            for keys,cohort in ((ids,'frozen'),(sorted(data[m]),'all')):
                panel=output[f'{m}B_{len(keys)}']
                self.assertEqual(panel['selected']['G'],panel['selected']['raw_pp'])
                self.assertEqual([panel['paired'][k][0] for k in p.FIELDS[:4]],
                         list(labels[m][cohort]['scores']['original']['average'].values()))
                for j in range(2):
                    K=[[data[m][uid]['marks'][off:off+16].count('1') for off in (48*j,48*j+16,48*j+32)] for uid in keys]
                    self.assertEqual(list(panel['blocks'][j]['hits'].values()),list(map(sum,zip(*K))))
                    self.assertEqual(panel['blocks'][j]['pass_n'],sum(r[0]<=12 for r in K))

    def test_pvalue_by_enumeration(self):
        # Three small problems, including both bounds and repeated distributions.
        setups=[(1,2,0,2),(0,2,0,1),(1,1,1,2),(0,2,0,1)]
        for n in [2,3,4]:
            slots=range(2*n)
            feasible=[[sum(i<n for i in z) for z in combinations(slots,a+b)
                       if lo<=sum(i<n for i in z)<=hi] for a,b,lo,hi in setups]
            observed=sum(t[0] for t in setups)
            sums=list(map(sum,product(*feasible)))
            rows=[dict(uid=str(i),n=n,pre=a,post=b,low=l,high=h) for i,(a,b,l,h) in enumerate(setups)]
            ans=d.test_counts(rows)
            self.assertAlmostEqual(ans['p_growth'],sum(v<=observed for v in sums)/len(sums))
            self.assertEqual(ans['possible_pre_totals'],len(set(sums)))
            self.assertEqual(ans,d.test_counts(rows[::-1]))

    def test_invalid_and_degenerate(self):
        row=dict(uid='a',n=4,pre=3,post=4,low=0,high=3)
        self.assertEqual(d.test_counts([row])['p_growth'],1)
        self.assertEqual(d.test_counts([dict(row,high=4)])['p_growth'],.5)
        for sample in ([],[row,row],[dict(row,n=0)],[dict(row,low=4)],[dict(row,high=2)],
                       [dict(row,uid=' ')],[dict(row,post=True)],[row,dict(row,uid='b',n=5)]):
            with self.assertRaises(ValueError): d.test_counts(sample)

    def test_selection_decreases_evidence(self):
        data,ids=p.load()
        snapshot=json.loads((HERE/'decisions.json').read_text())['models']
        for m in ('8','70'):
            K=np.array([list(data[m][k]['marks'][:96]) for k in ids],dtype=int).reshape(len(ids),6,16).sum(2)
            for j,(s,a,b) in enumerate([K[:,:3].T,K[:,3:].T]):
                result=d.contrast(s,a,b)
                self.assertGreaterEqual(result[1], result[0])
                for i,(pre,maxpre) in enumerate([(s,16),(s,12),(a,16)]):
                    rows=[dict(uid=ids[t],n=16,pre=int(pre[t]),post=int(b[t]),low=0,high=maxpre) for t in range(len(ids)) if s[t]<=12]
                    self.assertAlmostEqual(d.test_counts(rows)['p_growth'],result[i])
                    self.assertAlmostEqual(result[i],snapshot[m]['192'][j]['p_growth_if_screened'][d.NAMES[i]])

if __name__=='__main__': unittest.main(verbosity=2)
