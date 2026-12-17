"""Validate a single submission and normalize equivalent wire spellings before execution."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import fields
from fractions import Fraction
import re
import unicodedata

from ..formal_v3.ir import (ExecutableProblemGraph, SymbolSpec, ConstraintNode, ObjectiveSpec,
                            RequestedSlot, SolutionGraph, SolutionStep, DomainInvariant)
from ..formal_v3.sandbox_solver import Expression, normalize_expression


_GRAPH = {f.name for f in fields(ExecutableProblemGraph)}
_REQUIRED_GRAPH = {'symbols','constraints','requested_slots','solution'}
_POPULATION = {'measures','requested','sense','request_span','unit'}
_SEARCH = {'axes','accept','project','reduce','domain','invariants','steps','outputs'}


def _scalars(obj, names, location):
    if not isinstance(obj,dict):
        raise ValueError(f'{location} must be an object')
    for key in names:
        value = obj.get(key)
        if isinstance(value,list):
            if len(value) != 1 or isinstance(value[0],(dict,list)):
                raise ValueError(f'{location}.{key} requires one scalar, found array of length {len(value)}')
            obj[key] = value[0]


def _tex_citation(obj, key, stem):
    span = obj.get(key)
    if not isinstance(span,str) or span in stem or '\\\\' not in span:
        return
    reduced = span.replace('\\\\','\\')
    first = stem.find(reduced)
    if first >= 0:
        if stem.find(reduced, first+1) >= 0:
            raise ValueError(f'{key} with a duplicate escape matches several source intervals')
        obj[key] = stem[first:first+len(reduced)]


def _steps(rows):
    for i, row in enumerate(rows):
        _scalars(row, ('id','operation','expression','output','meaningful'),f'steps[{i}]')


def _ordered_outputs(outputs, slots):
    if not isinstance(outputs,list) or not isinstance(slots,list) or len(outputs) != len(slots):
        return
    for i,(out,slot) in enumerate(zip(outputs,slots)):
        if isinstance(out,dict):
            # The ordinal slot and its public role must identify the same entry.
            # Only its expression is a terminal output identifier in SolutionGraph.
            if not isinstance(slot,dict):
                raise ValueError(f'missing ordered slot {i}')
            value = out.get('expression')
            if out == slot:
                pass    # Complete repetition of the immutable ordered Slot record.
            elif set(out) in ({'slot','expression'},{'role','expression'}):
                if out.get('role',out.get('slot')) != slot.get('role'):
                    raise ValueError(f'ordered output {i} has a conflicting slot binding')
            elif (set(out) == {'name','value_expression'} and out['name'] ==
                  out['value_expression'] == slot.get('expression')):
                value = out['name']
            else:
                raise ValueError(f'ordered output {i} has conflicting or additional binding fields')
            if not isinstance(value,str) or not value.isascii() or not value.isidentifier():
                raise ValueError(f'ordered output {i} requires a symbol identifier')
            outputs[i] = value


def normalize_wire(raw, stem, independent):
    """Return an equivalent wire value, preserving every constraint and all slot order."""
    if not isinstance(raw,dict) or not isinstance(stem,str):
        raise ValueError('expected a compiler object and a public stem')
    data = deepcopy(raw)
    keys = set(data)
    if 'unsupported' in keys:
        if keys != {'unsupported'}:
            raise ValueError('unsupported is an exclusive result variant')
        return data
    if keys == _POPULATION:
        data = {'population':data}
    elif not independent and _REQUIRED_GRAPH <= keys and keys <= _GRAPH:
        data = {'graph':data}
    if 'population' in data:
        if set(data) != {'population'} or not isinstance(data['population'],dict) or set(data['population']) != _POPULATION:
            raise ValueError('expected a single complete population object')
        prog = data['population']
        scalar_keys = ('sense','request_span','unit') if independent else ('requested','sense','request_span','unit')
        _scalars(prog,scalar_keys,'population')
        _tex_citation(prog,'request_span',stem)
        for i, measure in enumerate(prog['measures']):
            scalar_keys = ('relation','value','span') if independent else ('region','relation','value','span')
            _scalars(measure, scalar_keys,f'population.measures[{i}]')
            _tex_citation(measure,'span',stem)
        return data
    if independent:
        if not keys <= _SEARCH or not {'axes','accept','project','reduce','steps','outputs'} <= keys:
            raise ValueError(f'unexpected search fields: {sorted(keys)}')
        axes, slots = data['axes'], data['project']
        _scalars(data['reduce'],('sense','expression'),'reduce')
        _scalars(data,('domain',),'search')
        _steps(data['steps'])
        _ordered_outputs(data['outputs'],slots)
        invariants = data.get('invariants',[])
    else:
        if set(data) != {'graph'} or not isinstance(data['graph'],dict):
            raise ValueError('expected one graph object or its exact documented fields')
        graph = data['graph']
        if not set(graph) <= _GRAPH or not _REQUIRED_GRAPH <= set(graph):
            raise ValueError(f'unexpected graph fields: {sorted(set(graph))}')
        axes, slots = graph['symbols'], graph['requested_slots']
        for i, con in enumerate(graph['constraints']):
            _scalars(con,('expression',),f'constraints[{i}]')
        if 'objective' in graph:
            _scalars(graph['objective'],('sense','expression'),'objective')
        _scalars(graph,('domain',),'graph')
        _steps(graph['solution']['steps'])
        _ordered_outputs(graph['solution']['requested_outputs'],slots)
        invariants = graph.get('invariants',[])
    for i, inv in enumerate(invariants):
        _scalars(inv,('name','value','scope'),f'invariants[{i}]')
    for i, axis in enumerate(axes):
        _scalars(axis,('name','domain','lower','upper','role','time_index','unit','stem_span'),f'symbols[{i}]')
        _tex_citation(axis,'stem_span',stem)
    for i, slot in enumerate(slots):
        _scalars(slot,('role','expression','unit','time_index','stem_span'),f'slots[{i}]')
        _tex_citation(slot,'stem_span',stem)
    return data


def record(value, cls, location):
    if not isinstance(value, dict):
        raise ValueError(f'{location} must be an object')
    allowed = {item.name for item in fields(cls)}
    extra = sorted(set(value) - allowed)
    if extra:
        raise ValueError(f'{location}: unexpected {extra}. Allowed fields: {sorted(allowed)}')
    return value


def _strip_markup(text):
    return re.sub(r'[\s$]', '', unicodedata.normalize('NFKC', text))


def citation(span, stem):
    """Recover exact source bytes only on an unambiguous typographical match."""
    if not isinstance(span, str):
        raise ValueError('stem_span must be text')
    if not span or span in stem:
        return span
    for a, b in [('"','"'),('“','”'),("'","'")]:
        if span.startswith(a) and span.endswith(b):
            span = span[len(a):-len(b)]
            break
    if span in stem:
        return span
    query = _strip_markup(span)
    positions = [i for i, ch in enumerate(stem) for _ in _strip_markup(ch)]
    text = ''.join(_strip_markup(ch) for ch in stem)
    start = text.find(query)
    if query and start >= 0 and text.find(query, start+1) < 0:
        return stem[positions[start]:positions[start+len(query)-1]+1]
    raise ValueError(f'stem_span has no unique verbatim source match: {span[:100]!r}. Copy a supplied public clause.')


def symbol(raw, path, stem):
    obj = dict(record(raw, SymbolSpec, path))
    name = obj.get('name')
    domain = obj.get('domain', 'rational')
    aliases = {'int': ('integer', None), 'nonneg_int': ('integer', 0), 'pos_int': ('integer', 1)}
    if domain in aliases:
        obj['domain'], lower = aliases[domain]
        if lower is not None:
            obj['lower'] = lower if obj.get('lower') is None or Fraction(obj['lower']) < lower else obj['lower']
    domain = obj.get('domain', 'rational')
    if domain not in {'integer','real','rational','finite','finite_set','boolean'}:
        raise ValueError(f'{path}.{name}: unknown domain {domain!r}')
    vals = obj.get('values')
    if vals is None or vals == []:
        obj.pop('values', None)
    elif domain not in ('finite','finite_set'):
        # A singleton admissible value on a numeric scalar is exactly a fixed
        # bound. Preserve conflicting bounds as admission failures.
        if (domain not in ('integer','rational','real') or not isinstance(vals,list)
                or len(vals) != 1 or type(vals[0]) is not int):
            raise ValueError(f'{path}.{name}: use values only with finite or finite_set; use lower and upper for scalar bounds')
        val = vals[0]
        if ((obj.get('lower') is not None and val < Fraction(obj['lower']))
                or (obj.get('upper') is not None and val > Fraction(obj['upper']))):
            raise ValueError(f'{path}.{name}: singleton contradicts scalar bounds')
        obj.update(lower=val, upper=val)
        obj.pop('values')
    if 'stem_span' in obj:
        obj['stem_span'] = citation(obj['stem_span'], stem)
    return obj


def expression(text, names, path):
    try:
        expr = normalize_expression(text)
        # Only repair immediate coefficient + exactly one declared identifier.
        # An exponent in a scientific literal is part of its number.
        def multiply(m):
            number, name = m.groups()
            if re.fullmatch(r'[eE]\d+',name):
                return m[0]
            return number + '*' + name if name in names else m[0]
        expr = re.sub(r'(?<![\w.])(\d+(?:\.\d+)?)([A-Za-z_]\w*)', multiply, expr)
        Expression(expr, names)
        return expr
    except (SyntaxError, ValueError, TypeError, OverflowError, RecursionError) as exc:
        reason = exc.msg if isinstance(exc, SyntaxError) else str(exc)
        raise ValueError(f'{path}: {reason}; expression={str(text)[:130]!r}. Use declared names and explicit mathematical syntax.') from None


def normalize_graph(spec, stem):
    spec = dict(record(spec, ExecutableProblemGraph, 'graph'))
    if spec.get('stem',stem) != stem:
        raise ValueError('submitted stem differs from public source')
    spec['stem'] = stem
    spec['symbols'] = [symbol(s, f'symbols[{i}]',stem) for i,s in enumerate(spec['symbols'])]
    names = {s['name'] for s in spec['symbols']}
    objective = dict(record(spec.get('objective',{}),ObjectiveSpec,'objective'))
    if objective.get('expression') is not None:
        objective['expression'] = expression(objective['expression'],names,'objective.expression')
    count = objective.get('sense') == 'count'
    spec['objective'] = objective
    for i, con in enumerate(spec['constraints']):
        path = f'constraints[{i}]'
        record(con, ConstraintNode, path)
        con['expression'] = expression(con['expression'],names,path)
    for i, slot in enumerate(spec['requested_slots']):
        path = f'requested_slots[{i}]'
        record(slot, RequestedSlot, path)
        if slot['role'] != f'blank_{i+1}':
            raise ValueError(f'{path}: positional role must be blank_{i+1}; keep the correct source citation and expression')
        slot['expression'] = expression(slot['expression'],names | ({'count'} if count else set()),path)
        slot['stem_span'] = citation(slot['stem_span'],stem)
    for i, inv in enumerate(spec.get('invariants',[])):
        record(inv, DomainInvariant, f'invariants[{i}]')
    solution = record(spec['solution'], SolutionGraph, 'solution')
    for i, step in enumerate(solution['steps']):
        path = f'solution.steps[{i}]'
        record(step, SolutionStep, path)
        if not (step['output'] in names or count and step['output'] == 'count'):
            raise ValueError(f'{path}.output {step["output"]!r} is undeclared')
        if any(x not in names for x in step.get('inputs',[])):
            raise ValueError(f'{path}: inputs must be declared symbol names')
        step['expression'] = expression(step['expression'],names | ({'count'} if count else set()),path)
    graph = ExecutableProblemGraph.from_dict(spec)
    graph.validate_structure()
    if len(graph.solution.requested_outputs) != len(graph.requested_slots):
        raise ValueError('solution.requested_outputs must cover every blank in order')
    return graph
