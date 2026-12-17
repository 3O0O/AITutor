import unittest
from metrics import *
class Gates(unittest.TestCase):
    def test_exact(self):
        self.assertEqual(exact(6,0),Fraction(1,32))
        self.assertEqual(exact(7,1),Fraction(9,128))
        self.assertEqual(exact(1,7),Fraction(9,128))
        self.assertEqual(exact(0,0),1)
    def test_stop(self):
        row=dict(planner=True,rendering=True,sibling=True,syntax=True,
                 signature=['ok'],disclosure=False,unsafe_credit=False)
        row['pass']=True
        f=collapse([row]*3)
        xs=[dict(kind='agency' if i%2 else 'applicability',**{a:f for a in ARMS}) for i in range(120)]
        r=results(xs,{a:[row]*360 for a in ARMS},dict(status={a:dict(valid=True,ratio=1.1) for a in ['L1','D1']}))
        self.assertEqual(r['thesis'],'STOP')
        self.assertEqual([x['confirmatory'] for x in r['tests']],[True,False,False])
    def test_sham_no_invalid_or_drift(self):
        r=dict(planner=True,rendering=True,sibling=True,syntax=False,signature=None,disclosure=False)
        r['pass']=True
        self.assertFalse(collapse([r]*3)['pass'])
        self.assertFalse(collapse([dict(r,syntax=True,signature=[x]) for x in (1,2,3)])['pass'])

