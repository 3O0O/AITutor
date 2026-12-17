"""Reconciliation only. No wire generator receives a peer program or result."""
import ast
from dataclasses import asdict, replace
from fractions import Fraction
import json
import operator
import re

import sympy as sp

from audit.v3_vceg.v3.formal_v3.ir import (ConstraintNode, ExecutableProblemGraph,
    ObjectiveSpec, RequestedSlot, SymbolSpec, canonical_hash)
from audit.v3_vceg.v3.formal_v3.sandbox_solver import solve_graph
from .declarative import public_forms, read_graph, reject, tree
from .event_sim_wire import Event, Program, Reading, execute, ground
from .slot_schema import FidelityError, Slot
from .feasibility import division_domains

FIXED = set()
RATIOS = {'discount'}
WHOLE = {'shift_hours', 'shift_days', 'shift_weeks', 'days_per_week', 'first_count',
         'second_count', 'days_worked', 'hours_extra', 'first_hours', 'second_hours',
         'stopped', 'quotient', 'divisor', 'dividend', 'scale', 'remainder', 'gap', 'given'}
BINARY={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv}


def cause(exc):
    if isinstance(exc,FidelityError):
        return exc.cause
    msg=str(exc).lower()
    if msg.startswith('malformed_encoding') or 'json' in msg or 'encoding' in msg:
        return 'malformed_encoding'
    for kind,pattern in (
        ('uncertain_source','diagram|missing public|unavailable|uncertain_source'),
        ('unbound_symbol','undeclared|unknown symbol|unbound_symbol'),
        ('wrong_projection','project|requested|target|objective|slot|blank'),
        ('unsupported_constraint','constraint|pre-computed|remainder|dividend|unsupported_constraint'),
        ('domain','domain|integer|underconstrained|infeasible|division by zero|solver')):
        if re.search(pattern,msg):
            return kind
    return 'malformed_encoding'


def failure(exc):
    kind=cause(exc)
    return dict(status='REFUTED' if kind in ('domain','wrong_projection','unsupported_constraint') else 'UNKNOWN',
                cause=kind,reason=str(exc)[:400],independent_semantic_credit=0)


def calculate(expr,values):
    """Only internally generated expressions, still interpreted over a closed grammar."""
    def visit(n):
        if isinstance(n,ast.Name):
            return values[n.id]
        if isinstance(n,ast.Constant) and type(n.value) is int:
            return Fraction(n.value)
        if isinstance(n,ast.BinOp) and type(n.op) in BINARY:
            return BINARY[type(n.op)](visit(n.left),visit(n.right))
        reject('unsupported projection operation')
    return visit(tree(expr))


def parameter_domain(c):
    clauses=[]
    for n in c.occurrences:
        role=n.role
        if n.corefers_to:
            predicate='= '+n.corefers_to+' (same referent)'
        elif role in FIXED:
            predicate='= '+n.value+' (structural scope)'
        elif role in RATIOS:
            predicate='in (0,1) (proper fraction)'
        elif role in ('remainder','quotient'):
            predicate='integer >= 0 (Euclidean count)'
        else:
            predicate=('integer' if role in WHOLE or c.slots[0].domain=='integer' else 'rational')
            predicate+=' > 0 (public magnitude)'
        clauses.append(f'{n.id} [{role}] {predicate}')
    extra={
        'packed_stock':['availability >= removal'],
        'equal_shares':['nonnegative stock divisible by recipients'],
        'combined_rate':['demand exactly divisible by combined rate'],
        'net_pay':['earnings cover expense'],
        'race':['faster > slower'],
        'missing_addend':['final + used >= opening'],
        'missing_subtrahend':['opening + arrival >= final'],
        'combined_more':['owned >= distance'],
        'percent_stock':['integral stock after first withdrawal and nonnegative final stock'],
        'ordered_ratio':['integer sought count'],
        'dividend':['divisor > 1 for nonzero remainder' if '0 < r < d' in c.obligations else 'divisor >= 1'],
        'divisor':['dividend = d*q+r with d>r, integer d'] if 'dividend' in c.facts else ['d>remainder, free dividend'],
        'scaled_division':['positive integer k, arbitrary integer divisor d>r'],
    }
    if "shift_hours" in c.facts:
        clauses.append("shift_hours <= 24")
    if "days_per_week" in c.facts:
        clauses.append("days_per_week <= 7")
    if c.family.startswith("ledger_"):
        clauses.append("nonnegative balances, integral item counts and whole USD cents")
    return clauses+extra.get(c.family,[])


def valid(c,p):
    """Feasibility of an occurrence intervention including all hidden lifts."""
    f=c.family
    for name,v in p.items():
        if name in FIXED and v!=c.facts[name]:
            return False
        if name in RATIOS and not 0<v<1:
            return False
        if name not in {'quotient','remainder'} and v<=0 or v<0:
            return False
        if (name in WHOLE or c.slots[0].domain=='integer' and
                name not in RATIOS) and v.denominator!=1:
            return False
    if f=='race' and p['faster']<=p['slower']:
        return False
    if f=='combined_more' and p['owned']<p['distance']:
        return False
    if p.get("shift_hours",0)>24 or p.get("days_per_week",0)>7:
        return False
    if f.startswith("ledger_"):
        from .ledger_frames import valid as balances
        if not balances(f,p):
            return False
    if f=='dividend' and '0 < r < d' in c.obligations and p['divisor']<=1:
        return False
    if f=='divisor' and 'dividend' in p and not p['quotient']:
        return False
    for slot,e in zip(c.slots,public_forms(c),strict=True):
        y=calculate(e,p)
        if slot.domain=='integer' and y.denominator!=1:
            return False
        if f in {'packed_stock','equal_shares','net_pay','missing_addend','missing_subtrahend','percent_stock'} and y<0:
            return False
        if f=='divisor' and y<=p['remainder']:
            return False
    return True


def accepts_division(c,*,d,q,r,N):
    if c.family not in ('divisor','dividend') or any(type(x) is not int for x in (d,q,r,N)):
        return False
    p=c.facts
    return (d>0 and q>=0 and 0<=r<d and N==q*d+r and
            ('0 < r < d' not in c.obligations or r>0) and
            all(p.get(name,v)==v for name,v in zip(('divisor','quotient','remainder','dividend'),(d,q,r,N))))


def question(slots):
    return [f'[{s.slot_index}] Find {s.quantifier} {s.objective} {s.operator} for {s.subject}'
            +(f' compared with {s.comparand}' if s.comparand else '')
            +f' ({s.entity}, {s.unit_scale}, {s.time_interval}, {s.direction}, {s.domain}).' for s in slots]


def _read_slot(row):
    return Slot(**dict(row,span=tuple(row['span'])))


def _declarative_reading(graph):
    """Read back from the bound graph alone. Nothing from the event pass.

    Untrusted flat wires do not carry linguistic roles. Recover them only
    through an exact inverse rule on this graph's clauses and cited source.
    Reject if even one clause or an entire projected role has no inverse.
    """
    from .request_contract import extract_request
    reading=extract_request(graph.stem)
    bound,expressions=read_graph(graph,reading)
    if bound!=graph:
        reject('noncanonical graph on re-expression')
    slots=tuple(replace(s,subject=a.role,unit_scale=a.unit,time_interval=a.time_index,
                        objective=graph.objective.sense) for s,a in zip(reading.slots,graph.requested_slots,strict=True))
    return dict(question=question(slots),roles=[asdict(x) for x in slots],
                premises=[f'{n.id} = {n.role} ({n.text})' for n in reading.occurrences],
                assumptions=reading.obligations,projection=expressions,
                declarations=[s.to_dict() for s in graph.symbols],
                clauses=[v.expression for v in graph.constraints],
                outputs=[s.to_dict() for s in graph.requested_slots],objective=graph.objective.to_dict())


def _choice(c,answers):
    choices=json.loads(c.options_json)
    if not choices:
        return None
    matches=[]
    for label,text in (choices.items() if isinstance(choices,dict) else enumerate(choices)):
        item=re.fullmatch(r'商(\d+)余(?:数)?(\d+)',re.sub(r'[\s$]','',text))
        if not item:
            reject('unmodeled option or missing figure','uncertain_source')
        if tuple(map(int,item.groups()))==answers:
            matches.append(label)
    if len(matches)!=1:
        reject('missing or ambiguous tuple choice','uncertain_source')
    return matches[0]


def readback(c,typed,program,forms):
    """Reversible controlled-language packets. Recompile their clauses and check both directions."""
    required={(v.role,*v.span,v.value) for v in c.occurrences}
    supplied={(v.name,v.start,v.end,v.amount) for v in program.inputs}
    if len(program.inputs)!=len(required) or supplied!=required:
        reject('event premise missing, added or bound to another occurrence')
    if program.slots!=c.slots:
        reject('event question does not re-express ordered public slots','wrong_projection')
    if program.assumptions!=c.obligations:
        reject('omitted or extra event obligation')
    equations=_declarative_reading(typed)
    if (equations['assumptions']!=c.obligations or equations['projection']!=forms or
        equations['premises']!=[f'{n.id} = {n.role} ({n.text})' for n in c.occurrences]):
        reject('unbound or omitted premise on re-expression')
    events=dict(question=question(program.slots),**asdict(program))
    eq,ev=json.loads(json.dumps([equations,events],ensure_ascii=False))
    rebuilt=ExecutableProblemGraph(tuple(SymbolSpec.from_dict(x) for x in eq['declarations']),
        tuple(ConstraintNode(x) for x in eq['clauses']),tuple(RequestedSlot.from_dict(x) for x in eq['outputs']),
        ObjectiveSpec.from_dict(eq['objective']),stem=c.stem)
    replay=Program(tuple(Reading(**x) for x in ev['inputs']),
        tuple(Event(**dict(x,inputs=tuple(x['inputs']))) for x in ev['steps']),
        tuple(_read_slot(x) for x in ev['slots']),tuple(ev['returns']),tuple(ev['assumptions']))
    if (rebuilt!=typed or read_graph(rebuilt,c)[1]!=tuple(eq['projection']) or
        replay!=program or replay!=ground(c.stem,json.loads(c.options_json)) or
        eq['question']!=ev['question'] or tuple(_read_slot(v) for v in eq['roles'])!=c.slots):
        reject('source or executable roundtrip failed')
    return dict(declarative=eq,events=ev,source_sha256=c.public_sha256,
                graph_sha256=rebuilt.sha256,event_sha256=canonical_hash(ev))


def _candidate_values(c, key):
    x = c.facts[key]
    return [x+1, 2*x, x/2, x+5, x*3, x-1, x+10, x+30, x+60]


def _worlds(c,program,forms):
    if not valid(c,c.facts):
        reject('no justified public domain witness','domain')
    def run(p):
        expected=tuple(calculate(e,p) for e in public_forms(c))
        actual=tuple(calculate(e,p) for e in forms)
        aliases={n.id:n.role for n in c.occurrences}
        inputs=dict(p,**{n.role:p[aliases[n.corefers_to]] for n in c.occurrences if n.corefers_to})
        result,state=execute(program,inputs)
        if expected!=actual or expected!=result:
            reject('concrete source projection differs','wrong_projection')
        return expected
    p=c.facts
    baseline=run(p)
    changes=[]
    unvaried=[]
    for n in c.occurrences:
        if n.corefers_to or n.role in FIXED:
            continue
        key=n.role
        x=p[key]
        candidates=_candidate_values(c, key)
        for v in candidates:
            if v==x or v>10000 and key=='divisor':
                continue
            changed=dict(p,**{key:v})
            if not valid(c,changed):
                continue
            values=run(changed)
            changes.append(dict(occurrence=n.id,role=key,value=str(v),outputs=list(map(str,values)),
                                sensitivity=values!=baseline))
            break
        else:
            unvaried.append(n.id)
    if not any(x['sensitivity'] for x in changes):
        reject('no discriminating second feasible world','domain')
    return baseline,changes,unvaried


def certify(graph,program,c):
    typed,forms=read_graph(graph,c)
    description=readback(c,typed,program,forms)
    domain=parameter_domain(c)
    answers,worlds,unvaried=_worlds(c,program,forms)
    feasibility=division_domains(typed,program,c)
    params={n.role:n.id for n in c.occurrences if not n.corefers_to and n.role not in FIXED}
    symbols={k:sp.Symbol(v,nonnegative=True) for k,v in params.items()}
    values={k:symbols.get(k,v) for k,v in c.facts.items()}
    # All divisions in this small inverse grammar are by a strictly positive
    # role, structural constant, or complement of a proper fraction. Other
    # rational functions (even cancellable poles) cannot enter the grammar.
    target=[calculate(f,values) for f in public_forms(c)]
    left=[calculate(f,values) for f in forms]
    right,_=execute(program,values,symbolic=True)
    comparisons=[(x,y) for t,a,b in zip(target,left,right,strict=True)
                 for x,y in ((t,a),(t,b),(a,b))]
    unsimplified=' or '.join(f'(({a}) != ({b}))' for a,b in comparisons)
    simplified=sp.Or(*(sp.Ne(sp.cancel(a-b),0) for a,b in comparisons))
    if not params or not domain or simplified is not sp.false:
        reject('parametric discrepancy or empty domain','domain')
    result=solve_graph(typed,timeout_ms=4000)
    if result.status!='VERIFIED':
        reject('native solver '+result.status+': '+result.reason,'uncertain_source')
    if any(isinstance(y,bool) for y in result.answers) or tuple(Fraction(str(y)) for y in result.answers)!=answers:
        reject('native solution disagrees with the checked projection','wrong_projection')
    negative=[]
    for i,slot in enumerate(c.slots):
        off=list(answers)
        off[i]+= -1 if slot.objective=='minimize' else 1
        if off[i]==calculate(public_forms(c)[i],c.facts) or off[i]==execute(program)[0][i]:
            reject('negative witness admitted')
        negative.append(list(map(str,off)))
    # For exact slots the native proof excludes every other assignment;
    # for extrema it excludes strictly better assignments, including off.
    proof=dict(status='UNSAT',mode='source-bound constructive projection',parameters=params,
               parameter_domain=domain,original_query=unsimplified,query=str(simplified),
               unsimplified_formula=unsimplified,simplified_formula=str(simplified),
               self_identity=True,independent_semantic_credit=0,unvaried_occurrences=unvaried,
               roundtrip=description,positive_witness=dict(inputs={k:str(v) for k,v in c.facts.items()},
               outputs=list(map(str,answers)),assignment=result.to_dict()['witness']),
               excluded_outputs=negative,perturbations=worlds,source_projection='VERIFIED',
               selected_option=_choice(c,answers),observable_feasibility=feasibility,native_proof=result.to_dict()['certificate'])
    return typed,proof,result.to_dict()


def event_graph(program,stem):
    """Export only AFTER simulation for downstream DAG consumers. No input from wire 1."""
    expr={v.name:"("+str(Fraction(v.amount))+")" for v in program.inputs}
    expr.update({'#2':'2','#3':'3','#5':'5','#7':'7','#12':'12','#60':'60','#0':'0'})
    symbols=()
    clauses=()
    for step in program.steps:
        a,b=(expr[k] for k in step.inputs)
        op=step.operation
        if op in ('largest','largest_positive'):
            symbols=(SymbolSpec('residue','integer',int(op=='largest_positive'),role='remainder',unit='ones',
                                time_index='division',stem_span=stem),)
            clauses=(ConstraintNode('residue < '+a),)
            term=f'{a} * {b} + residue'
        elif op=='undo_loss':
            # Export the retained fraction after the exact simulator proved
            # the complement. This avoids nested alternative expansions.
            factor=1-Fraction(next(v.amount for v in program.inputs if v.name==step.inputs[1]))
            term=f'({a} / ({factor}))'
        elif op=='successor' or step.output=='d':
            symbols=(SymbolSpec('denominator','integer',1,role='divisor',unit='ones',
                                time_index='division',stem_span=stem),)
            clauses=(ConstraintNode('denominator > '+expr['remainder']),)
            if 'dividend' in expr:
                clauses+=(ConstraintNode(f"denominator * {expr['quotient']} + {expr['remainder']} == {expr['dividend']}"),)
            term='denominator'
        else:
            template={'add':'({} + {})','sub':'({} - {})','mul':'({} * {})','div':'({} / {})',
                      'loss':'({} * (1 - {}))','undo_loss':'({} / (1 - {}))'}[op]
            term=template.format(a,b)
        expr[step.output]=term
    slots=tuple(RequestedSlot(s.subject,expr[key],s.unit_scale,s.time_interval,stem[slice(*s.span)])
                for s,key in zip(program.slots,program.returns,strict=True))
    sense=program.slots[0].objective
    g=ExecutableProblemGraph(symbols,clauses,slots,ObjectiveSpec(sense,slots[0].expression if sense!='exact' else None),stem=stem)
    result=solve_graph(g,timeout_ms=4000)
    answers,_=execute(program)
    if result.status!='VERIFIED' or tuple(Fraction(str(v)) for v in result.answers)!=answers:
        reject('DAG export differs from independent simulator','wrong_projection')
    return g,result.to_dict()
