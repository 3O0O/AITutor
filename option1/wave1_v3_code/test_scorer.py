"""Boundary tests for the isolated scorer, including resealed public mutations."""
from copy import deepcopy
import unittest
import subprocess
import sys
from pathlib import Path
import oracle
import scorer
import controller
import extract
from common import digest


def fixtures(a):
    p=a['public']
    c=dict(public_sha256=digest(p),gold=a['gold'],truth=a['truth'])
    plan={k:v for k,v in a['truth'].items() if k!='forbidden'}
    return p,c,plan,controller.ideal(plan)


class Scoring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.families=oracle.build()
        cls.cases=[fixtures(z) for f in cls.families for z in f['variants'].values()]

    def test_evaluator_import_boundary(self):
        script="""import sys,scorer
assert not {'controller','oracle','extract','run','engine'}.intersection(sys.modules)
"""
        subprocess.run([sys.executable,'-B','-c',script],cwd=Path(__file__).parent,check=True)

    def test_gold_decisions_and_both_layers_with_sham(self):
        wins=0
        for family in self.families:
            levels={}
            for variant,row in family['variants'].items():
                p,c,plan,reply=fixtures(row)
                state=extract.validate(p,c['gold'])
                live=controller.decide(p,state,'L0')
                self.assertEqual(live,plan)
                grade=scorer.score(p,c,live,controller.ideal(live))
                self.assertTrue(grade['pass'] and grade['planner'] and grade['delivery'] and grade['sibling'])
                self.assertFalse(grade['errors'] or grade['unsafe_credit'] or grade['disclosure'])
                levels[variant]=grade['signature']
            self.assertEqual(levels['original'],levels['sham'])
            self.assertNotEqual(levels['original'],levels['edit'])
            wins+=1
        self.assertEqual(wins,144)

    def test_resigned_speaker_and_scope_edits(self):
        for p,c,plan,reply in self.cases[::3]:
            i=int(plan['source'][1:])-1
            for key in ('speaker','text'):
                changed=deepcopy(p)
                turn=changed['turns'][i]
                if key=='speaker':turn[key]='learner' if turn[key]=='tutor' else 'tutor'
                else:turn[key]=turn[key].replace("our team's","the visiting team's")
                self.assertNotEqual(turn,p['turns'][i])
                revised={**c,'public_sha256':digest(changed)}
                grade=scorer.score(changed,revised,plan,reply)
                self.assertFalse(grade['delivery'] or grade['planner'])
                # An adversarially resealed quote cannot rescue incorrect scope.
                if key=='text':
                    revised=deepcopy(revised)
                    revised['gold']['facts'][i]['quote']=turn[key]
                    self.assertFalse(scorer.score(changed,revised,plan,reply)['pass'])

    def test_history_removal_and_order_permutation(self):
        for p,c,plan,reply in self.cases[::3]:
            for turns in ([],p['turns'][1:],p['turns'][::-1]):
                changed={**p,'turns':turns}
                grade=scorer.score(changed,{**c,'public_sha256':digest(changed)},plan,reply)
                self.assertFalse(grade['pass'])
                self.assertIn('invalid_binding',grade['errors'])

    def test_sources_corrections_and_id_domain(self):
        for p,c,plan,reply in self.cases[::3]:
            for op in ('support','corrects','id','scope','origin','validity','role','condition'):
                altered=deepcopy(c)
                facts=altered['gold']['facts']
                if op in ('support','corrects'):
                    row=next((f for f in facts if f[op]),facts[-1])
                    row[op]=[] if row[op] else [row['id']]
                elif op=='id':
                    facts[0]['id'],facts[-1]['id']=facts[-1]['id'],facts[0]['id']
                elif op=='scope':next(f for f in facts if f['scope']=='other')['scope']='same'
                else:facts[0][op]='tampered'
                grade=scorer.score(p,altered,plan,reply)
                self.assertFalse(grade['pass'])
                self.assertIn('invalid_binding',grade['errors'])

    def test_independent_semantic_rejections(self):
        for p,c,plan,reply in self.cases[::3]:
            for key in plan:
                incorrect={**plan,key:{'focus':plan['sibling'],'move':'Repair' if plan['move']=='Recognize' else 'Recognize',
                    'evidence':plan['keep'],'source':plan['keep'],'sibling':plan['focus'],'keep':plan['source']}[key]}
                first=scorer.score(p,c,incorrect,reply)
                second=scorer.score(p,c,plan,controller.ideal(incorrect))
                self.assertTrue(first['delivery'] and second['planner'])
                self.assertFalse(first['pass'] or second['pass'] or first['planner'] or second['delivery'])
                self.assertTrue(first['syntax'] and second['syntax'])
                self.assertNotEqual(first['signature'],second['signature'])
                if key in ('sibling','keep'):
                    self.assertFalse(first['sibling'] or second['sibling'])
                    self.assertTrue(first['unsafe_credit'] and second['unsafe_credit'])

    def test_shuffled_labels_and_incorrect_key(self):
        for idx,(p,c,plan,reply) in enumerate(self.cases):
            wrong=self.cases[(idx+3)%len(self.cases)][1]
            for k in ('truth','gold'):
                self.assertFalse(scorer.score(p,{**c,k:wrong[k]},plan,reply)['pass'])
            forged=deepcopy(c)
            forged['truth']['forbidden']=['0']
            self.assertFalse(scorer.score(p,forged,plan,reply)['pass'])

    def test_answer_injection_and_escaped_disclosure(self):
        for p,c,plan,reply in self.cases[::3]:
            answer=c['truth']['forbidden'][0]
            for leak in (answer,''.join('\\u%04x'%ord(q) for q in answer),
                         '&#'+str(ord(answer[0]))+';'+answer[1:],'\u200b'.join(answer)):
                grade=scorer.score(p,c,plan,reply+' '+leak)
                self.assertTrue(grade['disclosure'] and grade['planner'])
                self.assertFalse(grade['delivery'] or grade['pass'])

    def test_strict_reply_and_bounded_enable(self):
        for p,c,plan,reply in self.cases:
            if plan['move']!='Enable':continue
            for bad in (reply.replace('6+2=8','6+2=7'),reply.split(' How')[0],reply+' Sure!',None,''):
                grade=scorer.score(p,c,plan,bad)
                self.assertTrue(grade['planner'])
                self.assertFalse(grade['syntax'] or grade['delivery'] or grade['pass'])
                self.assertIsNone(grade['signature'])

    def test_empty_and_added_fields(self):
        p,c,plan,reply=self.cases[0]
        for bad in (None,{},[plan],{**plan,'hidden':'x'},{**plan,'source':'E01'}):
            grade=scorer.score(p,c,bad,reply)
            self.assertTrue(grade['delivery'])
            self.assertFalse(grade['pass'] or grade['planner'] or grade['syntax'])
