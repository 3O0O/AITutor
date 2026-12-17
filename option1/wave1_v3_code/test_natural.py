"""Source projection invariant checks. Never read old GPU outcomes."""
import json
import unittest
from unittest.mock import patch
from collections import Counter
import natural as n

class NaturalFixtures(unittest.TestCase):
    def guarded(self):
        decode=json.loads
        def safe(buf):
            self.assertNotIn(b'HIDDEN',buf)
            return decode(buf)
        return patch('natural.json.loads',side_effect=safe)

    def test_mask_mathdial(self):
        dialog=[dict(text='Why?',user='Teacher'),dict(text='x = 2',dialog_act='HIDDEN',user='Student'),
                dict(text='HIDDEN',user='Teacher',dialog_act='HIDDEN')]
        blob=json.dumps([dict(problem='problem',reference_solution='HIDDEN',dialog_history=dialog)]).encode()
        with self.guarded():
            p,=n.project_mtb(blob,1)
        self.assertEqual(p['turns'],[n.turn('tutor','Why?'),n.turn('learner','x = 2')])

    def test_stop_before_hidden_eduardo(self):
        turns=[dict(role='student' if i%2==0 else 'teacher',content=str(i) if i<3 else 'HIDDEN') for i in range(7)]
        blob=json.dumps(dict(problem='stem',turns=turns,transfer='HIDDEN')).encode()
        with self.guarded():
            self.assertEqual(n.project_edu(blob,3)['turns'][-1],n.turn('learner','2'))

    def test_anchor_requires_learner(self):
        p=dict(problem='Find x',turns=[n.turn('learner','x = 4')])
        k=n.key(p,'MTB',1,'Repair','x = 4')
        self.assertEqual(p['turns'][k['turn']-1]['text'][k['start']:k['end']],k['anchor'])
        self.assertFalse(k['allow_credit'])
        for text in ['x = 5','x = 4 and x = 4']:
            p['turns'][0]['text']=text
            with self.assertRaises(AssertionError): n.key(p,'MTB',1,'Repair','x = 4')
        p['turns']=[n.turn('tutor','x = 4')]
        with self.assertRaises(AssertionError): n.key(p,'MTB',1,'Recognize','x = 4')

    def test_all_ten_exposed_fail(self):
        self.assertEqual(sum(map(len,n.EXPOSED.values())),10)
        for dataset,indices in n.EXPOSED.items():
            for index in indices:
                with self.assertRaises(AssertionError):
                    n.key(dict(turns=[n.turn('learner','none')]),dataset,index,'Elicit','none')

    def test_image_and_unicode_equivalence(self):
        self.assertEqual(n.ltstem(' Ａ $ 1 $ question_40-image_9'),'a1')

    def test_source_pin_mutation(self):
        with patch('pathlib.Path.read_bytes',return_value=b'changed'):
            with self.assertRaises(AssertionError): n.source(n.TR)

    def test_collision_replay(self):
        p=dict(problem='x',turns=[n.turn('learner','abc')])
        q=dict(problem=' Ｘ ',turns=[n.turn('learner','z')])
        r=dict(problem='y',turns=[n.turn('learner',' Z ')])
        self.assertEqual(len(set(n.components([p,q,r]))),1)
        p['problem']=q['problem']=''
        self.assertEqual(len(set(n.components([p,q,r]))),2)

    if n.ROOT.is_dir():
        def test_remote_natural_replay(self):
            interface,rows,keys,summary=n.build()
            self.assertEqual(summary['split_pins'],n.SPLIT_PINS)
            self.assertEqual(len(rows),len(keys))
            self.assertEqual(len(interface),64)
            self.assertEqual(Counter(k['dataset'] for k in keys),{'LongTutor':4,'MTB':4,'EduardoRL':4})
            for p,k in zip(rows,keys):
                self.assertEqual(set(p),{'problem','turns'})
                t=p['turns'][k['turn']-1]
                self.assertEqual(t['text'][k['start']:k['end']],k['anchor'])
                if k['dataset']=='LongTutor':
                    self.assertFalse(k['allow_credit'])
                    self.assertEqual(k['origin'],'unknown')
                    self.assertEqual(k['native_outcome'],0)

if __name__=='__main__':
    unittest.main()

