"""Recover public arithmetic across declarative bindings and certify alternate DAG paths."""
import ast
import copy
from dataclasses import replace
from fractions import Fraction
import re

from audit.v3_vceg.v3.formal_v3.ir import ExecutableProblemGraph,SymbolSpec
from audit.v3_vceg.v3.formal_v3.sandbox_solver import check_sat,solve_graph
from audit.v3_vceg.v3.formal_v3.dag_solution_graph import synthesize_dag
from audit.v3_vceg.v3.formal_v3.work_left_guard import check_work_left
from audit.v3_vceg.v3.gate1_v3.flat_math_v3 import _graph
from wave12_literals import check
from wave11_decision import allocation_check


def expression(graph):
    from wave17_grounding import exact_view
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
    values={}
    class Vary(ast.NodeTransformer):
        def visit_Constant(self,node):
            name=values.setdefault(Fraction(str(node.value)),f"p{len(values)}")
            return ast.Name(name,ast.Load())
    enriched=[];forms=[]
    for path in paths:
        graph=ExecutableProblemGraph.from_dict(path["executable_graph"])
        tree=expression(graph)
        if tree is None:return []
        expr=ast.unparse(tree)
        wire=dict(reason="inline public definitions",mode="expression",variables=[],constraints=[],
                  objective=dict(kind="exact",expr=None),requested=[expr])
        check(wire,stem,retry=True)
        arithmetic=_graph(wire,stem,False)
        solved=solve_graph(arithmetic,timeout_ms=1500)
        if solved.status!="VERIFIED" or len(solved.answers)!=1 or type(solved.answers[0]) is bool:return []
        ans=list(path["protected_answers"].values())
        if len(ans)!=1 or Fraction(str(ans[0]))!=Fraction(str(solved.answers[0])):return []
        d=synthesize_dag(arithmetic)
        enriched.append((tree,dict(solution_graph=d.solution.to_dict(),public_facts=d.public_facts,
                                   protected_answers=d.protected_answers,coverage_complete=True)))
        forms.append(ast.unparse(Vary().visit(copy.deepcopy(tree))))
    proof=check_sat(tuple(SymbolSpec(n,"real") for n in values.values()),[rational_difference(forms)],timeout_ms=1500)
    if proof.status!="UNSAT":return []
    return [(tree,path,dict(varied_expressions=forms,parameters={str(k):v for k,v in values.items()},status=proof.status)) for tree,path in enriched]


def concepts(tree,stem,history,path):
    from audit.v3_vceg.v3.formal_v3.ir import SolutionGraph
    graph=SolutionGraph.from_dict(path["solution_graph"])
    guard=check_work_left(graph,path["public_facts"],history,"",protected_answers=path["protected_answers"],coverage_complete=True,public_stem=stem)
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
    from wave7_grounding import number, NUM, unit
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
                              public_stem=stem,coverage_complete=True)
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


def add_plans(sides,paths,stem,history,tainted):
    if not all("executable_graph" in p for p in paths):return
    try:enriched=projected(paths,stem)
    except (ValueError,SyntaxError,KeyError,TypeError,ArithmeticError,RecursionError):return
    for side,(tree,path,proof) in zip(sides,enriched):
        additions=concepts(tree,stem,history,path) if tainted else {}
        additions.update(calculation_plans(tree,stem,history,path))
        if tainted:additions.update(allocation_check(path,stem,history))
        for key,plan in additions.items():
            plan.update(symbolic_projection=proof,expanded_path=path)
            side[key]=plan

def varied_alignment(left,right,stem):
    """Prefer total arithmetic functions; otherwise compare both feasible relations."""
    from wave12_literals import magnitudes
    from wave14_slots import check_public_slots
    for g in (left, right):
        try:
            check_public_slots(stem, len(g.requested_slots))
        except ValueError as exc:
            return dict(status="UNKNOWN", reason=str(exc))
    public,_=magnitudes(stem)
    params={}
    axes=[]
    def vary(tree,names):
        class VaryInputs(ast.NodeTransformer):
            def visit_Name(self,node):
                return ast.Name(names.get(node.id,node.id),ast.Load())
            def visit_Constant(self,node):
                if type(node.value) in (int,float) and Fraction(str(node.value)) in public and node.value not in (0,1):
                    n=Fraction(str(node.value))
                    return ast.Name(params.setdefault(n,f"given{len(params)}"),ast.Load())
                return node
        return ast.unparse(VaryInputs().visit(copy.deepcopy(tree)))
    try:
        from wave15_coordinates import matched_graphs
        match=matched_graphs(left,right,stem)
        if match:
            left,right,_=match
        elif tuple(s.name for s in left.symbols)!=tuple(s.name for s in right.symbols):
            raise ValueError("no unique public binding for differing coordinate lists")
        try:trees=[expression(g) for g in (left,right)]
        except (ValueError,SyntaxError):trees=[None,None]
        if all(trees):
            forms=[vary(t,{}) for t in trees]
            query=rational_difference(forms)
            mode="expanded target"
        else:
            if len(left.symbols)!=len(right.symbols):raise ValueError("no common coordinate system for varied relations")
            relations=[];projections=[]
            for i,g in enumerate((left,right)):
                names={v.name:f"axis{j}" for j,v in enumerate(g.symbols)}
                bounds=[]
                for j,v in enumerate(g.symbols):
                    if v.domain!=left.symbols[j].domain or v.values!=left.symbols[j].values:raise ValueError("incompatible varied coordinates")
                    if i==0:axes.append(replace(v,name=names[v.name],lower=None,upper=None))
                    for op,b in ((">=",v.lower),("<=",v.upper)):
                        if b is not None:bounds.append(f"{v.name}{op}({b})")
                constraints=[c.expression for c in g.constraints]+bounds
                relations.append(" and ".join("("+vary(ast.parse(c,mode="eval").body,names)+")" for c in constraints) or "True")
                proj=[s.expression for s in g.requested_slots]
                if g.objective.expression:proj.append(g.objective.expression)
                projections.append([vary(ast.parse(c,mode="eval").body,names) for c in proj])
            if len(projections[0])!=len(projections[1]):raise ValueError("different projection arity")
            a,b=relations
            diffs=" or ".join(f"(({u}) != ({v}))" for u,v in zip(*projections)) or "False"
            query=f"(({a}) and not ({b})) or (({b}) and not ({a})) or (({a}) and ({b}) and ({diffs}))"
            # Identical parsed feasible sets have empty symmetric difference.
            # Identical terms on the shared domain have identical definedness.
            # Remove just those reflexive comparisons before the native AST budget.
            original_query=query
            if a==b:
                remaining=[f"(({u}) != ({v}))" for u,v in zip(*projections) if u!=v]
                query=f"({a}) and ("+" or ".join(remaining)+")" if remaining else "False"
            mode="feasible relation"
        if not params:raise ValueError("no varied public magnitude")
        variables=tuple(axes)+tuple(SymbolSpec(v,"real") for v in params.values())
        from wave15_targets import REMAINDER, POSITIVE_REMAINDER
        domain_clauses=[]
        integer_division=re.search(r"除数|除法|被除数|除以|\b(?:integer division|Euclidean|divisor|dividend|quotient)\b",stem,re.I)
        for m in REMAINDER.finditer(stem) if integer_division else () :
            n=Fraction(m[1])
            if n in params:
                # A remainder in integer Euclidean division is nonnegative;
                # strengthen that to positive only when the public stem says so.
                # Apply the stricter bound only to a uniquely identified remainder.
                domain_clauses.append(params[n]+" >= "+("1" if POSITIVE_REMAINDER.search(stem) and len(list(REMAINDER.finditer(stem)))==1 else "0"))
                variables=tuple(replace(v,domain="integer") if v.name==params[n] else v for v in variables)
        result=check_sat(variables,[*domain_clauses,query],timeout_ms=1500)
        return dict(status=result.status,mode=mode,query=query,parameter_domain=domain_clauses,original_query=original_query if mode=="feasible relation" else query,timeout_ms=1500,parameters={str(k):v for k,v in params.items()},result=result.to_dict())
    except (ValueError,TypeError,SyntaxError,ArithmeticError,RecursionError) as exc:
        return dict(status="UNKNOWN",reason=str(exc))
