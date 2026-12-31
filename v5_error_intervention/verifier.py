"""Online only. No benchmark, key, answer or reference data imports."""
import re
import unicodedata
from exact_math import check
from prompts import context, messages, structured_call


def canonical(text):
    return unicodedata.normalize('NFKC',text).casefold().replace('−','-').replace('·','*')


def leaks(text, locks):
    s = canonical(text)
    for item in locks:
        key = canonical(item).strip()
        if not key or key.isidentifier():
            continue
        number = re.fullmatch(r'(?:(final\s*answer|answer|[a-z]\w*)\s*(?:is|:|=)\s*)?(-?\d+(?:[./]\d+)?)',key)
        if number:
            label,value = number.groups()
            for m in re.finditer(r'(?<![\w.^])(?<!\*\*)'+re.escape(value)+r'(?!\w|\.\d)',s):
                before = s[:m.start()].rstrip()
                if re.search(r'(?:\^|\*\*)\s*\{?$',before):
                    continue
                if re.search(r'(?:\b(?:answer|solution|result)\s*(?:is|:|=)?|\\boxed\{)$',before):
                    return True
                if label and re.search(r'\b'+re.escape(label)+r'\s*=$',before):
                    return True
                if re.search(r'\b(?:try|test|plug|plugging|substitute|take|suppose|if|what happens|what about|evaluate at)\b[^?.!]{0,65}$',before):
                    continue
                if label or len(value.lstrip('-'))>=2 or before.endswith('=') or s.strip()==value:
                    return True
            continue
        # Preserve word boundaries while permitting spacing differences around math.
        parts = re.findall(r'\w+|[^\w\s]',key)
        if not parts or (len(''.join(parts))<4 and not re.search(r'[=+*/^≤≥<>-]',key)):
            continue
        if not any(c.isalnum() for c in key):
            continue
        if re.search(r'(?<!\w)'+r'\s*'.join(map(re.escape,parts))+r'(?!\w)',s):
            return True
    return False


def witness_safe(text, locks):
    s = canonical(text)
    giveaway = r'\\boxed|\b(?:answer is|solution is|result is|should be|instead of|instead use|correct formula|repaired|equals \d+ so)\b'
    return bool(s.strip()) and not leaks(text,locks) and not re.search(giveaway,s)


def _valid_claims(raw):
    status = raw['claim_status']
    locks = raw['downstream_obligations_to_withhold']
    if (status not in ('valid','flawed','incomplete_unjustified') or
        type(raw['checks'])!=list or len(raw['checks'])>32 or type(raw['reason'])!=str or
        any(type(v)!=list or not v or not all(type(s)==str and s.strip() for s in v)
            for v in (raw['claims'],locks))):
        raise ValueError('Malformed claim decomposition')
    for test in raw['checks']:
        if isinstance(test,str) and test.strip():
            continue
        if not isinstance(test,dict):
            raise ValueError('Invalid check')
        premises = test.get('premises',[])
        if not isinstance(premises,list) or not isinstance(test.get('points',[]),list):
            raise ValueError('Invalid premises or points')
        for rule in [*premises,test.get('assertion',test)]:
            if isinstance(rule,str) and rule.strip():
                continue
            if not isinstance(rule,dict) or not {'lhs','op','rhs'}<=rule.keys():
                raise ValueError('Invalid relation')


def _valid_witness(obj):
    return (obj['witness_type'] in ('substitution','boundary','recompute','condition')
            and type(obj['witness_prompt_guidance'])==str and bool(obj['witness_prompt_guidance'].strip()))


def verify(problem, prior_prefix, latest_student_msg, *, caller):
    ctx = context(problem,prior_prefix,latest_student_msg)
    raw = structured_call(caller,messages('verify',ctx),_valid_claims)
    status = raw['claim_status']
    locks = raw['downstream_obligations_to_withhold']
    results = [check(test) for test in raw['checks']]
    bad = [r['discrepancy'] for r in results if r['sympy_status']=='contradicted']
    math_status = 'not_applicable'
    if bad:
        status, math_status = 'flawed','contradicted'
    elif results and all(r['sympy_status']=='verified' for r in results):
        math_status = 'verified'
    verification = dict(claim_status=status, sympy_status=math_status,
                        discrepancy=' '.join(bad), claims=raw['claims'], checks=raw['checks'],
                        results=results, reason=raw['reason'], downstream_obligations_to_withhold=locks)
    witness = None
    if status!='valid':
        suggestion = structured_call(caller,messages('witness',ctx,verification=verification),_valid_witness)
        text = suggestion['witness_prompt_guidance']
        kind = suggestion['witness_type']
        if not witness_safe(text,locks):
            kind,text = 'condition','What assumption or calculation supports your last step?'
        witness = dict(witness_type=kind,witness_prompt_guidance=text)
    return dict(**verification,minimal_falsifying_witness=witness)
