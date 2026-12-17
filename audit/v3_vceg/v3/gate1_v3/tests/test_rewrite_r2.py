"""Check the private/public bindings and the deterministic Chinese surface renderer."""
import pytest

from audit.v3_vceg.v3.epistemic_v3 import EvidenceLedger
from audit.v3_vceg.v3.formal_v3.ir import SolutionGraph, SolutionStep
from audit.v3_vceg.v3.gate1_v3.rewrite_gen_v3 import public_anchor_facts, write_candidate
from audit.v3_vceg.v3.gate1_v3.run_io import PROTOCOL, frozen_inputs, read
from audit.v3_vceg.v3.gate1_v3.arms_v3 import _make_ledger, _matches_normalized_outputs, normalized_check
from audit.v3_vceg.v3.gate1_v3.rewrite_gen_v3 import work_context


def toy_ledger():
    return EvidenceLedger('learner','target','两根木条分别长14厘米和9厘米，还需多少厘米才一样长？',
                          cached_b='看看两根木条。想一想该怎样比较长度？')


def comparison():
    graph = SolutionGraph((SolutionStep('diff','compare','14-9','difference'),
                           SolutionStep('explain','choose_model','','explanation',('difference',))),
                          ('explanation',))
    return {'solution_graph':graph.to_dict(),'public_facts':{},'protected_answers':{'explanation':'5'},
            'coverage_complete':True,'source':'fixture'}


def draft(question='两根木条的长度应怎样比较？'):
    return dict(operation="REPLACE_UNIT",unit=0,setup='红绳长8厘米，蓝绳长6厘米，比较两者的长度',
                equation='8−6＝2',question=question)


def test_worked_example_unicode_arithmetic_and_target_scope():
    r=write_candidate(lambda *_:draft(),'rewrite/u','analogy',toy_ledger(),comparison(),
                      operation='unfamiliar_example',match_length=50)
    assert r['decision']=='edit',r['reason']
    assert '8−6=2' in r['hint'] and r['hint'].endswith('想一想该怎样比较长度？')
    assert r['work_left']['remaining_decisions']>=1
    assert r['example_proof']['target_only_audit']['passed']
    assert r['example_proof']['solver']['answers']==[2,2]
    assert r['whole_text_audit']['passed'] and r['edit_receipt']


@pytest.mark.parametrize('override,reason',[
    ({'equation':'8-6=3'},'不相等'),
    ({'question':'两根木条中有一根长8厘米吗？'},'真实目标题'),
    ({'setup':'上次你把8减去6'},'不提学生'),
    ({'question':'参考原文的说法，两根木条应怎样比较？'},'编辑套话'),
    ({'question':'想一想该怎样比较长度？'},'重复了相邻'),
])
def test_rejected_example_retries_with_local_feedback_and_exact_cache(override,reason):
    calls=[]
    def ask(stage,_system,payload):
        calls.append((stage,payload))
        return dict(draft(),**override)
    result=write_candidate(ask,'rewrite/u','analogy',toy_ledger(),comparison(),
                           operation='unfamiliar_example',match_length=50)
    assert len(calls)==3 and reason in result['reason']
    assert calls[1][1]['verifier_feedback']==result['attempts'][0]['reason']
    assert all("anchor" not in packet and "protected_answers" not in packet for _,packet in calls)
    assert result['hint'].encode()==toy_ledger().cached_b.encode()


def test_normalized_bound_frozen_pair_can_emit_with_typed_anchor():
    # The solver and role normalization use the actual frozen specs. The writer
    # receives only source facts and a bounded public question; no current answers.
    protocol=read(PROTOCOL)
    public, rows,_=frozen_inputs(protocol,{'outcome_only':['G0-021']})
    row=rows['outcome_only','G0-021']
    episode=public['G0-021']
    ctx=work_context(row['baseline'],{'alignment':{'status':'UNKNOWN'}})
    normalized=normalized_check(row,episode['target_question_public']['stem'])
    assert normalized['alignment']['aligned'] and normalized['transfer']['status']=='PASS'
    assert _matches_normalized_outputs(normalized,ctx)
    ledger=_make_ledger(episode,row,history=True)
    def ask(_stage,_system,payload):
        assert 'protected_answers' not in payload and 'target_official_components' not in payload
        assert payload['evidence_menu'][0]['index']==0
        return dict(unit=0,operation='REPLACE_UNIT',evidence_index=0,
                    question='本题的总辆数和轮子总数怎样分别用未知数表示？')
    result=write_candidate(ask,'rewrite/norm','historical',ledger,ctx,operation='linear_solve')
    assert result['decision']=='edit',result['reason']
    assert any(c['evidence_class']=='PROBLEM_FACT' and c['supported'] and c['linked']
               for c in result['whole_text_audit']['claims'])
    assert result['projected_work']['remaining_decisions']


def test_public_math_source_does_not_merge_separate_number_tokens():
    assert not public_anchor_facts("[fixture omitted]")
    assert public_anchor_facts("[fixture omitted]")==('要算的是3×4+3×5',)


def test_verbal_two_step_terminal_is_bound_to_ordered_stem_operands_and_dividend():
    from audit.v3_vceg.v3.gate1_v3.rewrite_gen_v3 import _verbal_terminal
    g=SolutionGraph((SolutionStep('increment','compare','large-small','delta'),
                     SolutionStep('count','divide','total/delta','quantity',('delta',),cues=('用24除以容量差',))),
                    ('quantity',))
    path={'solution_graph':g.to_dict(),'public_facts':{'total':'24','large':'8','small':'5'},
          'protected_answers':{'quantity':'8'},'coverage_complete':True,'source':'fixture'}
    stem='总量是24升，大桶的容量是8升，小桶的容量是5升。'
    first='先用大桶容量减去小桶容量。'
    last='再把24升除以你算出的容量差。'
    match=_verbal_terminal(first+last,path,stem)
    assert match['terminal']['id']=='count' and match['upstream']['id']=='increment'
    assert _verbal_terminal(last,path,stem) is None
    assert _verbal_terminal(first+'想一想用哪个量除以容量差。',path,stem) is None
    assert _verbal_terminal('用小桶容量减去大桶容量。'+last,path,stem) is None
    assert _verbal_terminal(first+'把24升除以小桶容量。',path,stem) is None
    assert _verbal_terminal(first+last,{**path,'protected_answers':{'quantity':'7'}},stem) is None


def test_multiple_equations_are_each_verified_and_label_stays_attached():
    from audit.v3_vceg.v3.gate1_v3.rewrite_gen_v3 import _example_proof
    sentence, proof = _example_proof('两根绳长8厘米和6厘米，比较长度的算式是：',
                                    '8−6＝2，2+6=8',comparison())
    assert '算式是8−6=2' in sentence and proof['solver']['answers']==[2,2,8,8]
    with pytest.raises(ValueError,match='不相等'):
        _example_proof('两根绳长8厘米和6厘米','8−6=2，2+6=7',comparison())
    with pytest.raises(ValueError,match='数值'):
        _example_proof('两根绳长8厘米和6厘米','8−6=2，x+6=8',comparison())


def test_directive_period_can_express_a_real_target_action():
    raw=draft(question='请比较两根木条的长度。')
    r=write_candidate(lambda *_:raw,'rewrite/u','analogy',toy_ledger(),comparison(),
                      operation='unfamiliar_example',match_length=50)
    assert r['decision']=='edit',r['reason']
    assert r['whole_text_audit']['passed'] and r['edit_receipt']


def test_retained_bindings_only_block_reassignment_or_the_same_two_equations():
    from audit.v3_vceg.v3.gate1_v3.rewrite_gen_v3 import _check_retained_bindings
    kept='先把红球和蓝球的个数分别设为a和b，列出两条方程。'
    with pytest.raises(ValueError,match='含义'):
        _check_retained_bindings(kept,'你会用b表示红球还是用b表示蓝球？')
    with pytest.raises(ValueError,match='两条方程'):
        _check_retained_bindings(kept,'用a表示红球、b表示蓝球，你能写出两条方程吗？')
    _check_retained_bindings(kept,'用a表示红球、b表示蓝球，怎样代入检验两条方程？')
    _check_retained_bindings(kept,'红球与蓝球的个数之差如何用a和b表示？')
