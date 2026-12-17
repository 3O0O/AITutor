"""CPU-only frozen input and contamination checks."""
from collections import Counter
import json
import os
import random
import unittest
from unittest.mock import patch

import splits as sp


class SplitChecks(unittest.TestCase):
    def test_last_turn_reference_and_unrelated_fields_never_decoded(self):
        records = [dict(problem='test "dialog_history": [{}] !', reference_solution='HIDDEN',
                        dialog_history=[dict(text='numeral: [1,2] \\', user='Teacher', hidden='HIDDEN'),
                                        dict(text='1',user='Student'), dict(text='HIDDEN',user='Teacher')])]
        seen = []
        load = json.loads
        def guard(buf):
            self.assertNotIn(b'HIDDEN', buf)
            seen.append(buf)
            return load(buf)
        with patch('splits.json.loads',side_effect=guard):
            row, = sp.mtb_projection(json.dumps(records).encode())
        self.assertEqual(len(seen),5)
        self.assertEqual(row[0],records[0]['problem'])
        self.assertEqual(row[1][-1],{'role':'student','content':'1'})

    def test_edu_no_future_or_variant_fields_decoded(self):
        turns = [dict(role='teacher' if i%2 else 'student',content=str(i) if i<3 else 'HIDDEN')
                 for i in range(6)]
        source = dict(source_index=17,source_sha256='x',calls=['HIDDEN'],transfer_problem='HIDDEN',
                      problem='current only',turns=turns)
        wire = '\n'.join(map(json.dumps,[source,dict(source_index=18,problem='HIDDEN')])).encode()
        load = json.loads
        def guard(buf):
            self.assertNotIn(b'HIDDEN',buf)
            return load(buf)
        with patch('splits.json.loads',side_effect=guard):
            self.assertEqual(list(sp.tr_projection(wire,{17:2})),[(17,'x','current only',turns[:3])])

    def test_hard_first_selection(self):
        hard = {'h%02d'%i:[i] for i in range(40)}
        regular = {'r%03d'%i:[i,i+400] for i in range(316)}
        regular['h00'] = [2000]
        draws = sp.allocate({'SH':hard,'S':regular})
        random.Random(100).shuffle(draws)
        self.assertEqual(len({r[2] for r in draws}),112)
        self.assertEqual(Counter((p,c) for p,c,f,i in draws),
                         {('interface','SH'):8,('interface','S'):8,('natural','SH'):32,('natural','S'):64})
        self.assertIn(('natural','SH','h00',0),draws)
        self.assertFalse(any(f in hard for p,c,f,i in draws if c=='S'))

    def test_family_links_transitive_not_blank(self):
        def h(t):
            return [dict(role='student',content=t)]
        ctx = {'a':(' Ａ b ',h('z')), 'b':('a B',h('y')), 'c':('',h(' Y ')), 'd':('',h('u'))}
        self.assertEqual(sp.rebuild_families(ctx),{'a':'a','b':'a','c':'a','d':'d'})

    def test_cross_panel_overlap_veto(self):
        one = ('a','A','hello',[dict(role='student',content='10')])
        for i in range(4):
            two = ['b','B',' world ',[dict(role='student',content='yes')]]
            two[i] = one[i]
            with self.assertRaises(AssertionError):
                sp.check_panels({'natural':[one],'stage0':[two]})

    def test_suffix_warning_is_not_a_selection_filter(self):
        def history(arg):
            return [dict(role='student',content=arg),dict(role='teacher',content='Ready now?'),
                    dict(role='student',content='Yes')]
        stats = sp.check_panels({'stage0':[('a','A','',history('1'))], 'interface':[('b','B','',history('2'))]})
        self.assertTrue(stats['suffix_warnings'][0]['last_two_equal'])

    def test_visibility(self):
        for t,s,label in [('100*10=?','200?','sufficient'),('Did you see the question on the whiteboard?','16','missing'),
                          ('Do you need any hints to solve this one?','142','missing'),
                          ('Have you added the 3 spoons?','yes','partial')]:
            self.assertEqual(sp.visibility('',[dict(role='teacher',content=t),dict(role='student',content=s)]),label)

    def test_reject_hash_mutation(self):
        with self.assertRaises(AssertionError):
            sp.independent_replay({k:[] for k in sp.PINS})

    if os. environ.get('WAVE1') == str(sp.RUN):
        def test_replay_persisted_assignments(self):
            saved = {k:json.loads((sp.RUN/k).read_text()) for k in sp.PINS}
            summary = json.loads((sp.RUN/'summary/splits.json').read_text())
            self.assertEqual(summary['file_sha256'],{k:sp.sha((sp.RUN/k).read_bytes()) for k in saved})
            self.assertEqual(sp.independent_replay(saved),summary['replay'])
            self.assertEqual(sp.prepare()[0],saved)


if __name__ == '__main__':
    unittest.main()
