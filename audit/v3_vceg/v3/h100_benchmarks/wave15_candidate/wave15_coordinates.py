"""Propose alpha-renamings only from unambiguous public bindings or answer slots."""
import ast
from fractions import Fraction
import re
from dataclasses import replace

def coordinate_keys(graph,stem):
    fixed={}
    for c in graph.constraints:
        e=ast.parse(c.expression,mode="eval").body
        if not isinstance(e,ast.Compare) or len(e.ops)!=1 or not isinstance(e.ops[0],ast.Eq):
            continue
        for name,n in ((e.left,e.comparators[0]),(e.comparators[0],e.left)):
            if isinstance(name,ast.Name) and isinstance(n,ast.Constant) and type(n.value) in (int,float):
                fixed.setdefault(name.id,set()).add(Fraction(str(n.value)))
    result={}
    for s in graph.symbols:
        vals=set(fixed.get(s.name,()))
        if s.lower==s.upper and s.lower is not None:
            vals.add(Fraction(str(s.lower)))
        slots=tuple(i for i,r in enumerate(graph.requested_slots) if r.expression==s.name)
        if len(vals)==1:
            value,=vals
            if s.stem_span and stem.count(s.stem_span)==1:
                span=s.stem_span
            else:
                # Unlabeled equal-valued occurrences cannot be coupled.
                matches=list(re.finditer(r"(?<![\w.])"+re.escape(str(value))+r"(?![\w.]|\.\d)",stem))
                if len(matches)!=1:
                    return None
                span=matches[0].span()
            key=("quantity",str(value),span,s.unit,s.role,s.time_index)
        elif slots and not vals:
            key=("output",slots,s.unit,s.role,s.time_index)
        else:
            # A one-unknown public equation also names its coordinate by role:
            # e.g. 17 == <divisor> * 4 + 1, independently of the IR identifier.
            import copy
            shapes=[]
            for constraint in graph.constraints:
                tree=ast.parse(constraint.expression,mode="eval").body
                names={v.id for v in ast.walk(tree) if isinstance(v,ast.Name)}
                if names!={s.name}:
                    continue
                literals=[n.value for n in ast.walk(tree) if isinstance(n,ast.Constant)]
                if not literals or not all(re.search(r"(?<![0-9.])"+re.escape(str(v))+r"(?![0-9.]|\.\d)",stem) for v in literals):
                    continue
                class Mask(ast.NodeTransformer):
                    def visit_Name(self,node):
                        return ast.Name("coordinate",ast.Load())
                shapes.append(ast.dump(Mask().visit(copy.deepcopy(tree)),include_attributes=False))
            if not shapes:
                return None
            key=("public_equations",tuple(sorted(shapes)),s.unit,s.role,s.time_index)
        if key in result:
            return None
        result[key]=s
    return result

def matched_graphs(left,right,stem):
    from audit.v3_vceg.v3.gate1_v3.flat_math_v3 import _renamed
    a,b=coordinate_keys(left,stem),coordinate_keys(right,stem)
    if a is None or b is None or a.keys()!=b.keys():
        return None
    if any((a[k].domain,a[k].values)!=(b[k].domain,b[k].values) for k in a):
        return None
    # Equal-valued but differently bound inputs must never share a parameter.
    # The native perturbation language currently has one symbol per magnitude.
    # Until it can encode those axes separately, decline ambiguous bindings.
    values=[k[1] for k in a if k[0]=="quantity"]
    if len(set(values))!=len(values):
        raise ValueError("distinct quantity bindings share a magnitude; independent variation unavailable")
    permutation={b[k].name:a[k].name for k in a}
    aligned=_renamed(replace(right,symbols=tuple(b[k] for k in a)),permutation)
    return left,aligned,permutation
