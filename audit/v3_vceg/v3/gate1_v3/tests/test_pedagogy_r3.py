"""Flat-math results stay authoritative when a teaching graph fails admission."""
from dataclasses import replace

from audit.v3_vceg.v3.formal_v3 import (ConstraintNode, ExecutableProblemGraph, ObjectiveSpec,
                                        RequestedSlot, SymbolSpec, solve_graph)
from audit.v3_vceg.v3.formal_v3.transfer_verify_v3 import verify_transfer_v3, PartitionAdaptation
from audit.v3_vceg.v3.gate1_v3.pedagogy_r3 import attach_pedagogy, pedagogical_view, transfer_flat


def graph(symbols=(),constraints=(),requested=(),sense='exact',objective=None,stem='public'):
    return ExecutableProblemGraph(symbols=tuple(symbols),constraints=tuple(map(ConstraintNode,constraints)),
        requested_slots=tuple(RequestedSlot(f'blank_{i}',expr) for i,expr in enumerate(requested)),
        objective=ObjectiveSpec(sense,objective),stem=stem)


def pair(g,draft=None):
    res=solve_graph(g,timeout_ms=4000).to_dict()
    assert res['status']=='VERIFIED', res
    original={'primary':g.to_dict(),'independent':g.to_dict(),
              'alignment':{'status':'VERIFIED','primary_result':res,'independent_result':res}}
    def ask(stage,system,packet):
        assert stage=='pedagogy/target' and 'result' not in packet and 'witness' not in packet
        assert draft is not None
        return draft
    p=attach_pedagogy(ask,'target',original)
    assert original['primary']==p['primary']==g.to_dict() and 'pedagogy' not in original
    return p


def transfer(a,b):
    def unused(*args):
        raise AssertionError('unique pair needs no model mapping')
    t, cert, prop=transfer_flat(unused,a,b)
    assert t['status']=='VERIFIED', t['reason']
    return cert,prop


def test_flat_factorization_matches_the_distributive_identity_without_decomposition_call():
    a=pair(graph(requested=['6*5+9*4']))
    b=pair(graph(requested=['8*3+12*5+16*7']))
    cert,_=transfer(a,b)
    assert cert.operation=='factor'
    assert any('parameterized distributive identity'==q['name'] for q in cert.obligations)


def test_two_category_weighted_totals_preserve_swapped_output_roles():
    def counts(n,w,rs):
        return pair(graph([SymbolSpec(x,'integer',0) for x in ['x','y']],
                    [f'y+x=={n}',f'5*y+3*x=={w}'],rs))
    a,b=counts(10,36,['x','y']),counts(8,34,['y','x'])
    cert,_=transfer(a,b)
    assert cert.operation=='assume_one_type' and cert.licensed_witness_numerals==['3','5']
    assert pedagogical_view(b)['primary']['solution']['requested_outputs']==['y','x']


def test_count_arity_and_order_refuted_by_native_counterfactuals():
    def parts(n,axes,ordered):
        cons=['+'.join(axes)+'=='+str(n)]+([] if ordered else [f'{a}>={b}' for a,b in zip(axes,axes[1:])])
        return pair(graph([SymbolSpec(x,'integer',1,n) for x in axes],cons,['count'],'count'))
    a,b=parts(5,['m','n'],True),parts(8,['a','b','c'],False)
    _,prop=transfer(a,b)
    ag,tg=(ExecutableProblemGraph.from_dict(pedagogical_view(p)['primary']) for p in (a,b))
    for wrong in (PartitionAdaptation(4,False),PartitionAdaptation(3,True)):
        assert verify_transfer_v3(ag,tg,replace(prop,partition=wrong)).status=='REFUTED'


def test_relative_speed_reparameterized_and_optimal_boundary_attainment():
    a=pair(graph(requested=['(9-5)*4'],stem='快9慢5，用4小时'),{
        'operation':'relative_speed','givens':{'f':9,'s':5,'t':4},
        'steps':[['rel','f-s'],['gap','rel*t']],'outputs':['gap']})
    b=pair(graph([SymbolSpec('v','real',0)],['(v-8)*3 >= 12'],['v'],'minimize','v',
                 '慢速8，间隔12，限时3'),{'operation':'relative_speed','givens':{'slow':8,'gap':12,'t':3},
        'steps':[['rel','gap/t'],['speed','slow+rel']],'outputs':['speed']})
    cert,_=transfer(a,b)
    assert cert.operation=='relative_speed'
    assert b['pedagogy']['primary']['obligations'][0]['domain']=='optimal'


def test_union_requires_a_path_to_requested_total_including_outsiders():
    def body(outside,omit):
        target='8+7-4'+('+3' if outside else '')
        givens={'first':8,'second':7,'both':4}
        steps=[['union','first+second-both']]
        if outside and not omit:
            givens['out']=3
            steps.append(['population','union+out'])
        return pair(graph(requested=[target],stem='8人或7人，重复4人，另有3人。'),{
            'operation':'inclusion_exclusion','givens':givens,'steps':steps,'outputs':[steps[-1][0]]})
    a,b=body(False,False),body(True,False)
    cert,_=transfer(a,b)
    assert cert.operation=='inclusion_exclusion'
    wrong=body(True,True)
    assert wrong['alignment']['status']=='VERIFIED' and wrong['pedagogy']['primary']['status']=='UNKNOWN'
    rejected,*_=transfer_flat(None,a,wrong)
    assert rejected['status']=='UNKNOWN'


def test_no_pedagogical_call_on_unknown_alignment():
    raw={'primary':None,'independent':None,'alignment':{'status':'UNKNOWN'}}
    assert attach_pedagogy(None,'target',raw) is raw


def test_operation_cues_leave_a_factorization_decision_to_the_learner():
    from audit.v3_vceg.v3.formal_v3.work_left_guard import check_work_left
    p=pair(graph(requested=['8*3+12*5+16*7']))
    enhanced=ExecutableProblemGraph.from_dict(pedagogical_view(p)['primary'])
    hint='你能改写哪个因数，让共同因数显出来？'
    protected=dict(zip(enhanced.solution.requested_outputs,p['alignment']['primary_result']['answers']))
    assert check_work_left(enhanced.solution,{},(),hint,protected_answers=protected).status=='MEANINGFUL_WORK_PRESERVED'


def test_signed_binary_selectors_to_subset_carries_full_objective_and_rejects_wrong_weights():
    aa=graph([SymbolSpec(n,'integer',0,1) for n in ('a','b')],
             ['15-2*(3*a+5*b)==9'],['3*a+5*b'],stem='15，3，5，9')
    gg=graph([SymbolSpec(n,'integer',0,1) for n in ('a','b','c')],
             ['12-2*(2*a+3*b+5*c)==2'],['(1+a)*(1+2*b)*(1+4*c)'],
             'maximize','(1+a)*(1+2*b)*(1+4*c)',stem='12，2，3，5')
    ad={'operation':'signed_balance','positive_total':'15','signed_total':'9','weights':{'a':3,'b':5}}
    gd={'operation':'signed_balance','positive_total':'12','signed_total':'2','weights':{'a':2,'b':3,'c':5}}
    a,b=pair(aa,ad),pair(gg,gd)
    assert b['pedagogy']['primary']['status']=='VERIFIED',b['pedagogy']
    cert,_=transfer(a,b)
    assert cert.operation=='signed_balance'
    import pytest
    from audit.v3_vceg.v3.gate1_v3.pedagogy_r3 import _signed
    with pytest.raises(ValueError,match='correspondence'):
        _signed(gg,b['alignment']['primary_result'],{**gd,'weights':{'a':3,'b':2,'c':5}})


def test_ratio_allocation_must_continue_from_final_holding_to_requested_change():
    def share(stem,req,givens,steps):
        return pair(graph(requested=[req],stem=stem),
                    {'operation':'ratio_share','givens':givens,'steps':steps,'outputs':[steps[-1][0]]})
    a=share('7与9合计，3倍','(7+9)*3/(3+1)',{'sum':'7+9','r':3},[['major','sum*r/(r+1)']])
    b=share('原为9与12，2倍','(9+12)*2/(2+1)-9',{'sum':'9+12','r':2,'start':9},
            [['major','sum*r/(1+r)'],['change','major-start']])
    _,prop=transfer(a,b)
    ag,tg=(ExecutableProblemGraph.from_dict(pedagogical_view(p)['primary']) for p in (a,b))
    cut=verify_transfer_v3(ag,tg,replace(prop,path=prop.path[:-1]))
    assert cut.status=='REFUTED' and 'requested blank' in cut.reason


def test_unique_public_signs_remain_ordered_from_canonical_binary_equation():
    bits=[SymbolSpec(f'take_{v}','integer',0,1) for v in (3,5,7)]
    a=pair(graph(bits,['9+3*(1-2*take_3)+5*(1-2*take_5)+7*(1-2*take_7)==8'],
                 ['1-2*take_7','1-2*take_3','1-2*take_5'],stem='9 3 5 7 = 8'))
    ans=a['pedagogy']['primary']
    assert ans['status']=='VERIFIED' and ans['source']=='deterministic',ans
    assert ans['solver_result']['answers']==[1,-1,-1]
    assert len(ans['graph']['solution']['requested_outputs'])==3
    t=pair(graph(bits,['9+3*(1-2*take_3)+5*(1-2*take_5)+7*(1-2*take_7)==8'],
                 ['(1+2*take_3)*(1+4*take_5)*(1+6*take_7)'],'maximize',
                 '(1+2*take_3)*(1+4*take_5)*(1+6*take_7)',stem='9 3 5 7 = 8'))
    cert,_=transfer(a,t)
    assert cert.operation=='signed_balance' and len(ans['graph']['requested_slots'])==3
