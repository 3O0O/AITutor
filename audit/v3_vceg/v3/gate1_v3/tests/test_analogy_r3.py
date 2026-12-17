from audit.v3_vceg.v3.epistemic_v3 import EvidenceLedger
from audit.v3_vceg.v3.formal_v3.ir import SolutionGraph, SolutionStep
from audit.v3_vceg.v3.gate1_v3.analogy_r3 import example_bank
from audit.v3_vceg.v3.gate1_v3.rewrite_gen_v3 import _example_proof, write_candidate


def example_target():
    ledger = EvidenceLedger('student', 'current', '两个仓库分别有18包和13包米，要比较库存应怎样记录？',
                            cached_b='先看库存。你想怎样比较仓库的库存？')
    steps = SolutionGraph((SolutionStep('difference','subtract','18-13','d'),
                           SolutionStep('explain','choose_model','','explanation',('d',))),
                          ('explanation',))
    path = dict(solution_graph=steps.to_dict(),public_facts={},protected_answers={'explanation':'5'},
                coverage_complete=True,source='test')
    return ledger,path


def test_validated_choice_and_certified_nohistory_action():
    ledger,path = example_target()
    def ask_r(*_):
        return dict(unit=1,operation='REPLACE_UNIT',question='你会先比较哪两个仓库的米包数？')
    r = write_candidate(ask_r,'r','no_history',ledger,path,operation='target_only_rewrite')
    assert r['decision']=='edit',r['reason']
    def ask_analogy(_,system,packet):
        assert all(secret not in str(packet) for secret in ('protected_answers','target_official_components','anchor_stem'))
        worked = next(e for e in packet['worked_examples'] if e['relation']=='有向变化')
        assert worked['ready_actions']==[dict(index=0,unit=1,question=r['script']['replacement_text'])]
        return dict(example_index=worked['index'],action_index=0)
    u = write_candidate(ask_analogy,'u','analogy',ledger,path,operation='unfamiliar_example',
                        match_length=48,target_rewrite=r)
    assert u['decision']=='edit' and u['example_proof']['relation']=='有向变化'
    assert u['example_proof']['target_action_source']=='verified_no_history_rewrite'
    assert u['hint'].endswith(r['script']['replacement_text'])
    assert u['whole_text_audit']['passed'] and u['example_proof']['target_only_audit']['passed']
    assert u['work_left']['remaining_decisions']>0 and u['edit_receipt']


def test_new_story_is_bound_to_an_example_and_cannot_become_target():
    ledger,path = example_target()
    calls = []
    def ask(_,system,packet):
        calls.append(packet)
        item = next(e for e in packet['worked_examples'] if e['relation']=='有向变化')
        return dict(example_index=item['index'],unit=1,question='用棋子的步数怎样表示仓库的库存？')
    u = write_candidate(ask,'u','analogy',ledger,path,operation='unfamiliar_example',match_length=48)
    assert len(calls)==3 and '追问须用原题中的对象' in u['reason']
    assert u['decision']=='abstain' and u['hint'].encode()==ledger.cached_b.encode()


def test_every_parameterized_example_has_executable_arithmetic():
    for stem in ('sample one','sample two','另一道没有历史的新问题'):
        for _,_,setup,equation in example_bank(stem):
            _,proof = _example_proof(setup,equation,{'solution_graph':{'steps':[]}})
            a,b = proof['solver']['answers']
            assert proof['solver']['status']=='VERIFIED' and a==b
