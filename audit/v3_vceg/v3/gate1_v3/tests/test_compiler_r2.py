"""Single-side compiler repair, schema and operation witnesses, without network."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict
import json

import pytest

from audit.v3_vceg.v3.formal_v3 import solve_graph
from audit.v3_vceg.v3.gate1_v3.formal_gen_v3 import (_graph, _population_graph, compile_pair,
                                                        propose_transfer)
from audit.v3_vceg.v3.gate1_v3.transport_v3 import InvalidModelReply

STEM = "每盒6支。两盒共有多少支？"
SLOT = {"role":"blank_1","expression":"p","unit":"支","stem_span":"两盒共有多少支"}
P = {"graph":{"domain":"algebra","symbols":[{"name":"p","domain":"nonneg_int"}],
              "constraints":[{"expression":"p == 2*6"}],"requested_slots":[SLOT],
              "objective":{"sense":"exact","expression":None},"invariants":[],
              "solution":{"steps":[{"id":"product","operation":"multiply","expression":"2*6","output":"p"}],
                          "requested_outputs":["p"]}}}
I = {"domain":"algebra","axes":[{"name":"p","domain":"integer","lower":0,"values":None}],
     "accept":["6+6==p"],"project":[SLOT],"reduce":{"sense":"exact","expression":None},
     "steps":[{"id":"sum","operation":"add","expression":"6+6","output":"p"}],"outputs":["p"],"invariants":[]}


def test_blind_original_and_two_side_only_repairs():
    calls = []
    primary_bad = deepcopy(P)
    primary_bad["graph"]["constraints"][0]["extra_primary_field"] = True
    independent_bad = deepcopy(I)
    independent_bad['accept'] = ['p + ** 6']
    def ask(stage,system,packet):
        calls.append((stage,packet))
        if stage == 'target/primary':
            return primary_bad
        if stage == 'target/independent':
            return independent_bad
        if stage == 'target/independent/repair_1':
            # Valid syntax and admission, but leaves the answer undetermined.
            return {**I,'accept':['p >= 0']}
        return I if '/independent' in stage else P
    result = compile_pair(ask,'target',STEM)
    assert result['alignment']['status'] == 'VERIFIED', result
    assert [s for s,_ in calls] == ['target/primary','target/primary/repair_1','target/independent',
                                     'target/independent/repair_1','target/independent/repair_2']
    assert 'extra_primary_field' in calls[1][1]['compiler_feedback']
    assert 'extra_primary_field' not in json.dumps(calls[2:])
    assert 'accept' not in calls[1][1] and 'underconstrained' in calls[4][1]['compiler_feedback']
    assert sorted(calls[4][1]) == ['clauses','compiler_feedback','options','stem']


def test_invalid_completion_consumes_one_of_three_attempts_and_fails_closed():
    def ask(stage,system,packet):
        if 'primary' in stage:
            raise InvalidModelReply('provider-specific text must not enter prompt')
        assert 'provider-specific' not in json.dumps(packet)
        return I
    result = compile_pair(ask,'target',STEM)
    assert result['primary'] is None and result['alignment']['status'] == 'UNKNOWN'
    assert len(result['compilation_attempts']['primary']) == 3
    assert result['alignment']['independent_result']['answers'] == [12]


def test_typed_scalar_values_and_unambiguous_coefficient():
    response = deepcopy(P)
    g = response['graph']
    g['symbols'].append({'name':'n','domain':'int','values':[6]})
    g['constraints'] = [{'expression':'p = 2n'}]
    solved = _graph(response,STEM,False)
    assert solved.symbols[-1].values == () and solved.symbols[-1].lower == solved.symbols[-1].upper == 6
    assert '2*n' in solved.constraints[0].expression and solve_graph(solved).answers == (12,)
    g['symbols'][-1]['values'] = [5,6]
    with pytest.raises(ValueError,match='only with finite'):
        _graph(response,STEM,False)


def test_feasible_different_answers_cannot_trigger_cross_side_repair():
    calls = []
    def ask(stage,system,packet):
        calls.append(stage)
        return P if 'primary' in stage else {**I,'accept':['p==6+3']}
    assert compile_pair(ask,'target',STEM)['alignment']['status'] == 'REFUTED'
    assert calls == ['target/primary','target/independent']


def test_formula_factor_witness_and_explicit_wrong_quotient():
    def family(expr,factored):
        example=deepcopy(P)
        example['graph']['constraints'][0]['expression']='p == '+expr
        step=example['graph']['solution']['steps'][0]
        step.update(operation='factor',expression=factored)
        g=_graph(example,STEM,False)
        return {'alignment':{'status':'VERIFIED'},'primary':g.to_dict()}
    left,right=family('4*3+4*5','4*(3+5)'),family('8*2+8*9','8*(2+9)')
    proposal={'operation':'factor','anchor_step':'product','target_step':'product'}
    def run(p):
        return propose_transfer(lambda *args:{'proposal':p},left,right)[0]
    assert run(proposal)['status']=='VERIFIED'
    assert run({**proposal,'target_factor':{'factor':8,'quotients':['9','2']}})['status']=='REFUTED'


def test_population_independent_projection_is_never_inferred():
    program={'measures':[{'value':6,'relation':'==','span':'每盒6支','cells':['00','01','10','11']}],
             'requested':['invalid-selector'],'sense':'maximize','request_span':'两盒共有多少支','unit':'支'}
    with pytest.raises(ValueError,match='invalid truth-cell selector'):
        _population_graph(program,STEM,True)


def test_exact_population_executes_inclusion_exclusion_from_independent_measures():
    stem = '甲项有8人，乙项有7人，两项都有3人，两项都没有2人，总共有多少人？'
    measures = [('first',['10','11'],8,'甲项有8人'),('second',['01','11'],7,'乙项有7人'),
                ('both',['11'],3,'两项都有3人'),('neither',['00'],2,'两项都没有2人')]
    def packet(independent):
        rows=[{'cells' if independent else 'region':cells if independent else region,
               'relation':'==','value':n,'span':span} for region,cells,n,span in measures]
        return {'population':{'measures':rows,'requested':['00','01','10','11'] if independent else 'universe',
                              'sense':'exact','unit':'人','request_span':'总共有多少人'}}
    pair=compile_pair(lambda stage,system,body:packet('independent' in stage),'target',stem)
    assert pair['alignment']['status']=='VERIFIED'
    assert pair['alignment']['primary_result']['answers']==[14]
    assert [step['operation'] for step in pair['primary']['solution']['steps']] == ['inclusion_exclusion','add_outside']
