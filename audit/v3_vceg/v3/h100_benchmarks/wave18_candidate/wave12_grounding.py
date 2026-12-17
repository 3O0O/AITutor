"""Recover public arithmetic across declarative bindings and certify alternate DAG paths."""
import ast
from dataclasses import replace
from fractions import Fraction
import re

from audit.v3_vceg.v3.formal_v3.ir import ExecutableProblemGraph,SymbolSpec
from audit.v3_vceg.v3.formal_v3.sandbox_solver import check_sat,solve_graph
from audit.v3_vceg.v3.formal_v3.dag_solution_graph import synthesize_dag
from audit.v3_vceg.v3.formal_v3.work_left_guard import check_work_left,coverage_obligations
from audit.v3_vceg.v3.gate1_v3.flat_math_v3 import _graph
from .wave11_decision import allocation_check


def expression(graph):
    from .wave17_grounding import exact_view
    graph=exact_view(graph)
    if graph.objective.sense!="exact" or len(graph.requested_slots)!=1:return None
    defs={}
    for c in graph.constraints:
        eq=ast.parse(c.expression,mode="eval").body
        if isinstance(eq,ast.Compare) and len(eq.ops)==1 and isinstance(eq.ops[0],ast.Eq):
            a,b=eq.left,eq.comparators[0]
            if not isinstance(a,ast.Name):a,b=b,a
            if isinstance(a,ast.Name) and not any(isinstance(n,ast.Name) and n.id==a.id for n in ast.walk(b)):
                if a.id in defs:return None
                defs[a.id]=b
    budget=128
    def expand(node,scope):
        nonlocal budget
        budget-=1
        if budget<0:raise ValueError("arithmetic projection exceeds budget")
        if isinstance(node,ast.Name) and node.id in defs and node.id not in scope:return expand(defs[node.id],scope|{node.id})
        if isinstance(node,ast.Constant) and type(node.value) in (int,float):return node
        if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.UAdd,ast.USub)):return ast.UnaryOp(node.op,expand(node.operand,scope))
        if isinstance(node,ast.BinOp) and isinstance(node.op,(ast.Add,ast.Sub,ast.Mult,ast.Div)):
            return ast.BinOp(expand(node.left,scope),node.op,expand(node.right,scope))
        raise ValueError("unresolved public arithmetic")
    return expand(ast.parse(graph.requested_slots[0].expression,mode="eval").body,set())


def rational_difference(forms):
    """Compare exact rational functions including every excluded denominator zero."""
    import sympy as sp
    def fraction(node, restrictions):
        if isinstance(node, ast.Name):return sp.Symbol(node.id),sp.Integer(1)
        if isinstance(node,ast.Constant):return sp.Rational(str(node.value)),sp.Integer(1)
        if isinstance(node,ast.UnaryOp):
            a,b=fraction(node.operand,restrictions)
            return (-a if isinstance(node.op,ast.USub) else a),b
        a,b=fraction(node.left,restrictions)
        c,d=fraction(node.right,restrictions)
        if isinstance(node.op,ast.Add):return a*d+c*b,b*d
        if isinstance(node.op,ast.Sub):return a*d-c*b,b*d
        if isinstance(node.op,ast.Mult):return a*c,b*d
        if not isinstance(node.op,ast.Div):raise ValueError("unsupported varied arithmetic")
        restrictions.append(c)
        return a*d,b*c
    domains=[];parts=[]
    for form in forms:
        restrictions=[]
        parts.append(fraction(ast.parse(form,mode="eval").body,restrictions))
        domains.append(" and ".join(f"(({v}) != 0)" for v in sorted(set(restrictions),key=str) if v.is_nonzero is not True) or "True")
    (a,b),(c,d)=parts
    x,y=domains
    delta=sp.expand(a*d-c*b)
    different=f"(({delta}) != 0)"
    if x==y:return f"({x}) and {different}"
    return f"(({x}) and not ({y})) or (({y}) and not ({x})) or (({x}) and ({y}) and {different})"


def projected(paths,stem):
    """No substitution shortcut before proving the original feasible sets."""
    from .request_contract import extract_request
    from .fidelity import certify, event_graph
    from .event_sim_wire import ground
    if len(paths)!=2:
        return []
    request=extract_request(stem)
    program=ground(stem)
    left,right=(ExecutableProblemGraph.from_dict(path["executable_graph"]) for path in paths)
    _,proof,_=certify(left,program,request)
    if right!=event_graph(program,stem)[0]:
        # Captured Wave 17 pairs have a second declarative variant.
        certify(right,program,request)
    receipt={k:proof[k] for k in ("status","parameters","parameter_domain","source_projection",
                                  "independent_semantic_credit","unsimplified_formula","simplified_formula")}
    enriched=[]
    for path,graph in zip(paths,(left,right)):
        try:
            tree=expression(graph)
        except ValueError:
            return []
        if tree is None:return []
        expr=ast.unparse(tree)
        wire=dict(reason="inline proved total definitions",mode="expression",variables=[],constraints=[],
                  objective=dict(kind="exact",expr=None),requested=[expr])
        arithmetic=_graph(wire,stem,False)
        solved=solve_graph(arithmetic,timeout_ms=1500)
        if solved.status!="VERIFIED" or len(solved.answers)!=1 or type(solved.answers[0]) is bool:return []
        ans=list(path["protected_answers"].values())
        if len(ans)!=1 or Fraction(str(ans[0]))!=Fraction(str(solved.answers[0])):return []
        d=synthesize_dag(arithmetic)
        routes=coverage_obligations(d.solution,d.public_facts,d.protected_answers)
        enriched.append((tree,dict(solution_graph=d.solution.to_dict(),public_facts=d.public_facts,
                         protected_answers=d.protected_answers,coverage_obligations=routes,
                         coverage_complete=bool(routes)),receipt))
    return enriched


def concepts(tree,stem,history,path):
    from audit.v3_vceg.v3.formal_v3.ir import SolutionGraph
    graph=SolutionGraph.from_dict(path["solution_graph"])
    guard=check_work_left(graph,path["public_facts"],history,"",protected_answers=path["protected_answers"],coverage_obligations=path["coverage_obligations"],public_stem=stem)
    if guard.status!="MEANINGFUL_WORK_PRESERVED":return {}
    text=stem.lower()
    def has(op):return any(isinstance(n,op) for n in ast.walk(tree))
    questions=[]
    lead={}
    pairs=re.search(r"\bpairs? of (\w+)\b",text)
    if pairs and has(ast.Mult) and any(isinstance(n,ast.BinOp) and isinstance(n.op,ast.Mult) and
            any(isinstance(v,ast.Constant) and v.value==2 for v in (n.left,n.right)) for n in ast.walk(tree)) and re.search(r"weigh|\blb",text):
        noun=pairs[1]
        questions.append(f"How would you account for both items in a pair of {noun} when using the listed weights?")
    inclusion=re.search(r"including (?:the |a )?([a-z]+(?: [a-z]+){0,2})[)?.,]",text)
    if inclusion and isinstance(tree,ast.BinOp) and isinstance(tree.op,ast.Add):
        questions.append(f"How could you check whether your proposed total includes the {inclusion[1]} exactly once?")
    if re.search(r"\b(?:sold|gave away|spent|removed) (?:a |one )?(?:third|quarter|half|\d+/\d+) of",text) and re.search(r"\b(?:start|originally|initially)\b",text) and has(ast.Div) and has(ast.Sub):
        obj=re.search(r"of (?:her|his|the|their) ([a-z]+(?: [a-z]+)?)",text)
        if obj:questions.append(f"Which fraction of the {obj[1]} remained immediately after the fractional sale you are reversing?")
    groups=re.search(r"both (\w+) have the same number of (\w+)",text)
    if groups and has(ast.Div) and has(ast.Sub):
        questions.append(f"How could you test a proposed count for one group against the total {groups[2]} across both {groups[1]}?")
    for q in questions:
        if pairs and "in a pair" in q:subject=f"the listed weights of the {pairs[1]}"
        elif inclusion and "includes" in q:subject=f"the {inclusion[1]}"
        elif groups and "proposed count" in q:subject=f"the {groups[2]} across both {groups[1]}"
        else:
            obj=re.search(r"of (?:her|his|the|their) ([a-z]+(?: [a-z]+)?)",text)
            if not obj:continue
            subject=f"the {obj[1]} remaining after a sale"
        lead[q]=f"Consider {subject}."
    return {("scope_question",q):dict(operation="scope_question",terms=(q,),lead=lead[q],output=graph.requested_outputs[0],subgoal_receipt=guard.to_dict()) for q in lead}


def calculation_plans(tree,stem,history,path):
    """Bind public quantities to an actual proper subtree on each independent projection."""
    from .wave7_grounding import number, NUM, unit
    text=stem.lower()
    choices={}
    def operands(node):
        if not isinstance(node,ast.BinOp):return None
        if not all(isinstance(n,ast.Constant) and type(n.value) in (float,int) for n in (node.left,node.right)):return None
        return sorted([Fraction(str(node.left.value)),Fraction(str(node.right.value))])
    def offer(node,key,lead,question):
        wire=dict(reason="verified intermediate subtree",mode="expression",variables=[],constraints=[],
                  objective=dict(kind="exact",expr=None),requested=[ast.unparse(node)])
        g=_graph(wire,stem,False)
        result=solve_graph(g,timeout_ms=1500)
        if result.status!="VERIFIED":return
        dag=synthesize_dag(g)
        guard=check_work_left(dag.solution,dag.public_facts,history,"",protected_answers=dag.protected_answers,
                              public_stem=stem,coverage_obligations=coverage_obligations(dag.solution,dag.public_facts,dag.protected_answers))
        if guard.status!="MEANINGFUL_WORK_PRESERVED":return
        choices[("certified_calculation",key)]=dict(operation="certified_calculation",terms=(question,),lead=lead,
            output=dag.solution.requested_outputs[0],subgoal_receipt=guard.to_dict(),
            arithmetic_expression=ast.unparse(node),calculation_guard=(dag.solution,dag.protected_answers),
            calculation_facts=dag.public_facts)
    pairs=re.search(r"\bpair of (\w+) (?:are|is|weighs?|contains?)\s+("+NUM+r")\s+(lb|kg|kilogram|pound)s?\b",text)
    rates=re.search(r"(?:each of (?:her|his|the|their) |each )([a-z]+)\s+(?:needs?\s+)?("+NUM+r")\s+(cups|grams|liters|pounds)\b",text)
    for node in ast.walk(tree):
        values=operands(node)
        if node is tree or values is None:continue
        if pairs:
            noun,amount,label=pairs.groups()
            weight=number(amount)
            doubled=isinstance(node.op,ast.Add) and values==[weight,weight]
            multiplied=isinstance(node.op,ast.Mult) and values==sorted([2,weight])
            if doubled or multiplied:
                offer(node,"pair "+amount,f"Consider one pair of {noun}.",
                    f"What is the combined weight of both {noun} if each weighs {amount} {label}?")
        if rates and isinstance(node.op,ast.Mult) and re.search(r"\bevery day|\beach day|\bper day",text):
            animals,amount,measure=rates.groups()
            for match in re.finditer(r"("+NUM+r")\s+"+re.escape(animals)+r"\b",text):
                if sorted([number(amount),number(match[1])])==values:
                    offer(node,"daily "+animals,f"Consider the daily allowance for each {unit(animals)}.",
                        f"How many {measure} would supply all {match[1]} {animals} for a full day?")
    return choices


def add_plans(sides,paths,stem,history,tainted,diagnostics=None):
    def failure(detail,reason='failed_projection'):
        if diagnostics is not None:
            diagnostics.append(dict(reason=reason,detail=detail))
    if not paths or not all("executable_graph" in p for p in paths):
        return failure('missing executable projection')
    try:
        enriched=projected(paths,stem)
    except (ValueError,SyntaxError,KeyError,TypeError,ArithmeticError,RecursionError) as exc:
        return failure(type(exc).__name__,'exception')
    if not enriched:
        return failure('no certified common arithmetic projection')
    for side,(tree,path,proof) in zip(sides,enriched):
        additions=concepts(tree,stem,history,path) if tainted else {}
        additions.update(calculation_plans(tree,stem,history,path))
        if tainted:additions.update(allocation_check(path,stem,history))
        for key,plan in additions.items():
            plan.update(symbolic_projection=proof,expanded_path=path)
            side[key]=plan

def varied_alignment(left,right,stem):
    """Legacy two-graph clients must also pass both independent source checks."""
    from .fidelity import certify, failure
    from .request_contract import extract_request
    from .event_sim_wire import ground
    try:
        c=extract_request(stem)
        events=ground(stem)
        proofs=[certify(g,events,c)[1] for g in (left,right)]
        return dict(proofs[0],checked_projection_count=2,second_projection=proofs[1])
    except (ValueError,TypeError,KeyError,SyntaxError,ArithmeticError,RecursionError) as exc:
        return failure(exc)
