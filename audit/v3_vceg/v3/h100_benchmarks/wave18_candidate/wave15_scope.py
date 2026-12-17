"""Reconcile a public inclusion clause with a certified additive projection."""
import ast
from fractions import Fraction
import re

def reconciliation(path,stem,history,tainted):
    if not tainted or 'executable_graph' not in path:
        return {}
    from audit.v3_vceg.v3.formal_v3.ir import SolutionGraph
    from audit.v3_vceg.v3.formal_v3.work_left_guard import check_work_left
    from .wave7_grounding import add_includes
    g=SolutionGraph.from_dict(path["solution_graph"])
    if len(g.requested_outputs)!=1:
        return {}
    root,=g.requested_outputs
    source=path['executable_graph']
    checked=check_work_left(g,path['public_facts'],history,"",protected_answers=path['protected_answers'],
                            coverage_complete=path['coverage_complete'],public_stem=stem)
    if checked.status!="MEANINGFUL_WORK_PRESERVED":
        return {}
    for match in re.finditer(r"\b(?:including|inclusive of)\s+(?:the |any )?([a-z]+(?: [a-z]+){0,3})(?=[).,?!])",stem,re.I):
        phrase=match[1].lower()
        name=phrase.replace(" ","_")
        if len(source['requested_slots'])!=1 or not add_includes(g,root,name):
            continue
        expression=ast.parse(source['requested_slots'][0]['expression'],mode='eval').body
        if not isinstance(expression,ast.BinOp) or not isinstance(expression.op,ast.Add):
            continue
        components=(expression.left,expression.right)
        for i,value in enumerate(components):
            other=components[1-i]
            if not isinstance(value,ast.Name) or value.id!=name or not isinstance(other,ast.BinOp) or not isinstance(other.op,ast.Mult):
                continue
            bindings={v['name']:Fraction(str(v['lower'])) for v in source['symbols']
                      if v['lower'] is not None and v['lower']==v['upper']}
            if any(not isinstance(x,ast.Name) or x.id not in bindings for x in (other.left,other.right)):
                continue
            factors=sorted([bindings[other.left.id],bindings[other.right.id]])
            # An equation in the visible learner turn must close the other addend.
            number=r"(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
            pattern=rf"(?<![\d.])\$?{number}\s*[x×*]\s*\$?{number}\s*=\s*\$?{number}(?![\d,]|\.\d)"
            for a,b,total in re.findall(pattern,' '.join(history),re.I):
                a,b,total=(Fraction(v.replace(',','')) for v in (a,b,total))
                if sorted((a,b))==factors and a*b==total:
                    return {('scope_reconciliation',phrase):dict(operation='scope_check',terms=(phrase,),output=root,
                        subgoal_receipt=checked.to_dict(),public_span=match[0],verified_subtotal=str(total))}
    return {}
