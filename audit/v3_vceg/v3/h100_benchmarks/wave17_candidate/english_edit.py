"""Ground English interventions in two independent DAGs and replay each native edit."""
import ast
from dataclasses import replace
from fractions import Fraction
import hashlib
import json
import re

PRAISE = re.compile(r"\b(?:great|good job|well done|excellent|nice work|accurate|indeed|right track|on the right track|correct(?:ly|ed)?|you got it|identified the mistake|fixed it|that's right|that is right|you are right|you're right)\b", re.I)
STOP = set("and or than to in for from at with without who where when that which will would need needs can could has have had are is was were he she they it but per if then more fewer less left each remaining another times equal equals does do should".split())
NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.]|\.\d)")
WORDS = re.compile(r"\s+([A-Za-z]+)")


def sha(value):
    return hashlib.sha256(value.encode()).hexdigest()


def digest(value):
    return sha(json.dumps(value,ensure_ascii=False,separators=(",",":"),sort_keys=True))


def quantity_phrases(stem):
    """Only unambiguous numeral occurrences with a short, contiguous public noun phrase."""
    out={}
    for m in NUMBER.finditer(stem):
        words=[]
        pos=m.end()
        while len(words)<5:
            w=WORDS.match(stem,pos)
            if not w or w[1].lower() in STOP:break
            words.append(w[1].lower())
            pos=w.end()
        if not words or words[0]=="of" or words[-1]=="of" or len(words)==5:continue
        val=Fraction(m[0])
        out.setdefault(val,set()).add((stem[m.start():pos],tuple(words)))
    return {v:next(iter(vals)) for v,vals in out.items() if len(vals)==1}


def plans(path, stem, history, tainted=False):
    from audit.v3_vceg.v3.formal_v3.ir import SolutionGraph
    from audit.v3_vceg.v3.formal_v3.work_left_guard import check_work_left

    graph=SolutionGraph.from_dict(path["solution_graph"])
    facts=path["public_facts"]
    phrases=quantity_phrases(stem)
    mentioned={Fraction(m[0]) for s in [stem,*history] for m in NUMBER.finditer(s)}
    roots=set(graph.requested_outputs)
    ancestors=set(roots)
    for _ in range(len(graph.steps)):
        prior=len(ancestors)
        for step in graph.steps:
            if step.output in ancestors:ancestors.update(step.inputs)
        if len(ancestors)==prior:break
    choices={}
    for st in graph.steps:
        if not st.meaningful or st.output in roots or st.output not in ancestors:continue
        try:
            expr=ast.parse(st.expression,mode="eval").body
            if not isinstance(expr,ast.BinOp) or not isinstance(expr.op,(ast.Add,ast.Sub)):continue
            if not isinstance(expr.left,ast.Name) or not isinstance(expr.right,ast.Name):continue
            a,b=(Fraction(str(facts[n.id])) for n in (expr.left,expr.right))
            left,u=phrases[a];right,v=phrases[b]
        except (SyntaxError,KeyError,ValueError,ZeroDivisionError):
            continue
        if u!=v or a==b:continue
        symbol="sum" if isinstance(expr.op,ast.Add) else "difference"
        result=a+b if symbol=="sum" else a-b
        if result in mentioned or any(str(result)==str(val) for val in path["protected_answers"].values()):continue
        check=check_work_left(replace(graph,requested_outputs=(st.output,)),facts,history,"",
                              protected_answers={st.output:str(result)},coverage_complete=path["coverage_complete"],public_stem=stem)
        if check.status!="MEANINGFUL_WORK_PRESERVED":continue
        if symbol=="sum" and a>b:left,right=right,left
        terms=(left,right)
        choices[(symbol,*terms)]=dict(step=st.id,output=st.output,operation=symbol,terms=terms,
                                      subgoal_receipt=check.to_dict())
    from wave7_grounding import extended_plans
    choices.update(extended_plans(path,stem,history,tainted))
    if tainted:
        from wave11_decision import allocation_check
        choices.update(allocation_check(path,stem,history))
    from wave15_scope import reconciliation
    choices.update(reconciliation(path,stem,history,tainted))
    from wave17_grounding import complement_plan
    choices.update(complement_plan(path,stem,history,tainted))
    return choices


def render(plan,n):
    if plan["operation"] in ("scope_question","certified_calculation"):
        q,=plan["terms"]
        return [q] if n==1 else [plan["lead"],q]
    if plan["operation"]=="allocation_check":
        objects,=plan["terms"]
        question=f"How could you check that the {objects} already prepared and a proposed new batch would give everyone exactly one?"
        return [question] if n==1 else [f"Consider the {objects} already prepared.","How could you check whether adding a proposed batch would give everyone exactly one?"]
    if plan["operation"]=="equation_check":
        a,b=plan["terms"]
        question=f"How would you test proposed values of {a} and {b} against the stated relation?"
        return [question] if n==1 else [f"Consider the relation involving {a} and {b}.",question]
    if plan["operation"]=="scope_check":
        phrase,=plan["terms"]
        question=f"How would you check whether your equation accounts for the {phrase} in the requested amount?"
        return [question] if n==1 else [f"Consider the wording about the {phrase}.",question]
    a,b=plan["terms"]
    if plan["operation"] in ("product","quotient"):
        question=f"What intermediate quantity does the {plan['operation']} of “{a}” and “{b}” represent here?"
        return [question] if n==1 else [f"Compare the units in “{a}” and “{b}”.",f"What would their {plan['operation']} measure in this problem?"]
    word="subtotal" if plan["operation"]=="sum" else "difference"
    if n==1:
        return [f"What {word} can you find by comparing the quantities “{a}” and “{b}”?"]
    return [f"Consider the quantities “{a}” and “{b}” together.",
            f"What {word} of {a.split(maxsplit=1)[1]} do these two amounts give?"]


def audit_english(text, certified):
    if PRAISE.search(text):
        raise ValueError("unverified learner endorsement")
    if text!=" ".join(certified):
        raise ValueError("whole text contains a claim or action outside the certified intermediate step")
    if not 1<=len(certified)<=2 or len(text)>160:
        raise ValueError("whole reply exceeds the English surface budget")


def ledger_for(ledger, cache):
    return type(ledger).from_dict(dict(ledger.to_dict(),cached_b=cache))


def verify_chain(base, final, ledger, proof, context):
    from audit.v3_vceg.v3.gate1_v3 import rewrite_gen_v3 as native
    if proof.get("cached_b_sha256")!=sha(base) or proof.get("candidate_sha256")!=sha(final):return False
    if proof.get("receipt_sha256")!=digest({k:v for k,v in proof.items() if k!="receipt_sha256"}):return False
    stages=proof["stages"]
    for stage in stages:
        after=stage["after"]
        work,args,_=native._selected_work(after,context)
        if work.status!="MEANINGFUL_WORK_PRESERVED":return False
        projected=native.project_work(work,cached_b=base,candidate=after,operation_id="target_only_rewrite",**args)
        if not native.verify_edit_receipt(base,after,stage["script"],ledger_for(ledger,base),projected,stage["receipt"]):return False
        base=after
    return bool(stages) and base==final


def write_english_candidate(ask,ledger,context,history=()):
    from audit.v3_vceg.v3.gate1_v3 import rewrite_gen_v3 as native
    from audit.v3_vceg.v3.epistemic_v3.discourse_rewriter import _evaluate
    base=ledger.cached_b
    attempts=[]
    try:
        units=native.segment_baseline(base)
        if not units:raise ValueError("empty baseline")
        baseline_work,_,_=native._selected_work(base,context)
        tainted=bool(PRAISE.search(base) or native.audit_baseline_math(base).status=="ERROR"
                     or baseline_work.status in {"TERMINAL_SETUP_DISCLOSURE","LITERAL_ANSWER_LEAK"})
        prefix=[]
        if len(units)>2:
            # Distinct source sentences cannot be deleted under DELETE_REDUNDANT.
            # Use only native, replayable changes of scope.
            if not tainted:
                raise ValueError("no certified baseline defect requiring whole-strategy replacement")
            empty_work,_,_=native._selected_work("",context)
            if empty_work.status!="MEANINGFUL_WORK_PRESERVED":
                raise ValueError("no meaningful work on all certified routes even before adding a hint")
            reduced=base
            while len(native.segment_baseline(reduced))>2:
                parts=native.segment_baseline(reduced)
                duplicate=next((u for u in reversed(parts) if any(t.index<u.index and t.text.strip()==u.text.strip() for t in parts)),None)
                if duplicate is None:
                    raise ValueError("distinct baseline units exceed native current-problem replacement scope")
                after=reduced[:duplicate.char_start]+reduced[duplicate.char_end:]
                script=native.SemanticEditScript("DELETE_REDUNDANT",sha(reduced),(duplicate.index,))
                work,args,_=native._selected_work(after,context)
                if work.status!="MEANINGFUL_WORK_PRESERVED":raise ValueError(work.status)
                checked=native.project_work(work,cached_b=reduced,candidate=after,operation_id="target_only_rewrite",**args)
                actual,receipt=_evaluate(reduced,script,ledger_for(ledger,reduced),checked)
                if actual!=after:raise ValueError("native duplicate removal diverged")
                prefix.append(dict(after=after,script=script.to_dict(),receipt=receipt.to_dict()))
                reduced=after
            units=native.segment_baseline(reduced)
        from wave10_grouping import bridge, validate_text
        paths=(context,context["additional_paths"][0])
        side=[plans(p,ledger.target_stem,history,tainted) for p in paths]
        bridge(side,paths,ledger.target_stem,history)
        from wave12_grounding import add_plans
        add_plans(side,paths,ledger.target_stem,history,tainted)
        shared=sorted(side[0].keys() & side[1].keys(), key=lambda k:(0 if k[0]=="certified_calculation" else 1 if k[0] in ("sum","difference","product","quotient") else 2,k))
        if not shared:raise ValueError("no shared unfinished, nonterminal step with unambiguous public quantities")
        for key in shared:
            candidates=[m[key] for m in side]
            row={"step_proofs":[{k:v for k,v in p.items() if k not in ("regroup_guard","residual_guard","expanded_path","calculation_guard")} for p in candidates]}
            attempts.append(row)
            try:
                sentences=render(side[0][key],len(units))
                final=" ".join(sentences)
                audit_english(final,sentences)
                for plan in candidates:
                    if "calculation_facts" in plan:
                        from audit.v3_vceg.v3.formal_v3.work_left_guard import check_work_left
                        sub,answers=plan["calculation_guard"]
                        subwork=check_work_left(sub,plan["calculation_facts"],history,final,protected_answers=answers,coverage_complete=True,public_stem=ledger.target_stem)
                        if subwork.status!="MEANINGFUL_WORK_PRESERVED":raise ValueError(subwork.status)
                validate_text(candidates,paths,ledger.target_stem,history,final)
                for plan in candidates:
                    if "expanded_path" in plan:
                        from audit.v3_vceg.v3.formal_v3.ir import SolutionGraph
                        from audit.v3_vceg.v3.formal_v3.work_left_guard import check_work_left
                        extra=plan["expanded_path"]
                        checked=check_work_left(SolutionGraph.from_dict(extra["solution_graph"]),extra["public_facts"],history,final,protected_answers=extra["protected_answers"],coverage_complete=True,public_stem=ledger.target_stem)
                        if checked.status!="MEANINGFUL_WORK_PRESERVED":raise ValueError(checked.status)
                    if "residual_guard" in plan:
                        from audit.v3_vceg.v3.formal_v3.work_left_guard import check_work_left
                        graph,kwargs=plan["residual_guard"]
                        work=check_work_left(graph,candidate_hint_expressions=final,**kwargs)
                        if work.status!="MEANINGFUL_WORK_PRESERVED" or work.remaining_decisions!=1:
                            raise ValueError("allocation check disclosed the remaining decision")
                if final==base or native._verbal_terminal(final,context,ledger.target_stem):
                    raise ValueError("redundant reply or terminal setup")
                current=prefix[-1]["after"] if prefix else base
                stages=list(prefix)
                # Remove unsupported attributions first. Nothing is released between stages.
                order=sorted(range(len(sentences)), key=lambda i:("you " not in units[i].text.lower(),i))
                for i in order:
                    sentence=sentences[i]
                    pieces=native.segment_baseline(current)
                    unit=pieces[i]
                    replacement=sentence+(" " if i+1<len(sentences) else "")
                    after=current[:unit.char_start]+replacement+current[unit.char_end:]
                    if after==current:continue
                    links=(native.ClaimLink(unit.char_start,unit.char_start+len(sentence),"target"),)
                    script=native.SemanticEditScript("REPLACE_UNIT",sha(current),(i,),replacement_text=replacement,claim_to_evidence_links=links)
                    work,args,source=native._selected_work(after,context)
                    if work.status!="MEANINGFUL_WORK_PRESERVED":raise ValueError(work.status)
                    checked=native.project_work(work,cached_b=current,candidate=after,operation_id="target_only_rewrite",**args)
                    actual,receipt=_evaluate(current,script,ledger_for(ledger,current),checked)
                    if actual!=after:raise ValueError("native render differs from planned edit")
                    stages.append(dict(after=after,script=script.to_dict(),receipt=receipt.to_dict()))
                    current=actual
                if current!=final or not stages:raise ValueError("whole strategy replacement incomplete")
                work,args,source=native._selected_work(final,context)
                row["work_pass"]=work.status=="MEANINGFUL_WORK_PRESERVED"
                if not row["work_pass"]:raise ValueError(work.status)
                projected=native.project_work(work,cached_b=base,candidate=final,operation_id="target_only_rewrite",**args)
                math=native.audit_baseline_math(final)
                if math.status in ("ERROR","UNKNOWN"):raise ValueError("unverified arithmetic")
                links=tuple(native.ClaimLink(u.char_start,u.char_start+len(u.text.rstrip()),"target") for u in native.segment_baseline(final))
                audit=native.audit_whole_text(final,ledger,claim_links=links,work_context=context)
                row["audit_pass"]=audit["passed"] and not audit["findings"]
                if not row["audit_pass"]:raise ValueError("whole-text provenance audit failed")
                # Every native receipt is replayed under the original immutable evidence scope;
                # only the cached text advances between bounded native transformations.
                proof=dict(kind="native_whole_text_receipt_chain",cached_b_sha256=sha(base),
                           candidate_sha256=sha(final),stages=stages)
                proof["receipt_sha256"]=digest(proof)
                if not verify_chain(base,final,ledger,proof,context):raise ValueError("native receipt chain failed replay")
                row["accepted"]=True
                return dict(hint=final,decision="edit",reason="whole reply grounded in a shared unfinished step",attempts=attempts,
                            work_left=work.to_dict(),work_context_source=source,projected_work=projected,
                            whole_text_audit=audit,math_audit=math.to_dict(),edit_receipt=proof)
            except (ValueError,KeyError,TypeError,IndexError) as exc:row["reason"]=str(exc)
        raise ValueError(attempts[-1]["reason"])
    except (ValueError,KeyError,TypeError,IndexError) as exc:
        return dict(hint=base,decision="abstain",reason=str(exc),attempts=attempts)
