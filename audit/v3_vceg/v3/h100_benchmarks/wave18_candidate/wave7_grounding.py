"""Derive bounded arithmetic prompts from public quantities and certified DAG nodes.

Text is used to license units, denominators and source scope. A model-supplied
identifier by itself is never a unit conversion or a source span.
"""
import ast
from dataclasses import dataclass, replace
from fractions import Fraction
import operator
import re

WORDS = dict(one=1,two=2,three=3,four=4,five=5,six=6,seven=7,eight=8,nine=9,ten=10,
             eleven=11,twelve=12,half=Fraction(1,2),third=Fraction(1,3),quarter=Fraction(1,4))
NUM = r"(?<![\w./−+\-])(?:\d+(?:,\d{3})*(?:\.\d+)?(?:/\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|half|third|quarter)(?![\w/]|\.\d)"
NUM_RE = re.compile(NUM,re.I)
OPS = {ast.Add:("sum",operator.add),ast.Sub:("difference",operator.sub),
       ast.Mult:("product",operator.mul),ast.Div:("quotient",operator.truediv)}
UNIT = r"[A-Za-z][A-Za-z-]*"
STOP = set("are is was were and or of the an as at from to per with how then than equally each have has had if in for by into out when".split())


@dataclass(frozen=True)
class Quantity:
    value: Fraction
    unit: str
    label: str
    denominator: str = ""
    referent: str = ""


def number(text):
    clean=text.lower().replace(",","")
    return Fraction(WORDS[clean]) if clean in WORDS else Fraction(clean)


def unit(word):
    w=word.lower()
    if w.endswith("ies"):return w[:-3]+"y"
    return w[:-1] if w.endswith("s") and not w.endswith("ss") else w


def noun_phrase(text):
    """Return a bounded public noun phrase without discarding modifiers or material."""
    words=[]
    end=0
    for token in re.finditer(r"\s+([A-Za-z][A-Za-z-]*)",text):
        if token.start()!=end:break
        word=token[1].lower()
        if word in STOP and word!="of" or word in {"need","needs","cost","costs","contain","contains","hold","holds","make","makes","remains","remaining","or","only","than","more","less","until","comes","come"}:break
        if not words and word=="of":break
        if len(words)>=5:return "",0
        words.append(word);end=token.end()
    if not words or words[-1]=="of":return "",0
    return " ".join(unit(w) for w in words),end


def amounts(stem):
    """Keep source units/qualifiers. A fraction must name the quantity it scales."""
    facts={}
    currencies = {}
    # Only unqualified dollar labels belong to the supported dollar scope.
    # Never reinterpret a currency prefix or suffix as a bare dollar amount.
    ambiguous = re.compile(r"(?i)(?:\b(?:USD|CAD|AUD|HKD|NZD|SGD|US|CA|AU|HK)\s*\$|[a-z]\$|"
                           r"\$[\d,.]+\s*(?:USD|CAD|AUD|HKD|NZD|SGD|euros?|pounds?|cents?)\b|[£€¥])")
    mixed_currencies = bool(ambiguous.search(stem))
    for m in NUM_RE.finditer(stem):
        try:val=number(m[0])
        except (ValueError,ZeroDivisionError):continue
        prefix=stem[:m.start()]
        sentence=re.split(r"[.!?]\s+",prefix)[-1]
        tail=stem[m.end():]
        denom=ref=""
        fraction=("/" in m[0] or m[0].lower() in ("half","third","quarter"))
        of=re.match(r"\s+of\s+(?:(?:the|these|those|her|his|its)\s+)?",tail,re.I) if fraction else None
        if of:
            ref,end=noun_phrase(" "+tail[of.end():])
            if not ref:continue
            name,label="fraction",m[0]+tail[:of.end()+end-1]
        elif prefix.endswith("$"):
            if mixed_currencies:
                continue
            currencies[val] = currencies.get(val, 0) + 1
            name, label = "dollar", "$" + m[0]
        else:
            name,end=noun_phrase(tail)
            if not name:continue
            label=m[0]+tail[:end]
        explicit=re.match(r"\s+"+UNIT+r"\s+(?:per|for each)\s+("+UNIT+")",tail,re.I)
        per=re.search(r"\b(?:each|every)\s+("+UNIT+r")\s+(?:contains?|has|holds?|uses?|receives?|needs?|makes?|produces?|lays?|weighs?|costs?)\s+(?:exactly\s+)?\$?$",sentence,re.I)
        rate = re.match(r"\s+(?:per|for each)\s+("+UNIT+r")\b", tail, re.I)
        if name == "dollar" and rate:
            denom = unit(rate[1])
            label += " per " + denom
        elif explicit:
            denom = unit(explicit[1])
            label = m[0] + explicit[0]
        elif per:denom=unit(per[1]);label=label+" per "+per[1].lower()
        elif name=="dollar" and re.search(r"\bmonthly\s+(?:payments?|fees?|charges?)\s+(?:are|is|of)\s*\$$",sentence,re.I):
            denom="month";label=label+" per month"
        facts.setdefault(val,set()).add(Quantity(val,name,label,denom,ref))
    if re.search(r"\byears?\b",stem,re.I) and re.search(r"\bmonth(?:ly|s)?\b",stem,re.I):
        facts.setdefault(Fraction(12),set()).add(Quantity(Fraction(12),"month","months per year","year"))
    return {v: values for v, values in facts.items() if currencies.get(v, 0) < 2}


def linear_aliases(graph, facts):
    """Follow public equality bindings and explicit coordinate projections only."""
    aliases={k:Fraction(str(v)) for k,v in facts.items()}
    symbols={}
    for s in graph.steps:
        m=re.fullmatch(r"([A-Za-z]\w*)\s*==\s*(\d+(?:\.\d+)?)",s.expression)
        if m:symbols[m[1]]=Fraction(m[2])
    for s in graph.steps:
        if s.operation=="project_feasible_coordinate" and s.expression in symbols:
            aliases[s.output]=symbols[s.expression]
    return aliases


def operand(node, aliases):
    if isinstance(node,ast.Name):return aliases.get(node.id)
    if isinstance(node,ast.Constant) and type(node.value) in (int,float):return Fraction(str(node.value))
    if isinstance(node,ast.BinOp) and isinstance(node.op,ast.Div):
        a,b=operand(node.left,aliases),operand(node.right,aliases)
        return a/b if a is not None and b else None
    return None


def compatible(op,a,b):
    if op in ("sum","difference"):
        return a.unit==b.unit and a.denominator==b.denominator and a.unit!="fraction"
    if op=="product":
        return (a.denominator==b.unit and not b.denominator or b.denominator==a.unit and not a.denominator
                or (a.unit=="fraction" and a.referent==b.unit and not b.denominator) or (b.unit=="fraction" and b.referent==a.unit and not a.denominator))
    return (a.unit==b.unit and not a.denominator and not b.denominator or
            b.denominator and b.unit==a.unit and not a.denominator or b.unit=="fraction" and b.referent==a.unit and not a.denominator)


def add_includes(graph, root, symbol):
    """A linear summand followed only by identity or addition edges to the requested output."""
    direct={s.output for s in graph.steps if s.expression==symbol and s.operation=="project_feasible_coordinate"}
    bound=set(direct)
    included=set()
    for _ in graph.steps:
        old=len(bound)+len(included)
        for s in graph.steps:
            try:e=ast.parse(s.expression,mode="eval").body
            except SyntaxError:continue
            if isinstance(e,ast.Name) and e.id in bound:
                bound.add(s.output)
                if e.id in included:included.add(s.output)
            elif isinstance(e,ast.BinOp) and isinstance(e.op,ast.Add) and any(
                isinstance(x,ast.Name) and x.id in bound for x in (e.left,e.right)):
                included.add(s.output);bound.add(s.output)
        if old==len(bound)+len(included):break
    return root in included


def extended_plans(path,stem,history,tainted=False,diagnostics=None):
    from audit.v3_vceg.v3.formal_v3.ir import SolutionGraph
    from audit.v3_vceg.v3.formal_v3.work_left_guard import check_work_left
    graph=SolutionGraph.from_dict(path["solution_graph"])
    facts=path["public_facts"]
    roots=set(graph.requested_outputs)
    reachable=set(roots)
    for _ in graph.steps:
        size=len(reachable)
        for s in graph.steps:
            if s.output in reachable:reachable.update(s.inputs)
        if size==len(reachable):break
    source=amounts(stem);aliases=linear_aliases(graph,facts)
    for step in graph.steps:
        try:e=ast.parse(step.expression,mode="eval").body
        except SyntaxError:continue
        if not isinstance(e,ast.BinOp) or not isinstance(e.op,ast.Div):continue
        a,b=operand(e.left,aliases),operand(e.right,aliases)
        if not a or not b or a.denominator!=1 or b.denominator!=1:continue
        if (any(q.unit=="fraction" for q in source.get(a/b,()))
                and re.search(r"(?<![\d/])"+str(a)+r"\s*/\s*"+str(b)+r"(?![\d/])",stem)):
            aliases[step.output]=a/b
    seen=set()
    for turn in history:
        for match in NUM_RE.finditer(turn):
            try:seen.add(number(match[0]))
            except (ValueError,ZeroDivisionError):continue
    result={}
    diagnostics = [] if diagnostics is None else diagnostics
    for s in graph.steps:
        if not s.meaningful or s.output in roots or s.output not in reachable:
            continue
        try:e=ast.parse(s.expression,mode="eval").body
        except SyntaxError:
            diagnostics.append(dict(reason="malformed_encoding", step=s.id))
            continue
        if not isinstance(e,ast.BinOp) or type(e.op) not in OPS:
            continue
        x,y=operand(e.left,aliases),operand(e.right,aliases)
        if x is None or y is None or x<=0 or y<=0:
            diagnostics.append(dict(reason="ambiguous_binding", step=s.id))
            continue
        op,calc=OPS[type(e.op)];v=calc(x,y)
        if v in source or v in seen or str(v) in {str(a) for a in path["protected_answers"].values()}:
            diagnostics.append(dict(reason="terminal_only" if str(v) in {
                str(a) for a in path["protected_answers"].values()} else "completed_action", step=s.id))
            continue
        possibilities=[(a,b) for a in source.get(x,()) for b in source.get(y,()) if compatible(op,a,b)]
        if len(possibilities)!=1:
            cause = "incompatible_domains" if not possibilities and source.get(x) and source.get(y) else "ambiguous_binding"
            diagnostics.append(dict(reason=cause, step=s.id))
            continue
        a,b=possibilities[0]
        # A bare count of time periods is not automatically a count in another unit.
        if a.label == b.label or a.value == b.value:
            diagnostics.append(dict(reason="ambiguous_binding", step=s.id))
            continue
        sub=check_work_left(replace(graph,requested_outputs=(s.output,)),facts,history,"",
                            protected_answers={s.output:str(v)},coverage_complete=path["coverage_complete"],public_stem=stem)
        if sub.status!="MEANINGFUL_WORK_PRESERVED":
            diagnostics.append(dict(reason="completed_action", step=s.id, detail=sub.status))
            continue
        labels=(a.label,b.label)
        if op == "product" and labels[0] > labels[1]:
            a, b = b, a
            labels = (a.label, b.label)
        result[("arithmetic",op,*labels)]=dict(step=s.id,output=s.output,operation=op,terms=labels,
            subgoal_receipt=sub.to_dict(),dimensions=[(a.unit,a.denominator),(b.unit,b.denominator)])
    if not tainted or len(roots)!=1:return result
    guard=check_work_left(graph,facts,history,"",protected_answers=path["protected_answers"],
                          coverage_complete=path["coverage_complete"],public_stem=stem)
    if guard.status!="MEANINGFUL_WORK_PRESERVED" or guard.remaining_decisions!=1:return result
    for m in re.finditer(r"\b(?:including|inclusive of)\s+(?:the |any )?([a-z]+(?: [a-z]+){0,3})",stem,re.I):
        phrase=m[1].strip().lower()
        if not re.fullmatch(r"[a-z]+(?: [a-z]+){0,3}",phrase):continue
        if not add_includes(graph,next(iter(roots)),phrase.replace(" ","_")):continue
        result[("constraint",phrase)]=dict(step=guard.unfinished_decisions[0],output=next(iter(roots)),
                operation="scope_check",terms=(phrase,),public_span=m[0],subgoal_receipt=guard.to_dict())
    for step in graph.steps:
        if step.operation!="select_constraint" or step.output not in reachable:continue
        expr=step.expression
        simplify=lambda text:re.sub(r"\s+","",text).replace("==","=").replace("**","^")
        if simplify(expr) not in simplify(stem):continue
        try:tree=ast.parse(expr,mode="eval")
        except SyntaxError:continue
        names=sorted({n.id for n in ast.walk(tree) if isinstance(n,ast.Name)})
        if len(names)!=2 or not all(re.search(r"(?<!\w)"+re.escape(n)+r"(?!\w)",stem) for n in names):continue
        result[("equation_check",expr)]=dict(step=step.id,output=step.output,operation="equation_check",
                terms=names,public_expression=expr,subgoal_receipt=guard.to_dict())
    return result
