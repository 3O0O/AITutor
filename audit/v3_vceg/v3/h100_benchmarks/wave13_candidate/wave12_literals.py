"""Public number lexicon, one advisory arithmetic retry and hard target checks."""
import ast
from fractions import Fraction
from functools import lru_cache
import re
import unicodedata
from wave7_grounding import WORDS

DIGITS = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+"
NUMBER = re.compile(r"(?<![A-Za-z0-9_.])("+DIGITS+r")")
CHINESE = "零一二三四五六七八九"
NAMES = dict(WORDS, **dict(zip("thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split(),range(13,21))),
             zero=0, pair=2, pairs=2, twice=2, dozen=12, square=4, triangle=3, week=7, year=365)
STANDARD = frozenset(range(13)) | {24,30,60,100,360,365}
WAYS = re.compile(r"\b(?:how many|number of|count(?: all)?)\s+(?:(?:different|distinct|possible|valid|integer|ordered|shortest|positive|nonnegative)\s+)*(?:ways|routes|paths|solutions|tuples|arrangements|combinations|assignments)\b|(?:多少|几|多少种|几种|共有种)(?:种)?(?:方法|方案|走法|路线|组合|排列|解)|(?:方案|方法|解)的?(?:个数|数目)",re.I)

class DerivedConstant(ValueError):
    """Advisory on the first lowering only."""

def chinese_value(token):
    if token=="半":return Fraction(1,2)
    token=token.replace("两","二")
    if all(c in CHINESE for c in token):
        return int("".join(str(CHINESE.index(c)) for c in token))
    total=section=digit=0
    for c in token:
        if c in CHINESE:digit=CHINESE.index(c)
        elif c=="万":
            total+=(section+digit or 1)*10000
            section=digit=0
        else:
            section+=(digit or 1)*{"十":10,"百":100,"千":1000}[c]
            digit=0
    return total+section+digit

@lru_cache(maxsize=256)
def magnitudes(stem):
    text=unicodedata.normalize("NFKC",stem).lower()
    source=set()
    for m in NUMBER.finditer(text):
        n=Fraction(m[1].replace(",",""));source.add(n)
        tail=text[m.end():]
        if re.match(r"\s*(?:%|percent\b)",tail):source.add(n/100)
        frac=re.match(r"\s*/\s*("+DIGITS+")",tail)
        if frac:
            d=Fraction(frac[1].replace(",",""))
            if d:source.add(n/d)
    for word in re.findall(r"[a-z]+",text):
        if word in NAMES:source.add(Fraction(NAMES[word]))
    for m in re.finditer(r"[零一二两三四五六七八九十百千万]+|半",text):
        source.add(Fraction(chinese_value(m[0])))
    for m in re.finditer(r"([零一二两三四五六七八九十百千万]+)分之([零一二两三四五六七八九十百千万]+)",text):
        denominator=chinese_value(m[1])
        if denominator:source.add(Fraction(chinese_value(m[2]),denominator))
    return frozenset(source),frozenset(source|STANDARD)

def identity(node):
    """Strip only exact zero-work algebraic identities from a projection."""
    if isinstance(node,ast.UnaryOp) and isinstance(node.op,ast.UAdd):return identity(node.operand)
    if isinstance(node,ast.BinOp):
        for arg,rest,ops in ((node.right,node.left,(ast.Add,ast.Sub)),(node.left,node.right,(ast.Add,))):
            if isinstance(arg,ast.Constant) and type(arg.value) in (int,float):
                if arg.value==0 and isinstance(node.op,ops):return identity(rest)
                if arg.value==1 and (isinstance(node.op,ast.Mult) or arg is node.right and isinstance(node.op,ast.Div)):return identity(rest)
    return ast.dump(node,include_attributes=False)

def count_question(stem):
    questions=re.findall(r"(?:how many|what is|find|count|calculate)\b[^.?!]*",stem,re.I)
    target=questions[-1] if questions else re.split(r"[。！？]",stem.rstrip("。！？"))[-1]
    return bool(WAYS.search(target) or re.search(r"(?:how many|number of) (?:(?:distinct|possible) )?(?:ordered|integer) pairs|how many (?:distinct |positive |nonnegative )?(?:integers|integer values)|number of (?:distinct |positive )?integers",target,re.I))

def check(wire,stem,*,retry=False):
    source,allowed=magnitudes(stem)
    if wire["mode"]=="count_tuples" and not count_question(stem):
        raise ValueError("count_tuples is for counting solutions or ways; project the requested scalar using exact")
    fields=[*wire["constraints"],*wire["requested"]]
    if wire["objective"]["expr"]:fields.append(wire["objective"]["expr"])
    fields.extend(str(v[k]) for v in wire["variables"] for k in ("lb","ub") if v.get(k) is not None)
    nodes={s:ast.parse(s.replace("^","**"),mode="eval").body for s in fields if s not in ("$objective","count")}
    edges={};given=set();numbers=set()
    for node in nodes.values():
        for child in ast.walk(node):
            if isinstance(child,ast.Constant) and type(child.value) in (int,float):
                val=Fraction(str(child.value));numbers.add(val)
                if val in source:given.add(identity(child))
    for c in wire['constraints']:
        term=nodes[c]
        if isinstance(term,ast.Compare) and len(term.ops)==1 and isinstance(term.ops[0],ast.Eq):
            a,b=identity(term.left),identity(term.comparators[0])
            edges.setdefault(a,set()).add(b);edges.setdefault(b,set()).add(a)
    pending=[identity(nodes[s]) for s in wire["requested"] if s in nodes];seen=set()
    while pending:
        k=pending.pop()
        if k in given:raise ValueError("Requested target is a given quantity; project the unknown in the final question")
        if k not in seen:seen.add(k);pending.extend(edges.get(k,()))
    if not retry:
        for n in sorted(numbers-allowed):
            # Invert binary operations: O(number of public magnitudes) per suspect.
            if any(n-a in source or a-n in source or a+n in source or
                   a and (n/a in source or n*a in source) for a in source):
                raise DerivedConstant(f"Do not hardcode pre-computed value {n}; write the relation using stem literals")
