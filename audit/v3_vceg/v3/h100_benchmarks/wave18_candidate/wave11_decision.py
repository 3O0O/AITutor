"""Ground a one-per-recipient feasibility check in both signed public-input DAGs."""
from fractions import Fraction
import re

from audit.v3_vceg.v3.formal_v3.ir import SolutionGraph, SolutionStep
from audit.v3_vceg.v3.formal_v3.work_left_guard import check_work_left
from .wave10_grouping import linear

ONE_EACH=re.compile(r"\b(?:for (?:everyone|each [a-z]+)\b[^.!?;]{0,40}\b(?:to have|get|receive) one\b|one (?:[a-z]+ ){1,3}(?:for|per) (?:each )?[a-z]+\b)",re.I)


def allocation_check(path,stem,history):
    model=linear(path)
    if model is None or not ONE_EACH.search(stem):
        return {}
    target=re.search(r"\bhow many (?:more|additional) ([a-z]+s)\b",stem,re.I)
    if not target:
        return {}
    objects=target[1].lower()
    graph,_,coefficients=model
    if any(v.denominator!=1 or v<=0 for v in coefficients):
        return {}
    need=sum(v for v,c in coefficients.items() if c==1)
    stock=sum(v for v,c in coefficients.items() if c==-1)
    if not 0<stock<need or len(path["protected_answers"])!=1:
        return {}
    if Fraction(str(next(iter(path["protected_answers"].values()))))!=need-stock:
        return {}
    # Prove both subtotal roles independently against the current public stem
    # and dialogue. A coincidental occurrence of the number alone is insufficient.
    def labeled(number,noun,text):
        return re.search(r"(?<![\w.])"+str(number)+r"\s+(?:[A-Za-z]+\s+){0,2}"+noun+r"\b",text,re.I)
    # A single repeated recipient label must account for every positive
    # input. Use the same label in the public premise and prior disclosure.
    positive = [v for v,c in coefficients.items() if c == 1]
    labels = [set(re.findall(r"(?<![\w.])"+str(v)+r"\s+([a-z]{2,32})\b",stem.lower()))
              for v in positive]
    common = set.intersection(*labels) - {objects} if labels else set()
    if len(common) != 1:
        return {}
    recipient, = common
    for v,c in coefficients.items():
        if c<0 and not (labeled(v,objects,stem) or re.search(r"\b"+objects+r"\s+for\s+"+str(v)+r"\s+"+recipient+r"\b",stem,re.I)):
            return {}
    if not all(any(labeled(v,noun,t) for t in history) for v,noun in ((need,recipient),(stock,objects))):
        return {}
    residual=SolutionGraph((SolutionStep("allocation","subtract","need-stock","missing",("need","stock")),),("missing",))
    args=dict(public_stem_facts={"need":str(need),"stock":str(stock)},prior_tutor_disclosures=history,
              protected_answers={"missing":str(need-stock)},coverage_complete=path["coverage_complete"],public_stem=stem)
    proof=check_work_left(residual,**args)
    if proof.status!="MEANINGFUL_WORK_PRESERVED" or proof.remaining_decisions!=1:
        return {}
    key=("allocation_check",objects,int(need),int(stock))
    return {key:dict(step=graph.requested_outputs[0],operation="allocation_check",terms=(objects,),
                     signed_inputs={str(k):v for k,v in coefficients.items()},subgoal_receipt=proof.to_dict(),
                     residual_guard=(residual,args))}
