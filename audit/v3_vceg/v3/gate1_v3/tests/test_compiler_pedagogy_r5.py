from dataclasses import replace

import pytest

from audit.v3_vceg.v3.formal_v3 import ExecutableProblemGraph, RequestedSlot, SymbolSpec
from audit.v3_vceg.v3.formal_v3.transfer_verify_v3 import verify_transfer_v3
from audit.v3_vceg.v3.gate1_v3.flat_math_v3 import _symbols, compile_pair
from audit.v3_vceg.v3.gate1_v3.pedagogy_r3 import _terminal_names, pedagogical_view
from audit.v3_vceg.v3.gate1_v3.tests.test_compiler_r4 import model
from audit.v3_vceg.v3.gate1_v3.tests.test_pedagogy_r3 import graph, pair, transfer


def test_reserved_names_fail_schema_before_expression_lowering():
    for name in ('prod sum min max abs len int float bool all any pow round divmod range set list '
                 'dict True False None card ite class').split():
        with pytest.raises(ValueError, match=rf"reserved variable name '{name}'.*rename"):
            _symbols([dict(name=name, domain='int', lb=None, ub=None)])


def test_single_side_repair_renames_reserved_variable_everywhere():
    packets = {}
    def ask(stage, system, packet):
        name = 'prod' if stage == 'target/primary' else 'max_prod'
        packets[stage] = packet
        return model('equations', [(name, 'int', None, None)], [f'{name} == 3 * 5'], [name])
    result = compile_pair(ask, 'target', 'Find the product of 3 and 5.')
    assert set(packets) == {'target/primary', 'target/primary/repair_1', 'target/independent'}
    assert "reserved variable name 'prod'" in packets['target/primary/repair_1']['compiler_feedback']
    assert packets['target/primary'] == packets['target/independent']
    assert result['alignment']['status'] == 'VERIFIED'
    assert result['alignment']['primary_result']['answers'] == [15]


@pytest.mark.parametrize('encoded_as', ['bounds', 'chained', 'opposite'])
def test_singletons_preserve_transfer_and_reject_a_path_ending_at_holding(encoded_as):
    stem = '原有14份和10份，分配后为3倍。'
    a = pair(graph([SymbolSpec('a','integer'), SymbolSpec('b','integer')],
                   ['a+b==60-7+3','a==3*b'], ['a'], stem='原共60，离开7，加入3，3倍'))
    names = [SymbolSpec(n,'integer',0) for n in ('q','after','other')]
    relations = ['after == before+q', 'other == start-q', 'after == 3*other']
    for name, v in [('before', 14), ('start', 10)]:
        if encoded_as == 'bounds':
            names.append(SymbolSpec(name,'integer',v,v))
        else:
            names.append(SymbolSpec(name,'integer'))
            if encoded_as == 'chained':
                relations.append(f'{v} <= {name} <= {v}')
            else:
                relations.extend([f'{v} >= {name}', f'{name} >= {v}'])
    b = pair(graph(names, relations, ['q'], stem=stem))
    cert, proposal = transfer(a,b)
    assert cert.operation == 'ratio_share' and b['pedagogy']['primary']['source'] == 'deterministic'
    ag, tg = (ExecutableProblemGraph.from_dict(pedagogical_view(p)['primary']) for p in (a,b))
    assert tg.solution.steps[-1].expression == 'ped_holding - ped_initial'
    cut = verify_transfer_v3(ag, tg, replace(proposal, path=proposal.path[:-1]))
    assert cut.status == 'REFUTED' and cut.reason == 'mapped path does not reach every requested blank'


def test_nested_terminal_ref_preserves_full_union_path_and_rejects_the_union_alone():
    a = pair(graph(requested=['45+38-15'],stem='两集合共有45与38，其中重复15'))
    g = graph(requested=['14+20-5+4'],stem='两集合14与20人，重复5，另有4人。')
    draft = dict(operation='inclusion_exclusion', givens={'first':14,'second':20,'both':5,'neither':4},
                 steps=[['union','first+second-both'],['total','union+neither']], outputs=[['total','total']])
    b = pair(g,draft)
    assert b['pedagogy']['primary']['source'] == 'post_alignment_draft'
    cert, proposal = transfer(a,b)
    assert cert.operation == 'inclusion_exclusion' and len(proposal.path) == 2
    invalid = pair(g,dict(draft, outputs=[['union','union']]))
    assert invalid['pedagogy']['primary']['status'] == 'UNKNOWN'


def test_ambiguous_nested_references_cannot_move_between_blank_positions():
    slots = [RequestedSlot('blank_a','a'), RequestedSlot('blank_b','b')]
    assert _terminal_names([['a','red_count'],['blank_b','blue_count']], slots) == ['red_count','blue_count']
    with pytest.raises(ValueError,match='ambiguous'):
        _terminal_names([['b','red_count'],['a','blue_count']], slots)
    with pytest.raises(ValueError,match='arity'):
        _terminal_names([['red_count','blue_count']], slots)


def test_computed_objective_names_preserve_active_bounds_and_omit_redundant_ones():
    from audit.v3_vceg.v3.formal_v3 import solve_graph
    from audit.v3_vceg.v3.gate1_v3.flat_math_v3 import _graph
    def compiled(bound):
        return _graph(model('optimize', [('x','int',1,3),('max_prod','int',0,bound)],
                            ['max_prod==x*x'], ['max_prod'], 'maximize', 'max_prod'), 'Find the maximum value.')
    free, limited = compiled(10), compiled(5)
    assert [s.name for s in free.symbols] == ['x']
    assert free.constraints == () and solve_graph(free).answers == (9,)
    assert len(limited.constraints) == 1 and solve_graph(limited).answers == (4,)
