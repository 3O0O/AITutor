"""Pure question-only routing, independent of generation and pilot outcomes."""
from collections import Counter
from fractions import Fraction
import re

from .public_relation import final_question, resolve
from .request_contract import extract_request
from .event_sim_wire import ground
from .wave15_targets import POSITIVE_REMAINDER

MEDIA = re.compile(
    r'question_\d+-image|<img\b|\[(?:image|diagram|figure|chart)\b|如图|见图|[上下附]图|图中所示|如下表|下表所示|根据图表|见下表'
    r'|\b(?:the |this |following |given )?(?:figure|diagram|image|picture|chart|table|graph) '
    r'(?:above|below|shown|provided|attached|depicts|shows|illustrates|given)\b'
    r'|\b(?:see|using|refer to|based on|according to|shown in|from|as in|look at|use) (?:the |this )?'
    r'(?:(?:following|above|below|attached|given) )?(?:figure|diagram|image|picture|chart|table|graph)\b'
    r'|\b(?:attached|following|above|given) (?:figure|diagram|image|chart|table|graph)\b', re.I)
BLANK = re.compile(r'_{2,}|□|▢|\\(?:square|Box|blank)\b|[（(]\s*[）)]|\[\s*\]')
WORDS = dict(zip("zero one two three four five six seven eight nine ten eleven twelve".split(), range(13)))
WORDS.update({'twice':2, 'once':1, 'half':'1/2', 'one third':'1/3', 'a third':'1/3',
              'one quarter':'1/4', 'a quarter':'1/4', 'quarter':'1/4'})
WORDS.update(dict(zip("thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(), range(13,20))))
for i,tens in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(),2):
    WORDS[tens]=i*10
    for ones in "one two three four five six seven eight nine".split():
        WORDS[tens+"-"+ones]=i*10+WORDS[ones]
        WORDS[tens+" "+ones]=i*10+WORDS[ones]
for d,den in enumerate("third fourth fifth sixth seventh eighth ninth tenth".split(),3):
    for num in "a one two three four five six seven eight nine".split():
        n=WORDS.get(num,1)
        if n<d:
            for sep in (" ","-"):
                WORDS[num+sep+den+("s" if n>1 else "")]=str(Fraction(n,d))
WORDS["one-quarter"]="1/4"
NUMERIC = re.compile(r'(?<![0-9.])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+|/\d+)?(?:[%％])?'
                     r'|(?<!\d)\.\d+%?|\b(?:' + '|'.join(sorted(WORDS,key=len,reverse=True)) + r')\b',re.I)


def stem_numbers_with_spans(stem):
    """Fractions are atomic. Percent values are in percentage points, never decimals."""
    out = []
    for m in NUMERIC.finditer(stem):
        word = m[0].casefold().replace(",", "")
        value = Fraction(WORDS.get(word, word.rstrip("%％")))
        if max(value.numerator.bit_length(), value.denominator.bit_length()) > 96:
            raise ValueError("numeric budget")
        left, right = stem[:m.start()].rstrip(), stem[m.end():].lstrip()
        span = list(m.span())
        if (left.endswith(("−","-")) and not left[:-1].rstrip()[-1:].isdigit()
                and (len(left)==1 or left[-2] in " =(，,:：")):
            value=-value
            span[0]=len(left)-1
        if word.endswith(("%","％")) or re.match(r"percent\b",right,re.I) or left.endswith("百分之"):
            kind = "percentage"
        elif left.endswith(("$","£","¥","€")) or re.match(r"(?:dollars?|cents?|元)\b",right,re.I):
            kind = "currency"
        elif "/" in word or "/" in str(WORDS.get(word,"")):
            kind = "fraction"
        elif re.match(r"(?:per\b|each\b|每)", right, re.I):
            kind = "rate"
        else:
            kind = "quantity"
        out.append(dict(id=f"p{len(out)}", span=span, text=stem[slice(*span)], value=str(value),
                        kind=kind, sort="integer" if value.denominator==1 else "rational"))
    return out


def parameter_domain(params):
    domain = []
    for p in params:
        amount = Fraction(p["value"])
        kind = p["kind"]
        cap = 100 if kind=="percentage" else 1 if kind=="fraction" else None
        domain.append(dict(id=p["id"], span=p["span"], kind=kind, sort=p["sort"],
                           lower=0 if amount>=0 else None, strict=amount>0, upper=cap if cap and amount<=cap else None,
                           upper_strict=bool(cap and amount<cap), fixed=amount<=0))
    return domain


def screen(stem, *, media_available=False):
    if not isinstance(stem,str) or not stem.strip():
        return dict(eligible=False, reason="empty_stem")
    if not media_available and MEDIA.search(stem):
        return dict(eligible=False, reason="missing_media")
    blanks = [list(m.span()) for m in BLANK.finditer(stem)]
    positive = bool(POSITIVE_REMAINDER.search(stem) or "余数不为零" in stem) and "没有余数" not in stem
    if positive and re.search(r'(?:余数(?:为|是)?\s*\$*(?:0|零)(?!\d)|remainder (?:is |of )?0\b)',stem,re.I):
        return dict(eligible=False, reason="violates_positive_remainder")
    return dict(eligible=True, blank_spans=blanks, arity=max(1,len(blanks)),
                obligations=["r > 0"] if positive else [])


def route(stem, options=None, *, media_available=False):
    """A failed controlled reading only selects a different compiler."""
    result = screen(stem, media_available=media_available)
    if not result["eligible"]:
        return dict(result, route="reject")
    try:
        request = extract_request(stem, options, media_available=media_available)
        ground(stem, options)
    except (ValueError, TypeError, KeyError, SyntaxError, ArithmeticError, RecursionError):
        return dict(result, route="open_domain")
    if result["arity"] > 1 and len(request.slots) != result["arity"]:
        return dict(result, route="reject", eligible=False, reason="ordered_blank_arity")
    return dict(result, route="controlled", family=request.family)


def pilot_screen():
    from .manifest import load_manifest, dialogues, HERE, MANIFEST_SHA256, sha, canonical
    data = dialogues(HERE.parents[4]/"third_party/MathTutorBench/datasets")
    entries = []
    for row in load_manifest()["rows"]:
        stem = data[row["key"]]["problem"]
        if sha(canonical(stem)) != row["stem_sha256"]:
            raise ValueError("stem mismatch")
        packet = route(stem)
        entries.append(dict(key=row["key"], stem_sha256=row["stem_sha256"],
                            occurrences=len(stem_numbers_with_spans(stem)), **packet))
    return dict(manifest_sha256=MANIFEST_SHA256, rows=entries, counts=dict(Counter(
        e.get("reason",e["route"]) for e in entries)), eligible=sum(e["eligible"] for e in entries),
        model_calls=0, stage="public eligibility only")


if __name__ == "__main__":
    from .manifest import HERE, serialize
    data = pilot_screen()
    (HERE/"evidence/public_screen_v2.json").write_bytes(serialize(data))
    print(data["counts"])


# v4 lexical transport. Keep the v3 spans API byte-compatible for archived proofs.
from dataclasses import dataclass


@dataclass(frozen=True)
class Mention:
    id: str
    span: tuple
    byte_span: tuple
    text: str
    value: str
    kind: str
    scale: int
    unit: str
    classification: str
    reason: str


def mention_ledger(stem):
    """Lexical evidence only. Quantity and calendar uses have different roles."""
    params = stem_numbers_with_spans(stem)
    elapsed = re.search(r'\byears?\s+(?:between|from|ago|apart|since|pass|elapsed)|'
                        r'\b(?:how many years|difference (?:in|between) (?:the )?years?|how old)\b', stem, re.I)
    query = final_question(stem).lower()
    out = []
    for p in params:
        a, b = p['span']
        left, right = stem[:a].lower().rstrip(), stem[b:].lower().lstrip()
        category, reason = "operand", "quantity in premise"
        noun = re.match(r'[a-z]+', right)
        unit = noun[0] if noun else "quantity"
        if p["kind"] in {"percentage", "currency", "fraction"}:
            unit = p["kind"]
        if (re.search(r'(?:\b(?:numbered|labelled|labeled)\s*|#)$', left)
                or (re.fullmatch(r"[A-Z][a-z]+",stem[:a].strip())
                    and re.match(r"(?:has|holds|contains|is)\b",right))):
            category, reason, unit = "entity_index", "indexed entity label", "index"
        elif (p["kind"] == "quantity" and re.fullmatch(r'[12][0-9]{3}',p["text"])
              and re.search(r'\b(?:in|since|during|year|from|compared to|between|to|and)$',left)
              and (not right or right[0] in ".,?!;" or re.match(r'(?:and|to|was|there|they|he|she)\b',right))):
            unit = "year"
            if not elapsed:
                category, reason = "temporal_index", "date identifies a state"
            else:
                reason = "elapsed-year operand"
        elif (re.search(r'\bafter(?: another)?$', left)
              and re.match(r'(?:seconds?|minutes?|hours?|days?|weeks?|months?|years?)\b', right)
              and re.search(r"\bhow many\b|\bnumber of\b", query)
              and not re.search(r"\b(?:seconds?|minutes?|hours?|days?|weeks?|months?|years?)\b", query)
              and not re.search(r"\b(?:per|every|each) (?:second|minute|hour|day|week|month|year)\b", stem, re.I)):
            category, reason = "temporal_index", "event order outside a duration query"
        elif re.match(r'days? (?:in|a|per) (?:a )?week\b',right) and Fraction(p['value'])==7:
            category, reason = "definition", "calendar week in days"
        elif (re.search(r'\beach \w+\b', left[-40:]) and
              re.match(r'(?:cubic|square) \w+\b', right)):
            category, reason = "conversion", "explicit dimensional conversion"
        elif (p['kind']=="currency" and re.search(r'\bfor [$£¥€]$', left)
              and re.search(r'\bhow many\b', query) and not re.search(r'[$£¥€]', query)
              and sum(t["kind"]=="currency" for t in params)==1
              and re.search(r'\b(?:average|mean)\b', stem, re.I)):
            category, reason = "distractor", "price outside mean count"
        elif (re.match(r'-(?:day|week|month|year)\b', right) and
              re.search(r'\bfirst\b', right) and re.search(r'\blast\b', right)):
            category, reason = "entity_index", "extent of enumerated timeline"
        elif (noun and noun[0].endswith("s") and re.match(r"\w+s of\b", right)
              and re.search(r'\bthere (?:are|were)$', left)
              and len(re.findall(r'\bthe '+re.escape(noun[0][:-1])+r'\b', right)) >= 2
              and re.search(r'\bthe '+re.escape(noun[0][:-1])+r'\b|\b'+re.escape(noun[0][:-1])+r'\b', query)):
            category, reason = "entity_index", "named groups queried individually"
        out.append(Mention(p['id'],(a,b),(len(stem[:a].encode()),len(stem[:b].encode())),
                           p["text"],p["value"],p["kind"],100 if p["kind"]=="percentage" else 1,
                           unit,category,reason))
    return tuple(out)


def tagged_stem(stem, ledger=None):
    """Escape literal delimiters by doubling. Offsets in the inverse are UTF-8 bytes."""
    expected = mention_ledger(stem)
    if ledger is not None and ledger != expected:
        raise ValueError("corrupt lexical occurrence map")
    def escape(s):
        return s.replace("⟦","⟦⟦").replace("⟧","⟧⟧")
    buf, cursor = [], 0
    for p in expected:
        buf.extend((escape(stem[cursor:p.span[1]]), "⟦" + p.id + "⟧"))
        cursor = p.span[1]
    buf.append(escape(stem[cursor:]))
    return "".join(buf)


def untag(text):
    """Reject forged, lost or moved coordinates, including when values are equal."""
    chars = []
    i = 0
    while i < len(text):
        if text[i] in "⟦⟧":
            if text.startswith(text[i]*2, i):
                chars.append(text[i])
                i += 2
                continue
            match = re.match(r"⟦p[0-9]+⟧", text[i:])
            if not match:
                raise ValueError("invalid escaped coordinate")
            i += len(match[0])
        else:
            chars.append(text[i])
            i += 1
    raw = "".join(chars)
    if tagged_stem(raw) != text:
        raise ValueError("non-bijective occurrence map")
    return raw


def obligations(stem, params):
    if params != stem_numbers_with_spans(stem):
        raise ValueError("corrupt occurrence ledger")
    return resolve(stem, mention_ledger(stem))
