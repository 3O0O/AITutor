"""Prove regrouping by symbolic signed source leaves in two verified additive DAGs."""
import ast
from dataclasses import replace
from fractions import Fraction
import re
from audit.v3_vceg.v3.formal_v3.ir import SolutionGraph, SolutionStep
from audit.v3_vceg.v3.formal_v3.work_left_guard import check_work_left

def linear(path):
    graph=SolutionGraph.from_dict(path["solution_graph"])
    if len(graph.requested_outputs)!=1:return None
    try:leaves={node:Fraction(str(v)) for node,v in path["public_facts"].items()}
    except (ValueError,ZeroDivisionError):return None
    terms={k:[(v,1)] for k,v in leaves.items()}
    for step in graph.steps:
        if step.output in terms:return None
        try:e=ast.parse(step.expression,mode="eval").body
        except SyntaxError:return None
        if isinstance(e,ast.Name) and e.id in terms and tuple(step.inputs)==(e.id,):
            terms[step.output]=terms[e.id]
        elif (isinstance(e,ast.BinOp) and isinstance(e.op,(ast.Add,ast.Sub))
              and isinstance(e.left,ast.Name) and isinstance(e.right,ast.Name)
              and tuple(step.inputs)==(e.left.id,e.right.id) and all(k in terms for k in step.inputs)):
            if {v for v,_ in terms[e.left.id]} & {v for v,_ in terms[e.right.id]}:return None
            sign=-1 if isinstance(e.op,ast.Sub) else 1
            terms[step.output]=terms[e.left.id]+[(v,c*sign) for v,c in terms[e.right.id]]
        else:return None
    root=terms.get(graph.requested_outputs[0],[])
    if len(root)<3 or len(set(v for v,_ in root))!=len(root):return None
    return graph,leaves,dict(root)

def work(graph,path,stem,history,candidate,answers):
    return check_work_left(graph,path["public_facts"],history,candidate,protected_answers=answers,
                           coverage_complete=path["coverage_complete"],public_stem=stem)

def bridge(sides,paths,stem,history):
    models=[linear(path) for path in paths]
    if not all(models) or models[0][2]!=models[1][2]:return
    for i,j in ((0,1),(1,0)):
        graph,leaves,root=models[i]
        other,peer,_=models[j]
        for key,plan in list(sides[i].items()):
            if key in sides[j] or plan["operation"] not in ("sum","difference"):continue
            step=next((s for s in graph.steps if s.output==plan["output"]),None)
            if not step or len(step.inputs)!=2 or not all(n in leaves for n in step.inputs):continue
            x,y=(leaves[n] for n in step.inputs)
            if x not in root or y not in root:continue
            if root[x] != (root[y] if plan["operation"]=="sum" else -root[y]):continue
            # An identity at one numerical assignment is insufficient. Each
            # abstract leaf needs its own unambiguous public occurrence.
            if any(v.denominator!=1 or len(re.findall(r"(?<![\w.])"+str(v)+r"(?!\w|\.\d)",stem))!=1 for v in (x,y)):continue
            if any(list(peer.values()).count(v)!=1 for v in (x,y)):continue
            a,b=(next(n for n,v in peer.items() if v==q) for q in (x,y))
            symbol="+" if plan["operation"]=="sum" else "-"
            value=x+y if symbol=="+" else x-y
            name="verified_subtotal"
            if name in peer or any(s.output==name or s.id==name for s in other.steps):continue
            target=SolutionStep(name,"add" if symbol=="+" else "subtract",f"{a} {symbol} {b}",name,(a,b),True)
            sub=replace(other,steps=(target,),requested_outputs=(name,))
            proof=work(sub,paths[j],stem,history,"",{name:str(value)})
            if proof.status!="MEANINGFUL_WORK_PRESERVED":continue
            # The root coefficient of the new subtotal is the signed coefficient
            # of x. Its removal leaves only the other independent public leaves.
            evidence=dict(leaf_coefficients={str(v):c for v,c in root.items()},subtotal_inputs=[str(x),str(y)],
                          coefficient=root[x],operation=symbol)
            own=replace(graph,requested_outputs=(step.output,))
            sides[i][key]=dict(plan,regroup_guard=(own,{step.output:str(value)}))
            sides[j][key]=dict(plan,step=name,output=name,subgoal_receipt=proof.to_dict(),regrouping=evidence,
                               regroup_guard=(sub,{name:str(value)}))

def validate_text(plans,paths,stem,history,text):
    for plan,path in zip(plans,paths):
        if "regroup_guard" not in plan:continue
        graph,answers=plan["regroup_guard"]
        intermediate=work(graph,path,stem,history,text,answers)
        final=work(SolutionGraph.from_dict(path["solution_graph"]),path,stem,history,text,path["protected_answers"])
        if any(p.status!="MEANINGFUL_WORK_PRESERVED" for p in (intermediate,final)):
            raise ValueError("regrouped prompt does not preserve intermediate and final work")
