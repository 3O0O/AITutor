"""Local public-stem challenges and exact archived compiler output replay."""
from dataclasses import replace
from fractions import Fraction
import gzip
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from .fixtures.controlled_replay import historical_controlled

from audit.v3_vceg.v3.formal_v3.ir import (
    ConstraintNode, ExecutableProblemGraph as Graph, ObjectiveSpec, RequestedSlot, SymbolSpec)
from audit.v3_vceg.v3.gate1_v3.transport_v3 import InvalidModelReply
from .event_sim_wire import execute, ground
from .fidelity import accepts_division, certify, FidelityError
from .request_contract import extract_request
from .wave9_compiler import BlindCompiler, GENERAL, MATH, PREFIX, parse_wire
from .wave11_alignment import compare, compile_math_pair
from .wave12_grounding import varied_alignment


HERE=Path(__file__).parent
D=HERE.parent/'outputs/wave6-diagnostics/113389'
BAD=json.load(gzip.open(HERE/'fixtures/mtb_discrepancies.json.gz'))
GOOD=json.load(gzip.open(HERE/'fixtures/mtb_edits.json.gz'))
SOLVERS=[json.loads(line)['pairs']['target'] for line in (D/'wave17-solvers.jsonl').read_text().splitlines()]


def problem(i):
    return json.loads((D/f'{i:02d}.json').read_bytes())['public_problem']


def graph(g):
    return Graph.from_dict(g)


def pair(g):
    return compile_math_pair(lambda *_:g,'target',g.stem)


def eq(stem,expressions,slots,variables=()):
    return Graph(tuple(SymbolSpec(n,'integer') for n in variables),
                 tuple(ConstraintNode(e) for e in expressions),
                 tuple(RequestedSlot(f'blank_{i+1}',x,stem_span=stem) for i,x in enumerate(slots)),stem=stem)


def wire(g):
    return dict(reason='test public graph',mode='equations' if g.objective.sense=='exact' else 'optimize',
                variables=[dict(name=x.name,domain='int' if x.domain=='integer' else x.domain,
                                lb=x.lower,ub=x.upper) for x in g.symbols],
                requested=[s.expression for s in g.requested_slots],constraints=[s.expression for s in g.constraints],
                objective=dict(kind=g.objective.sense,expr=g.objective.expression))


@pytest.mark.parametrize('row,expected,reason', [
    ('194',63,'wrong_projection'),('226',63,'wrong_projection'),
    ('31',150,'unsupported_constraint'),('653',220,'wrong_projection'),
    ('838',45,'wrong_projection'),('903',20,'wrong_projection')])
def test_correlated_error_fails(row,expected,reason, historical_controlled):
    r=BAD[row]
    g=graph(r['primary'])
    assert execute(ground(r['stem']))[0]==(expected,)
    # Agreement of a graph with itself cannot authorize it.
    assert compare(g,g,g.stem,{'status':'VERIFIED'})['cause']==reason
    a=pair(g)['alignment']
    assert a['status']=='REFUTED' and a['cause']==reason
    assert varied_alignment(g,g,g.stem)['status']!='UNSAT'


def test_all_55_disputed_pairs_are_development_negatives(historical_controlled):
    assert len(BAD)==55 and len({r['stem'] for r in BAD.values()})==20
    for r in BAD.values():
        for side in ('primary','independent'):
            assert pair(graph(r[side]))['alignment']['status']!='VERIFIED',r['key']


@pytest.mark.parametrize('question,expr,expected,varied',[
    ('how many more marbles does Mabel have than Amanda?','85 - A',63,'66'),
    ('how many fewer marbles does Amanda have than Mabel?','85 - A',63,'66'),
    ('how many marbles does Amanda have?','A',22,'24'),
    ('how many more marbles does Amanda have than Mabel?','A - 85',-63,'-66')])
def test_inventory_and_direction(question,expr,expected,varied, historical_controlled):
    original=graph(BAD['194']['primary'])
    stem=original.stem.split('how many')[0]+question
    g=eq(stem,[c.expression for c in original.constraints],[expr],['K','A'])
    a=pair(g)['alignment']
    assert a['status']=='VERIFIED' and a['independent_result']['answers']==[expected]
    p=a['wave12_perturbation']
    assert any(t['role']=='holding' and t['value']=='90' and t['outputs']==[varied] for t in p['perturbations'])
    for wrong in ('abs(85-A)','A-85' if expr!='A - 85' else '85-A'):
        assert pair(replace(g,requested_slots=(replace(g.requested_slots[0],expression=wrong),)))['alignment']['status']!='VERIFIED'


def test_spending_added_and_unsignaled_isomorph(historical_controlled):
    s=BAD['31']['stem'].replace('Kenny','Zoe').replace('$100','$130')
    good=eq(s,['2/3 * x * (3/2) == 130 + 50'],['x'],['x'])
    assert pair(good)['alignment']['primary_result']['answers']==[180]
    assert pair(eq(s,['2/3 * x * (3/2) == 130 - 50'],['x'],['x']))['alignment']['status']=='REFUTED'


@pytest.mark.parametrize('index,expected',[ (0,46000),(1,32),(2,20),(3,18),(8,60) ])
def test_authentic_positives_and_actual_lowering(index,expected, historical_controlled):
    captured=SOLVERS[index]
    g=graph(captured['primary'])
    assert compare(g,graph(captured['independent']),g.stem)['status']=='VERIFIED'
    raw=parse_wire(json.dumps(wire(g)),stem=g.stem)
    calls=[]
    def declarative(key,system,payload):
        calls.append(key)
        assert set(payload)=={'stem','options'}
        return raw
    result=compile_math_pair(declarative,'target',g.stem)
    assert calls==['target/primary']
    a=result['alignment']
    assert a['status']=='VERIFIED' and a['primary_result']['answers']==a['independent_result']['answers']==[expected]
    p=a['wave12_perturbation']
    assert p['positive_witness']['outputs']==[str(expected)] and p['excluded_outputs']
    assert p['unsimplified_formula']!=p['simplified_formula'] and p['parameter_domain']
    assert p['independent_semantic_credit']==0 and p['self_identity']
    assert p['source_projection']=='VERIFIED' and any(x['sensitivity'] for x in p['perturbations'])
    assert p['roundtrip']['events']['question']==p['roundtrip']['declarative']['question']
    assert all(x['unit'] and x['time_index'] and x['stem_span'] for side in ('primary','independent')
               for x in result[side]['requested_slots'])


def test_occurrences_keep_percent_thirds_and_dollars_independent(historical_controlled):
    row=GOOD['590']
    c=extract_request(row['stem'])
    assert [x.text for x in c.occurrences]==['30%','1/3','10','50']
    assert len({x.id for x in c.occurrences})==4
    assert all(c.stem[slice(*x.span)]==x.text for x in c.occurrences)
    output,state=execute(ground(c.stem),{'value':5})
    assert output==(100,) and state['response']==Fraction(3,10) and state['gift_fraction']==Fraction(1,3)
    p=pair(graph(row['v3']['formal']['target']['primary']))['alignment']['wave12_perturbation']
    assert p['parameters']['value']==c.occurrences[2].id
    assert any(x['role']=='value' and x['outputs']==['100'] for x in p['perturbations'])


def test_9495_entire_feasible_set_including_varied_divisor():
    stem=problem(18)
    for side in ('primary','independent'):
        g=graph(SOLVERS[23][side])
        assert g.stem==stem and SOLVERS[23]['alignment'][side+'_result']['answers']==[464]
        assert pair(g)['alignment']['cause']=='domain'
    g=replace(g,symbols=(SymbolSpec('remainder','integer',1),),constraints=(ConstraintNode('remainder < 15'),))
    assert pair(g)['alignment']['independent_result']['answers']==[464]
    for bad in [replace(g,symbols=(SymbolSpec('remainder','integer',0),)),
                replace(g,constraints=(ConstraintNode('remainder <= 14'),))]:
        assert pair(bad)['alignment']['cause']=='domain'
    for d,r,good in [(14,14,False),(16,15,True),(15,0,False),(15,1,True)]:
        c=extract_request(stem.replace('15',str(d)))
        assert accepts_division(c,d=d,q=30,r=r,N=d*30+r) is good
    ordinary=extract_request(stem.replace('有余数，',''))
    assert accepts_division(ordinary,d=15,q=30,r=0,N=450)
    assert pair(replace(g,stem=ordinary.stem,symbols=(SymbolSpec('remainder','integer',0),)))['alignment']['status']=='VERIFIED'


def test_5734_rejects_fixed_dividend_only_when_unstated():
    bad,good=(graph(SOLVERS[19][k]) for k in ('primary','independent'))
    assert bad.stem==good.stem==problem(14)
    denial=pair(bad)['alignment']
    assert denial['cause']=='unsupported_constraint' and 'fixed-dividend' in denial['conflicts'][0]['reason']
    assert pair(good)['alignment']['primary_result']['answers']==[9]
    for q in (4,7):
        c=extract_request(good.stem.replace('4',str(q)))
        assert accepts_division(c,d=10,q=q,r=8,N=q*10+8)
        assert not accepts_division(c,d=8,q=q,r=8,N=q*8+8)
    stated='被除数为$$44$$，'+bad.stem
    assert pair(replace(bad,stem=stated))['alignment']['primary_result']['answers']==[9]


def test_tuple_order_and_two_transfer_directions():
    s=problem(13)
    assert pair(eq(s,[],['4','10*3']))['alignment']['primary_result']['answers']==[4,30]
    for slots in (['4'],['10*3','4'],['True','10*3']):
        assert pair(eq(s,[],slots))['alignment']['status']!='VERIFIED'
    for idx,expr,answer in [(4,'2*6+3',15),(12,'2*4-2',6)]:
        assert pair(eq(problem(idx),[],[expr]))['alignment']['primary_result']['answers']==[answer]


def test_unsupported_missing_or_ambiguous_source(historical_controlled):
    for stem,options in [('See <img> for dimensions',{}),(problem(21),{'a':'','b':'7'}),
                         (problem(13),{'A':'question_1-image_3'}),(problem(21).replace('5 lb','5 kg'),{}),
                         (problem(21)+' Excluding the first. ',{})]:
        a=compile_math_pair(lambda *_:pytest.fail('must abstain before algebra'),'x',stem,options)
        assert a['alignment']['cause']=='uncertain_source'


def test_dormant_condition_poles_owner_and_side_constraints(historical_controlled):
    g=graph(SOLVERS[1]['primary'])
    slot=g.requested_slots[0]
    for corrupt in [replace(g,constraints=g.constraints+(ConstraintNode('total_weight > 0'),)),
                    replace(g,requested_slots=(replace(slot,unit='kg'),)),
                    replace(g,requested_slots=(replace(slot,role='other owner'),)),
                    replace(g,requested_slots=(replace(slot,time_index='tomorrow'),)),
                    replace(g,requested_slots=(replace(slot,expression='total_weight * total_weight / total_weight'),))]:
        assert pair(corrupt)['alignment']['status']!='VERIFIED'
    base=eq('Given x >= 0, return y=x.', ['x==1','y==x'],['y'],['x','y'])
    for clause in ('x>0','y==x*x/x'):
        assert varied_alignment(base,replace(base,constraints=base.constraints+(ConstraintNode(clause),)),
                                base.stem)['status']=='UNKNOWN'


def test_shortfall_surplus_and_unjustified_domain_do_not_pass(historical_controlled):
    g=graph(SOLVERS[8]['primary'])
    s=g.stem.replace('20 people','120 people')
    assert pair(replace(g,stem=s))['alignment']['status']!='VERIFIED'
    for x in [replace(g,symbols=g.symbols+(SymbolSpec('free','integer'),)),
              replace(g,objective=ObjectiveSpec('minimize',g.requested_slots[0].expression),
                      constraints=(*g.constraints,ConstraintNode('additional_bags_needed >= 0')))]:
        assert pair(x)['alignment']['status']!='VERIFIED'


def test_event_roundtrip_rejects_extra_or_missing_bindings_and_wrong_operator(historical_controlled):
    g=graph(SOLVERS[0]['primary'])
    c=extract_request(g.stem)
    p=ground(g.stem)
    for bad in [replace(p,inputs=p.inputs[:-1]),replace(p,assumptions=p.assumptions[:-1]),
                replace(p,slots=(replace(p.slots[0],direction='exclude'),)),
                replace(p,steps=(*p.steps[:-1],replace(p.steps[-1],operation='sub')))]:
        with pytest.raises(FidelityError):
            certify(g,bad,c)


def test_retry_preserves_public_packet_and_never_restores_invalid_wire(historical_controlled):
    g=graph(SOLVERS[1]['primary'])
    bodies=[]
    tr=SimpleNamespace(log=[],engine=SimpleNamespace(model_id=GENERAL,blind_compiler=SimpleNamespace(model_id=MATH)))
    blind=BlindCompiler(tr)
    bad=wire(g);bad['constraints']=['total_weight == absent + 3']
    def mock(engine,key,instruction,body,prefix,limit):
        bodies.append(body)
        if not prefix:return 'weights of pairs',{}
        return json.dumps(bad if len(bodies)==2 else wire(g))[len(PREFIX):],{}
    blind.generate=mock
    packet={'stem':g.stem,'options':{}}
    with pytest.raises(InvalidModelReply,match='unbound_symbol'):
        blind.ask('x/primary',packet,300)
    assert blind.ask('x/primary/repair_1',packet,300)['constraints']==wire(g)['constraints']
    assert len(bodies)==3 and all(g.stem in b and '"choices": {}' in b for b in bodies)
    with pytest.raises(InvalidModelReply):
        blind.ask('x/primary/repair_2',packet,300)
    with pytest.raises(InvalidModelReply):
        blind.ask('x/independent',packet,300)


def test_public_threshold_and_pole_counterexamples_are_not_sample_checks():
    from .feasibility import scalar_variation
    same=scalar_variation('x>=0','x>=0','x')
    assert same['difference']=='UNSAT' and same['checks']['lost']['status']=='UNSAT'
    for constraint,expr in [('x>0','x'),('x>=0','x*x/x')]:
        probe=scalar_variation('x>=0',constraint,expr)
        assert probe['checks']['lost']['status']=='SAT'
        assert Fraction(probe['checks']['lost']['witness']['x'])==0


def test_correct_positive_remainder_raw_wire_and_immutable_retries():
    s=problem(18)
    proposal=dict(reason='public Euclidean division',mode='optimize',
        variables=[dict(name='r',domain='int',lb=1,ub=None),dict(name='n',domain='int',lb=None,ub=None)],
        constraints=['r < 15','n == 15 * 30 + r'],requested=['n'],objective=dict(kind='maximize',expr='n'))
    raw=parse_wire(json.dumps(proposal),stem=s)
    a=compile_math_pair(lambda *_:raw,'check',s)['alignment']
    assert a['status']=='VERIFIED'
    proof=a['wave12_perturbation']['observable_feasibility']['checks']
    for checks in proof.values():
        assert [checks[k]['status'] for k in ('model','legal','lost','spurious')]==['SAT','SAT','UNSAT','UNSAT']
    for bad in (dict(proposal,constraints=['r <= 14',proposal['constraints'][1]]),
                dict(proposal,variables=[dict(proposal['variables'][0],lb=0),proposal['variables'][1]])):
        trace=compile_math_pair(lambda *_:bad,'check',s)
        assert trace['alignment']['status']!='VERIFIED'
        assert len(trace['compilation_attempts']['primary'])==2
        assert all(not r['admitted'] for r in trace['compilation_attempts']['primary'])


def test_actual_ordered_options_and_retry_provenance():
    source=json.loads((D/'cohort.json').read_bytes())['manifest'][1]['target']
    s=source['stem']
    g=eq(s,['q==4','r==10*3'],['q','r'],['q','r'])
    sent=[]
    def ask(key,system,packet):
        sent.append(packet)
        if len(sent)==1:
            raise InvalidModelReply('malformed_encoding')
        return wire(g)
    pair=compile_math_pair(ask,'target',s,source['options'])
    assert len(sent)==2 and all(x['stem']==s and x['options']==source['options'] for x in sent)
    assert pair['alignment']['wave12_perturbation']['selected_option']=='C'
    dup=dict(source['options'],D=source['options']['C'])
    assert compile_math_pair(lambda *_:g,'x',s,dup)['alignment']['status']=='UNKNOWN'


def test_raw_front_end_never_licenses_ambiguous_currency(historical_controlled):
    stem=GOOD['833']['stem']
    for variant in (stem.replace('$3,000','CAD $3,000'),stem.replace('$7,000','€7,000')):
        with pytest.raises(FidelityError):
            extract_request(variant)


def test_scoped_release_and_replay_inventory():
    from .wave3_hash import FILES
    import hashlib
    from collections import Counter
    d=json.loads((HERE/'replay_mtb_results.json').read_bytes())
    # Archived readers are test-only. The runtime has no forensic recovery path.
    local_only = {"forensic_writer.py", "open_domain_v3.py", "legacy_writer_v3.py", "roundtrip_v3.py"}
    assert local_only.isdisjoint(FILES)
    assert {p.name for p in HERE.glob('*.py') if not p.name.startswith(('test_', 'replay_'))} == set(FILES) | local_only
    # This immutable v4 result is historical evidence. It cannot certify v5.
    assert hashlib.sha256((HERE/'replay_mtb_results.json').read_bytes()).hexdigest() == (
        '3f8f5c3fd5e0a39db57235893247a8836615052bd2f16222a35761a997e2dc83')
    assert d['code_sha256'] == '60241b85ca6e8ca6d972170a84e22361dba4666c61a52a4f2eae71e35a225d2d'
    assert d['fixture_sha256']==hashlib.sha256((HERE/'fixtures/mtb_edits.json.gz').read_bytes()).hexdigest()
    original=[r for r in d['rows'] if r['archived_chain_pass']]
    assert len(original)==26 and len({r['rowid'] for r in original})==26
    assert all(r['integrated']['admitted'] for r in original)
    assert Counter(r['integrated']['reason'] for r in original)=={
        'verified current-problem semantic edit':14,'no_shared_action':7,'terminal_only':3,'no_defect':2}
    assert all(r['integrated']['same'] for r in original if r['integrated']['decision']=='edit')


def test_unpatched_routes_and_release_exclude_historical_english():
    from . import declarative, semantic_plans
    from .open_domain_screen import route
    from .release import payload

    for row in [BAD[key] for key in ('194', '226', '31', '653', '838', '903')] + [GOOD['590']]:
        assert route(row['stem'])['route'] == 'open_domain'
    assert route(problem(18))['family'] == 'dividend'
    assert route(problem(14))['family'] == 'divisor'
    assert route('If 3x + 5 = 26, what is x?')['family'] == 'affine_plus'
    old = {'inventory', 'cards', 'ticket', 'tilling', 'hidden', 'shrink', 'sales',
           'pairs', 'loan', 'feed', 'bread', 'stock', 'energy', 'bags', 'savings'}
    for bank in (declarative.FORMS, semantic_plans.CUES, semantic_plans.ALTERNATIVES):
        assert old.isdisjoint(bank)
    _, files = payload()
    assert not any('fixtures/' in k or b'controlled_replay' in data for k, data in files.items())


@pytest.mark.parametrize('stem,family', [
    ('Eva had 24 thermistors. She sold 8 thermistors and bought 6 thermistors. '
     'How many thermistors does Eva have left?', 'ledger_stock_mp'),
    ('A plotter prints 30 thermograms in 3 minutes. At the same rate, '
     'how many thermograms can it print in 12 minutes?', 'scaled_output'),
    ('There are 3 vaults. Each vault contains 2 galleries. Each gallery has 10 frescoes. '
     'How many frescoes are there in total?', 'nested_load'),
])
def test_unpatched_generic_count_families_bind_open_nouns(stem, family):
    request = extract_request(stem)
    assert request.family == family and ground(stem).slots == request.slots
