"""Read-only data, conditional tail, and integrity audits for the packaged demo."""
import collections
import json
import re
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from build import TARGET,render,prepare,replay

class Interactive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html=TARGET.read_text(encoding='utf-8')
        cls.payload=json.loads(re.search(r'<script id="payload" type="application/json">([^<]+)</script>',cls.html)[1])

    def test_rebuilt_exact_document(self):
        self.assertEqual(render(prepare()),TARGET.read_bytes())

    def test_network_free(self):
        self.assertNotRegex(self.html,r'\b(?:fetch|XMLHttpRequest|WebSocket)\b|https?://|\b(?:src|href)\s*=|@import')
        self.assertIn("default-src 'none'",self.html)
        ids=re.findall(r'\bid="([a-zA-Z]+)"',self.html)
        self.assertEqual(len(ids),len(set(ids)))
        self.assertTrue(set(re.findall(r'(?:el|text)\("([A-Za-z]+)"',self.html)).issubset(ids))

    def test_68_cohorts(self):
        data=replay.data()
        for k,m in [('N_TR',336),('N_C',240)]:
            entry=self.payload[k]
            self.assertEqual(collections.Counter((x,y) for _,x,y in data[k]),{(x,y):c for x,y,c in entry['grid']})
            self.assertEqual(len(entry['states']),2)
            for rev,tab in enumerate(entry['states']):
                self.assertEqual(len(tab),17)
                for cap,r in enumerate(tab):
                    rows=[(y,x) if rev else (x,y) for _,x,y in data[k]]
                    valid=[(x,y) for x,y in rows if x<=cap]
                    self.assertEqual(r['n'],len(valid))
                    self.assertEqual(r['x'],sum(x for x,y in valid))
                    self.assertEqual(r['y'],sum(y for x,y in valid))
                    self.assertEqual(sum(r['counts']),m)
                    self.assertEqual(sum(r['counts'][:3]),len(valid))
                    self.assertEqual(r['counts'][0],sum(y>cap for x,y in valid))
                    self.assertEqual(r['counts'][1],sum(y<=cap and x!=y for x,y in valid))
                    self.assertEqual(r['fixed'],sum(y-x for x,y in valid if y>cap))
                    self.assertEqual(r['rest'],r['y']-r['x']-r['fixed'])
                    self.assertLessEqual(r['tests'][3][0],.05)
                    self.assertEqual(r['rest'],-entry['states'][1-rev][cap]['rest'])

    def test_conditional_probability_independent_difference_dp(self):
        for panel in self.payload.values():
            for rev,tab in enumerate(panel['states']):
                for cap,r in enumerate(tab):
                    ways=collections.Counter({0:1})
                    for a,b,c in panel['grid']:
                        if max(a,b)>cap or a==b:continue
                        for _ in range(c):
                            extra=collections.Counter()
                            for x,n in ways.items():
                                extra[x+a-b]+=n
                                extra[x+b-a]+=n
                            ways=extra
                    total=sum(ways.values())
                    p=sum(n for x,n in ways.items() if x>=r['rest'])/total
                    left=0
                    for x,n in sorted(ways.items(),reverse=True):
                        if 20*(left+n)>total:break
                        left+=n
                    self.assertEqual(left/total,r['tests'][3][0])
                    self.assertEqual(p,r['tests'][3][1])

    def test_extremes_and_default(self):
        r=self.payload['N_TR']['states'][0][12]
        self.assertEqual((r['n'],r['y']-r['x'],r['fixed'],r['rest']),(162,205,203,2))
        self.assertEqual(r['counts'],[29,82,51,174])
        self.assertAlmostEqual(r['tests'][3][1],0.4891618256141594)
        self.assertEqual([round(100*t[0],3) for t in r['tests']],[100.,99.965,99.901,4.751])
        self.assertLess(r['tests'][0][0],1)
        self.assertFalse(r['tests'][0][2])
        for panel in self.payload.values():
            for states in panel['states']:
                self.assertEqual(states[0]['tests'][3],[0.,1.,False])
                self.assertEqual(states[16]['fixed'],0)
                self.assertEqual(states[16]['tests'][0],states[16]['tests'][1])
                self.assertEqual(states[16]['tests'][2],states[16]['tests'][3])

if __name__=='__main__':
    unittest.main()
