"""Tests of wire shape alone. All values are small synthetic compiler submissions."""
from copy import deepcopy
import pytest
from audit.v3_vceg.v3.gate1_v3.compiler_admission import normalize_wire
from audit.v3_vceg.v3.gate1_v3.formal_gen_v3 import _graph


def _body():
    return {'symbols':[{'name':'x','domain':'integer'}],
            'constraints':[{'expression':'x==3+5'}],
            'requested_slots':[{'role':'blank_1','expression':'x','unit':'','stem_span':'求和'}],
            'solution':{'steps':[{'id':'s','operation':'add','expression':'3+5','output':['x']}],
                        'requested_outputs':[{'slot':'blank_1','expression':'x'}]},
            'objective':{'sense':'exact','expression':None},'domain':'algebra','invariants':[]}


def test_bare_graph_vs_wrapped_graph_idempotent():
    raw=_body()
    original=deepcopy(raw)
    n=normalize_wire(raw,'求和',False)
    assert n==normalize_wire({'graph':raw},'求和',False)==normalize_wire(n,'求和',False)
    assert n['graph']['solution']['steps'][0]['output']=='x'
    assert n['graph']['solution']['requested_outputs']==['x']
    assert raw==original
    for extra in ('population','extra'):
        with pytest.raises(ValueError):
            normalize_wire({**raw,extra:{}},'求和',False)


def test_population_requested_cells_even_singletons_stay_arrays():
    raw={'requested':['11'],'request_span':'both','unit':'','sense':'maximize',
         'measures':[{'cells':['01','11'],'relation':'==','value':8,'span':'8'}]}
    n=normalize_wire(raw,'8, both?',True)
    assert n=={'population':raw}
    with pytest.raises(ValueError):
        normalize_wire({**raw,'other_conditions':[]},'8, both?',True)


def test_step_with_multiple_or_zero_outputs_remains_invalid():
    raw=_body()
    for bad in ([],['x','y']):
        raw['solution']['steps'][0]['output']=bad
        with pytest.raises(ValueError,match='requires one scalar'):
            normalize_wire(raw,'求和',False)
    raw=_body()
    raw['solution']['requested_outputs'][0]['slot']='blank_2'
    with pytest.raises(ValueError,match='binding'):
        normalize_wire(raw,'求和', False)


def test_backslash_escape_requires_exact_unique_source_interval():
    s=r'3\times5'; bad=r'3\\times5'
    raw=_body()
    raw['requested_slots'][0]['stem_span']=bad
    assert normalize_wire(raw,s,False)['graph']['requested_slots'][0]['stem_span']==s
    with pytest.raises(ValueError,match='several source intervals'):
        normalize_wire(raw,s+' '+s,False)
    assert normalize_wire(raw,'other source',False)['graph']['requested_slots'][0]['stem_span']==bad


def test_repeated_slot_aliases_must_agree_with_the_existing_binding():
    raw=_body()
    slot=raw['requested_slots'][0]
    for repeated in (dict(slot),{'role':'blank_1','expression':'x'}, {'name':'x','value_expression':'x'}):
        raw['solution']['requested_outputs']=[repeated]
        assert normalize_wire(raw,'求和',False)['graph']['solution']['requested_outputs']==['x']
    for changed in ({**slot,'unit':'other'},{'name':'x','value_expression':'other'}):
        raw['solution']['requested_outputs']=[changed]
        with pytest.raises(ValueError,match='binding'):
            normalize_wire(raw,'求和',False)


def test_graph_normal_entry_preserves_legal_optional_defaults_and_stem_binding():
    graph=_body()
    graph.pop('domain')
    graph.pop('objective')
    graph.pop('invariants')
    graph['stem']='求和'
    assert _graph(graph,'求和',False)==_graph({'graph':graph},'求和',False)
    with pytest.raises(ValueError,match='stem differs'):
        _graph(graph,'different source',False)
    with pytest.raises(ValueError,match='no executable'):
        _graph({'unsupported':'missing public relation'},'求和',False)
    with pytest.raises(ValueError,match='exclusive'):
        _graph({'unsupported':'missing public relation','graph':graph},'求和',False)
