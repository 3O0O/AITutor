"""Independent enumerations of conditional assignment probabilities."""
import csv,itertools,json,math,sys,tempfile,unittest
from collections import Counter
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import gain as g
import replay,three


class PairTests(unittest.TestCase):
    def test_reject(self):
        cases=[[],[(' ',0,0)],[('x',4,0)],[('x',True,0)],[('x',3,0)],
               [('x',0,0),('x',0,0)],[('x',0,-1)],[('x',0,1.0)]]
        for rows in cases:
            with self.assertRaises(ValueError):
                g.audit(rows,3,2)
        with self.assertRaises(ValueError):
            g.audit([('x',0,1)],3,4)

    def test_csv(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'bad.csv'
            path.write_text('unknown,x,y\nz,2,3\n')
            with self.assertRaises(ValueError):
                g.load_csv(path)

    def test_ideal_null_boundaries(self):
        self.assertEqual(g.limit((7,[1,19])),7)
        self.assertEqual(g.limit((7,[2,18])),6)
        self.assertEqual(g.tail((5,[2,8]),-5),0.)
        self.assertEqual(g.tail((5,[2,8]),16),1.)
        self.assertEqual(g.tail((5,[2,8]),5),.2)

    def test_forced(self):
        v=g.audit([(str(i),2,3) for i in range(6)],3,2)
        self.assertEqual(v['informative'],0)
        self.assertEqual(v['tests']['pair']['false_rejection'],1)
        self.assertEqual(v['tests']['pair_screen']['false_rejection'],0)
        self.assertEqual(v['tests']['pair_screen']['stored_orientation_p'],1)
        self.assertEqual(v['excess_pp'],0.)

    def test_paired_law_via_flips(self):
        rows=[(str(i),*q) for i,q in enumerate([(0,2),(1,1),(1,3),(0,2),(2,1),(2,0),(2,0),(1,0)])]
        actual=g.poly(rows,3,2,'pair_screen')
        xs=[]
        for bits in itertools.product((1,2),repeat=len(rows)):
            v=[r[z] for z,r in zip(bits,rows)]
            if max(v)<=2:
                xs.append(sum(v))
        for x in range(-1,18):
            self.assertEqual(g.tail(actual,x),sum(q<=x for q in xs)/len(xs))
        for key in g.KEYS:
            ref=g.poly(rows,3,2,key)
            rejected=sum(g.tail(ref,q)<=.05 for q in xs)
            self.assertEqual(g.audit(rows,3,2)['tests'][key]['false_rejection'],rejected/len(xs))

    def test_positions(self):
        for t in range(8):
            for cap in range(max(t-4,0),5):
                lo,v=g.block(t//2,t-t//2,4,cap,False)
                hist=Counter(sum(i<t for i in c) for c in itertools.combinations(range(8),4))
                elig=[x for x in hist.elements() if x<=cap]
                for x in range(6):
                    self.assertEqual(g.tail((lo,v),x),sum(z<=x for z in elig)/len(elig))

    def test_unfiltered_equivalence(self):
        rows=replay.data()['N_TR']
        a=g.audit(rows,cap=16)
        z=json.loads((HERE.parent/'cluster_null/result.json').read_text())['panels']['all']['one']
        for k,ref in [('pair','item_size'),('answer','item_naive_size')]:
            self.assertEqual(a['tests'][k],a['tests'][k+'_screen'])
            self.assertAlmostEqual(a['tests'][k]['false_rejection'],z[ref],11)

    def test_both_eligible_equivalence(self):
        for name,rows in replay.data().items():
            d=g.audit(rows)
            same=g.audit([(u,x,y) for u,x,y in rows if max(x,y)<=12],cap=16)
            p=d['tests']['pair_screen']
            q=same['tests']['pair']
            for key in ('false_rejection','stored_orientation_p'):
                self.assertEqual(p[key],q[key])
            self.assertLessEqual(p['false_rejection'],.05)
            self.assertEqual([v['detect'] for v in d['positive_control']],
                             [v['detect'] for v in same['positive_control']])

    def test_archive(self):
        with (HERE.parent/'results/protocol_rows.csv').open() as f:
            a=sorted((r['id'],int(r['live']),int(r['historic'])) for r in csv.DictReader(f))
        self.assertEqual(a,sorted(g.load_csv(HERE/'example.csv')))
        z=[y-x for u,x,y in a if x<=12]
        self.assertEqual((len(z),sum(z),sum(y-x for u,x,y in a if x<=12<y)),(162,205,203))
        self.assertEqual(sum(x<=12 and y<=12 for u,x,y in a),133)

    def test_fixed_gate(self):
        m=replay.run_masks(replay.data()['316'],17,runs=32)
        self.assertAlmostEqual(m['tests']['pair_screen']['se'],0.)
        self.assertGreater(m['tests']['answer']['se'],0.)

    def test_three_whole(self):
        records=[(0,1,2),(0,0,1),(1,2,2),(0,2,1)]
        for fn in [lambda a,b:b-a,lambda a,b:b]:
            distributions=[[fn(a,b) for s,a,b in itertools.permutations(r) if s<=1] for r in records]
            hist=Counter(map(sum,itertools.product(*distributions)))
            law=three.blocks(records,1,fn)
            self.assertEqual(hist,Counter({law[0]+j:k for j,k in enumerate(law[1]) if k}))
            c=three.critical(law)
            self.assertLessEqual(three.high(law,c),.05)
            self.assertGreater(three.high(law,c-1),.05)

    def test_three_position(self):
        for t in range(6):
            c=Counter()
            for pos in itertools.combinations(range(6),t):
                if sum(j<2 for j in pos)<=1:
                    c[sum(j>=4 for j in pos)]+=1
            self.assertEqual(three.joint.weights(t,2,1),tuple(c[i] for i in range(3)))

    def test_three_bound(self):
        for k,r in three.run().items():
            for s,z in r.items():
                if k=='cold':
                    self.assertLessEqual(z['whole'],.05)
                else:
                    for v in [z['D_whole'],z['B_whole'],z['fixed_S']['whole']]:
                        self.assertLessEqual(v,.05)
                    p=[a['power'] for a in z['positive_control']]
                    self.assertEqual(p,sorted(p))
                    self.assertAlmostEqual(p[0],z['D_whole'])


if __name__=='__main__':
    unittest.main()
