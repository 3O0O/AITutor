"""Order 6 controls. Only constructed or previously quarantined public stems."""
import copy
import json

import pytest

from .fixtures.controlled_replay import historical_controlled

from . import port
from .english_edit import _guards, native
from .replay_mtb import fixtures, StubTokenizer
from .semantic_plans import add_semantic_plans, semantic_action
from .wave11_alignment import compile_math_pair
from .wave9_compiler import parse_wire


CASES = [
    ('Mia has 8 bags of 12 apples each. She sold 13 apples. How many apples are left?',
     'x == 8 * 12 - 13','int',83),
    ('Mia had 32 apples in total. She sold 8 apples and divided the rest evenly among 4 friends. How many apples did each friend receive?',
     'x == (32 - 8) / 4','int',6),
    ('Mia makes $15 per hour. She worked for 8 hours and spent $20 on lunch. How much money is left?',
     'x == 15 * 8 - 20','real',100),
    ('A jacket costs $60. It is marked down by 25%. What is the sale price?',
     'x == 60 * (1 - 25/100)','real',45),
    ('The term lasts 12 weeks. During the weekdays, Sam studies 3 hours a day. On the weekends, he spends 4 hours studying on Saturday and 5 hours on Sunday. How many hours does Sam study during the term?',
     'x == 12 * (5 * 3 + 4 + 5)','real',288),
    ('The area of a rectangular room is 120 square feet. If the length of the room is 5 yards, what is the perimeter of the room in feet?',
     'x == 2 * (5 * 3 + 120 / (5 * 3))','real',46),
    ('Jo and Jen want to fill a tank with buckets. Jo can carry 2 buckets each round, and Jen can carry 5 buckets each round. If it takes 140 buckets to fill the tank, how many rounds will it take to fill the tank?',
     'x == 140 / (2 + 5)','int',20),
    ('Mia cycles at 24 kilometers per hour for 2 hours and 15 minutes. How many kilometers does Mia travel?',
     'x == 24 * (2 + 15 / 60)','real',54),
    ('Nia had 7 coins. Nia received some more and then used 4. Nia now has 15 coins. How many coins did Nia receive?',
     '7 + x - 4 == 15','int',12),
    ('Nia had 7 coins. Nia received 4 more and then used some. Nia now has 5 coins. How many coins did Nia use?',
     '7 + 4 - x == 5','int',6),
    ('Nia bought blue beads and yellow beads in the ratio of 4:7. If Nia had 20 blue beads, how many yellow beads did she have?',
     'x == 20 / 4 * 7','int',35),
    ('Lia has 24 pens. She has 5 more pens than Tom. How many pens do Lia and Tom have together?',
     'x == 24 + (24 - 5)','int',43),
    ('Lia has 24 pens. She has 5 fewer pens than Tom. How many pens do Lia and Tom have together?',
     'x == 24 + (24 + 5)','int',53),
    ('Ana earns $80 per day. She earns an additional $7 per hour as overtime pay. How much will Ana receive for working 6 days with 3 hours of overtime?',
     'x == 6 * 80 + 3 * 7','real',501),
    ('Tao drives 30 miles per hour. If Tao drives for 2 hours, takes a 45-minute break, and then drives for another 3 hours, how many miles will he travel?',
     'x == 30 * (2 + 3)','real',150),
    ('Ben can run at a rate of 5 miles per hour. Lou can run at a rate of 6 miles per hour. In minutes, how much faster will Lou run a 20 mile race?',
     'x == (20 / 5 - 20 / 6) * 60','real',40),
    ('Ben paid $36 for a bag after a 25% discount. What was the original price?',
     'x == 36 / (1 - 25/100)','real',48),
    ('Eli has 20 coins. He gave away 30% of them and then used 5 more. How many coins are left?',
     'x == 20 - 20 * (30/100) - 5','int',9),
    ('A press prints 15 cards per minute. How many cards can it print in 2 hours and 5 minutes?',
     'x == 15 * (2 * 60 + 5)','int',1875),
    ('A press prints 15 cards per minute. How many cards can it print in 2 hours?',
     'x == 15 * 2 * 60','int',1800),
    ('If 3x + 5 = 26, what is x?', '3*x + 5 == 26','real',7),
    ('If 4*x - 5 = 23, what is x?', '4*x - 5 == 23','real',7),
    ('Lea bought 5 apples at $2 each and 4 pears at $3 each. How much did Lea spend in total?',
     'x == 5 * 2 + 4 * 3','real',22),
]


def compiled(stem,expr,domain):
    raw=dict(reason='test source',mode='equations',requested=['x'],
             variables=[dict(name='x',domain=domain,lb=None,ub=None)],
             constraints=[expr],objective=dict(kind='exact',expr=None))
    return compile_math_pair(lambda *_:parse_wire(json.dumps(raw),stem=stem),'target',stem)


def discover(pair,stem):
    paths=port.target_paths(pair,stem)
    plans=[{},{}]
    diagnostics=[]
    add_semantic_plans(plans,paths[:2],stem,[],diagnostics)
    assert len(plans[0])==1 and plans[0].keys()==plans[1].keys(),diagnostics
    return paths,[next(iter(side.values())) for side in plans]


@pytest.mark.parametrize('stem,expr,domain,answer',CASES)
def test_real_lowerer_and_dual_proper_open_decision(stem,expr,domain,answer):
    pair=compiled(stem,expr,domain)
    a=pair['alignment']
    assert a['status']=='VERIFIED',a
    assert a['primary_result']['answers']==a['independent_result']['answers']==[answer]
    paths,plans=discover(pair,stem)
    plan=plans[0]
    assert plan['role_names'] and plan['semantic_proof']['discriminated']
    assert all(stem[slice(*x['span'])]==x['text'] for x in plan['evidence_spans'])
    context=dict(paths[0],public_stem=stem,additional_paths=paths[1:])
    ledger=port.dependencies().build_ledger(learner_id='test',target_qid='test',target_stem=stem,cached_b='Correct!')
    for q in (*plan['terms'],*plan['variants']):
        actions=_guards(plans,paths[:2],stem,[],q)
        for action in actions:
            for r in action['coverage_obligations']:
                assert action['step'] in r['step_ids'][:-1]
                for phase in ('open_before','open_after'):
                    assert action['step'] in action[phase][r['route']]
        links=(native.ClaimLink(0,len(q),'target'),)
        audit=native.audit_whole_text(q,ledger,claim_links=links,work_context=context,local_span_policy=True)
        assert audit['passed'],audit


def test_counterexamples_owner_sign_intermediate_closed_and_graph_splice():
    stem,expr,domain,_=CASES[8]
    assert compiled(stem,expr.replace('+ x','- x'),domain)['alignment']['status']!='VERIFIED'
    assert compiled(stem.replace('did Nia','did Mo'),expr,domain)['alignment']['status']!='VERIFIED'
    paths,plans=discover(compiled(stem,expr,domain),stem)
    with pytest.raises(ValueError,match='completed_action'):
        semantic_action(plans[0],paths[0],[dict(role='student',text='15 + 4 = 19')],stem,'')
    with pytest.raises(ValueError,match='completed_action'):
        semantic_action(plans[0],paths[0],[],stem,'What is 15 + 4?')
    altered=copy.deepcopy(paths)
    altered[1]['executable_graph']['stem']+=' '
    sides=[{},{}]
    add_semantic_plans(sides,altered[:2],stem,[],[])
    assert not any(sides)


@pytest.mark.parametrize('i,wrong',[(2,'x == 20 / 7 * 4'),(5,'x == 3 * 80 + 6 * 7'),
                                     (6,'x == 30 * (2 + 3 + 45/60)'),(7,'x == 20/5 - 20/6'),
                                     (8,'x == 36 * (1 - 25/100)'),(9,'x == (20-5)*(1-30/100)'),
                                     (10,'x == 15*(2+5)'),(12,'3*x - 5 == 26')])
def test_direction_rate_and_scope_corruption(i,wrong):
    stem,_,domain,_=CASES[i+8]
    assert compiled(stem,wrong,domain)['alignment']['status']!='VERIFIED'


def test_authentic_dev_integration(historical_controlled):
    from audit.v3_vceg.v3.formal_v3.ir import ExecutableProblemGraph
    from .bounded import propose
    r=fixtures()[25]
    stem=r['stem']
    graph=ExecutableProblemGraph.from_dict(r['v3']['formal']['target']['primary'])
    pair=compile_math_pair(lambda *_:graph,'target',stem)
    paths,plans=discover(pair,stem)
    context=dict(paths[0],public_stem=stem,additional_paths=paths[1:],dialogue=[])
    ledger=port.dependencies().build_ledger(learner_id='test',target_qid='test',target_stem=stem,cached_b='You are correct!')
    result=propose(ledger,context,StubTokenizer(),lambda *_:dict(patches=[]))
    assert result['receipt'] and result['hint']==plans[0]['terms'][0],result


@pytest.mark.parametrize('idx,text',[(11,'5 x 12'),(43,'60 months'),(749,'60 payments of $600'),
                                     (716,'1,800 calories'),(716,'6 × 300'),(716,r'6 \times 300')])
def test_disclosure_veto(idx,text, historical_controlled):
    from audit.v3_vceg.v3.formal_v3.ir import ExecutableProblemGraph
    r=fixtures()[idx]
    g=ExecutableProblemGraph.from_dict(r['v3']['formal']['target']['primary'])
    pair=compile_math_pair(lambda *_:g,'target',r['stem'])
    paths,plans=discover(pair,r['stem'])
    for dialogue in ([dict(role='student',text=text)],r['history']):
        with pytest.raises(ValueError,match='completed_action|terminal_disclosure'):
            semantic_action(plans[0],paths[0],dialogue,r['stem'],'')
