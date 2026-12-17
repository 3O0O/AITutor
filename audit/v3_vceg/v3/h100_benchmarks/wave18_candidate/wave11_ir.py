"""Canonical spellings for the native flat wire; only explicit fields supply math."""
import ast
import re


def json_escapes(text):
    # Only recognized math commands in JSON strings. Leave quotes, doubled
    # backslashes and every unknown sequence to the strict JSON decoder.
    out=[]
    inside=False
    i=0
    commands=re.compile(r"\\(?:dfrac|tfrac|frac|pmod)(?=\s*\{)|\\(?:equiv|cdot|times|leq?|geq?|leqslant|geqslant|left|right)(?![A-Za-z])")
    while i<len(text):
        ch=text[i]
        if inside and ch=="\\" and i+1<len(text):
            if commands.match(text,i):out.append("\\")
            out.append(text[i:i+2])
            i+=2
            continue
        if ch=='"':inside=not inside
        out.append(ch)
        i+=1
    return "".join(out)


def positive_constraint(var,constraints):
    name=re.escape(var)
    return any(isinstance(s,str) and re.fullmatch(rf"\s*(?:{name}\s*>\s*0|0\s*<\s*{name})\s*",s) for s in constraints)


def canonicalize(raw,spec):
    obj=raw["objective"]
    if not isinstance(obj,dict) or set(obj)!={"kind","expr"}:raise ValueError("invalid objective fields")
    kind=obj["kind"]
    if kind in ("exact","count"):
        expr=obj["expr"]
        if raw["requested"]==[] and isinstance(expr,str) and expr.strip():
            raw["requested"]=[expr]
        obj["expr"]=None
        if kind=="count":raw["mode"]="count_tuples"
        elif raw["mode"] not in ("expression","equations"):
            raw["mode"]="equations" if raw["variables"] or raw["constraints"] else "expression"
    elif kind in ("minimize","maximize"):
        raw["mode"]="optimize"
    if not isinstance(raw["variables"],list) or not isinstance(raw["constraints"],list):
        raise ValueError("variables and constraints must be arrays")
    for var in raw["variables"]:
        if not isinstance(var,dict) or not isinstance(var.get("name"),str):raise ValueError("invalid variable")
        name=var["name"];domain=var.get("domain")
        aliases = {
            "positive integer":("int",">"),"positive int":("int",">"),"positive_integer":("int",">"),
            "nonnegative integer":("int",">="),"nonnegative int":("int",">="),"whole":("int",">="),
            "positive real":("real",">"),"pos_real":("real",">"),
            "nonnegative real":("real",">="),"nonneg_real":("real",">="),
        }
        if isinstance(domain,str) and domain in aliases:
            var["domain"],op=aliases[domain]
            reverse="<=" if op==">=" else "<"
            equivalent={f"{name}{op}0",f"0{reverse}{name}"}
            if not any(isinstance(c,str) and "".join(c.split()) in equivalent for c in raw["constraints"]):
                raw["constraints"].append(f"{name} {op} 0")
        elif isinstance(domain,str):
            var["domain"]={"integer":"int","Z":"int","float":"real","R":"real","boolean":"bool"}.get(domain,domain)
    return raw


def validate_expressions(wire):
    """Run the native declaration and expression checks without constructing or solving a second graph."""
    from audit.v3_vceg.v3.gate1_v3.flat_math_v3 import _symbols, _expression, _array
    symbols,_=_symbols(wire["variables"])
    names={s.name for s in symbols}
    bools={s.name for s in symbols if s.domain=="boolean"}
    for field in ("constraints","requested"):
        values=_array(wire[field],field,128 if field=="constraints" else 32)
        if field=="requested" and wire["objective"]["kind"]=="count" and values==["count"]:continue
        for i,value in enumerate(values):
            if field=="requested" and value!="$objective" and isinstance(value,str):
                # Check the uncoerced AST before native numeric Boolean lifting.
                tree=ast.parse(value.replace("^","**"),mode="eval")
                if any(isinstance(n,(ast.Compare,ast.BoolOp,ast.Not)) or
                       isinstance(n,ast.Name) and n.id in bools or
                       isinstance(n,ast.Constant) and type(n.value) is bool for n in ast.walk(tree)):
                    raise ValueError("requested must be numeric variable name(s), never an equation or boolean")
            _expression(value,names,bools,f"{field}[{i}]")
    if wire["objective"]["kind"] in ("minimize","maximize"):
        _expression(wire["objective"]["expr"],names,bools,"objective.expr")


def validated_graph(wire,stem,options=None):
    """All repair and first attempts have the same source and type obligations."""
    from audit.v3_vceg.v3.gate1_v3.flat_math_v3 import _graph
    from .request_contract import extract_request
    from .declarative import read_graph
    from .wave12_literals import check
    from .wave17_grounding import check_mod_domains
    from .wave15_targets import validate_division
    request=extract_request(stem,options)
    validate_expressions(wire)
    check_mod_domains(wire,stem)
    validate_division(wire,request)
    check(wire,stem)
    # One printed choice may stand for the ordered (quotient, remainder)
    # pair. Bind each slot explicitly before invoking the native solver.
    if request.family=='scaled_division':
        from audit.v3_vceg.v3.formal_v3.ir import (ConstraintNode, ExecutableProblemGraph,
                                                  RequestedSlot, SymbolSpec)
        from audit.v3_vceg.v3.gate1_v3.flat_math_v3 import _symbols
        if wire['objective']!={'kind':'exact','expr':None} or wire['mode']!='equations':
            raise ValueError('wrong tuple projection')
        syms,_=_symbols(wire['variables'])
        graph=ExecutableProblemGraph(tuple(syms),tuple(ConstraintNode(t) for t in wire['constraints']),
            tuple(RequestedSlot(f'blank_{i+1}',e,stem_span=stem) for i,e in enumerate(wire['requested'])),stem=stem)
    else:
        graph=_graph(wire,stem)
    return read_graph(graph,request)[0]
