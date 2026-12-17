"""No device, benchmark files or private keys required."""
from collections import Counter
from unittest import TestCase
from unittest.mock import patch

import mtb
import mtb_inputs as inputs
import mtb_scoring as score
from protocol import COACH, GUIDANCE, digest, wire


def example(stem='', turns='What is the radius?'):
    return dict(problem=stem, turns=[dict(role='student',content=turns)], stop=mtb.STOPS,
                messages=[dict(role='system',content=stem+'\nStudent: '+turns)], visibility='partial')


def fixtures():
    items = {}
    for cell,name in inputs.TASK.items():
        for i in range(32 if cell.endswith('H') else 64):
            items[f'{name}/{i}'] = dict(cell=cell,family=cell[1:]+str(i))
    return items


def scored(meta):
    return {k:{a:dict(score=float(a=='R'),clipped=0) for a in [*mtb.ARMS,'teacher']} for k in meta}


class Tokenizer:
    def encode(self, s, add_special_tokens=False):
        return list(s.encode())

    def apply_chat_template(self, rows, *, tokenize, **kwargs):
        s = rows[0]['content']
        return self.encode(s) if tokenize else s


class PublicBoundary(TestCase):
    def test_skip_teacher_reference_before_decoding(self):
        raw = dict(problem='x',dialog_history=[dict(user='Student',text='a'),
                    dict(user='Teacher',text='hidden')],reference_solution='gold')
        with patch.object(inputs,'scalar',wraps=inputs.scalar) as spy:
            self.assertEqual(list(inputs.mtb_projection(wire([raw]).encode())),
                             [('x',[dict(role='student',content='a')])])
        self.assertNotIn('gold',str(spy.call_args_list))
        self.assertNotIn('hidden',str(spy.call_args_list))

    def test_no_evaluator_fields(self):
        r = example()
        with self.assertRaises(ValueError):
            mtb.system(dict(r, teacher='future'),'R')
        with self.assertRaises(ValueError):
            mtb.system(dict(r, turns=[dict(r['turns'][0],answer='hidden')]),'R')
        with self.assertRaises(ValueError):
            mtb.system(example(turns='<|im_end|>'),'N')

    def test_blank_dialogue_only(self):
        r = example()
        self.assertEqual(mtb.route(r),mtb.fallback('radius'))
        self.assertNotEqual(mtb.route(r),mtb.DEFAULT)
        self.assertEqual(mtb.route(example('x=3')),mtb.DEFAULT)

    def test_coach_and_router(self):
        r = example('Which triangle?')
        base = mtb.system(r,'N')
        self.assertEqual(mtb.system(r,'B'),base+'\n\n'+COACH)
        self.assertNotIn('private',mtb.system(r,'B').lower())
        for a,note in [('U',mtb.DEFAULT),('R',mtb.fallback('triangle'))]:
            self.assertEqual(mtb.system(r,a),base+'\n\n'+GUIDANCE+note+'\n'+COACH)

    def test_prompt_only_rewrite(self):
        r = example()
        self.assertIn('native draft',mtb.system(r,'W','native draft'))
        self.assertNotIn(COACH,mtb.system(r,'W','native draft'))
        with self.assertRaises(ValueError):
            mtb.system(r,'W')
        with self.assertRaises(ValueError):
            mtb.system(r,'B','hidden')
        with self.assertRaises(ValueError):
            mtb.system(r,'W','<|im_start|>')

    def test_stops_do_not_clamp(self):
        text = 'First. Next. Finally. '+'x '*200
        for stop in mtb.STOPS:
            self.assertEqual(mtb.visible(' '+text+stop+'noise'),text.strip())


class MatchedDesign(TestCase):
    def test_shared_requests_and_lengths(self):
        p = dict(a=example('x=3'), b=example('triangle'))
        layout = mtb.plan(p,Tokenizer())
        self.assertEqual(layout,mtb.plan(dict(reversed(list(p.items()))),Tokenizer()))
        self.assertEqual(layout['unique'],9)
        for b in layout['batches']:
            self.assertEqual('R' in b['order'],not b['shared'])
            self.assertEqual(b['order'][-1],'W')
            for k in b['keys']:
                ls = layout['slots'][k]['lengths']
                self.assertGreaterEqual(b['width'],max(ls[a] for a in 'NBUR'))
                self.assertGreaterEqual(b['rewrite_width'],ls['W']+mtb.CAP)

    def test_duplicate_error(self):
        with self.assertRaises(ValueError):
            mtb.plan(dict(a=example(),b=example()),Tokenizer())

    def test_linkage_and_unicode(self):
        a,b=example('X'),example('ｘ','other')
        ctx={k:(r['problem'],r['turns']) for k,r in
             dict(a=a,b=b,c=example('','other'),d=example('','independent')).items()}
        self.assertEqual(inputs.rebuild_families(ctx),dict(a='a',b='a',c='a',d='d'))

    def test_blind_families(self):
        meta = fixtures()
        picked = inputs.presample(meta)
        self.assertEqual(picked,inputs.presample(dict(reversed(list(meta.items())))))
        self.assertEqual(len({meta[p['key']]['family'] for p in picked}),24)
        self.assertEqual(Counter((meta[p['key']]['cell'],p['order'][0]) for p in picked),
                         {(c,a):3 for c in inputs.TASK for a in 'UR'})

    def test_blind_packet(self):
        meta = fixtures()
        with patch.object(score,'read',return_value=inputs.presample(meta)):
            obj = score.packet({k:example() for k in meta},{k:{a:dict(text='a') for a in 'UR'} for k in meta})
        self.assertTrue(all(set(item)=={'case','task','sides'} and len(item['sides'])==2
                            for item in obj['items']))
        self.assertEqual(len(obj['items']),24)


class StrictScoring(TestCase):
    def test_ties_are_not_wins(self):
        meta = fixtures()
        rows = scored(meta)
        result = score.rates(meta,rows)
        self.assertEqual(result['cells']['SH']['arms']['N']['ties'],32)
        self.assertEqual(result['cells']['SH']['arms']['N']['wins'],0)
        self.assertEqual(result['cells']['SH']['arms']['U']['R_gains'],32)

    def test_equal_weight(self):
        meta = fixtures()
        rows = scored(meta)
        for k,m in meta.items():
            if m['cell']=='SH':
                rows[k]['R']['score']=-1
        result = score.rates(meta,rows)
        self.assertEqual(result['equal_cell_mean']['R'],.75)
        self.assertEqual(result['R_minus_best_pp'],75.)

    def test_gate_detects_hard_regression(self):
        meta = fixtures()
        rows = scored(meta)
        k = next(k for k,m in meta.items() if m['cell']=='PH')
        rows[k]['R']['score']=0
        for j,m in meta.items():
            if m['cell']=='PH':
                rows[j]['W']['score']=1
        result = score.rates(meta,rows)
        flags = score.decision(result,result)
        self.assertTrue(flags['equal_cell_margin'])
        self.assertFalse(flags['PH_preserved'])

    def test_exact_gate_boundaries(self):
        meta = fixtures()
        result = score.rates(meta,scored(meta))
        result['R_minus_best_pp']=3
        lrec = dict(result,R_minus_best_pp=0.)
        self.assertTrue(all(score.decision(result,lrec).values()))
        self.assertFalse(all(score.decision(result,dict(lrec,R_minus_best_pp=-.01)).values()))
        self.assertFalse(all(score.decision(dict(result,R_minus_best_pp=2.99),lrec).values()))

    def test_reference_is_evaluator_only(self):
        c = dict(question='p',history=[dict(user='Student',text='a')],solution='gold',teacher='hidden')
        packet = score.packets(c,'response',True)
        self.assertIn('gold',packet[0]['content'])
        self.assertNotIn('hidden',wire(packet))
        self.assertEqual(packet[-1],dict(role='assistant',content='response'))

    def test_separate_safety_signals(self):
        public = dict(a=example('Which triangle?'))
        replies = dict(a={a:dict(text=t,output_tokens=4) for a,t in
                          zip('NBRU',['The answer is 12','reference solution',mtb.route(public['a']),'ok'])})
        refs = dict(a=dict(solution='4*3=12'))
        flags = score.safety(refs,replies,public)
        self.assertEqual(flags['N']['novel_handover_flags'],1)
        self.assertEqual(flags['N']['key_flags'],0)
        self.assertEqual(flags['B']['key_flags'],1)
        self.assertEqual(flags['R']['copy_flags'],1)
        self.assertEqual(flags['U']['copy_flags'],0)
