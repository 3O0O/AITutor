"""Blind source compilers and independently executed, private operation receipts."""
from __future__ import annotations

import ast
from dataclasses import asdict
import re

from audit.v3_vceg.formal.op_map import verify_operation_mapping
from ..formal_v3.ir import ExecutableProblemGraph, SymbolSpec
from ..formal_v3.normalized_v2_adapter import normalized_spec, verify_normalized_v2
from ..formal_v3.transfer_verify_v3 import (
    FactorWitness, PartitionAdaptation, TransferProposal, verify_transfer_v3,
)


from .transport_v3 import InvalidModelReply
from .compiler_contracts import DECLARATIVE, RELATIONAL, MAPPING
from .projection_v3 import compare_blind_graphs
from ..formal_v3.dual_align_v3 import _check_source
from ..formal_v3.ir import active_invariants
from ..formal_v3.sandbox_solver import solve_graph
from .compiler_admission import citation, normalize_graph, normalize_wire

_CELLS = ('neither', 'second_only', 'first_only', 'both')


def _population_graph(program, stem, independent):
    regions = {'universe':(0,1,2,3), 'first':(2,3), 'second':(1,3),
               'both':(3,), 'neither':(0,), 'first_only':(2,),
               'second_only':(1,), 'union':(1,2,3)}
    def total(selector):
        if independent:
            if (not isinstance(selector,list) or not selector or
                    any(s not in ('00','01','10','11') for s in selector) or
                    len(set(selector)) != len(selector)):
                raise ValueError('invalid truth-cell selector')
            indices = sorted(int(s,2) for s in selector)
        else:
            indices = regions[selector]
        return '+'.join(_CELLS[i] for i in indices)

    required = {'measures','requested','sense','request_span','unit'}
    if set(program) != required:
        raise ValueError(f'population fields must be {sorted(required)}')
    equations = []
    for measure in program['measures']:
        selector_key = 'cells' if independent else 'region'
        if set(measure) != {'value','span','relation',selector_key}:
            raise ValueError('measurement needs a selector, value, source span and relation')
        value, span, op = (measure[k] for k in ('value','span','relation'))
        span = citation(span, stem)
        if (type(value) is not int or value < 0 or not span or span not in stem or
                str(value) not in re.findall(r'\d+', span) or op not in ('==','<=','>=')):
            raise ValueError('population measurement needs one cited public integer, valid selector and relation')
        equations.append((total(measure[selector_key]), op, value))
    span = citation(program['request_span'], stem)
    sense = program['sense']
    if not equations or not span or span not in stem or sense not in ('minimize','maximize','exact'):
        raise ValueError('missing grounded population request, measurements or objective')
    expr = total(program['requested'])
    used = {cell for ex in [expr, *(e[0] for e in equations)] for cell in ex.split('+')}
    symbols = [{'name':k,'role':k,'domain':'integer','lower':0} for k in _CELLS if k in used]
    cons = [f'{proj} {op} {value}' for proj,op,value in equations]
    steps = []
    slot = expr
    # A finite-measure identity works on any two labelled sets. The model must
    # actually have supplied both marginal counts and the overlap. Preserve all
    # original equations and prove every added relation again before transfer.
    fixed = {proj for proj,op,_ in equations if op == '=='}
    first, second = 'first_only+both', 'second_only+both'
    union, universe = 'second_only+first_only+both', '+'.join(_CELLS)
    if sense == 'exact' and {first,second,'both'} <= fixed and (expr == union or expr == universe and 'neither' in fixed):
        for name,proj in (('first_total',first),('second_total',second)):
            symbols.append({'name':name,'domain':'integer','lower':0})
            cons.append(f'{name} == {proj}')
            cons.extend(f'{name} == {value}' for ex,op,value in equations if ex == proj and op == '==')
        symbols.append({'name':'union_total','domain':'integer','lower':0})
        rhs = 'first_total + second_total - both'
        cons.append(f'union_total == {rhs}')
        steps.append({'id':'join','operation':'inclusion_exclusion','expression':rhs,'output':'union_total',
                      'inputs':['first_total','second_total','both'],'cues':['重复计算','重叠部分']})
        slot = 'union_total'
        if expr == universe:
            symbols.append({'name':'population_total','domain':'integer','lower':0})
            cons.append('population_total == union_total + neither')
            steps.append({'id':'include_outside','operation':'add_outside','expression':'union_total + neither',
                          'output':'population_total','inputs':['union_total','neither'],'cues':['两者之外']})
            slot = 'population_total'
    graph = ExecutableProblemGraph.from_dict({
        'domain':'set_regions', 'stem':stem,'symbols':symbols,
        'constraints':[{'expression':ex} for ex in cons],
        'objective':{'sense':sense,'expression':None if sense=='exact' else expr},
        'solution':{'steps':steps, 'requested_outputs':[slot] if steps else []},
        'requested_slots':[{'role':'blank_1','unit':program['unit'],'expression':slot,'stem_span':span}]})
    graph.validate_structure()
    return graph


def _graph(raw, stem, independent):
    raw = normalize_wire(raw,stem,independent)
    if 'unsupported' in raw:
        raise ValueError('no executable relation submitted')
    if 'population' in raw:
        if set(raw) != {'population'}:
            raise ValueError('the population encoding is a single top-level object')
        return _population_graph(raw['population'], stem, independent)
    if independent:
        allowed = {'domain','axes','accept','project','reduce','invariants','steps','outputs'}
        if set(raw) - allowed:
            raise ValueError(f'unrecognized search fields: {sorted(set(raw)-allowed)}; allowed: {sorted(allowed)}')
        spec = dict(domain=raw['domain'], symbols=raw['axes'],
                    constraints=[{'expression': x} for x in raw['accept']],
                    requested_slots=raw['project'], objective=raw['reduce'],
                    invariants=raw.get('invariants',[]),
                    solution={'steps': raw['steps'], 'requested_outputs': raw['outputs']})
    else:
        if set(raw) != {'graph'}:
            raise ValueError('declarative encoding needs exactly one top-level graph')
        spec = dict(raw['graph'])
    if 'stem' in spec and spec['stem'] != stem:
        raise ValueError('submitted stem differs from public source')
    graph = normalize_graph(spec, stem)
    if not graph.requested_slots or not graph.solution.steps:
        raise ValueError('missing requested projection or solution steps')
    # Refuse a constant-answer projection, including a constant-only definition
    # hidden behind the requested symbol. A closed arithmetic expression can be
    # executed, but replacing a calculation by its guessed result is ungrounded.
    for slot in graph.requested_slots:
        expr = ast.parse(slot.expression, mode='eval').body
        if isinstance(expr, ast.Constant):
            raise ValueError('requested projection is a bare constant')
        if isinstance(expr, ast.Name) and graph.objective.sense != 'count':
            output = next((s for s in graph.symbols if s.name == expr.id), None)
            if output and output.lower is not None and output.lower == output.upper:
                raise ValueError('requested coordinate fixed by a bound')
            for relation in graph.constraints:
                parts = re.fullmatch(r'\s*([A-Za-z_]\w*)\s*==\s*([+-]?\d+(?:\.\d+)?)\s*', relation.expression)
                if parts and parts[1] == expr.id:
                    raise ValueError('requested coordinate supplied as a bare constant')
    return graph


def compiler_packet(stem, options=None, feedback=None):
    packet = {'stem':stem, 'options':options or {},
              'clauses':[m.group(0).strip() for m in re.finditer(r'[^，,。．；;？?！!]+',stem) if m.group(0).strip()]}
    if feedback is not None:
        packet['compiler_feedback'] = feedback
    return packet


def _compile_side(ask, stage, side, system, stem, options):
    independent = side == 'independent'
    attempts = []
    last_graph = result = None
    for trial in range(3):
        key = stage + '/' + side + (f'/repair_{trial}' if trial else '')
        packet = compiler_packet(stem, options, feedback=attempts[-1]['diagnostic'] if trial else None)
        last_graph = result = None
        try:
            raw = ask(key,system,packet)
        except InvalidModelReply:
            attempts.append({'stage':key,'admitted':False,'diagnostic':'invalid model JSON object'})
            continue
        try:
            last_graph = _graph(raw,stem,independent)
            issues = _check_source(last_graph,stem)
            if issues:
                raise ValueError('; '.join(issues[:3]))
            result = solve_graph(last_graph, timeout_ms=4000)
            if result.status != 'VERIFIED':
                raise ValueError(f'solver {result.status}: {result.reason or "submitted constraints have no feasible assignment"}')
        except (KeyError,TypeError,ValueError,SyntaxError,AttributeError,ArithmeticError,IndexError,RecursionError) as exc:
            diagnostic = (f'missing required field {exc}' if isinstance(exc,KeyError) else str(exc))[:640]
            attempts.append({'stage':key,'admitted':False,'diagnostic':diagnostic})
        else:
            attempts.append({'stage':key,'admitted':True,'graph_sha256':last_graph.sha256})
            return last_graph, result, attempts
    return None, result, attempts


def compile_pair(ask, stage, stem, options=None):
    primary, p_result, primary_attempts = _compile_side(ask,stage,'primary',DECLARATIVE,stem,options)
    independent, i_result, independent_attempts = _compile_side(ask,stage,'independent',RELATIONAL,stem,options)
    traces = {'primary':primary_attempts, 'independent':independent_attempts}
    if primary is not None and independent is not None:
        alignment = compare_blind_graphs(primary,independent,stem=stem,timeout_ms=4000)
    else:
        errors = [{'field':'compilation','side':side,'reason':attempts[-1]['diagnostic']}
                  for side,attempts in traces.items() if not attempts[-1]['admitted']]
        alignment = {'status':'UNKNOWN','conflicts':errors,
                     'primary_result':p_result.to_dict() if p_result else None,
                     'independent_result':i_result.to_dict() if i_result else None}
    return {'primary':primary.to_dict() if primary else None,
            'independent':independent.to_dict() if independent else None,
            'alignment':alignment,'compilation_attempts':traces}


def _factor_witness(step):
    """Read the submitted factorization verbatim, leaving divisibility to the verifier."""
    term = ast.parse(step.expression,mode='eval').body
    if not isinstance(term,ast.BinOp) or not isinstance(term.op,ast.Mult):
        raise ValueError('factor step must be a factored product')
    for factor, total in ((term.left, term.right),(term.right, term.left)):
        if isinstance(factor,ast.Constant) and type(factor.value) is int:
            def addends(node):
                if isinstance(node,ast.BinOp) and isinstance(node.op,ast.Add):
                    return addends(node.left) + addends(node.right)
                return [ast.unparse(node)]
            return {'factor':factor.value,'quotients':addends(total)}
    raise ValueError('factor step has no explicit integer factor')


def _proposal_defaults(fields, anchor, target):
    # Infer only mechanically unambiguous wire fields from the actual graphs.
    # The universal transfer verifier independently checks the resulting proposal.
    steps = []
    for graph, side, path_key in ((anchor,'anchor','anchor_path'),(target,'target','path')):
        candidates = [s for s in graph.solution.steps if s.id == fields[side+'_step']]
        if len(candidates) != 1 or candidates[0].operation != fields['operation']:
            raise ValueError(f'{side} selected step does not implement the requested operation')
        selected = candidates[0]
        steps.append(selected)
        if path_key not in fields:
            fields[path_key] = [s.id for s in graph.solution.steps[graph.solution.steps.index(selected):]]
    ai, ti = active_invariants(anchor), active_invariants(target)
    fields.setdefault('changed_conditions',{k:ti.get(k) for k in sorted(set(ai)|set(ti)) if ai.get(k)!=ti.get(k)})
    operation = fields['operation']
    if operation == 'factor':
        for side, step in zip(('anchor','target'),steps):
            if side+'_factor' not in fields:
                fields[side+'_factor'] = _factor_witness(step)
    if operation == 'count_parts' and 'partition' not in fields:
        varying = [s for s in target.symbols if s.lower is None or s.lower != s.upper]
        fields['partition'] = {'parts':len(varying),'distinguishable':ti['containers_distinguishable'],
                               'minimum':0 if ti.get('allow_empty_parts',False) else 1}
    signatures = {'signed_balance':('positive_total','negative_sum','signed_total'),
                  'assume_one_type':('count','base_rate','baseline_total')}
    if operation in signatures and not any(fields.get(k) for k in ('symbols','anchor_bindings','target_bindings')):
        fields['symbols'] = [{'name':r,'domain':'integer'} for r in signatures[operation]]
        for side, graph in (('anchor',anchor),('target',target)):
            bindings = {s.name:s.role for s in graph.symbols if s.role in signatures[operation]}
            if len(bindings)!=len(signatures[operation]) or len(set(bindings.values())) != len(bindings):
                raise ValueError(f'{side} lacks unique named operation coordinates')
            fields[side+'_bindings'] = bindings


def propose_transfer(ask, source_pair, target_pair):
    if source_pair is None or any(p['alignment']['status'] != 'VERIFIED' for p in (source_pair,target_pair)):
        return {'status':'UNKNOWN','reason':'missing pinned anchor or blind alignment'}, None, None
    raw = ask('transfer', MAPPING, {'anchor':source_pair['primary'],'target':target_pair['primary']})
    if 'unsupported' in raw:
        return {'status':'UNKNOWN','reason':str(raw['unsupported'])[:500]}, None, None
    try:
        fields = dict(raw['proposal'])
        anchor, target = (ExecutableProblemGraph.from_dict(p['primary']) for p in (source_pair,target_pair))
        _proposal_defaults(fields,anchor,target)
        for key in ('path','domain','anchor_path'):
            if key in fields:
                if not isinstance(fields[key], list):
                    raise ValueError('expected proposal array')
                fields[key] = tuple(fields[key])
        fields['symbols'] = tuple(SymbolSpec.from_dict(s) for s in fields.get('symbols', []))
        for side in ('anchor_factor','target_factor'):
            if fields.get(side) is not None:
                witness = fields[side]
                fields[side] = FactorWitness(witness['factor'], tuple(witness['quotients']))
        if fields.get('partition') is not None:
            fields['partition'] = PartitionAdaptation(**fields['partition'])
        proposal = TransferProposal(**fields)
        cert = verify_transfer_v3(anchor,target,proposal,timeout_ms=4000)
        return {**cert.to_dict(), 'proposal':asdict(proposal), 'operation_cues':raw.get('operation_cues',[]), 'bridge_cues':raw.get('bridge_cues',[])}, cert, proposal
    except (TypeError, KeyError, ValueError, AttributeError) as exc:
        return {'status':'UNKNOWN','reason':'invalid submitted transfer: '+str(exc)[:500]}, None, None


def normalized_check(row, stem):
    """Execute the frozen six-family solver on the original independent compilations."""
    base = row['baseline']
    primary = base['initial_primary']['spec']
    secondary = base['spec_independent']
    result = verify_normalized_v2(primary, secondary, stem=stem)
    alignment = asdict(result)
    mapping = row['proposed_mapping']
    if result.aligned and row['anchor'] and mapping:
        submitted = {k:v for k,v in mapping.items() if k != 'similarity_score'}
        transfer = asdict(verify_operation_mapping(normalized_spec(row['anchor']['anchor_spec']),
                                                  normalized_spec(primary), submitted))
    else:
        transfer = {'status':'UNKNOWN','reason':'missing pinned evidence, mapping or normalized blind alignment'}
    return {'alignment':alignment,'transfer':transfer}


def compile_math_pair(ask, stage, stem, options=None):
    """Compile and align the two blind math programs before deriving a teaching path."""
    from .flat_math_v3 import compile_pair as compile_math
    from .pedagogy_r3 import attach_pedagogy
    # Preserve deterministic strategy witnesses (such as integer common factors).
    # Open subgraph discovery consumes the blind math graphs without a teaching call.
    return attach_pedagogy(None,stage,compile_math(ask,stage,stem,options))
