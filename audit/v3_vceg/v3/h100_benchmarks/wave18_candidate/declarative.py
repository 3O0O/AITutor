"""Controlled inverse grammar for declarative equations.

A proof rule matches a complete projection (including every defining equation),
not the solver's answer. Public leaves are bound by their role in the matched
rule. Only acyclic, total definitions or the explicit inverse rules below can
be eliminated. Unknown premises are never projected away.
"""
import ast
from dataclasses import replace
from fractions import Fraction

from .slot_schema import FidelityError
from .wave17_grounding import exact_view


def reject(message, cause='unsupported_constraint'):
    raise FidelityError(cause,message)


def tree(text):
    if len(text)>1024:
        reject('overlong clause','malformed_encoding')
    n=ast.parse(text,mode='eval').body
    if sum(1 for _ in ast.walk(n))>100:
        reject('oversized expression','malformed_encoding')
    return n


def same(a,b):
    return ast.dump(a)==ast.dump(b)


def equation(text):
    n=tree(text)
    if isinstance(n,ast.Compare) and len(n.ops)==1 and isinstance(n.ops[0],ast.Eq):
        return n.left,n.comparators[0]
    return None


def full_expression(g):
    """Return a closed expression only after a constructive lift for every variable."""
    defs={}
    for clause in g.constraints:
        pair=equation(clause.expression)
        if not pair:
            reject('side condition outside total definition grammar')
        a,b=pair
        if not isinstance(a,ast.Name):
            a,b=b,a
        if not isinstance(a,ast.Name) or a.id in defs:
            reject('unsupported or repeated defining equation')
        defs[a.id]=b
    if set(defs)!={s.name for s in g.symbols}:
        reject('incomplete definitions','unbound_symbol')
    used=set()
    remaining=200
    def expand(node,seen):
        nonlocal remaining
        remaining-=1
        if remaining<0:
            reject('expansion limit','malformed_encoding')
        if isinstance(node,ast.Name):
            if node.id in seen or node.id not in defs:
                reject('cyclic or missing input','unbound_symbol')
            used.add(node.id)
            return expand(defs[node.id],seen|{node.id})
        if isinstance(node,ast.BinOp) and isinstance(node.op,(ast.Add,ast.Sub,ast.Mult,ast.Div)):
            return ast.BinOp(expand(node.left,seen),node.op,expand(node.right,seen))
        if isinstance(node,ast.Constant) and type(node.value) in (int,float):
            return node
        reject('operation outside arithmetic grammar')
    result=tuple(expand(tree(slot.expression),set()) for slot in g.requested_slots)
    if used!=set(defs):
        reject('unsupported unused definition')
    return result


# Projection normal forms for the public fragment. The first form is the
# public reading. The other entries describe surface-preserving decompositions.
FORMS={
    'packed_stock': ('groups * group_size - used',),
    'equal_shares': ('(opening - used) / recipients',),
    'net_pay': ('unit_pay * duration - expense',),
    'discount_price': ('original * (1 - discount)','original - original * discount'),
    'weekly_hours': ('weeks * (5 * weekday + saturday + sunday)',
                     'weeks * (5 * weekday + (saturday + sunday))',
                     'weeks * (5 * weekday) + weeks * (saturday + sunday)'),
    'perimeter': ('2 * (yards * 3 + area / (yards * 3))',),
    'combined_rate': ('demand / (first_rate + second_rate)',),
    'mixed_travel': ('speed * (duration_hours + duration_minutes / 60)',),
    'missing_addend': ('final + used - opening','final - opening + used'),
    'missing_subtrahend': ('opening + arrival - final','opening - final + arrival'),
    'ordered_ratio': ('known_count / known_parts * sought_parts',
                      'known_count * sought_parts / known_parts','known_count * (sought_parts / known_parts)'),
    'combined_more': ('owned + (owned - distance)','2 * owned - distance'),
    'combined_fewer': ('owned + (owned + distance)','2 * owned + distance'),
    'wages': ('daily_pay * days_worked + overtime * hours_extra',),
    'travel': ('speed * (first_hours + second_hours)','speed * first_hours + speed * second_hours'),
    'race': ('(course / slower - course / faster) * 60',
             'course / slower * 60 - course / faster * 60'),
    'reverse_discount': ('paid / (1 - discount)',),
    'percent_stock': ('opening * (1 - discount) - used','opening - opening * discount - used'),
    'mixed_minutes': ('per_minute * (duration_hours * 60 + duration_minutes)',),
    'hours_minutes': ('per_minute * (duration_hours * 60)','per_minute * duration_hours * 60'),
    'affine_plus': ('(rhs - offset) / coefficient',),
    'affine_minus': ('(rhs + offset) / coefficient',),
    'basket': ('first_price * first_count + second_price * second_count',),
}


from . import ledger_frames, rate_frames
FORMS.update(ledger_frames.FORMS)
FORMS.update(rate_frames.FORMS)


def public_forms(c):
    family=c.family
    if family=='transfer':
        return (('2 * given + gap' if c.obligations[-1]=='after 多' else '2 * given - gap'),)
    if family=='scaled_division':
        return ('quotient','scale * remainder')
    if family=='divisor':
        return ('(dividend - remainder) / quotient' if 'dividend' in c.facts else 'remainder + 1',)
    if family=='dividend':
        return ('divisor * quotient + (divisor - 1)',)
    return (FORMS[family][0],)


def instantiate(form,facts):
    class Put(ast.NodeTransformer):
        def visit_Name(self,node):
            if node.id not in facts:
                return node
            return tree(str(facts[node.id]))
    return Put().visit(tree(form))


def _matches(node,form,values):
    """Decimal and rational spellings are interchangeable only at a leaf."""
    def match(n,p):
        if isinstance(p,ast.Name) and p.id in values:
            v=values[p.id]
            return same(n,tree(str(v))) or (isinstance(n,ast.Constant) and
                    type(n.value) in (int,float) and Fraction(str(n.value))==v)
        if isinstance(p,ast.BinOp):
            return (isinstance(n,ast.BinOp) and type(n.op)==type(p.op)
                    and match(n.left,p.left) and match(n.right,p.right))
        return same(n,p)
    return match(node,tree(form))


def _division(g,c):
    if len(g.symbols)!=1:
        reject('need a unique observable division coordinate','domain')
    var=g.symbols[0]
    if var.domain!='integer' or var.values:
        reject('integer division requires integer coordinates','domain')
    x=var.name
    facts=c.facts
    clauses=[tree(e.expression) for e in g.constraints]
    projection=tree(g.requested_slots[0].expression)
    if c.family=='dividend':
        positive='0 < r < d' in c.obligations
        lower=Fraction(str(var.lower)) if var.lower is not None else None
        upper=False
        for clause in clauses:
            if any(same(clause,tree(t)) for t in (x+' > 0','0 < '+x,x+' >= 1')):
                lower=max(1,lower or 0)
            elif any(same(clause,tree(t)) for t in (x+' >= 0','0 <= '+x)):
                lower=max(0,lower or 0)
            elif any(same(clause,instantiate(t,facts)) for t in
                     (x+' < divisor','divisor > '+x,x+' <= divisor - 1')):
                upper=True
            else:
                reject('unsupported fixed or additional remainder restriction','domain')
        if lower!=int(positive) or not upper or var.upper is not None:
            reject('remainder must track the divisor and public lower bound','domain')
        if not _matches(projection,'divisor * quotient + '+x,facts):
            reject('must project the dividend','wrong_projection')
    else:
        if not same(projection,tree(x)):
            reject('must project the divisor','wrong_projection')
        strict=False
        fixed=False
        for clause in clauses:
            if any(same(clause,instantiate(t,facts)) for t in
                   ('remainder < '+x,x+' > remainder',x+' >= remainder + 1')):
                strict=True
            elif isinstance(clause,ast.Compare) and len(clause.ops)==1 and isinstance(clause.ops[0],ast.Eq):
                if 'dividend' not in facts:
                    reject('unsupported fixed-dividend restriction')
                if not any(same(clause,instantiate(t,facts)) for t in
                           (x+' * quotient + remainder == dividend','quotient * '+x+' + remainder == dividend')):
                    reject('fixed dividend does not follow from the stem')
                fixed=True
            else:
                reject('unsupported divisor restriction')
        if ('dividend' in facts)!=fixed:
            reject('missing public dividend')
        if not strict or var.lower not in (0,1,None) or var.upper is not None:
            reject('divisor must exceed remainder without extra bounds','domain')
    return public_forms(c)



def _arithmetic_pattern(node, pattern, facts):
    # A complete shape match, allowing commutative swaps at the same node.
    # Public percentages may be spelled p/100, even when p/100 reduces.
    def walk(n, p):
        if isinstance(p, ast.Name) and p.id == 'discount':
            v=facts['discount']*100
            if (isinstance(n,ast.BinOp) and isinstance(n.op,ast.Div)
                    and same(n.left,tree(str(v))) and same(n.right,tree('100'))):
                return True
        if not isinstance(p, ast.BinOp):
            return _matches(n, ast.unparse(p), facts)
        if not isinstance(n, ast.BinOp) or type(n.op) != type(p.op):
            return False
        return ((walk(n.left,p.left) and walk(n.right,p.right))
                or isinstance(p.op,(ast.Mult, ast.Add))
                and walk(n.left,p.right) and walk(n.right,p.left))
    return walk(node,tree(pattern))


def _inverse_equation(g,c):
    forms={
        'missing_addend': ('opening + X - used', 'final'),
        'missing_subtrahend': ('opening + arrival - X', 'final'),
        'ordered_ratio': ('known_parts * X','known_count * sought_parts'),
        'affine_plus': ('coefficient * X + offset','rhs'),
        'affine_minus': ('coefficient * X - offset','rhs'),
        'reverse_discount': ('X * (1 - discount)', 'paid'),
    }
    if c.family not in forms or len(g.symbols)!=1 or len(g.constraints)!=1:
        return False
    name=g.symbols[0].name
    if g.requested_slots[0].expression!=name or name in c.facts:
        return False
    pair=equation(g.constraints[0].expression)
    if pair is None:
        return False
    left,right=forms[c.family]
    return any(_arithmetic_pattern(a,left.replace('X',name),c.facts)
               and _arithmetic_pattern(b,right,c.facts) for a,b in (pair,pair[::-1]))


def recognize(g,c):
    """Return the typed parametric functions proved by this complete graph."""
    facts=c.facts
    family=c.family
    slot=c.slots[0]
    if family in ('dividend','divisor'):
        return _division(g,c)
    if any(v.lower is not None or v.upper is not None or v.values for v in g.symbols):
        reject('extra variable restriction','domain')
    sorts=('real','rational') if slot.domain=='rational' else ('integer',)
    if any(v.domain not in sorts for v in g.symbols):
        reject('incompatible quantity sort','domain')
    if _inverse_equation(g,c):
        return public_forms(c)
    expr=full_expression(g)
    forms=public_forms(c)
    if family=='scaled_division':
        if not all(_matches(n,f,facts) for n,f in zip(expr,forms,strict=True)):
            reject('quotient and scaled remainder must remain ordered','wrong_projection')
        return forms
    for pattern in FORMS.get(family,forms):
        if _arithmetic_pattern(expr[0],pattern,facts):
            return (pattern,)
    reject('operator, role, multiplicity, time or projection mismatch','wrong_projection')


def read_graph(graph,request):
    graph.validate_structure()
    from audit.v3_vceg.v3.formal_v3.dual_align_v3 import _check_source
    if graph.stem!=request.stem or _check_source(graph,request.stem):
        reject('unbound public source','uncertain_source')
    if graph.solution.steps or graph.solution.requested_outputs or graph.invariants or graph.domain!='algebra':
        reject('unlicensed extra semantics in declarative input')
    g=exact_view(graph) if request.slots[0].operator=='shortfall' else graph
    if (len(g.requested_slots)!=len(request.slots) or g.objective.sense!=request.slots[0].objective
            or (g.objective.expression is not None and
                (g.objective.sense=='exact' or g.objective.expression!=g.requested_slots[0].expression))):
        reject('objective or ordered slots disagree','wrong_projection')
    result=[]
    for i,(slot,target) in enumerate(zip(g.requested_slots,request.slots)):
        if slot.stem_span and not (slot.stem_span in request.stem and
                                      (request.stem[slice(*target.span)].rstrip('？?．.') in slot.stem_span or
                                       slot.stem_span in request.stem[slice(*target.span)])):
            reject('wrong question citation','wrong_projection')
        if (slot.role not in (f'blank_{i+1}',target.subject) or slot.unit not in ('',target.unit_scale)
                or slot.time_index not in ('',target.time_interval)):
            reject('wrong owner, unit or time','wrong_projection')
        result.append(replace(slot,role=target.subject,unit=target.unit_scale,time_index=target.time_interval,
                              stem_span=request.stem[slice(*target.span)]))
    forms=recognize(g,request)
    # Legacy flat declarations carry no metadata. Bind only after recognizing
    # the complete rule, never use blank-to-blank agreement as evidence.
    typed=[]
    for v in g.symbols:
        slot=next((s for s in result if s.expression==v.name),None)
        role=slot.role if slot else ('remainder' if request.family=='dividend' else v.name)
        unit=slot.unit if slot else request.slots[0].unit_scale
        when=slot.time_index if slot else request.slots[0].time_interval
        if v.role not in ('',role) or v.unit not in ('',unit) or v.time_index not in ('',when):
            reject('wrong coordinate binding','wrong_projection')
        typed.append(replace(v,role=role,unit=unit,time_index=when,stem_span=v.stem_span or
                             (slot.stem_span if slot else g.stem)))
    return replace(g,symbols=tuple(typed),requested_slots=tuple(result)),forms
