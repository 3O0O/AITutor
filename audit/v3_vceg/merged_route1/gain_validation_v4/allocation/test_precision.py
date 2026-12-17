import sys,unittest
from pathlib import Path
from itertools import product,combinations
from fractions import Fraction as F
sys.path.insert(0,str(Path(__file__).resolve().parent))
import precision as p


class Test(unittest.TestCase):
    def test_bad(self):
        for x,y,n in [(1,1,1),(0,2,3),(-1,0,4),(2,7,4),(True,2,4)]:
            with self.assertRaises(ValueError):
                p.contributions(x,y,n)

    def test_without_replacement(self):
        n=4
        for x,y in product(range(5),repeat=2):
            h,b,u,v=p.contributions(x,y,n)
            target=F(x+y,2*n)
            a=[1]*x+[0]*(n-x)
            d=[1]*y+[0]*(n-y)
            def mse(values):
                return sum((F(k,n)-target)**2 for k in values)/len(values)
            self.assertEqual(mse([x,y]),h)
            self.assertEqual(mse([sum(v+w) for v in combinations(a,2) for w in combinations(d,2)]),b/(2*(n-1)))
            self.assertEqual(mse([sum(v) for v in combinations(a+d,n)]),(b+h)/(2*n-1))

    def test_with_replacement(self):
        for x,y in product(range(3),repeat=2):
            h,b,u,v=p.contributions(x,y,2)
            target=F(x+y,4)
            a,d=[[1]*k+[0]*(2-k) for k in (x,y)]
            def risk(v):return sum((F(sum(z),2)-target)**2 for z in v)/len(v)
            self.assertEqual(risk(list(product(a,d))),b/2)
            self.assertEqual(risk(list(product(a,a))+list(product(d,d))),h+b/2)

    def test_threshold(self):
        for u,v in [(F(1,8),F(1,80)),(F(2,15),F(0))]:
            rows=p.model(u,v)['comparison']
            for row in rows:
                c=row['break_even_cost']
                t=v*row['between_fraction']
                self.assertAlmostEqual((c+16)*(t+u/16),(c+8)*(t+u/8))

    def test_base(self):
        r=p.produce()['N_TR']
        self.assertAlmostEqual(r['without_replacement']['one16_mse']*336*1024,4461)
        self.assertLess(r['without_replacement']['two8_mse'],r['posthoc_pool']['mse'])


if __name__=='__main__':unittest.main()
