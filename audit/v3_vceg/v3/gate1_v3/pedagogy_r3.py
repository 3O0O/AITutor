"""Post-alignment pedagogical projections and proof-bound, flat transfer choices.

Mathematical compilation never consumes a pedagogical draft. New scalar nodes
are definitions. Every ordered terminal is checked against its original slot,
and each transfer is submitted to the native counterfactual/path verifier.
"""
from __future__ import annotations

import ast
import math
import re
from dataclasses import asdict, replace
from fractions import Fraction

from ..formal_v3.ir import (ConstraintNode, DomainInvariant, ExecutableProblemGraph, ObjectiveSpec,
                            SolutionGraph, SolutionStep, SymbolSpec, active_invariants)
from ..formal_v3.sandbox_solver import Expression, Interpreter, check_sat, exact_expression_tree, solve_graph
from ..formal_v3.transfer_verify_v3 import (FactorWitness, PartitionAdaptation, TransferProposal,
                                            verify_transfer_v3)
from .pedagogy_flow import flow_draft


DECOMPOSE = """Return one JSON object. You receive only ONE public mathematical stem and its aligned
math graph. Decompose its actual ordered requested quantities without reporting any computed answers.
Use this small format: operation (string); givens (object mapping fresh ASCII names to public
numeric literals or explicit arithmetic on public givens, e.g. a conserved or updated total);
steps (array of two-element [new_name, arithmetic_expression] arrays);
outputs (a flat list of strings, one final step name per requested blank, in order;
never include nested pairs, expressions, intermediates, or duplicate check calculations). Steps are ordered assignments. Givens may only contain
numeric literals or arithmetic on explicit stem numerals; no graph variables or equality signs.
Put an aggregate of public data needed before the teaching operation in givens, using the
unevaluated expression on those numerals. Every name on a step's right must be a given or an
earlier step output, even when the math graph contains a variable with that name.
Use symbolic operands from givens or preceding steps. Start with the mathematical action that
helps the learner. Carry every step through to the actual requested quantity. A transfer amount
requires subtracting the original holding from the final holding. Do not return just the latter.
The operation is relative_speed for a closing-speed difference fast-slow or a required closing
speed gap/duration (both first operands symbolic); inclusion_exclusion for first+second-both
(including complements; add outside only when required); ratio_share for combined/(ratio+1)
or combined*ratio/(ratio+1), using two symbolic operands; continue through the actual
requested holding or final-minus-initial change. Otherwise use arithmetic. For a minimum speed, use the binding
boundary, then include the other participant's speed if the question asks for individual speed.
Do not invent a related calculation on an extremum or an incompatible question.
For choosing signs, instead use {"operation":"signed_balance","weights":{...},"positive_total":"...",
"signed_total":"..."}: map each 0/1 MINUS selector or -1/+1 signed coefficient in the actual graph to its distinct positive
integer magnitude; express the all-positive total as the sum of the public unsigned terms
and the signed total using the public equality. Pass only executable expressions and numbers.
When no grounded decomposition applies return only unsupported with the reason."""


def _names(expr):
    tree = exact_expression_tree(expr)
    calls = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}
    return {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and id(n) not in calls}


def _same(a, b):
    return ast.dump(exact_expression_tree(a)) == ast.dump(exact_expression_tree(b))


def _unsat(graph, extra, label):
    result = check_sat(graph.symbols, [*(c.expression for c in graph.constraints), extra],timeout_ms=3500)
    if result.status != 'UNSAT':
        raise ValueError(f'{label}: {result.status} {result.reason}')


class _Builder:
    def __init__(self, graph):
        self.base = graph
        self.symbols = list(graph.symbols)
        self.cons = list(graph.constraints)
        self.steps = []
        self.proofs = []

    def graph(self):
        return replace(self.base,symbols=tuple(self.symbols), constraints=tuple(self.cons))

    def fresh(self, label):
        name = 'ped_' + label
        if not re.fullmatch(r'[A-Za-z_]\w{0,60}',label,re.ASCII) or name in {s.name for s in self.symbols}:
            raise ValueError('duplicate or invalid pedagogical identifier')
        return name

    def define(self, name, expr, *, domain='rational', role='', lower=None):
        if name in {s.name for s in self.symbols}:
            raise ValueError('pedagogical definition shadows a graph variable')
        atoms = _names(expr)
        if not atoms <= {s.name for s in self.symbols}:
            raise ValueError('unknown operand in pedagogical definition')
        tree = exact_expression_tree(expr)
        for node in ast.walk(tree):
            if isinstance(node,ast.BinOp) and isinstance(node.op,(ast.Div,ast.Mod)):
                _unsat(self.graph(),f'{ast.unparse(node.right)} == 0','undefined pedagogical division')
        self.symbols.append(SymbolSpec(name,domain,lower=lower,role=role))
        self.cons.append(ConstraintNode(f'{name} == {ast.unparse(tree)}'))
        return name

    def step(self, op, output, expr):
        self.steps.append(SolutionStep(f's{len(self.steps)+1}',op,expr,output,
                                       tuple(sorted(_names(expr)-{output}))))

    def finish(self, outputs, solver_result):
        if len(outputs)!=len(self.base.requested_slots):
            raise ValueError('wrong pedagogical output arity')
        g = self.graph()
        for out,slot in zip(outputs,self.base.requested_slots):
            if _same(out,slot.expression):
                continue
            optimal = ''
            if g.objective.sense in ('minimize','maximize'):
                proof=solver_result.get('certificate') or {}
                if proof.get('strictly_better')!='UNSAT' or 'optimum' not in proof:
                    raise ValueError('missing certified optimal boundary')
                bound=Fraction(str(proof['optimum']))
                optimal=f'(({g.objective.expression}) == ({bound})) and '
            _unsat(g,f'{optimal}(({out}) != ({slot.expression}))','ordered pedagogical projection')
            self.proofs.append({'slot':slot.expression,'output':out,'counterexample':'UNSAT',
                                'domain':'optimal' if optimal else 'feasible'})
        return replace(g,requested_slots=tuple(replace(s,expression=o) for s,o in zip(g.requested_slots,outputs)),
                       solution=SolutionGraph(tuple(self.steps),tuple(outputs)))


def _split(node, operator):
    if isinstance(node,ast.BinOp) and isinstance(node.op,operator):
        return _split(node.left,operator)+_split(node.right,operator)
    return [node]


def _eqs(g):
    for con in g.constraints:
        node=exact_expression_tree(con.expression)
        if isinstance(node,ast.Compare) and len(node.ops)==1 and isinstance(node.ops[0],ast.Eq):
            yield node.left,node.comparators[0]


def _factor(g,result):
    if g.objective.sense!='exact' or len(g.requested_slots)!=1:
        return None
    slot=g.requested_slots[0].expression
    alternatives=[exact_expression_tree(slot)]
    for a,b in _eqs(g):
        for lhs,rhs in ((a,b),(b,a)):
            if _same(ast.unparse(lhs),slot):
                alternatives.append(rhs)
    for expr in alternatives:
        terms=_split(expr,ast.Add)
        if len(terms)<2:
            continue
        factors=[_split(t,ast.Mult) for t in terms]
        if any(len(fs)<2 for fs in factors):
            continue
        literals=[[n.value for n in row if isinstance(n,ast.Constant) and type(n.value) is int and n.value>1]
                  for row in factors]
        candidates={n for row in literals for n in row}
        for row in literals:
            candidates={math.gcd(p,q) for p in candidates for q in row} | {
                n for n in candidates if any(q%n==0 for q in row)}
        valid=sorted((n for n in candidates if n>=2 and all(any(q%n==0 for q in row) for row in literals)),reverse=True)
        if not valid:
            continue
        f=valid[0]
        terms=[]
        for row in factors:
            parts=[]
            removed=False
            for n in row:
                if not removed and isinstance(n,ast.Constant) and type(n.value) is int and n.value%f==0:
                    if n.value//f!=1:
                        parts.append(str(n.value//f))
                    removed=True
                else:
                    parts.append(f'({ast.unparse(n)})')
            terms.append('*'.join(parts) or '1')
        b=_Builder(g)
        out=slot if isinstance(exact_expression_tree(slot),ast.Name) else b.define(b.fresh('sum'),ast.unparse(expr),domain='integer')
        b.step('factor',out,f"{f}*({'+'.join(terms)})")
        return b.finish([out],result),b.proofs
    return None


def _linear(node, variables):
    """Exact affine coefficients over two unknowns; unsupported expressions stay opaque."""
    if isinstance(node,ast.Constant) and type(node.value) is int:
        return (0,0,node.value)
    if isinstance(node,ast.Name) and node.id in variables:
        return (int(node.id==variables[0]),int(node.id==variables[1]),0)
    if isinstance(node,ast.UnaryOp) and isinstance(node.op,ast.USub):
        x=_linear(node.operand,variables)
        return tuple(-v for v in x) if x else None
    if isinstance(node,ast.BinOp):
        x,y=_linear(node.left,variables),_linear(node.right,variables)
        if x is None or y is None:
            return None
        if isinstance(node.op,(ast.Add,ast.Sub)):
            return tuple(a+(-b if isinstance(node.op,ast.Sub) else b) for a,b in zip(x,y))
        if isinstance(node.op,ast.Mult):
            if not any(x[:2]):
                return tuple(x[2]*b for b in y)
            if not any(y[:2]):
                return tuple(y[2]*a for a in x)
    return None


def _two_type(g,result):
    variables=[s.expression for s in g.requested_slots]
    if g.objective.sense!='exact' or len(variables)!=2 or any(n not in {s.name for s in g.symbols if s.domain=='integer'} for n in variables):
        return None
    rows=[]
    for a,b in _eqs(g):
        v,w=_linear(a,variables),_linear(b,variables)
        if v is None or w is None:
            continue
        ca,cb,rhs=v[0]-w[0],v[1]-w[1],w[2]-v[2]
        if ca<0:
            ca,cb,rhs=-ca,-cb,-rhs
        rows.append((ca,cb,rhs))
    totals=[v for a,b,v in rows if a==b==1]
    weighted=[r for r in rows if min(r[:2])>0 and r[0]!=r[1]]
    if len(totals)!=1 or len(weighted)!=1:
        return None
    ca,cb,observed=weighted[0]
    low,high=variables if ca<cb else variables[::-1]
    build=_Builder(g)
    build.symbols=[replace(s,role='first_count' if s.name==low else 'second_count') if s.name in variables else s for s in build.symbols]
    def scalar(role,expr,lower=None):
        return build.define(build.fresh(role),str(expr),domain='integer',role=role,lower=lower)
    n=scalar('count',totals[0]);a=scalar('base_rate',min(ca,cb));c=scalar('other_rate',max(ca,cb))
    w=scalar('observed',observed)
    base=scalar('baseline_total',f'{n}*{a}')
    inc=scalar('increment',f'{c}-{a}',lower=1)
    build.step('assume_one_type',base,f'{n}*{a}')
    build.step('replacement_increment',inc,f'{c}-{a}')
    build.step('replace_until_total',high,f'{high}*{inc} == {w}-{base}')
    build.step('complement',low,f'{n}-{high}')
    return build.finish(variables,result),build.proofs


def _partition(g,result):
    if g.objective.sense!='count' or any(s.domain!='integer' for s in g.symbols):
        return None
    axes={s.name for s in g.symbols}
    if not 1<=len(axes)<=16:
        return None
    totals=[(a,b) for a,b in _eqs(g) if sorted(ast.unparse(t) for t in _split(a,ast.Add))==sorted(axes)
            and isinstance(b,ast.Constant) and type(b.value) is int]
    if len(totals)!=1:
        return None
    precedes=set()
    for c in g.constraints:
        n=exact_expression_tree(c.expression)
        if isinstance(n,ast.Compare):
            for a,op,b in zip([n.left,*n.comparators[:-1]],n.ops,n.comparators):
                if isinstance(a,ast.Name) and isinstance(b,ast.Name) and {a.id,b.id}<=axes:
                    if isinstance(op,ast.LtE): precedes.add((a.id,b.id))
                    elif isinstance(op,ast.GtE): precedes.add((b.id,a.id))
    order=[]
    while len(order)<len(axes):
        ready=sorted(a for a in axes-set(order) if all(p in order for p,q in precedes if q==a))
        if not ready or precedes and len(ready)!=1:
            return None
        order.append(ready[0])
    syms={s.name:s for s in g.symbols}
    minimum=0 if any(check_sat(g.symbols,[*(c.expression for c in g.constraints),f'{a} == 0'],timeout_ms=2000).status=='SAT' for a in order) else 1
    inv=(DomainInvariant('containers_distinguishable',not bool(precedes)),DomainInvariant('allow_empty_parts',minimum==0))
    step=SolutionStep('count','count_parts','count','count')
    out=replace(g,symbols=tuple(syms[n] for n in order),domain='partition',invariants=inv,
                solution=SolutionGraph((step,),('count',)))
    return out,[{'ordering':order,'minimum':minimum}]


def _public_literals(g):
    return set(re.findall(r'(?<![\d.])\d+(?:\.\d+)?(?![\d.])',g.stem))


def _literal_expr(expr,g):
    if not isinstance(expr,str) or len(expr)>300:
        raise ValueError('invalid public quantity expression')
    tree=exact_expression_tree(expr)
    nodes=list(ast.walk(tree))
    if not all(isinstance(n,(ast.Constant,ast.BinOp,ast.UnaryOp,ast.Add,ast.Sub,ast.USub,
                             ast.Mult,ast.Div)) for n in nodes):
        raise ValueError('expected arithmetic over cited public numerals')
    if not all(str(n.value) in _public_literals(g) for n in nodes if isinstance(n,ast.Constant)):
        raise ValueError('unlicensed public numeral in decomposition')
    return ast.unparse(tree)


def _terminal_names(outputs, slots):
    """Resolve one explicit step reference per ordered blank, preserving its binding."""
    if not isinstance(outputs, list) or len(outputs) != len(slots):
        raise ValueError('wrong pedagogical output arity')
    names = []
    for ref, slot in zip(outputs, slots):
        if isinstance(ref, list):
            if len(ref) == 1:
                ref = ref[0]
            elif (len(ref) == 2 and isinstance(ref[1], str)
                  and ref[0] in (ref[1], slot.role, slot.expression)):
                ref = ref[1]
        if not isinstance(ref, str) or not ref:
            raise ValueError('ambiguous or invalid ordered terminal reference')
        names.append(ref)
    return names


def _arithmetic_draft(g,result,draft):
    if set(draft)!={'operation','givens','steps','outputs'}:
        raise ValueError('expected a flat decomposition with operation, givens, steps and outputs')
    method=draft['operation']
    if method not in ('relative_speed','inclusion_exclusion','ratio_share','arithmetic'):
        raise ValueError('unrecognized decomposition operation')
    givens,steps=draft['givens'],draft['steps']
    outputs=_terminal_names(draft['outputs'], g.requested_slots)
    if not isinstance(givens,dict) or len(givens)>16 or not isinstance(steps,list) or not 1<=len(steps)<=12:
        raise ValueError('invalid decomposition size')
    builder=_Builder(g)
    aliases={}
    public_definitions={}
    divisors=set()
    for entry in steps:
        if isinstance(entry,list) and len(entry)==2 and isinstance(entry[1],str):
            for node in ast.walk(exact_expression_tree(entry[1])):
                if isinstance(node,ast.BinOp) and isinstance(node.op,ast.Div):
                    divisors.update(_names(ast.unparse(node.right)))
    def positive_bound(name,expr):
        # Functional and sensitivity obligations vary inputs off-instance.
        # Preserve a valid nonzero operand domain for divisions on these paths.
        if name in divisors:
            raw_graph=builder.graph()
            for b in ('1','1/1000'):
                witness=check_sat(raw_graph.symbols,[*(c.expression for c in raw_graph.constraints),
                                  f'({expr}) < ({b})'],timeout_ms=2000)
                if witness.status=='UNSAT':
                    return b
        return None
    for key,value in givens.items():
        given=_literal_expr(str(value),g)
        aliases[key]=builder.define(builder.fresh(key),given,lower=positive_bound(key,given))
        public_definitions[aliases[key]]=exact_expression_tree(given)
    def expression(expr):
        if not isinstance(expr,str) or len(expr)>360:
            raise ValueError('invalid step expression')
        n=exact_expression_tree(expr)
        valid=(ast.Name,ast.Load,ast.Constant,ast.BinOp,ast.UnaryOp,ast.USub,ast.Mult,ast.Add,ast.Sub,ast.Div)
        if any(not isinstance(a,valid) for a in ast.walk(n)):
            raise ValueError('steps must use elementary scalar arithmetic')
        if any(isinstance(a,ast.Constant) and str(a.value) not in _public_literals(g)|{'0','1','2'} for a in ast.walk(n)):
            raise ValueError('unlicensed numeral in pedagogical step')
        class Substitute(ast.NodeTransformer):
            def visit_Name(self,node):
                if node.id not in aliases:
                    raise ValueError('decomposition uses a value before it is defined')
                return ast.Name(id=aliases[node.id],ctx=ast.Load())
        return ast.unparse(Substitute().visit(n))
    for entry in steps:
        if not isinstance(entry,list) or len(entry)!=2:
            raise ValueError('expected [output, expression]')
        key,expr=entry
        if key in aliases:
            raise ValueError('duplicate pedagogical alias')
        rhs=expression(expr)
        if not _names(rhs):
            raise ValueError('a pedagogical step must relate public operands')
        op=method if not builder.steps else 'compose'
        name=builder.fresh(key)
        if op in ('ratio_share','inclusion_exclusion'):
            try:
                _bindings(SolutionStep('candidate',op,rhs,name))
            except ValueError:
                # A public aggregate can precede the transferable operation in
                # a model's topological ordering. Preserve its exact arithmetic
                # as a fixed input to the mapped path.
                if key in outputs or not _names(rhs) <= public_definitions.keys():
                    raise
                class PublicOperands(ast.NodeTransformer):
                    def visit_Name(self,node):
                        return public_definitions[node.id]
                tree=PublicOperands().visit(exact_expression_tree(rhs))
                source=ast.unparse(tree)
                aliases[key]=builder.define(name,source,lower=positive_bound(key,source))
                public_definitions[name]=tree
                continue
        out=builder.define(name,rhs,lower=positive_bound(key,rhs))
        builder.step(op,out,rhs)
        aliases[key]=out
    if any(k not in aliases for k in outputs):
        raise ValueError('invalid ordered decomposition outputs')
    ends=[aliases[k] for k in outputs]
    if any(k not in {s.output for s in builder.steps} for k in ends):
        raise ValueError('decomposition must end in substantive student operations')
    graph=builder.finish(ends,result)
    if method in ('relative_speed','inclusion_exclusion','ratio_share'):
        _bindings(graph.solution.steps[0])
    return graph,builder.proofs


def _binary_axis(s):
    return s.domain=='boolean' or (s.domain=='integer' and s.lower==0 and s.upper==1)


def _selector_levels(graph):
    """Prove the two values represented by an absent/present minus choice."""
    if not 1 <= len(graph.symbols) <= 12:
        return None
    levels = {}
    signs = []
    for symbol in graph.symbols:
        if _binary_axis(symbol):
            levels[symbol.name] = (False, True) if symbol.domain == 'boolean' else (0, 1)
        elif symbol.domain == 'integer' and (symbol.lower is None or symbol.lower == -1) and (
                symbol.upper is None or symbol.upper == 1):
            levels[symbol.name] = (1, -1)
            signs.append(symbol.name)
        else:
            return None
    if signs:
        outside = ' or '.join(f'({name} != -1 and {name} != 1)' for name in signs)
        if check_sat(graph.symbols, [*(c.expression for c in graph.constraints), outside],
                     timeout_ms=3500).status != 'UNSAT':
            return None
    return levels


def _source_flow(g,result):
    draft=flow_draft(g)
    return _arithmetic_draft(g,result,draft) if draft is not None else None


def _native_value(expr,env):
    return Interpreter(env,'exact').run(Expression(expr,set(env)))


def _signed_identity(g,result):
    """Recover magnitudes from a signed equation's finite differences on its binary cube."""
    levels = _selector_levels(g)
    if levels is None:
        return None
    if g.objective.sense not in ('exact','maximize'):
        return None
    zeros = {name: absent for name, (absent, _) in levels.items()}
    public=_public_literals(g)
    for left,right in _eqs(g):
        for rel,fixed in ((left,right),(right,left)):
            lhs,rhs=ast.unparse(rel),ast.unparse(fixed)
            if _names(rhs) or _names(lhs)!=set(zeros):
                continue
            base=_native_value(lhs,zeros)
            goal=_native_value(rhs,{})
            weights={}
            for s in g.symbols:
                flipped=_native_value(lhs,{**zeros,s.name:levels[s.name][1]})
                magnitude=Fraction(base-flipped,2)
                if magnitude.denominator!=1 or magnitude<=0 or str(magnitude) not in public:
                    break
                weights[s.name]=int(magnitude)
            if len(weights)!=len(zeros) or len(set(weights.values()))!=len(weights) or str(goal) not in public:
                continue
            fixed_addend=base-sum(weights.values())
            if fixed_addend<0 or (fixed_addend and str(fixed_addend) not in public):
                continue
            terms=[str(v) for v in weights.values()]
            if fixed_addend:
                terms.insert(0,str(fixed_addend))
            return _signed(g,result,dict(operation='signed_balance',weights=weights,
                                        positive_total='+'.join(terms),signed_total=str(goal)))
    return None


def _sign_projections(g,weights,joint,levels):
    # Compute the all-masks intersection at each reachable sum. On a unique
    # mask this exactly recovers its membership bits. An ambiguous requested
    # sign fails the original-instance counterexample obligation below.
    masks={}
    entries=list(weights.items())
    for mask in range(1<<len(entries)):
        total=sum(weight for j,(_,weight) in enumerate(entries) if mask & (1<<j))
        masks[total]=masks.get(total,mask)&mask
    specs={s.name:s for s in g.symbols}
    outputs=[];steps=[];syms=[];equations=[]
    for i,slot in enumerate(g.requested_slots):
        ids=_names(slot.expression)
        if len(ids)!=1 or not ids<=set(weights):
            raise ValueError('each sign slot must be a function of one public selector')
        name=next(iter(ids))
        bit=next(j for j,(key,_) in enumerate(entries) if key==name)
        one_sums=sorted(s for s,mask in masks.items() if mask & (1<<bit))
        zero,one=(_native_value(slot.expression,{name:v}) for v in levels[name])
        if zero==one or {zero,one} not in ({0,1},{-1,1}):
            raise ValueError('unsupported sign projection')
        domain='boolean' if type(zero) is bool and type(one) is bool else 'integer'
        out=f'ped_sign_{i+1}'
        if out in specs:
            raise ValueError('reserved sign output coordinate')
        members='{'+','.join(map(str,one_sums))+'}'
        expr=f'ite(ped_neg in {members}, {one}, {zero})'
        original=f'ite(sum(ped_subset) in {members}, {one}, {zero})'
        _unsat(joint,f'({slot.expression}) != ({original})','ordered sign projection')
        outputs.append(out)
        syms.append(SymbolSpec(out,domain))
        equations.append(f'{out} == {expr}')
        steps.append(SolutionStep(f'place{i+1}','select_sign',expr,out,('ped_neg',)))
    return outputs,syms,equations,steps


def _signed(g,result,draft):
    """Prove the bit-to-finite-subset bijection, feasible set, objective and slots."""
    if set(draft)!={'operation','weights','positive_total','signed_total'}:
        raise ValueError('invalid signed subset decomposition')
    weights=draft['weights']
    if not isinstance(weights,dict) or not 1<=len(weights)<=12 or len(set(weights.values()))!=len(weights):
        raise ValueError('signed subset needs distinct candidate magnitudes')
    if set(weights)!={s.name for s in g.symbols}:
        raise ValueError('unmapped coordinates in signed subset')
    levels = _selector_levels(g)
    for s in g.symbols:
        if (type(weights[s.name]) is not int or weights[s.name]<=0 or str(weights[s.name]) not in _public_literals(g)
                or levels is None):
            raise ValueError('subset selectors must be grounded binary variables')
    total=_literal_expr(draft['positive_total'],g)
    goal=_literal_expr(draft['signed_total'],g)
    names={s.name for s in g.symbols}
    if names & {'ped_subset','ped_total','ped_goal','ped_neg','ped_product'}:
        raise ValueError('reserved subset coordinate already in use')
    if g.objective.sense not in ('exact','maximize') or (g.objective.sense=='maximize' and len(g.requested_slots)!=1):
        raise ValueError('subset reduction does not implement the actual ordered request')
    chosen=SymbolSpec('ped_subset','finite_set',values=tuple(sorted(weights.values())))
    links = []
    for symbol in g.symbols:
        absent, present = levels[symbol.name]
        if present == -1:
            # Domain exhaustiveness was proved against the original graph above.
            links.append(f'({symbol.name} == {absent} or {symbol.name} == {present})')
        member = symbol.name if symbol.domain == 'boolean' else f'{symbol.name} == {present}'
        links.append(f'({member}) == ({weights[symbol.name]} in ped_subset)')
    original=' and '.join(f'({c.expression})' for c in g.constraints) or 'True'
    joint=replace(g, symbols=(*g.symbols,chosen),constraints=tuple(ConstraintNode(v) for v in links))
    reduced=f'(({total}) - 2*sum(ped_subset) == ({goal}))'
    _unsat(joint,f'({original}) != {reduced}','subset feasibility correspondence')
    optim=g.objective.sense=='maximize'
    if optim:
        _unsat(joint,f'({g.objective.expression}) != prod(ped_subset)','subset objective correspondence')
    feasible=replace(joint,constraints=(*joint.constraints,*g.constraints))
    sign_slots=(not optim and all(len(_names(s.expression))==1 and _names(s.expression)<=set(weights)
                                  for s in g.requested_slots))
    if not sign_slots:
        if len(g.requested_slots)!=1:
            raise ValueError('unsupported combination of subset projections')
        expected='prod(ped_subset)' if optim else 'sum(ped_subset)'
        _unsat(feasible,f'({g.requested_slots[0].expression}) != {expected}','subset request correspondence')
    width=sum(weights.values())
    named=(SymbolSpec('ped_total','integer',role='positive_total'),
           SymbolSpec('ped_goal','integer',role='signed_total'),
           SymbolSpec('ped_neg','integer',0,width,role='negative_sum'))
    cons=[f'ped_total == {total}',f'ped_goal == {goal}','ped_total - 2*ped_neg == ped_goal']
    steps=[SolutionStep('balance','signed_balance',cons[-1],'ped_neg')]
    outputs=['ped_neg']
    if optim:
        named+= (chosen,SymbolSpec('ped_product','integer',lower=1))
        cons+=['sum(ped_subset) == ped_neg','ped_product == prod(ped_subset)']
        steps+= [SolutionStep('choose','maximize',cons[-2],'ped_subset',('ped_neg',)),
                 SolutionStep('multiply','multiply','prod(ped_subset)','ped_product',('ped_subset',))]
        outputs=['ped_product']
    elif sign_slots:
        outputs,members,equations,placing=_sign_projections(g,weights,feasible,levels)
        named+=tuple(members)
        cons+=equations
        steps+=placing
    ng=replace(g,symbols=named,constraints=tuple(map(ConstraintNode,cons)),
               requested_slots=tuple(replace(s,expression=o) for s,o in zip(g.requested_slots,outputs)),
               objective=ObjectiveSpec('maximize','prod(ped_subset)') if optim else g.objective,
               solution=SolutionGraph(tuple(steps),tuple(outputs)))
    return ng,[{'subset_bijection':dict(weights),'selector_levels':dict(levels),'feasible_counterexample':'UNSAT',
                'projection_counterexample':'UNSAT','objective_counterexample':'UNSAT' if optim else None}]


def _bindings(step):
    """Type the first relation by the actual input operations, with independent operands."""
    node=exact_expression_tree(step.expression)
    if step.operation=='relative_speed':
        if not(isinstance(node,ast.BinOp) and isinstance(node.op,(ast.Sub,ast.Div))
               and isinstance(node.left,ast.Name) and isinstance(node.right,ast.Name) and node.left.id!=node.right.id):
            raise ValueError('closing rate requires a rate difference or gap/duration')
        return ('difference' if isinstance(node.op,ast.Sub) else 'quotient'),[node.left.id,node.right.id]
    if step.operation=='inclusion_exclusion':
        if not(isinstance(node,ast.BinOp) and isinstance(node.op,ast.Sub)
               and isinstance(node.left,ast.BinOp) and isinstance(node.left.op,ast.Add)):
            raise ValueError('union requires two marginals less their common measure')
        triple=(node.left.left,node.left.right,node.right)
        if not all(isinstance(x,ast.Name) for x in triple) or len({x.id for x in triple})!=3:
            raise ValueError('union requires three independent operand roles')
        return 'union',[x.id for x in triple]
    if step.operation=='ratio_share':
        coordinates=sorted(_names(step.expression))
        if len(coordinates)!=2:
            raise ValueError('ratio allocation needs two independent coordinates')
        syms=tuple(SymbolSpec(x,'rational') for x in coordinates)
        for total,ratio in (coordinates,coordinates[::-1]):
            for form,num in (('one_share',total),('ratio_shares',f'{total}*{ratio}')):
                comparison=f'({step.expression}) != (({num})/({ratio}+1))'
                proof=check_sat(syms,[f'{ratio}>0',comparison],timeout_ms=2500)
                if proof.status=='UNSAT':
                    return form,[total,ratio]
        raise ValueError('ratio relation is not a symbolic division into proportional shares')
    raise ValueError('no counterfactual binding signature')


def attach_pedagogy(ask,stage,pair):
    if pair['alignment']['status']!='VERIFIED':
        return pair
    pedagogy={}
    for side in ('primary','independent'):
        g=ExecutableProblemGraph.from_dict(pair[side])
        result=pair['alignment'][side+'_result']
        kind='deterministic'
        try:
            prepared=next((x for f in (_factor,_two_type,_partition,_signed_identity,_source_flow) if (x:=f(g,result)) is not None),None)
            if prepared is None and ask is not None and side=='primary' and g.objective.sense!='count':
                request={'stem':g.stem,'constraints':[c.expression for c in g.constraints],
                         'variables':[{'name':s.name,'domain':s.domain,'lb':s.lower,'ub':s.upper} for s in g.symbols],
                         'objective':g.objective.to_dict(),'requested':[s.expression for s in g.requested_slots]}
                draft=ask('pedagogy/'+stage,DECOMPOSE,request)
                kind='post_alignment_draft'
                if 'unsupported' in draft:
                    raise ValueError(str(draft['unsupported'])[:350])
                prepared=(_signed(g,result,draft) if draft.get('operation')=='signed_balance' else
                          _arithmetic_draft(g,result,draft))
            if prepared is None:
                raise ValueError('no deterministic pedagogical decomposition')
            graph,proofs=prepared
            graph.validate_structure()
            executed=solve_graph(graph,timeout_ms=4000)
            if executed.status!='VERIFIED' or executed.to_dict()['answers']!=result['answers']:
                raise ValueError('pedagogical execution does not preserve all ordered projections')
        except (ValueError,TypeError,KeyError,SyntaxError,ArithmeticError,AttributeError) as exc:
            pedagogy[side]={'status':'UNKNOWN','reason':str(exc)[:400]}
        else:
            pedagogy[side]={'status':'VERIFIED','source':kind,'graph':graph.to_dict(),
                            'graph_sha256':graph.sha256,'solver_result':executed.to_dict(),'obligations':proofs}
    return {**pair,'pedagogy':pedagogy}


def pedagogical_view(pair):
    if pair is None or 'pedagogy' not in pair:
        return pair
    view={**pair,'alignment':dict(pair['alignment'])}
    for side,entry in pair['pedagogy'].items():
        if entry['status']=='VERIFIED':
            view[side]=entry['graph']
            view['alignment'][side+'_result']=entry['solver_result']
    return view


TRANSFER="""Return one JSON object. Select a common operation actually used in both lists of proven
steps. Compare the mathematical action and each continuation to the requested outputs. Return only
operation, anchor_step, target_step, each a string copied from the menus; if none applies return
only unsupported with a short reason. A union formula does not establish a maximum intersection.
A partition's arity and distinguishability belong to the target. A path to a final holding alone
is incomplete when the question asks for change. No numerical answers or prose are needed."""
_SUPPORTED={'signed_balance','assume_one_type','factor','count_parts','relative_speed','inclusion_exclusion','ratio_share'}


def _menus(g):
    return [{'id':s.id,'operation':s.operation,'inputs':list(s.inputs),'output':s.output}
            for s in g.solution.steps]


def transfer_flat(ask,anchor_pair,target_pair):
    if not anchor_pair or any(p['alignment']['status']!='VERIFIED' for p in (anchor_pair,target_pair)):
        return {'status':'UNKNOWN','reason':'missing pinned anchor or blind alignment'},None,None
    ag,tg=[ExecutableProblemGraph.from_dict(pedagogical_view(p)['primary']) for p in (anchor_pair,target_pair)]
    shared={s.operation for s in ag.solution.steps}&{s.operation for s in tg.solution.steps}&_SUPPORTED
    if not shared:
        return {'status':'UNKNOWN','reason':'no shared proved pedagogical operation reaches the requests'},None,None
    packet={'anchor_steps':_menus(ag),'target_steps':_menus(tg),'permitted_operations':sorted(shared)}
    if len(shared)==1 and all(sum(s.operation in shared for s in g.solution.steps)==1 for g in (ag,tg)):
        op=next(iter(shared))
        raw={'operation':op,**{side+'_step':next(s.id for s in g.solution.steps if s.operation==op)
                              for side,g in (('anchor',ag),('target',tg))}}
    else:
        if ask is None:
            return {'status':'UNKNOWN','reason':'ambiguous named steps'},None,None
        raw=ask('transfer',TRANSFER,packet)
    if 'unsupported' in raw:
        return {'status':'UNKNOWN','reason':str(raw['unsupported'])[:350]},None,None
    try:
        if set(raw)!={'operation','anchor_step','target_step'} or raw['operation'] not in shared:
            raise ValueError('transfer needs one permitted operation and two actual step ids')
        from .formal_gen_v3 import _proposal_defaults
        fields=dict(raw)
        _proposal_defaults(fields,ag,tg)
        op=fields['operation']
        if op in ('relative_speed','inclusion_exclusion','ratio_share'):
            selected=[next(s for s in g.solution.steps if s.id==fields[k+'_step'])
                      for k,g in (('anchor',ag),('target',tg))]
            shapes=[_bindings(s) for s in selected]
            if op=='inclusion_exclusion':
                names=('first','second','overlap','delta'); domain=()
            elif op=='ratio_share':
                if shapes[0][0]!=shapes[1][0]:
                    raise ValueError('different projected ratio shares')
                names=('total','ratio','delta');domain=('ratio > 0',)
            elif all(shape=='difference' for shape,_ in shapes):
                names=('fast','slow','delta'); domain=()
            elif all(shape=='quotient' for shape,_ in shapes):
                names=('gap','duration','delta');domain=('duration > 0',)
            else:
                names=('slow','gap','duration','delta');domain=('duration > 0',)
            fields['symbols']=[{'name':n,'domain':'rational'} for n in names]
            fields['domain']=domain
            for side,step,(shape,keys) in zip(('anchor','target'),selected,shapes):
                vals=(names[:-1] if len(set(s for s,_ in shapes))==1 else
                      ('slow+gap/duration','slow') if shape=='difference' else ('gap','duration'))
                fields[side+'_bindings']={**dict(zip(keys,vals)),step.output:'delta'}
        fields['symbols']=tuple(SymbolSpec.from_dict(s) for s in fields.get('symbols',()))
        for key in ('path','domain','anchor_path'):
            fields[key]=tuple(fields.get(key,()))
        for key in ('anchor_factor','target_factor'):
            if key in fields:
                fields[key]=FactorWitness(fields[key]['factor'],tuple(fields[key]['quotients']))
        if 'partition' in fields:
            fields['partition']=PartitionAdaptation(**fields['partition'])
        proposal=TransferProposal(**fields)
        cert=verify_transfer_v3(ag,tg,proposal,timeout_ms=4000)
        return {**cert.to_dict(),'flat_submission':raw,'proposal':asdict(proposal),
                'operation_cues':[],'bridge_cues':[]},cert,proposal
    except (ValueError,TypeError,KeyError,StopIteration) as exc:
        return {'status':'UNKNOWN','reason':'invalid flat transfer: '+str(exc)[:350]},None,None
