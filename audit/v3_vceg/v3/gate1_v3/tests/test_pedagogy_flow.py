from dataclasses import replace

import pytest

from audit.v3_vceg.v3.formal_v3 import ExecutableProblemGraph, SymbolSpec
from audit.v3_vceg.v3.formal_v3.transfer_verify_v3 import verify_transfer_v3
from audit.v3_vceg.v3.gate1_v3.pedagogy_r3 import pedagogical_view
from audit.v3_vceg.v3.gate1_v3.tests.test_pedagogy_r3 import graph, pair, transfer


def integers(names):
    return [SymbolSpec(name, 'integer', 0) for name in names.split()]


@pytest.mark.parametrize('ratio', ['final_a == 3 * final_b', 'final_a / final_b == 3'])
def test_conservation_then_ratio_then_change_from_the_original_holding(ratio):
    a = pair(graph(integers('a b'), ['a+b==60-7+3', 'a==3*b'], ['a'], stem='原共60，离开7，加入3，3倍'))
    g = graph([*integers('q final_a'), SymbolSpec('final_b','integer',1)], ['final_a == 14+q', 'final_b == 10-q', ratio],
              ['q'], stem='原有14与10，变为3倍')
    b = pair(g)
    cert, proposal = transfer(a, b)
    assert cert.operation == 'ratio_share'
    assert b['pedagogy']['primary']['source'] == 'deterministic'
    ag, tg = (ExecutableProblemGraph.from_dict(pedagogical_view(p)['primary']) for p in (a, b))
    assert b['pedagogy']['primary']['solver_result']['answers'] == [4]
    assert tg.solution.steps[-1].expression == 'ped_holding - ped_initial'
    cut = verify_transfer_v3(ag, tg, replace(proposal, path=proposal.path[:-1]))
    assert cut.status == 'REFUTED' and cut.reason == 'mapped path does not reach every requested blank'


def test_arithmetic_draft_hoists_conserved_sum_without_losing_either_public_operand():
    draft = dict(operation='ratio_share', givens={'before': 14, 'other': 10, 'ratio': 3},
                 steps=[['sum', 'before+other'], ['holding','sum*ratio/(ratio+1)'],
                        ['change', 'holding-before']], outputs=['change'])
    b = pair(graph(requested=['(14+10)*3/(3+1)-14'],stem='14，10，3'),draft)
    result = b['pedagogy']['primary']
    assert result['status'] == 'VERIFIED'
    assert result['graph']['solution']['steps'][0]['operation'] == 'ratio_share'
    assert any('ped_sum == 14 + 10' == c['expression'] for c in result['graph']['constraints'])


def test_project_union_and_outside_from_shared_region_membership():
    a = pair(graph(requested=['45+38-15'],stem='两集合共有45与38，其中重复15'))
    b = pair(graph(integers('x y z w n'),
                   ['x+z==14','20==y+z','z==5','w==4','n==x+y+z+w'], ['n'],
                   stem='两集合，14与20，共同5，另有4'))
    cert, prop = transfer(a,b)
    assert cert.operation == 'inclusion_exclusion' and len(prop.path) == 2
    assert b['pedagogy']['primary']['source'] == 'deterministic'


def test_relative_speed_ratio_boundary_has_a_required_continuation():
    a = pair(graph(integers('x y'), ['x==17*5','y==13*5'], ['x-y'],
                   stem='每分钟17米与13米，跑5分钟'))
    b = pair(graph([SymbolSpec('v','real',0)], ['(v-7)*4>=12'], ['v'], 'minimize','v',
                   stem='每小时7千米，间隔12千米，限4小时追上'))
    cert, prop = transfer(a,b)
    assert cert.operation == 'relative_speed' and len(prop.path) == 2
    assert b['pedagogy']['primary']['obligations'][0]['domain'] == 'optimal'
