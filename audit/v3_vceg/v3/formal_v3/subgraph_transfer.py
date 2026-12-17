"""Counterfactual substeps extracted from the two executable graphs.

The public input to discovery is two aligned IRs. Each match retains the actual
operand expressions, constraint/slot provenance and the open relation proved
over fresh coordinates. No archive, teaching draft or solved label is an input.
"""
from __future__ import annotations

import ast
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
import itertools
import re

import sympy as sp

from .ir import ExecutableProblemGraph, SymbolSpec, active_invariants
from .sandbox_solver import Expression, Interpreter, check_sat, exact_expression_tree


@dataclass
class RelationProof:
    status: str
    reason: str
    domain_witness: dict | None
    counterexample: dict | None
    obligations: list[dict]


@dataclass
class SubgraphMatch:
    operation: str
    operation_cues: tuple[str, ...]
    bridge_cues: tuple[str, ...]
    changed_conditions: dict
    anchor_origins: tuple
    target_origins: tuple
    domain_witness: dict
    obligations: list[dict]
    anchor_relation: str
    target_relation: str
    anchor_mapping: dict
    target_mapping: dict
    target_occurrences: tuple = ()
    anchor_occurrences: tuple = ()
    # Only elementary choices actually inside the matched kernel. Origins
    # bind a whole equation/slot and are too coarse to identify a decision.
    decision_ids: tuple = ()
    decision_bindings: tuple = ()


def _names(expr):
    return {n.id for n in ast.walk(exact_expression_tree(expr)) if isinstance(n, ast.Name)}


def _rename(expr, substitutions):
    class Rename(ast.NodeTransformer):
        def visit_Name(self, node):
            if node.id in substitutions:
                return exact_expression_tree(substitutions[node.id])
            return node
    return ast.unparse(Rename().visit(exact_expression_tree(expr)))


def verify_relations(anchor_relation, target_relation, parameters, *, domain=(), timeout_ms=2000):
    """Check D, functionality, variation, and D & S & ~T for a fixed mapping.

    The output coordinate is 'out'. A failing proposed direction is returned
    with its model and is never repaired by silently trying a different map.
    """
    obligations = []
    witness = None
    try:
        symbols = tuple(SymbolSpec(p) if isinstance(p, str) else p for p in parameters)
        names = {s.name for s in symbols}
        domain = tuple(domain)
        if ('out' not in names or len(symbols) != len(names) or len(names) < 2
                or any(n.startswith('cf_') for n in names)
                or any('out' in _names(d) for d in domain)):
            raise ValueError('invalid parameter domain or output coordinate')
        for relation in (anchor_relation, target_relation):
            used = _names(relation)
            if 'out' not in used or not (used - {'out'}) or not used <= names:
                raise ValueError('unbound or input-independent relation')
        queries = [('counterfactual domain', domain, 'SAT'),
                   ('source relation attainable', (*domain, anchor_relation), 'SAT'),
                   ('forward counterexample D & S & ~T',
                    (*domain, anchor_relation, f'not ({target_relation})'), 'UNSAT')]
        out = next(s for s in symbols if s.name == 'out')
        other = SymbolSpec('cf_output', out.domain, out.lower, out.upper, out.values)
        aliases = {s.name:'cf_' + s.name for s in symbols}
        varied = tuple(SymbolSpec(aliases[s.name], s.domain, s.lower, s.upper, s.values)
                       for s in symbols)
        for title, relation in dict.fromkeys((('source', anchor_relation), ('target', target_relation))):
            if title == 'target' and relation == anchor_relation:
                continue
            queries.append((title+' has one output per input',
                            (*domain, relation, _rename(relation, {'out':other.name}),
                             'out != cf_output'), 'UNSAT'))
            queries.append((title+' changes output under input variation',
                            (*domain, *(_rename(d, aliases) for d in domain), relation,
                             _rename(relation, aliases), 'out != cf_out'), 'SAT'))
        for name, clauses, expected in queries:
            available = symbols
            if name.endswith('per input'):
                available += (other,)
            elif name.endswith('variation'):
                available += varied
            result = check_sat(available, clauses, timeout_ms=timeout_ms)
            obligations.append(dict(name=name, query=list(clauses), status=result.status))
            if result.status != expected:
                return RelationProof('UNKNOWN' if result.status == 'UNKNOWN' else 'REFUTED',
                                     name + (': '+result.reason if result.reason else ''),
                                     witness, result.witness, obligations)
            if name == 'source relation attainable':
                witness = result.witness
        return RelationProof('VERIFIED', 'forward entailment on a varying domain', witness,
                             None, obligations)
    except (TypeError, ValueError, SyntaxError, RecursionError, AttributeError) as exc:
        return RelationProof('UNKNOWN', str(exc), witness, None, obligations)


@dataclass
class _View:
    # The signature indexes independently extracted relations. Equality of this
    # index proposes a mapping; only the subsequent solver can admit it.
    signature: tuple
    relation: str
    bindings: dict
    origins: tuple
    domain: tuple
    operation: str
    cues: tuple
    score: int
    detail: str
    output: str


_OPS = {ast.Add: '+', ast.Sub: '-', ast.Mult: '*', ast.Div: '/'}
_WORDS = {'+': ('sum', '相加'), '-': ('difference', '相减'),
          '*': ('product', '相乘'), '/': ('quotient', '相除')}


def _patterns(node, depth=0):
    """Connected rooted trees, with boundary edges as symbolic input ports."""
    text = ast.unparse(node)
    yield ('arg',), (text,)
    if depth >= 4 or not isinstance(node, ast.BinOp) or type(node.op) not in _OPS:
        return
    op = _OPS[type(node.op)]
    for (a, av), (b, bv) in itertools.product(_patterns(node.left, depth+1),
                                               _patterns(node.right, depth+1)):
        if op in ('+', '*') and a > b:
            yield (op, b, a), bv + av
        else:
            yield (op, a, b), av + bv


def _instantiate(shape, terms, ops, guards):
    if shape == ('arg',):
        return next(terms)
    op, left, right = shape
    a = _instantiate(left, terms, ops, guards)
    b = _instantiate(right, terms, ops, guards)
    ops.append(op)
    if op == '/':
        guards.append(b + ' != 0')
    return f'({a} {op} {b})'


def _label(ops, shape, stem):
    if (len(ops)==2 and ops[-1]=='*' and ops[0] in ('+','-')
            and re.search(r'米|千米',stem) and re.search(r'每|速度|同时',stem)):
        return 'relative_speed', ('相对速度','按两者速度的和或差计算距离','relative speed')
    if all(op == '+' for op in ops):
        if re.search(r'(?:种|多少|共有).*?(?:选择|选法|取法)|共有.*?种|(?:ways|options) (?:to|for)|how many (?:choices|ways)',stem,re.I):
            return 'sum_rule', ('分类相加', '互斥选择的数量相加', 'sum of alternatives')
        return 'multi_term_sum', ('各项相加','sum the terms')
    if ops.count('*') > 1 and '+' in ops:
        return 'sum_of_products', ('把各项乘积相加', '乘积之和', 'sum of products')
    if shape==('+',('*',('arg',),('arg',)),('arg',)) and ('商' in stem and '余' in stem):
        return 'quotient_remainder', ('除数乘商再加余数', '商和余数', 'quotient and remainder')
    if shape==('+',('*',('-',('arg',),('arg',)),('arg',)),('arg',)) and '等差' in stem:
        return 'arithmetic_progression', ('项数减一再乘公差', '等差数列', 'arithmetic progression')
    if shape==('-',('+',('arg',),('arg',)),('arg',)):
        return 'sum_difference', ('相加后扣除', '相加后减去第三项', 'sum less a component')
    if len(ops)==2 and '/' in ops and '*' in ops and re.search(r'速度|每层|每秒|每小时|每分钟|照这样|单位量',stem):
        return 'unit_rate_scaling', ('先求单位量再按份数换算', '单位量', 'unit rate scaling')
    op_name = '_then_'.join(_WORDS[o][0] for o in ops)
    return op_name, ('再'.join(_WORDS[o][1] for o in ops), ' then '.join(_WORDS[o][0] for o in ops))


def _active_bound(graph,index):
    # A constraint whose removal leaves the optimum unchanged cannot teach
    # the extremal projection, even when its syntax resembles the source.
    from .dag_solution_graph import synthesize_dag
    dag = synthesize_dag(graph)
    return bool(dag.nodes_for_origin('constraint',index))


def _direct_views(graph):
    for index, slot in enumerate(graph.requested_slots):
        yield exact_expression_tree(slot.expression), (('slot', index),), {}
    for index, relation in enumerate(graph.constraints):
        node = exact_expression_tree(relation.expression)
        if (isinstance(node, ast.Compare) and len(node.ops) == 1
                and (isinstance(node.ops[0], ast.Eq)
                     or graph.objective.sense in ('maximize','minimize') and
                     _active_bound(graph, index))):
            for expr in (node.left, node.comparators[0]):
                yield expr, (('constraint', index),), {}


def _equations(graph):
    for i, c in enumerate(graph.constraints):
        node = exact_expression_tree(c.expression)
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and isinstance(node.ops[0], ast.Eq):
            yield i, node.left, node.comparators[0]


def _sym(node, symbols):
    expr = Expression(ast.unparse(node), set(symbols))
    return Interpreter(symbols, 'sympy').run(expr)


def _linear_projections(graph):
    """Symbolic elimination of unit-coefficient incidence rows.

    Lift each RHS observation *before* elimination. The resulting formula
    keeps repeated observations distinct and stores their graph bindings.
    """
    eqs = list(_equations(graph))
    variables = [sp.Symbol(s.name) for s in graph.symbols]
    if not (3 <= len(eqs) == len(variables) <= 7):
        return
    env = {str(s):s for s in variables}
    expressions, bindings, labels = [], {}, []
    for i, a, b in eqs:
        left, right = _sym(a, env), _sym(b, env)
        if not (isinstance(left, sp.Expr) and isinstance(right, sp.Expr)):
            return
        poly = left-right
        const = poly.subs({x:0 for x in variables})
        coeffs = [poly.coeff(x) for x in variables]
        if any(v not in (-1, 0, 1) for v in coeffs) or sp.expand(poly-const-sum(
                x*v for x,v in zip(variables,coeffs))) != 0:
            return
        if const:
            name = f'given_{i}'
            if name in env:
                return
            value = abs(const)
            bindings[name] = str(value)
            poly = poly - const + sp.sign(const)*sp.Symbol(name)
        expressions.append(poly)
        labels.append(('constraint',i))
    matrix,rhs = sp.linear_eq_to_matrix(expressions,variables)
    if not matrix.det():
        return
    inverse = matrix.inv()
    for slot in graph.requested_slots:
        if slot.expression in env:
            i = variables.index(env[slot.expression])
            expression = (inverse.row(i)*rhs)[0]
            origins = tuple(label for label,coef in zip(labels,inverse.row(i)) if coef)
            # Order signed terms by their incidence support. Two margins can
            # share a component; an extra isolated class is added afterwards.
            summands = expression.as_ordered_terms()
            negative = [-term for term in summands if term.could_extract_minus_sign()]
            positive = [term for term in summands if not term.could_extract_minus_sign()]
            def incidence(term):
                for j,(idx,l,r) in enumerate(eqs):
                    if str(term)==f'given_{idx}':
                        return sum(bool(c) for c in matrix.row(j))
                return 0
            margins = [term for term in positive if incidence(term)>=2]
            if len(negative)==1 and len(margins)==2:
                other = [str(term) for term in positive if term not in margins]
                subtotal = f'(({margins[0]} + {margins[1]}) - {negative[0]})'
                yield exact_expression_tree(' + '.join((subtotal,*other))), origins, bindings
            else:
                yield exact_expression_tree(str(expression)), origins, bindings


@lru_cache(maxsize=8192)
def _influences(context, subterm):
    """Change all equal occurrences together, retaining the surrounding math."""
    needle = ast.dump(exact_expression_tree(subterm))
    fresh = 'cf_subterm'
    while fresh in _names(context):
        fresh += 'x'
    class Vary(ast.NodeTransformer):
        def visit(self,node):
            if ast.dump(node) == needle:
                return ast.Name(fresh,ast.Load())
            return super().visit(node)
    changed = Vary().visit(exact_expression_tree(context))
    env = {x:sp.Symbol(x) for x in _names(ast.unparse(changed))}
    if fresh not in env:
        return False
    try:
        return env[fresh] in sp.cancel(_sym(changed,env)).free_symbols
    except (ArithmeticError, TypeError, ValueError):
        return False


def _expression_candidates(graph):
    sources = itertools.chain(_direct_views(graph), _linear_projections(graph))
    for root, origins, substitutions in sources:
        context = ast.unparse(root)
        if len(origins)==1 and origins[0][0]=='constraint' and not substitutions:
            original = exact_expression_tree(graph.constraints[origins[0][1]].expression)
            context = f'({ast.unparse(original.left)}) - ({ast.unparse(original.comparators[0])})'
        for node in ast.walk(root):
            if not isinstance(node,ast.BinOp) or not _influences(context,ast.unparse(node)):
                continue
            variants = [node]
            # Invert a ratio of rates without losing the divisor's definedness.
            if (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div)
                    and isinstance(node.right, ast.BinOp) and isinstance(node.right.op, ast.Div)):
                variants.append(ast.BinOp(ast.BinOp(node.right.right, ast.Div(), node.right.left),
                                          ast.Mult(), node.left))
            for variant in variants:
                if not isinstance(variant, ast.BinOp):
                    continue
                for shape, args in _patterns(variant):
                    if len(args) < 3 or len(args) > 9:
                        continue
                    if any(not _influences(ast.unparse(variant),arg) for arg in args):
                        continue
                    bindings = {f'p{i}': _rename(x, substitutions) if substitutions else x
                                for i,x in enumerate(args)}
                    # A closed arithmetic fragment composed entirely of
                    # uncited magnitudes has no grounded pedagogical ports.
                    if graph.stem and not any(_names(v) for v in bindings.values()):
                        numbers = set(re.findall(r'\d+',graph.stem))
                        if not any(numbers.intersection(re.findall(r'\d+',v)) for v in bindings.values()):
                            continue
                    # A repeated *variable* is the same coordinate in every
                    # counterfactual. Equal numerals at separate public ports
                    # can be varied independently as a more general schema.
                    aliases, coordinates = {}, []
                    for name, value in bindings.items():
                        coordinates.append(aliases.setdefault(value,name) if _names(value) else name)
                    ops, guards = [], []
                    formula = _instantiate(shape, iter(coordinates), ops, guards)
                    if len(set(coordinates)) < 2:
                        continue
                    if '/' in ops and variant is not node:
                        # a/(b/c) has the extra restriction c != 0.
                        c = ast.unparse(node.right.right)
                        candidates = [n for n,v in bindings.items() if v == c]
                        if not candidates:
                            continue
                        guards.append(f'{candidates[0]} != 0')
                    output = _rename(ast.unparse(node),substitutions)
                    name, cues = _label(ops,shape,graph.stem)
                    used = {n:v for n,v in bindings.items() if n in coordinates}
                    if (shape == ('/',('*',('arg',),('arg',)),('arg',))
                            and bindings['p2']=='2'):
                        yield _View(('half_product',), 'out == (p0*p1)/2',
                                    {k:bindings[k] for k in ('p0','p1')},
                                    origins,(), 'half_product',
                                    ('两因数之积除以二','取乘积的一半','half product'),
                                    37,ast.unparse(variant),output)
                    # At least two actual operations must survive abstraction.
                    yield _View(('tree',shape,tuple(coordinates)), 'out == '+formula, used,
                                origins,tuple(guards),name,cues,10+len(ops),
                                ast.unparse(variant),output)


def _shifts(graph):
    """Substitute only explicit one-step state updates into a ratio equation."""
    eqs = list(_equations(graph))
    shifts = {}
    def shifted(node):
        if not (isinstance(node, ast.BinOp) and type(node.op) in (ast.Add,ast.Sub)
                and isinstance(node.left, ast.Name) and isinstance(node.right,(ast.Name,ast.Constant))):
            return None
        delta = ast.unparse(node.right)
        return node.left.id, delta if isinstance(node.op, ast.Add) else '-('+delta+')'
    for i, a,b in eqs:
        for lhs,rhs in ((a,b),(b,a)):
            if isinstance(lhs,ast.Name) and shifted(rhs):
                shifts[lhs.id] = (i, shifted(rhs))
    for i,a,b in eqs:
        for lhs,rhs in ((a,b),(b,a)):
            if not (isinstance(rhs,ast.BinOp) and isinstance(rhs.op,ast.Mult)):
                continue
            for scale, stock in ((rhs.left,rhs.right),(rhs.right,rhs.left)):
                def resolve(n):
                    if isinstance(n,ast.Name) and n.id in shifts:
                        return shifts[n.id]
                    return i,shifted(n)
                li,l = resolve(lhs)
                ri,r = resolve(stock)
                if (not l or not r or l[0] == r[0]
                        or not isinstance(scale,(ast.Name,ast.Constant))):
                    continue
                bindings = dict(source_stock=r[0], scaled_change=r[1],
                                other_change=l[1], scale=ast.unparse(scale))
                origins = tuple(('constraint',n) for n in sorted({i,li,ri}))
                yield _View(('shifted_ratio',), 'out == scale*(source_stock+scaled_change)-other_change',
                            bindings,origins,(),'signed_stock_balance',
                            ('按各自增减后的数量比较倍数','数量的增减','post-change stock ratio'),
                            65,'updated stocks in '+ast.unparse(lhs)+' == '+ast.unparse(rhs),l[0])


def _row_system(graph):
    """Cramer's row operation for a connected, non-singular two-unknown system."""
    eqs = list(_equations(graph))
    if len(eqs)!=2 or len(graph.symbols)!=2:
        return
    variables = tuple(sp.Symbol(s.name) for s in graph.symbols)
    env = {str(x):x for x in variables}
    try:
        matrix, rhs = sp.linear_eq_to_matrix([_sym(a,env)-_sym(b,env) for _,a,b in eqs], variables)
    except (ValueError, TypeError):
        return
    if any(not c.is_Rational for c in list(matrix)+list(rhs)) or not matrix.det():
        return
    if any(not c for c in matrix):
        return
    # A scaled share of a fixed total depends on WHICH share was requested.
    # Leave that projection to a ratio-share verifier that binds the numerator.
    for i in (0,1):
        j = 1-i
        if matrix[i,0]==matrix[i,1] and matrix[j,0]*matrix[j,1]<0 and not rhs[j]:
            return
    # Choose the eliminated quantity from the actual request when possible.
    requested = [s.expression for s in graph.requested_slots]
    chosen = next((variables.index(env[s]) for s in requested if s in env),0)
    col, other = chosen, 1-chosen
    bindings = {k:str(v) for k,v in zip(('a','b','c','d','h','k'),
                 (matrix[0,col],matrix[0,other],matrix[1,col],matrix[1,other],rhs[0],rhs[1]))}
    guards = ('a*d-b*c != 0',)
    yield _View(('eliminate',), 'out*(a*d-b*c) == h*d-k*b', bindings,
                tuple(('constraint',i) for i,_,_ in eqs),guards,'simultaneous_elimination',
                ('联立两个等式消元','消去同一个未知量','eliminate a common unknown'),
                45, 'row elimination for '+str(variables[col]),str(variables[col]))


def _rates(graph):
    # A single quotient is not a candidate in isolation. There must be a
    # second use of the same inferred rate in a distinct equation, or an
    # explicit rescaling product within the ordered projection.
    cue = ('先求每单位对应的量','单位量','unit rate')
    eqs = list(_equations(graph))
    def candidate(amount,exposure,origins,detail,output):
        return _View(('rate',), 'out * exposure == amount',
                     {'exposure':ast.unparse(exposure),'amount':ast.unparse(amount)},
                     origins,('exposure != 0',),'unit_rate_scaling',cue,48,detail,output)
    for i,a,b in eqs:
        for amount,product in ((a,b),(b,a)):
            if not (isinstance(product,ast.BinOp) and isinstance(product.op,ast.Mult)):
                continue
            for rate,exposure in ((product.left,product.right),(product.right,product.left)):
                if (not isinstance(rate,ast.Name) or _names(ast.unparse(amount))
                        or _names(ast.unparse(exposure))):
                    continue
                for j,other_a,other_b in eqs:
                    if i==j:
                        continue
                    for other in (other_a,other_b):
                        if (isinstance(other,ast.BinOp) and isinstance(other.op,ast.Mult) and
                                any(isinstance(n,ast.Name) and n.id==rate.id
                                    for n in (other.left,other.right))):
                            yield candidate(amount,exposure,(('constraint',i),('constraint',j)),
                                            'use '+rate.id+' in '+ast.unparse(other),rate.id)
    for i,slot in enumerate(graph.requested_slots):
        n=exact_expression_tree(slot.expression)
        if not isinstance(n,ast.BinOp):
            continue
        choices=[]
        if isinstance(n.op,ast.Mult):
            for base,scale in ((n.left,n.right),(n.right,n.left)):
                if isinstance(base,ast.BinOp) and isinstance(base.op,ast.Div):
                    choices.append((base.left,base.right,scale))
        elif isinstance(n.op,ast.Div) and isinstance(n.left,ast.BinOp) and isinstance(n.left.op,ast.Mult):
            choices.append((n.left.left,n.right,n.left.right))
        for amount,exposure,scale in choices:
            if not all(_influences(slot.expression,ast.unparse(x)) for x in (amount,exposure,scale)):
                continue
            yield candidate(amount,exposure,(('slot',i),),'rescale per-unit amount by '+ast.unparse(scale),
                            f'({ast.unparse(amount)})/({ast.unparse(exposure)})')


def _decimals(graph):
    if not re.search(r'小数点|数位|位值|末尾添|decimal point|place value',graph.stem,re.I):
        return
    # Decimal rescaling is one typed operation, with an independent
    # power-of-ten check. Mere occurrence of the numeral ten is insufficient.
    factors=tuple(str(10**k) for k in range(1,13))
    allowed=' or '.join(f'factor == {q}' for n in factors for q in (n,'1/'+n))
    for root,origins,_ in _direct_views(graph):
        for term in ast.walk(root):
            if not isinstance(term,ast.BinOp) or type(term.op) not in (ast.Mult,ast.Div):
                continue
            for value,scale in ([(term.left,term.right),(term.right,term.left)]
                                if isinstance(term.op,ast.Mult) else [(term.left,term.right)]):
                if ast.unparse(scale) not in factors:
                    continue
                factor=ast.unparse(scale)
                if isinstance(term.op,ast.Div):
                    factor='1/'+factor
                context=ast.unparse(root)
                if origins[0][0]=='constraint':
                    row=exact_expression_tree(graph.constraints[origins[0][1]].expression)
                    context=f'({ast.unparse(row.left)}) - ({ast.unparse(row.comparators[0])})'
                if not _influences(context,ast.unparse(term)):
                    continue
                yield _View(('decimal',),'out == value * factor',
                            {'value':ast.unparse(value),'factor':factor},origins,(allowed,),
                            'decimal_place_shift',('按数位移动小数点','小数点移位','decimal place shift'),
                            52,'decimal scale '+factor,ast.unparse(term))


def _views(graph):
    if graph.objective.sense not in ('exact','minimize','maximize'):
        return []
    graph.validate_structure()
    return list(itertools.chain(_shifts(graph),_row_system(graph),_rates(graph),_decimals(graph),_expression_candidates(graph)))


def _under_complement(graph, view):
    if not _overlap_interpretation(graph,view):
        return False
    wanted = ast.dump(exact_expression_tree(view.output))
    origins = [graph.requested_slots[i].expression if k=='slot' else graph.constraints[i].expression
               for k,i in view.origins]
    return any(isinstance(n,ast.BinOp) and isinstance(n.op,ast.Sub) and ast.dump(n.right)==wanted
               for expr in origins for n in ast.walk(exact_expression_tree(expr)))


def _change_conditions(a,t,x,y):
    conditions = {}
    ai,ti = active_invariants(a),active_invariants(t)
    for k in sorted(ai.keys()|ti.keys()):
        if ai.get(k) != ti.get(k):
            conditions[k] = ti.get(k)
    if len(a.requested_slots)!=len(t.requested_slots):
        conditions['requested_arity'] = 'complete all '+str(len(t.requested_slots))+' ordered target projections'
    if a.objective.sense != t.objective.sense:
        conditions['objective'] = t.objective.sense
    units_a = tuple(s.unit for s in a.requested_slots)
    units_t = tuple(s.unit for s in t.requested_slots)
    if units_a != units_t and any(units_a+units_t):
        conditions['requested_units'] = ' / '.join(units_t)
    for s in t.requested_slots:
        if isinstance(exact_expression_tree(s.expression), ast.BinOp):
            if any(o[0]=='constraint' for o in y.origins):
                conditions['target_final_projection'] = 'evaluate ordered target expression '+s.expression
    if x.signature==('shifted_ratio',):
        def net(v):
            n = v.bindings
            env = {k:sp.Symbol(k) for k in _names(n['scaled_change'])|_names(n['other_change'])}
            return _sym(exact_expression_tree(n['scaled_change']), env)+_sym(exact_expression_tree(n['other_change']),env)
        an,tn = net(x),net(y)
        slots={s.expression for s in t.requested_slots}
        for i,l,r in _equations(t):
            for lhs,rhs in ((l,r),(r,l)):
                if (isinstance(lhs,ast.Name) and isinstance(rhs,ast.BinOp)
                        and isinstance(rhs.op,ast.Add) and isinstance(rhs.right,ast.Name)
                        and rhs.right.id in slots):
                    conditions['requested_change'] = (rhs.right.id+' = '+lhs.id+' - '+ast.unparse(rhs.left))
        if (an==0)!=(tn==0):
            conditions['stock_conservation'] = ('total is conserved' if tn==0
                                                else 'account for the net change of both stocks')
    if x.signature==('eliminate',):
        def signs(v):
            b=v.bindings
            for c,d in (('a','c'),('b','d')):
                if abs(sp.Rational(b[c])) == abs(sp.Rational(b[d])) == 1:
                    return sp.sign(sp.Rational(b['h'])*sp.Rational(b['k'])/
                                   (sp.Rational(b[c])*sp.Rational(b[d])))
            return None
        def both_offsets(v):
            b=v.bindings
            return all(sp.Rational(b[c])*sp.Rational(b[d])<0 for c,d in (('a','b'),('c','d')))
        if both_offsets(x) and both_offsets(y) and {signs(x),signs(y)}=={-1,1}:
            conditions['offset_polarity'] = ('two offsets with the same sign' if signs(y)==1
                                              else 'offsets with opposite signs')
        def requested_coordinate(v):
            p = {k:sp.Rational(value) for k,value in v.bindings.items()}
            for c,d,h in (('a','b','h'),('c','d','k')):
                if p[h]==0 and p[c]*p[d]<0:
                    ratio = -p[d]/p[c]
                    if ratio!=1:
                        return 'larger initial quantity' if ratio>1 else 'smaller initial quantity'
            for c,d,h in (('a','b','h'),('c','d','k')):
                if p[c]==-p[d] and p[h]!=0:
                    return 'larger quantity' if p[h]/p[c]>0 else 'smaller quantity'
            return None
        ac,tc=requested_coordinate(x),requested_coordinate(y)
        if ac and tc and ac!=tc:
            conditions['requested_coordinate']=tc
    if x.operation==y.operation=='relative_speed':
        def speed_units(graph):
            distance=next((u for u in ('千米','公里','厘米','米') if u in graph.stem),'')
            time=next((u for u in ('小时','分钟','秒') if u in graph.stem),'')
            return distance+'/'+time if distance and time else ''
        if speed_units(t) and speed_units(a)!=speed_units(t):
            conditions['rate_units'] = speed_units(t)
    if x.signature==('rate',):
        conditions['target_scale'] = y.detail
    if x.signature==('decimal',) and x.bindings['factor']!=y.bindings['factor']:
        conditions['place_scale']='multiply by target place-value scale '+y.bindings['factor']
    if _under_complement(t,y) and not _under_complement(a,x):
        conditions['target_complement']='subtract the shared subtotal from the target whole'
    if x.signature[0]=='tree' and len(t.requested_slots)==1 and y.origins[0][0]=='slot':
        slot = t.requested_slots[0].expression
        if ast.dump(exact_expression_tree(slot))!=ast.dump(exact_expression_tree(y.detail)):
            conditions['target_final_projection'] = 'continue to the full requested expression '+slot
    return conditions


def _bridge(graph, view):
    # Only substrings of the public anchor can be rendered as historical cues.
    # Prefer the sentence with the most bindings and relation cues, never an
    # answer deduced from either graph.
    clauses = [s.strip() for s in re.split(r'[，,；;。．！？?!\n]',graph.stem) if s.strip()]
    tokens = {m.group() for v in view.bindings.values() for m in re.finditer(r'\d+',v)}
    def affinity(clause):
        numbers = set(re.findall(r'\d+',clause))
        return (len(tokens & numbers), sum(c in clause for c in view.cues),-len(clause))
    if not clauses:
        return ()
    best = max(clauses,key=affinity)
    # If no numeral/alias binds an individual clause, preserve the complete
    # public example. A short setting phrase cannot identify a relation.
    return (best if any(affinity(best)[:2]) else graph.stem,)


def _local_obligation(view):
    return dict(name='extract '+view.operation+' from executable graph',
                query=[repr(view.origins),view.detail,view.relation,
                       *[n+' <- '+v for n,v in view.bindings.items()]],status='VERIFIED')


def _common_label(x,y,a,t):
    if x.operation == y.operation == 'sum_difference':
        if _overlap_interpretation(a,x) and _overlap_interpretation(t,y):
            return 'inclusion_exclusion', ('容斥','相加后扣除重复计算的部分','inclusion-exclusion')
    if x.operation==y.operation:
        return x.operation,x.cues
    # The same algebraic tree need not have the same physical interpretation.
    ops=[]
    if x.signature[0]=='tree':
        _instantiate(x.signature[1],iter(x.signature[2]),ops,[])
        return _label(ops,x.signature[1],'')
    return x.operation,x.cues


def _overlap_interpretation(graph,view):
    if not (view.signature[0]=='tree' and view.signature[1] ==
            ('-',('+',('arg',),('arg',)),('arg',))):
        return False
    if len(view.origins)>1:
        # An incidence model gives the total as a sum of disjoint atoms, and
        # obtains each marginal by omitting one of these atoms.
        for _,a,b in _equations(graph):
            for total,partition in ((a,b),(b,a)):
                if not isinstance(total,ast.Name) or not isinstance(partition,ast.BinOp):
                    continue
                symbols=_names(ast.unparse(partition))
                if len(symbols)<3:
                    continue
                omit={part.right.id for _,l,r in _equations(graph) for part in (l,r)
                      if isinstance(part,ast.BinOp) and isinstance(part.op,ast.Sub)
                      and isinstance(part.left,ast.Name) and part.left.id==total.id
                      and isinstance(part.right,ast.Name) and part.right.id in symbols}
                if len(omit)>=2:
                    return True
    common=view.bindings.get('p2','')
    return any(re.search(r'(?<![\w.])'+re.escape(common)+r'(?![\d.])',s)
               and re.search(r'全对|都对|都会|两.*都|交集|同时',s)
               for s in re.split(r'[，,。．；;]',graph.stem))


def find_subgraphs(anchor, target, *, timeout_ms=2000, target_dag=None):
    """Yield solver-verified, graph-bound candidates in deterministic order."""
    if not isinstance(anchor,ExecutableProblemGraph) or not isinstance(target,ExecutableProblemGraph):
        raise ValueError('expected two executable graphs')
    if anchor.objective.sense == target.objective.sense == 'count':
        from .transfer_verify_v3 import partition_subgraph
        result = partition_subgraph(anchor,target,timeout_ms)
        if result is not None:
            yield result
        return
    avs, tvs = _views(anchor), _views(target)
    source, dest = defaultdict(list),defaultdict(list)
    for view in avs:
        source[view.signature].append(view)
    for view in tvs:
        dest[view.signature].append(view)
    def priority(k):
        left,right=source[k][0],dest[k][0]
        score=left.score
        if left.operation==right.operation=='sum_difference' and (
                _overlap_interpretation(anchor,left) and _overlap_interpretation(target,right)):
            score=60
        return -score,repr(k)
    for sig in sorted(source.keys() & dest.keys(), key=priority):
        anchors = _distinct_occurrences(source[sig])
        targets = _distinct_occurrences(dest[sig])
        x, y = anchors[0], targets[0]
        # A stricter source precondition cannot be silently added to the
        # target. Restrict discovery to identical native guard sets.
        guards = tuple(dict.fromkeys(g for v in targets for g in v.domain))
        if any(set(v.domain) != set(guards) for v in (*anchors, *targets)):
            continue
        proofs = {}
        for left, right in itertools.product(anchors,targets):
            key = left.relation, right.relation
            if key not in proofs:
                proofs[key] = verify_relations(*key, (*left.bindings,'out'),
                                               domain=guards, timeout_ms=timeout_ms)
        if any(p.status!='VERIFIED' for p in proofs.values()):
            continue
        try:
            embeddings = list(_derive_kernel(x.signature,x.relation,timeout_ms))
            embeddings += _verify_embeddings(anchor, anchors, guards, timeout_ms)
            embeddings += _verify_embeddings(target, targets, guards, timeout_ms)
            if target_dag is not None:
                groups = [tuple(n for k,i in v.origins for n in target_dag.nodes_for_origin(k,i))
                          for v in targets]
                target_dag.certify_reachability([n for group in groups for n in group], groups=groups)
        except ValueError:
            continue
        name, cues = _common_label(x,y,anchor,target)
        bindings = _matched_choices(anchor, target, anchors, targets, target_dag)
        yield SubgraphMatch(name, cues, _bridge(anchor,x), _change_conditions(anchor,target,x,y),
                            _origins(anchors), _origins(targets), proofs[x.relation,y.relation].domain_witness,
                            [*map(_local_obligation,anchors), *map(_local_obligation,targets),
                             *embeddings, *[o for p in proofs.values() for o in p.obligations]],
                            x.relation, y.relation, _bindings(anchors), _bindings(targets),
                            tuple(v.origins for v in targets), tuple(v.origins for v in anchors),
                            tuple(b['step_id'] for b in bindings), bindings)


def _distinct_occurrences(views):
    unique = {}
    for v in views:
        unique.setdefault((v.origins, tuple(v.bindings.items()), v.output), v)
    return list(unique.values())


def _origins(views):
    return tuple(dict.fromkeys(o for v in views for o in v.origins))


def _bindings(views):
    mappings = [dict(v.bindings, out=v.output) for v in views]
    return mappings[0] if len(mappings)==1 else {'occurrences':mappings}


@lru_cache(maxsize=64)
def _derive_kernel(signature, relation, timeout_ms):
    """Prove the symbolic elimination from lifted rows before substituting data."""
    if signature == ('eliminate',):
        premises = ('a*d-b*c != 0', 'a*out+b*other == h', 'c*out+d*other == k')
    elif signature == ('shifted_ratio',):
        premises = ('out + other_change == scale * (source_stock + scaled_change)',)
    else:
        return ()
    query = (*premises, f'not ({relation})')
    coordinates = sorted(set().union(*(_names(e) for e in query)))
    result = check_sat(tuple(SymbolSpec(n) for n in coordinates),query,timeout_ms=timeout_ms)
    if result.status != 'UNSAT':
        raise ValueError('symbolic row derivation failed')
    return (dict(name='derive elimination from parameterized native rows',
                 query=list(query),status=result.status),)


def _verify_embeddings(graph, views, guards, timeout_ms):
    log = []
    for view in views:
        mapping = dict(view.bindings,out=view.output)
        native = _rename(view.relation,mapping)
        claims = [('actual graph entails instantiated substep',native)]
        if guards:
            domain = ' and '.join('('+_rename(g,mapping)+')' for g in guards)
            claims.insert(0, ('actual graph satisfies mapped domain',domain))
        for name, claim in claims:
            query = [c.expression for c in graph.constraints] + ['not ('+claim+')']
            result = check_sat(graph.symbols,query,timeout_ms=timeout_ms)
            if result.status!='UNSAT':
                raise ValueError('unverified embedding: '+name)
            log.append(dict(name=name, query=query, status=result.status))
    return log


def find_subgraph(anchor,target,*,timeout_ms=2000,target_dag=None):
    match = next(find_subgraphs(anchor,target,timeout_ms=timeout_ms,target_dag=target_dag),None)
    if match is None:
        raise ValueError('no nontrivial proved substep reaches all ordered target requests')
    return match


def _public_port(graph, value, *, ordinal=False):
    """Require a unique, literal occurrence or a justified sequence offset."""
    if ordinal and value == '1':
        return dict(kind='first ordinal', expression='1')
    if ordinal and any(slot.expression == value for slot in graph.requested_slots):
        return dict(kind='requested ordinal', expression=value)
    if not re.fullmatch(r'\d+', value):
        return None
    spans = [m.span() for m in re.finditer(r'(?<![\d.])' + re.escape(value) + r'(?!\d|\.\d)', graph.stem)]
    if len(spans) != 1:
        return None
    return dict(kind='public operand', expression=value, span=list(spans[0]))


def _matched_choices(anchor, target, anchors, targets, dag):
    """Bind a common subexpression, not any available ancestor of the slot.

    Supported fragment: a two-port choice over independently cited public
    operands inside an exact composite. A compound port is opaque. E.g.,
    proving (a+b)*c does not justify an arbitrary step used to obtain a.
    """
    if dag is None or len(anchors) != 1:
        return ()
    left = anchors[0]
    if left.signature[0] != 'tree' or anchor.objective.sense != target.objective.sense:
        return ()
    if (anchor.domain != target.domain or active_invariants(anchor) != active_invariants(target)
            or [(s.unit, s.time_index, s.role) for s in anchor.requested_slots]
            != [(s.unit, s.time_index, s.role) for s in target.requested_slots]):
        return ()

    def context(g):
        kinds = (
            r'price|cost|per met(?:er|re)|[$¥￥]|元|价钱|售价',
            r'speed|velocity|km/h|速度|相向|同向|每秒|每小时|每分钟',
            r'quotient|remainder|商|余数|除数',
            r'先前|原来|before', r'后来|之后|after',
        )
        return tuple(bool(re.search(word, g.stem, re.I)) for word in kinds)

    if context(anchor) != context(target) or context(target)[2]:
        # A product commutes, the quotient and divisor roles do not. Until
        # the full Euclidean domain is transported, this is algebra only.
        return ()
    candidates = []
    for right in targets:
        if (left.operation != right.operation or left.relation != right.relation
                or left.signature != right.signature):
            continue
        roots = [i for k, n in right.origins for i in dag.nodes_for_origin(k, n)]
        scope = set(roots)
        for n in reversed(dag.nodes):
            if n.id in scope:
                scope.update(n.inputs)
        for node in ast.walk(exact_expression_tree(right.relation)):
            if not (isinstance(node, ast.BinOp) and isinstance(node.left, ast.Name)
                    and isinstance(node.right, ast.Name) and type(node.op) in _OPS):
                continue
            ports = (node.left.id, node.right.id)
            if ports[0] == ports[1] or any(k not in right.bindings or k not in left.bindings for k in ports):
                continue
            ordinal = ('等差' in anchor.stem and '等差' in target.stem and isinstance(node.op, ast.Sub)
                       and left.bindings[ports[1]] == right.bindings[ports[1]] == '1'
                       and re.search(r'第\s*\$*' + re.escape(right.bindings[ports[0]]) + r'\$*个', target.stem))
            bound = [[_public_port(g, v.bindings[k], ordinal=ordinal) for k in ports]
                     for g, v in ((anchor, left), (target, right))]
            if not all(itertools.chain.from_iterable(bound)):
                continue
            if any(pair[0] == pair[1] for pair in bound):
                continue
            a, b = (int(q['expression']) for q in bound[1])
            op = _OPS[type(node.op)]
            # Distinguishing witness against a plausible wrong operator.
            if op == '/' and b == 0:
                continue
            correct = {'+':a+b, '-':a-b, '*':a*b, '/':sp.Rational(a,b) if b else None}[op]
            distractor = '-' if op == '+' else '+'
            if correct == (a-b if distractor == '-' else a+b):
                continue
            expected = ast.dump(exact_expression_tree(f'{a} {op} {b}'))
            eligible = [n for n in dag.nodes if n.kind == 'MEANINGFUL_DECISION' and n.id in scope
                        and ast.dump(exact_expression_tree(_rename(n.expression, dag.public_facts))) == expected]
            if len(eligible) == 1:
                candidates.append(dict(step_id=eligible[0].id, operator=op, ports=list(ports),
                                       anchor=bound[0], target=bound[1], distractor=distractor))
    return tuple(candidates)
