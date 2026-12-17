"""Check arithmetic against public magnitudes and locally licensed unit conventions."""
import ast
from decimal import Decimal
import re
import unicodedata
from wave7_grounding import WORDS

DIGITS=re.compile(r"(?<![A-Za-z0-9_.])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")
WORD_VALUES={**WORDS,"zero":0,"dozen":12,"twice":2,"double":2,"pair":2,"pairs":2,"half":2,"third":3,"quarter":4}
CONVERSIONS=((12,r"\byears?\b","month"),(60,r"\bhours?\b","minute"),(60,r"\bminutes?\b","second"),
             (24,r"\bdays?\b","hour"),(7,r"\bweeks?\b","day"),(365,r"\byears?\b","day"),
             (100,r"(?:%|percent|百分之)",r"."),(10,r"(?:decimal|十进制)",r"."))
def magnitudes(stem):
    stem=unicodedata.normalize("NFKC",stem).lower()
    source={Decimal(m[0].replace(",","")) for m in DIGITS.finditer(stem)}
    for word in re.findall(r"[a-z]+",stem):
        if word in WORD_VALUES:source.add(Decimal(str(WORD_VALUES[word])))
    allowed=source|{Decimal(0),Decimal(1)}
    for val,first,second in CONVERSIONS:
        if re.search(first,stem) and re.search(second,stem):allowed.add(Decimal(val))
    return source,allowed


def check(wire,stem):
    source,allowed=magnitudes(stem)
    requested=wire["requested"]
    targets={expr.strip() for expr in requested if isinstance(expr,str) and expr.strip().isidentifier()}
    definitions={}
    for field in ("constraints","requested","objective","bounds"):
        if field=="objective":exprs=[wire["objective"]["expr"]] if wire["objective"]["expr"] is not None else []
        elif field=="bounds":exprs=[str(v[k]) for v in wire["variables"] for k in ("lb","ub") if v.get(k) is not None]
        else:exprs=wire[field]
        for expr in exprs:
            if expr in ("$objective","count"):continue
            tree=ast.parse(expr.replace("^","**"),mode="eval").body
            for node in ast.walk(tree):
                if isinstance(node,ast.Constant) and type(node.value) in (int,float):
                    n=Decimal(str(node.value))
                    if n not in allowed:
                        raise ValueError(f"Do not hardcode pre-computed value {n}; write it symbolically from the numbers given in the problem")
            if field=="constraints" and isinstance(tree,ast.Compare) and len(tree.ops)==1 and isinstance(tree.ops[0],ast.Eq):
                a,b=tree.left,tree.comparators[0]
                for var,val in ((a,b),(b,a)):
                    if isinstance(var,ast.Name):
                        if isinstance(val,ast.Name):definitions.setdefault(var.id,set()).add(val.id)
                        if isinstance(val,ast.Constant) and type(val.value) in (int,float) and Decimal(str(val.value)) in source:
                            definitions.setdefault(var.id,set()).add(None)
    pending=list(targets);seen=set()
    while pending:
        var=pending.pop()
        if var in seen:continue
        seen.add(var);aliases=definitions.get(var,set())
        if None in aliases:
            raise ValueError("Requested target cannot be a quantity already given in the problem stem; project the unknown asked in the final question")
        pending.extend(aliases-seen)
