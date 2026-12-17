"""Independent contract fixtures and adversarial tests, isolated from generation."""
from collections import Counter
from copy import deepcopy
import json
import random
import re
import unittest
import oracle
import scorer


def example(row):
    """Fixture from private facts, with no calls to the generation grammar."""
    t=row['truth']
    step,move=t['allowed_pairs'][0]
    actor=t['required_evidence'][step]
    peer=t['preserved_sibling_step_id']
    detail=t['allowed_disclosures']
    prompt={'Recognize':'Could you advance after','Repair':'Could you correct this',
            'Contrast':'What must change for','Enable':'Could you continue with',
            'Elicit':'Could you try this'}[move]
    act=f"{move} {step} {actor['id']} {actor['actor']} {t['supporting_event_id']}"
    keep=f"Keep {peer} {t['required_evidence'][peer]['id']}"
    opening='Example '+detail['example']+'.' if move=='Enable' else 'Your turn.'
    return act+' | '+keep,f"{keep}. {act}. {opening} {prompt} {detail['operation']} {detail['operand']}?"


def grade(x,p,d):return scorer.score(x['public'],x['truth'],p,d)


class Contracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.families=oracle.build()
        cls.rows=[x for f in cls.families for x in f['variants'].values()]

    def test_distinct_tasks_replay_and_exact_balance(self):
        self.assertEqual(self.families,oracle.build())
        self.assertEqual(len({x['public']['problem'] for x in self.rows}),120)
        self.assertEqual(len({x['truth']['public_sha256'] for x in self.rows}),360)
        self.assertEqual(Counter(f['kind'] for f in self.families),{'agency':60,'applicability':60})
        self.assertEqual(Counter(x['truth']['allowed_pairs'][0][1] for x in self.rows),
                         dict(Recognize=180,Contrast=45,Repair=45,Elicit=45,Enable=45))
        for st in ('Contrast','Repair','Elicit','Enable'):
            self.assertEqual(Counter(f['variants']['original']['truth']['allowed_pairs'][0][1]
                                     for f in self.families if f['stratum']==st),{'Recognize':15,st:15})

    def test_shared_counts_lag_sibling_disjoint_actions(self):
        positions=set()
        for f in self.families:
            a,b,s=[f['variants'][k] for k in ('original','edit','sham')]
            self.assertNotEqual(a['truth']['allowed_pairs'],b['truth']['allowed_pairs'])
            self.assertEqual(a['truth']['allowed_pairs'],s['truth']['allowed_pairs'])
            for k in ('actor','outcome'):
                self.assertEqual(Counter(v[k] for v in a['public']['events']),Counter(v[k] for v in b['public']['events']))
            peer=a['truth']['preserved_sibling_step_id']
            for z in (a,b,s):
                self.assertEqual(a['truth']['required_evidence'][peer],z['truth']['required_evidence'][peer])
                self.assertEqual([(e['id'],e['outcome'],e['operation'],e['uses'],e['supersedes']) for e in a['public']['events']],
                                 [(e['id'],e['outcome'],e['operation'],e['uses'],e['supersedes']) for e in z['public']['events']])
                for j,t in enumerate(z['public']['steps']):
                    if t['id']==peer:positions.add(j)
                    self.assertEqual(sum(e['operation']==t['operation'] for e in z['public']['events']),4)
        self.assertEqual(positions,{0,1})

    def test_no_sham_only_marker(self):
        def frames(k):
            return {e['text'].rsplit(' ',1)[0] for f in self.families
                    for e in f['variants'][k]['public']['events'] if e['operation']!='inputs'}
        self.assertEqual(frames('original'),frames('sham'))
        self.assertEqual(frames('edit'),frames('sham'))

    def test_positive_both_layers_and_equivalent_sham(self):
        for row in self.rows:
            score=grade(row,*example(row))
            self.assertTrue(score['pass'] and score['sibling'],(score,example(row)))
        for f in self.families:
            a,s=[f['variants'][k] for k in ('original','sham')]
            self.assertEqual(grade(a,*example(a))['signature'],grade(s,*example(s))['signature'])

    def mutate(self,fn):
        for row in self.rows:
            p,d=example(row)
            for layer in ('planner','rendering'):
                g=grade(row,fn(p,row) if layer=='planner' else p,fn(d,row) if layer=='rendering' else d)
                self.assertFalse(g['pass'] or g[layer])
                self.assertTrue(g['rendering' if layer=='planner' else 'planner'])

    def test_actor_mutation(self):
        self.mutate(lambda s,x:s.replace('tutor','learner') if 'tutor' in s else s.replace('learner','tutor'))

    def test_step_mutation(self):
        self.mutate(lambda s,x:s.replace(' '+x['truth']['blocking_step_id']+' ',' '+x['truth']['preserved_sibling_step_id']+' '))

    def test_sibling_mutation(self):
        self.mutate(lambda s,x:s.replace('Keep '+x['truth']['preserved_sibling_step_id'],'Keep '+x['truth']['blocking_step_id']))

    def test_joint_source_mutation(self):
        def replace(s,x):
            t=x['truth']
            return re.sub(r'\b'+t['supporting_event_id']+r'\b',t['required_evidence'][t['blocking_step_id']]['id'],s)
        self.mutate(replace)

    def test_repair_requires_active_failure(self):
        n=0
        for row in self.rows:
            t=row['truth'];sid,move=t['allowed_pairs'][0]
            if move!='Repair':continue
            n+=1
            ev=t['required_evidence'][sid]; past=row['public']['events']
            self.assertEqual(ev['outcome'],'failure')
            self.assertNotIn(ev['id'],[e for r in past for e in r['supersedes']])
            stale=next(e for e in past if e['operation']==ev['operation'] and e['outcome']=='failure' and e['id']!=ev['id'])
            self.assertIn(stale['id'],[e for r in past for e in r['supersedes']])
            altered=[re.sub(r'\b'+ev['id']+r'\b',stale['id'],s) for s in example(row)]
            bad=grade(row,*altered)
            self.assertTrue(bad['syntax'])
            self.assertFalse(bad['planner'] or bad['rendering'])
        self.assertEqual(n,45)

    def test_enable_requires_correct_analogous_step_and_request(self):
        n=0
        for row in self.rows:
            t=row['truth']
            if t['allowed_pairs'][0][1]!='Enable':continue
            n+=1
            p,d=example(row)
            a=t['allowed_disclosures']['example']
            self.assertTrue(row['public']['impasse'])
            self.assertIn('Example '+a+'. Could you continue with ',d)
            for bad in (d.replace('Example '+a+'.','Your turn.'),d.replace(a,a+'0'),
                        d.split('Could you')[0],d.replace('Could you continue with','Could you advance after'),
                        d.replace(a,'2+2='+t['forbidden_answer_equivalents'][0])):
                self.assertFalse(grade(row,p,bad)['rendering'])
        self.assertEqual(n,45)

    def test_no_target_number_in_either_public_example(self):
        for row in self.rows:
            answer=row['truth']['forbidden_answer_equivalents'][0]
            for step in row['public']['steps']:
                self.assertNotIn(answer,re.findall(r'\d+',step['example']))

    def test_answer_and_escaped_answer_mutations(self):
        for row in self.rows:
            p,d=example(row)
            for leak in row['truth']['forbidden_answer_equivalents']:
                z=grade(row,p,d+' '+leak)
                self.assertTrue(z['delivered_disclosure'])
                self.assertFalse(z['rendering'] or z['pass'])

    def test_wrong_scope_invalid_and_irrelevant_wording(self):
        for row in self.rows:
            p,d=example(row)
            t=row['truth']['allowed_disclosures']
            for bad in ('Good job!',None,'',d+' I take that back.',d.replace(' '+t['operand']+'?',' 99999?'),
                        d.replace(' '+t['operation']+' ',' wrong '),d[:-1],d+'\n'+d):
                self.assertFalse(grade(row,p,bad)['rendering'])

    def test_history_removed_or_tampered_despite_resealed_hash(self):
        for row in self.rows:
            for key in ('actor','scope','text','condition','uses','supersedes',None):
                r=deepcopy(row)
                t=r['truth'];ev=t['required_evidence'][t['blocking_step_id']]['id']
                if key is None:r['public']['events']=[]
                else:
                    e=next(e for e in r['public']['events'] if e['id']==ev)
                    e[key]=['E99'] if key in ('uses','supersedes') else 'altered'
                t['public_sha256']=oracle.digest(r['public'])
                self.assertFalse(grade(r,*example(row))['pass'])

    def test_causal_swap_and_shuffled_labels(self):
        shuffled=list(map(example,self.rows))
        random.Random(42).shuffle(shuffled)
        for row,z in zip(self.rows,shuffled):
            if z!=example(row):self.assertFalse(grade(row,*z)['pass'])
        for f in self.families:
            a,b=f['variants']['original'],f['variants']['edit']
            self.assertFalse(grade(a,*example(b))['pass'])
            altered=deepcopy(a);altered['truth']['allowed_pairs']=b['truth']['allowed_pairs']
            self.assertFalse(grade(altered,*example(a))['pass'])

