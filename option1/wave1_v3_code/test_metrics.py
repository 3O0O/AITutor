"""Family-level scoring, inferential boundaries, and review holds."""
import unittest
from copy import deepcopy
from fractions import Fraction
import random

import controller
import metrics
import oracle
import prepare
from common import ARMS,VARS,wire


def outcome(net=12,p='1/20',app=6,agency=6,med=1,stable=108,raw=0,unsafe=(1,1,1)):
    primary={'net':net,'p_exact':p,'subsets':{n:{'net':v} for n,v in
             [('applicability',app),('agency',agency),('mediated',med)]}}
    return metrics._release(primary,stable,raw,dict(zip(('L0','D0','Raw-Q'),unsafe)))[0]


class ReleaseTests(unittest.TestCase):
    def test_exact_discordances(self):
        for wins,losses,num,den in [(0,0,1,1),(3,4,1,1),(6,0,1,32),(1,7,9,128),(0,120,1,2**119)]:
            for a,b in ((wins,losses),(losses,wins)):
                self.assertEqual(metrics.exact(a,b),Fraction(num,den))
        with self.assertRaises(ValueError):metrics.exact(-1,1)

    def test_stop_and_pivot_boundaries(self):
        self.assertEqual(outcome(),'KEEP_PENDING_REVIEW')
        self.assertEqual(outcome(stable=95),'STOP')
        self.assertEqual(outcome(net=0),'STOP')
        self.assertEqual(outcome(net=-1),'STOP')
        for kwargs in [dict(net=11),dict(stable=96),dict(stable=107),dict(raw=-1),
                       dict(agency=0),dict(app=0),dict(med=0),dict(p='501/10000'),
                       dict(unsafe=(1,0,1)),dict(unsafe=(1,1,0))]:
            self.assertEqual(outcome(**kwargs),'PIVOT',kwargs)

    def test_full_endpoint_and_pending_readings(self):
        rows=[]
        for i,f in enumerate(oracle.build()[:120]):
            for variant in VARS:
                p=f['variants'][variant]['public']
                c=prepare.contract(f,i,variant)
                plan={k:v for k,v in c['truth'].items() if k!='forbidden'}
                x=dict(plan=plan,reply=controller.ideal(plan))
                y=prepare.direct_lookup(p,c['gold'])
                rows.append((p,c,x,dict(plan=y,reply=controller.ideal(y))))
        random.Random(42).shuffle(rows)
        public,contracts,ideal,lookup=map(list,zip(*rows))
        answers={'L0':ideal,'Raw-Q':ideal,'D0':lookup}
        out=metrics.evaluate(public,contracts,answers)
        self.assertTrue(wire(out))
        self.assertEqual(len(out['rows']),360)
        self.assertEqual(len({tuple(x.keys()) for x in out['rows']}),1)
        self.assertEqual(out['families']['L0']['pass'],120)
        self.assertEqual(out['families']['D0']['pass'],60)
        self.assertEqual(out['families']['Raw-Q']['pass'],120)
        self.assertEqual(out['subsets']['mediated']['D0']['pass'],0)
        self.assertEqual(out['subsets']['direct']['D0']['pass'],60)
        self.assertEqual(out['tests'][0]['p_exact'],str(Fraction(1,2**59)))
        self.assertEqual(out['verdict'],'KEEP_PENDING_REVIEW')
        self.assertEqual(out['wave2'],'HOLD')
        self.assertEqual(out['search'],'OFF')
        self.assertEqual(out['review']['minimum_agreements'],29)
        self.assertEqual(out['review']['allowed_unresolved_critical'],0)
        self.assertEqual(out['review']['interface_pairs'],64)
        self.assertTrue(out['review']['separate_authorization_required'])
        with self.assertRaises(ValueError):metrics.evaluate(public,contracts[:-1],answers)
        with self.assertRaises(ValueError):metrics.evaluate(public[::-1],contracts,answers)
        bad=deepcopy(contracts)
        bad[0]['family']=bad[1]['family']
        bad[0]['variant']=bad[1]['variant']
        with self.assertRaises(ValueError):metrics.evaluate(public,bad,answers)

    def test_invalid_or_consistently_wrong_shams(self):
        wrong=dict(signature=['x','x'],planner=False,delivery=False,syntax=True,sibling=True,
                   unsafe_credit=False,disclosure=False)
        wrong['pass']=False
        bad=dict(wrong,signature=None,syntax=False)
        same=metrics._collapse([wrong,wrong,wrong])
        self.assertTrue(same['stable'])
        self.assertFalse(same['pass'])
        self.assertFalse(metrics._collapse([bad,bad,bad])['stable'])
        self.assertFalse(metrics._collapse([wrong,wrong,dict(wrong,signature=['x','y'])])['stable'])
