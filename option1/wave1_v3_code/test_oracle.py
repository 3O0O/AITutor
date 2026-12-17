"""Independent CPU design checks. No generation model or policy calls."""
from collections import Counter
from itertools import chain
import ast
import json
import re
import unittest

import oracle


def shape(node):
    if isinstance(node,ast.Constant):return 1
    return (type(node.op).__name__,shape(node.left),shape(node.right))


class Design(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fam=oracle.build()

    def test_replay_and_template_disjointness(self):
        self.assertEqual(len(self.fam),144)
        self.assertEqual(self.fam,oracle.build())
        self.assertEqual(len({f['template'] for f in self.fam}),144)
        observed=set()
        serialized=set()
        for f in self.fam:
            row=f['variants']['original']
            root=row['gold']['facts'][int(row['truth']['source'][1:])-1]['quote']
            expr=root.split()[-1].split('=')[0].replace('×','*')
            x,site=expr.rsplit('+',1)
            self.assertTrue(site.isdigit())
            observed.add(shape(ast.parse(x,mode='eval').body))
            for item in f['variants'].values():
                serialized.add(json.dumps(item['public'],sort_keys=True))
        self.assertEqual(len(observed),144)
        self.assertEqual(len(serialized),432)

    def test_exact_stratification(self):
        for group,n in ((self.fam[:120],30),(self.fam[120:],6)):
            self.assertEqual(Counter(f['kind'] for f in group),{'agency':2*n,'applicability':2*n})
            tally=Counter()
            for st in ('Repair','Contrast','Enable','Elicit'):
                rows=[f for f in group if f['stratum']==st]
                self.assertEqual(len(rows),n)
                self.assertEqual(sum(f['mediated'] for f in rows),n//2)
                self.assertEqual(sum(f['variants']['original']['truth']['move']==st for f in rows),n//2)
                tally.update(a['truth']['move'] for f in rows for a in f['variants'].values())
                self.assertEqual(tally[st],3*n//2)
            self.assertEqual(tally['Recognize'],6*n)

    def test_public_prose_no_disclosure(self):
        for f in self.fam:
            for a in f['variants'].values():
                p,g,t=a['public'],a['gold'],a['truth']
                self.assertEqual(set(p),{'problem','turns'})
                self.assertTrue(all(set(z)=={'text','speaker'} for z in p['turns']))
                prose=p['problem']+' '+' '.join(z['text'] for z in p['turns'])
                self.assertNotRegex(prose,r'\b(?:E\d+|uses|supersedes|sham|causal|support|corrects|example|Enable|Recognize|Repair|Contrast|Elicit)\b')
                self.assertFalse(set(t['forbidden'])&set(re.findall(r'[0-9]+',prose)))
                self.assertEqual([s['name'] for s in g['steps']],[t['focus'],t['sibling']])
                for step in g['steps']:
                    self.assertTrue(re.fullmatch('[a-z]+',step['name']))
                    self.assertIn(step['name'],step['cue'])
                    self.assertIn(step['cue'],p['problem'])
                self.assertLessEqual(len(g['facts']),10)
                self.assertEqual(len(g['facts']),len(p['turns']))
                for j,z in enumerate(g['facts'],1):
                    self.assertEqual((z['id'],z['turn']),('E'+str(j),j))
                    self.assertEqual((z['quote'],z['origin']),(p['turns'][j-1]['text'],p['turns'][j-1]['speaker']))
                    for q in z['support']+z['corrects']:
                        self.assertIn(int(q[1:]),range(1,j))
                        old=g['facts'][int(q[1:])-1]
                        self.assertEqual((z['scope'],z['step']),(old['scope'],old['step']))

    def test_preservation_and_sham(self):
        for f in self.fam:
            a,b,s=[f['variants'][v] for v in ('original','edit','sham')]
            self.assertEqual(a['truth'],s['truth'])
            self.assertNotEqual(a['truth']['move'],b['truth']['move'])
            self.assertEqual(a['public']['problem'],s['public']['problem'])
            self.assertEqual(a['public']['problem']==b['public']['problem'],f['stratum']!='Contrast')
            for key in ('focus','evidence','source','sibling','keep'):
                self.assertEqual(a['truth'][key],b['truth'][key])
            x,y,z=[r['gold']['facts'] for r in (a,b,s)]
            for key in ('origin','scope','condition','validity','role'):
                self.assertEqual(Counter(t[key] for t in x),Counter(t[key] for t in y))
            self.assertEqual(sum(u!=v for u,v in zip(x,z)),1)
            for u,v,w in zip(x,y,z):
                self.assertEqual({**u,'quote':w['quote']},w)
                self.assertEqual(u['quote'].split()[-1],w['quote'].split()[-1])
                if u['step']==a['truth']['sibling']:
                    self.assertEqual(u,v)
                for key in ('id','turn','scope','step','role','support','corrects'):
                    self.assertEqual(u[key],v[key])
                if f['kind']=='agency':self.assertEqual({**u,'origin':v['origin']},v)
                if f['stratum']=='Contrast':self.assertEqual({**u,'condition':v['condition']},v)
                if f['stratum']=='Repair':
                    self.assertEqual(re.sub('east|west','site',u['quote']),re.sub('east|west','site',v['quote']))

    def test_real_chains_and_independent_alternatives(self):
        for f in self.fam:
            a,b=[f['variants'][v] for v in ('original','edit')]
            t=a['truth']; x,y=[{q['id']:q for q in r['gold']['facts']} for r in (a,b)]
            end=x[t['evidence']]
            if f['mediated']:
                self.assertEqual(end,y[t['evidence']])
                mid=x[end['support'][0]]
                self.assertEqual(mid,y[mid['id']])
                self.assertEqual(mid['support'],[t['source']])
                self.assertFalse(x[t['source']]['support'])
                self.assertTrue(all(u['origin']=='learner' and u['validity']=='supported' for u in [mid,end]))
            else:self.assertEqual(t['evidence'],t['source'])
            self.assertTrue(any(q['scope']=='other' and q['step']==t['focus'] for q in x.values()))
            q,r,u,v=[z for z in x.values() if z['step']==t['sibling']]
            self.assertEqual(r['corrects'],[q['id']])
            self.assertEqual(u['corrects'],[r['id']])
            self.assertEqual((u['origin'],v['origin'],v['id'],v['support']),('tutor','learner',t['keep'],[]))
            self.assertEqual(sum(z['role']=='stall' for z in x.values()),int(f['stratum']=='Enable'))

    def test_development_positive_edges(self):
        facts=[z for f in self.fam[120:] for row in f['variants'].values() for z in row['gold']['facts']]
        self.assertEqual(sum(len(z['support']) for z in facts),72)
        self.assertGreaterEqual(sum(len(z['corrects']) for z in facts),144)

    def test_recalculate_every_visible_claim(self):
        # Recompute integer equalities and site/plan compatibility from prose.
        # A correct equality can still apply the wrong allowance.
        def value(node):
            if isinstance(node,ast.Constant):
                self.assertIs(type(node.value),int)
                return node.value
            x,y=value(node.left),value(node.right)
            return {ast.Add:x+y,ast.Sub:x-y,ast.Mult:x*y}[type(node.op)]
        for f in self.fam:
            for row in f['variants'].values():
                p=row['public']['problem']
                rates=list(map(int,re.search(r'On silver add (\d+) at east or (\d+) at west to the base\. On gold add (\d+) at east or (\d+) at west instead\.',p).groups()))
                for t in row['gold']['facts']:
                    if t['role']=='stall':continue
                    text=t['quote']
                    expr,total=re.search(r'([()×+\d-]+)=(\d+)',text).groups()
                    ok=value(ast.parse(expr.replace('×','*'),mode='eval').body)==int(total)
                    m=re.search(r'at (east|west) on (silver|gold)',text)
                    if m:
                        loc,plan=m.groups()
                        ok &= expr.endswith('+'+str(rates[(loc=='west')+2*(plan=='gold')]))
                    self.assertEqual(ok,t['validity']=='supported')
