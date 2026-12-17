"""Canonical spellings for the native flat wire; only explicit fields supply math."""
import re


def json_escapes(text):
    # Only recognized math commands in JSON strings. Leave quotes, doubled
    # backslashes and every unknown sequence to the strict JSON decoder.
    out=[]
    inside=False
    i=0
    commands=re.compile(r"\\(?:dfrac|tfrac|frac|pmod)(?=\s*\{)|\\equiv(?![A-Za-z])")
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
        if domain in ("positive real","pos_real","positive integer","positive_integer","pos_int"):
            in_wire=positive_constraint(name,raw["constraints"])
            in_spec=positive_constraint(name,re.split(r"[;,:\n]",spec))
            if domain in ("positive real","pos_real"):
                # A real domain alone would erase positivity. Carry only the
                # exact inequality already supplied by this wire's own spec.
                if not in_wire and not in_spec:raise ValueError(f"positive real domain for {name} requires explicit {name} > 0")
                if not in_wire:raw["constraints"].append(f"{name} > 0")
                var["domain"]="real"
            else:
                if not in_spec and not in_wire:raise ValueError(f"positive integer alias for {name} requires an explicit positivity inequality")
                var["domain"]="pos_int"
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
            _expression(value,names,bools,f"{field}[{i}]")
    if wire["objective"]["kind"] in ("minimize","maximize"):
        _expression(wire["objective"]["expr"],names,bools,"objective.expr")
