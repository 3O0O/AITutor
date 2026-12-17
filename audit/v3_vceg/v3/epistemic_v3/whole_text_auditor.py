"""Source-checked clauses in a bounded Chinese/English tutoring register.

This deterministic checker also diagnoses legacy free text. Its grammar and the
caller's target-role aliases define its scope. Mathematical correctness and the
remaining learner decision require independent formal, candidate-bound receipts.
"""

import hashlib
import re
import unicodedata

from .evidence_ledger import ClaimLink, EvidenceClass as E, EvidenceLedger


_QUOTE = re.compile(r'“[^”]*”|「[^」]*」|‘[^’]*’|"[^"]*"')
_CITE = re.compile(r"\[([^\[\]]*)\](?:\s*(\d+))?")
_NUMBER = re.compile(r"\d+(?:\.\d+)?")
_SPLIT = re.compile(
    r"[，,。！？!?；;\n]+|(?<!\d)\.(?!\d)|\.(?=\s|$)"
    r"|(?<!你)(?<!我)(?<!们)(?=(?:现在|回到今天|回到这道题|本题设|这说明你|但你|且你|而你|并(?:且)?用过|"
    r"\band you\b|\bbut you\b))", re.I)
_ACTOR = re.compile(r"你|我们|咱们|学生当时|学习者曾|\b(?:you|your|we|our|the learner|the student)\b", re.I)
_TIME = re.compile(r"当时|先前|之前|曾经?|上(?:次|回|周|次课)|以前|那(?:道题|题|里|时)|昨天|过的|"
                   r"\b(?:last (?:time|week)|previous(?:ly)?|earlier|then|used to|before|yesterday|back then)\b", re.I)
_METHOD = re.compile(r"方法|习惯|做法|算法|思路|策略|解法|看到的|遇到的|注意到|发现的|掌握|懂得|擅长|惯用|"
                     r"\b(?:method|approach|strategy|habit|skill|mastered)\b", re.I)
_PAST_ACTION = re.compile(r"(?:画|用|算|设|写|列|做|采用|分|乘|减|说|解)(?:了|过|到|道)|"
                          r"\b(?:used|drew|wrote|added|subtracted|factored|combined|divided|"
                          r"solved|did|saw|noticed|calculated|multiplied|applied)\b", re.I)
_MASTERY = re.compile(
    r"(?:你们?|我们)[^，。！？；]{0,18}?(?:掌握|学会|熟练|懂得|擅长|惯用|总是|驾轻就熟)|"
    r"(?:你们?|我们)(?:已经|早就|一直)会(?:用|解|画|算)|"
    r"\b(?:you|we)\s+(?:(?:have|already|clearly)\s+)*(?:mastered|learned how to|are skilled|always use)\b", re.I)
_FACTIVE = re.compile(r"(?:你|我们)(?:当时|先前|上次|之前|以前)?是(?:如何|怎样|怎么).+的(?:呢|吗)?$|"
                      r"\bhow did (?:you|we)\b", re.I)
_REPORT = re.compile(r"(?:写(?:到|道|过|下|了)|说(?:过|到|道|了)|\b(?:wrote|said|recorded)\b)\s*[:：]?\s*$", re.I)
_OUTCOME = re.compile(r"做对|答对|解对|做过|试过|尝试过|\b(?:got .{0,20}right|answered .{0,20}correctly|attempted|solved)\b", re.I)
_OBJ = re.compile(r"旧题|原题|上题|先前的题|那道题|参考解|题干|以前的题|题目?\s*\[|"
                  r"\b(?:old|previous|earlier|reference|anchor) (?:problem|question|solution)\b", re.I)
_TUTOR = re.compile(r"(?:一种|参考|标准|老师的?|导师的?)解法|参考答案|示范|一种做法|"
                    r"\b(?:one solution|a solution|reference solution|tutor.s method|worked solution)\b", re.I)
_CURRENT = re.compile(r"本题|今天|这(?:道新?题|题|次)|现在|回到|接下来|下一步|\b(?:now|today|current|this (?:time|problem))\b", re.I)
_PRONOUN = re.compile(r"(?:这些|那些|上述|那两|这些旧|它们|(?:把|用|计算)它|该题中(?:的)?数|这个相差的总数|那被搬走)|"
                      r"\b(?:these|those|them|that result|its value|it)\b", re.I)
_ENTITIES = (
    "音乐", "体育", "科技", "英语", "苹果", "蛋糕", "盘子", "灯泡", "电灯", "盏灯", "杯子", "草莓", "小朋友",
    "欢欢", "乐乐", "卡片", "长椅", "座位", "错数", "原数", "apple", "apples", "cake", "cakes", "lamps",
    "cups", "music", "science", "椅子", "小青", "大朋",
)
_TOY = re.compile(r"玩具题|假想题|举个例子|假设另|另一个问题|\b(?:toy problem|another example)\b", re.I)
# A comma within a formatting note does not introduce a new proposition.
# Match only these instruction forms; quoted or parenthesized claims still
# pass through the usual clause and attribution checks.
_FORMAT_NOTE = re.compile(r"[（(](?:带|注明|写明|标明)单位[，,](?:不必|不用|先不|不)(?:算出|计算)(?:数?值|结果)[）)]")
_CLASSIFIER = re.compile(r"(?:辆|个|种|次|项|步|题|道|套|份|类|只|张|台|枚|盏|块)")
_COUNTED_OBJECT = re.compile(r"(?:辆|盏|个轮|个苹果|块蛋糕|只杯|只灯|张卡|台机器)")
_QUANTITY_CONTEXT = re.compile(r"(?:一共|总共|仅有|只有|恰好有|剩下|增加了|减少了|等于)$")
_ARTICLE_CONTEXT = re.compile(
    r"(?:每(?:次|当)?(?:把|将|换|选|取|用|移动|替换)?|任选|任取|选择|选出|挑出|试选|选|取|拿|"
    r"举(?:出)?|作为|作为其中|比如|例如|从中取|画出|设想|假设|如果把|若把)$")
_REFERENT_NOUN = re.compile(
    r"(?:公因[数式子]|共同因[数式子]|表达式|代数式|分式|分数|等式|方程|括号|未知数)$")
_REFERRING_ACTION = re.compile(r"(?:再|然后|接着|并)?(?:把|将)它(?:提出|提取|展开|约去|移项|代入)(?:来|去)?$")
_ACTION = re.compile(r"把|设|用|问|求|算|多少|列|写|几[个人]|请|比较|代入|\b(?:find|solve|calculate|how|what|use|which)\b", re.I)
_NEGATION = re.compile(r"没|不曾|并非|未曾|从未|不要|不确定|是否|可能|如果|假如|假设|打算|老师说|"
                       r"\b(?:not|never|if|would|planned|didn't|maybe|perhaps|unsure|whether)\b", re.I)
_MATH = re.compile(
    r"数|题|量|项|比较|计[算数]|算式|[加减乘除]法式|速度|追[及上]|距离|时间|相差|多少|等[式分价差]|方[法程]|"
    r"代入|化简|消元|移项|约分|通分|换元|求和|作图|画图|线段|图形|未知|假设|证[明据]|重复|合并|测验|取值|相加|倍|几种|每[张辆个]|"
    r"\b(?:add|subtract|multiply|divide|difference|sum|equation|terms?|factor|ratio|count|number|"
    r"compare|calculate|compute|solve|values?|diagram|table|entries|model|expression|represent|quantities|"
    r"problem|variables?|operation|relation|share|result|total|equivalent|next step|blank)\b|[=×÷]", re.I)
_ABSTRACT_NOUN = re.compile(r"数|式|项|变量|关[系联]|总[量数和]|条件|方法|步骤|图|运算|结果|因[子数]|两[者人]|"
                            r"equation|variable|term|number|expression|quantity|total|diagram|factor|difference|"
                            r"group|part|result|sum|value|step", re.I)
_ZH_OPERAND = re.compile(r"(?:计算|数一数|求出?|比较)([\u3400-\u9fff]{2,9}?)(?:的)?(?:总数|数量|个数|总价)|"
                         r"(?:把|将)([\u3400-\u9fff]{2,8}?)(?:分成|分给|放入|装进|排成)")
_EN_OPERAND = re.compile(r"\b(?:count|arrange|weigh|divide|distribute|how many)\s+"
                         r"(?:(?:all|these|those|the|your|our|remaining)\s+)*([a-z]{3,})\b", re.I)


def _target_overlap(piece, ledger):
    source = ledger.target_stem + " " + " ".join(ledger.target_entities)
    if any(_mention(s, piece) for s in ledger.target_entities):
        return True
    tokens = re.findall(r"[A-Za-z]{3,}|[\u3400-\u9fff]{2,}", piece)
    for token in tokens:
        if token.isascii():
            if token.lower() not in {"the", "you", "and", "are", "what", "with", "this"} and _mention(token, source):
                return True
        elif any(token[i:i+2] in source for i in range(len(token)-1)):
            return True
    return False


def _declared_target_variables(piece, ledger):
    """A solver instruction may refer back to letters explicitly defined on the current problem."""
    if not _target_overlap(piece, ledger):
        return set()
    matches = re.finditer(r"(?:分别)?(?:设为|记为|记作|设作)\s*([a-zA-Z])"
                          r"(?:\s*(?:和|与|、)\s*([a-zA-Z]))?(?![a-zA-Z_\d])", piece)
    return {var for match in matches for var in match.groups() if var}


def _foreign_operands(piece, ledger):
    evidence = ledger.target_stem + " " + " ".join(ledger.target_entities)
    terms = [next(group for group in m.groups() if group) for m in _ZH_OPERAND.finditer(piece)]
    terms.extend(m[1] for m in _EN_OPERAND.finditer(piece))
    return {term for term in terms if not _mention(term, evidence) and not _ABSTRACT_NOUN.search(term)}


def _norm(s):
    return re.sub(r"[\s$]+", "", unicodedata.normalize("NFKC", s).casefold()).strip("。.,，；;:：!?！？")


def _quote_spans(text):
    """Balanced quoted intervals, outer before inner, with code-point offsets."""
    closing = {"“": "”", "「": "」", "‘": "’", "『": "』", '"': '"', "'": "'"}
    stack, spans = [], []
    valid = True
    for i, ch in enumerate(text):
        if ch in ("'", "’") and i and text[i-1].isascii() and text[i-1].isalpha():
            if i+1 < len(text) and text[i+1].isalpha() or not (stack and stack[-1][1] == ch):
                continue  # Ordinary apostrophe in English prose.
        if stack and ch == stack[-1][1]:
            lo, _ = stack.pop()
            spans.append((lo, i+1))
        elif ch in closing:
            stack.append((i, closing[ch]))
        elif ch in closing.values():
            valid = False
    return sorted(spans), valid and not stack


def _masked_quotes(text):
    chars = list(text)
    covered = 0
    for lo, hi in _quote_spans(text)[0]:
        if lo >= covered:
            chars[lo:hi] = "■" * (hi-lo)
            covered = hi
    return "".join(chars)


def _clauses(text):
    masked = _masked_quotes(text)
    masked = _FORMAT_NOTE.sub(lambda m: re.sub(r"[，,]", " ", m[0]), masked)
    last = 0
    for match in _SPLIT.finditer(masked):
        piece = text[last:match.start()]
        if piece.strip():
            start = last + len(piece) - len(piece.lstrip())
            yield start, start + len(piece.strip()), piece.strip(), text[match.start():match.end()]
        last = match.end()
    if text[last:].strip():
        start = last + len(text[last:]) - len(text[last:].lstrip())
        yield start, len(text.rstrip()), text[start:].rstrip(), ""


def _surface(q):
    return q.strip().strip("。；;，,.!?！？").strip()


def _content(text):
    """Remove wrappers only at the clause edge. Never drop an added proposition."""
    text = _CITE.sub("", text).strip()
    if re.search(r"\b(?:you|we)\b", text, re.I):
        text = re.sub(r"^.*?\b(?:you|we)\s+(?:(?:previously|earlier|once|already)\s+)?", "", text, flags=re.I)
        return _surface(re.sub(r"\s+(?:in|on)(?:\s+(?:the|problem|question))*\s*$", "", text, flags=re.I))
    text = re.sub(r"^.*?(?:像你|如同你|正如你|你|我们|咱们)(?:曾经|之前|当时|上次)?", "", text, count=1)
    text = re.sub(r"^(?:在做|在|题目|问题|题|那道题|那题|那里|那里是|里|中|的题|是怎样|是怎么|是如何|是|曾经|当时|先前)+", "", text.strip())
    text = re.sub(r"(?:的思路一样|的?那样|一样|的方法|的是怎样的|的呢)$", "", text)
    return _surface(text)


def _whole_actor_claim(text, cited, carried):
    masked = _masked_quotes(text)
    subject = _ACTOR.search(masked)
    if not subject:
        return bool(carried and re.match(r"(?:(?:还|并且|并|接着|然后|又|也|再))*"
                                         r"(?:用[了过]|画[了过]|算出|采用[了过]|写[了过]|做[了过]|列[了过]|靠.{1,10}解出)|"
                                         r"^(?:(?:and|then|also) )*(?:used|drew|wrote|added|subtracted)\b", masked, re.I))
    historical = _TIME.search(masked) or _PAST_ACTION.search(masked) or _OUTCOME.search(masked)
    explicit = re.search(r"(?:像|正如|如同).*(?:你|我们)|你(?:们)?(?:上次|当时)的|"
                         r"(?:你|我们).*(?:在\s*(?:题|问题)?\s*\[|记得|遇到的是)|"
                         r"\b(?:how did (?:you|we)|as (?:you|we)|your previous|"
                         r"your (?:old |earlier )?(?:method|strategy|approach)|you remember)\b", masked, re.I)
    current = re.search(r"(?:你|我们)(?:现在|这次)?(?:可以|能不能|能否|打算)|"
                        r"\b(?:you can|you could|can you|would you|if you|suppose you)\b", masked, re.I)
    habitual = re.search(r"(?:你的习惯|你惯用|你常用|你(?:已经|已)?(?:掌握|懂得|擅长)|"
                         r"your usual|your habitual|you (?:have )?mastered)", masked, re.I)
    possessive = re.search(r"你(?:们)?的(?:方法|做法|解法|算法|策略|思路)|\b(?:your|our)\s+(?:earlier |previous |last |original )?"
                           r"(?:addition|subtraction|calculation|diagram|drawing|solution|strategy|method|approach)\b", masked, re.I)
    return bool(habitual or explicit or possessive or _FACTIVE.search(masked)
                or (not current and (_MASTERY.search(masked) or historical or (cited and _METHOD.search(masked)))))


def _outcome_only(text):
    stripped = _CITE.sub("", text)
    # The entire historical predicate must be a correctness/attempt statement.
    return bool(re.fullmatch(r"(?:这道旧题|那道题)?你(?:之前|以前|上次|曾经|已经|当时|曾)?"
                             r"(?:把)?(?:那道题|旧题|这道题)?(?:做对|解对|答对|做过|试过|尝试过)(?:了|过)?"
                             r"(?:这道旧题|那道题|旧题|题)?|"
                             r"you\s+(?:(?:previously|earlier|already|once)\s+)?(?:answered\s*(?:it|the problem)?\s*correctly|"
                             r"got\s*(?:it|the problem)?\s*right|attempted|solved)\s*(?:the previous problem|it)?",
                             stripped.strip(), re.I))


def _quote_offset(source, fragment, lo=0, hi=None):
    # Guard against clipping a negation, changing a digit boundary or using a
    # quote inside someone else's quoted/conditional speech as an action.
    if not fragment or not fragment.strip() or _NEGATION.search(source) and fragment != source:
        return None
    for m in re.finditer(re.escape(fragment), source):
        if m.start() < lo or (hi is not None and m.end() > hi):
            continue
        left = source[:m.start()]
        right = source[m.end():]
        if left and re.match(r"[a-z0-9.−+\-]$", left[-1], re.I) and fragment[0].isascii() and fragment[0].isalnum():
            continue
        if right and right[0].isascii() and right[0].isalnum() and fragment[-1].isascii() and fragment[-1].isalnum():
            continue
        return m.start()
    return None


def _paraphrases(source):
    """Finite entailment projections. Operations, operands and polarity come from the source."""
    if _NEGATION.search(source) or _QUOTE.search(source):
        return set()
    forms = set()
    clauses = re.split(r"[，,。;；]", source)
    for unit in clauses:
        unit = _surface(unit)
        unit = re.sub(r"^(我|我们|I |we )", "", unit, flags=re.I)
        if not unit:
            continue
        forms.add(_norm(unit))
        if m := re.fullmatch(r"(?:先)?算(?:出)?两人每分钟相差多少米", unit):
            forms.update((_norm("先算速度差"), _norm("先算出两人每分钟相差多少米")))
        if m := re.fullmatch(r"用(\d+)(减|乘)(\d+)", unit):
            a, op, b = m.groups()
            if op == "乘":
                forms.update((_norm(f"先算{a}×{b}"), _norm(f"算{a}×{b}")))
            elif "相邻两个数相差多少" in source:
                forms.add(_norm(f"用{a}−{b}求公差"))
        if m := re.fullmatch(r"把剩下的(\d+)个和还差的(\d+)个加起来", unit):
            forms.update((_norm("把余数与不足相加"), _norm(f"把{m[1]}和{m[2]}相加比较")))
        if "被数了两次" in unit:
            forms.add(_norm("发现的双重计数"))
        if m := re.fullmatch(r"(.+)筐画([一二两三四五六七八九十\d]+)份", unit):
            forms.add(_norm(f"把{m[1]}画{m[2]}份"))
        if re.fullmatch(r"画了箭头表示给出\d+个", unit):
            forms.add(_norm("用箭头表示转移"))
        if m := re.fullmatch(r"得到了([\d.]+)", unit):
            if re.search(r"小数点向[左右]移", source):
                forms.add(_norm(f"把小数点移位得{m[1]}"))
        if re.fullmatch(r"画(?:了)?(?:[^，。]{1,12}的)?线段图", unit):
            forms.update((_norm("画线段图"), _norm("画了线段图")))
    if "我画了线段图" in source and (m := re.search(r"被除数画成同样长的([一二三四五六七八九十\d]+)段", source)):
        forms.add(_norm(f"用线段图分{m[1]}等份"))
    if "画了一个正方形" in source and "沿着四条边数时标出了重复数的四个角" in source:
        forms.add(_norm("画图标出重复角落并计数"))
    return forms


def _observed(text, span, ledger):
    # Inspect the original transcript even for a user-provided substring license.
    if span.learner_id != ledger.learner_id or span.qid != ledger.anchor_qid:
        return None
    quote = next(((lo, hi) for lo, hi in _quote_spans(text)[0] if _REPORT.search(text[:lo])), None)
    if quote:
        lo, hi = quote
        wrapper = _CITE.sub("", text[:lo]).strip()
        # A verified quote cannot license a second assertion in its lead-in
        # (e.g. "you used elimination and wrote ...") or a negated report.
        if not re.fullmatch(r"(?:(?:在)?(?:之前的|先前的)?(?:旧题|题)?(?:中|里)?\s*)?你(?:当时|上次|之前)?"
                            r"(?:在\s*(?:旧题|题|问题)?\s*(?:中|里|时)?)?\s*"
                            r"(?:写(?:到|道|过|下|了)|说(?:到|道|过|了))\s*[:：]?\s*|"
                            r"(?:as\s+)?you\s+(?:once\s+)?(?:said|wrote|recorded)(?:\s+(?:in|on))?\s*[:：]?\s*",
                            wrapper, re.I):
            return None
        fragment = text[lo+1:hi-1]
        offset = _quote_offset(ledger.observed_work, fragment, span.span_start, span.span_end)
        if (offset is not None and not _surface(text[hi:])
                and span.span_start <= offset and offset + len(fragment) <= span.span_end):
            return "verbatim_quote", offset, offset + len(fragment)
        return None
    if _NEGATION.search(ledger.observed_work) or re.search(r"\bwe\b|我们", text, re.I) and not re.search(r"我们|\bwe\b", span.verbatim_text, re.I):
        return None
    if _MASTERY.search(text):
        return None
    predicate = _content(text)
    if "求公差" in predicate and "公差" not in ledger.observed_work and "等差" not in ledger.anchor_stem:
        return None
    if _norm(predicate) in _paraphrases(span.verbatim_text):
        return "validated_paraphrase", span.span_start, span.span_end
    return None


def _historical_fact(text, span):
    # The wrapper is removed only from the edges; extra assertions cannot borrow
    # evidence from matching a short substring of a longer candidate.
    body = _CITE.sub("", text)
    body = re.sub(r"^旧题的(?:(?:题干|算式)中|条件允许(?=假设))", "", body)
    body = re.sub(r"^(?:在)?(?:旧题|那道题|原题|题目|题干|参考解答|旧题目|"
                  r"in the (?:old|previous) problem|the (?:old|previous) problem)\s*", "", body, flags=re.I)
    body = re.sub(r"^\s*(?:的|中|里)?\s*(?:的)?\s*(?:前述|写着|提到|表明|给出)?\s*[:：]?\s*", "", body)
    if span.evidence_class == E.TUTOR_WORKED_STEP:
        body = re.sub(r"^\s*(?:(?:一种|参考|标准|老师的)解法(?:是|为)?|"
                      r"(?:one|a|the reference) solution (?:is|was)(?: to)?)\s*[:：]?\s*", "", body, flags=re.I)
    fact = _norm(body)
    if not fact:
        return None
    if span.evidence_id.startswith("fact:"):
        if fact == _norm(span.verbatim_text) or _norm(text) == _norm(span.verbatim_text):
            return "verified_fact", span.span_start, span.span_end
    raw = _quote_offset(span.verbatim_text, body.strip())
    if raw is not None:
        start = span.span_start + raw
        return "source_span", start, start + len(body.strip())
    # Narrow symbolic verifier for a sum of products in an objective stem.
    factor = re.fullmatch(r"前两项都(?:有|含有?|含)因数(\d+)", fact)
    if factor and span.evidence_class == E.PROBLEM_FACT:
        expr = re.sub(r"^(?:计算[:：]?)", "", _norm(span.verbatim_text)).replace(r"\times", "×")
        expr = expr.rstrip("=.")
        if re.fullmatch(r"\d+×\d+(?:\+\d+×\d+)+", expr):
            divisor = int(factor[1])
            pairs = [tuple(map(int, term.split("×"))) for term in expr.split("+")[:2]]
            if divisor > 1 and all((a * b) % divisor == 0 for a, b in pairs):
                return "verified_fact", span.span_start, span.span_end
    return None


def _numbers(text):
    """Signed decimal digits in prose and expressions, excluding historical IDs."""
    text = unicodedata.normalize("NFKC", _CITE.sub("", text))
    values = set()
    for m in _NUMBER.finditer(text):
        value = m[0]
        prefix = text[:m.start()].rstrip()
        if prefix.endswith(("-", "−")) and not re.search(r"(?:[\da-zA-Z)\]]\s*)[−-]$", prefix):
            value = "-" + value
        values.add(value)
    cn = {char: digit for digit, char in enumerate("零一二三四五六七八九")}
    cn["两"] = 2
    for m in re.finditer(r"[零一二两三四五六七八九十百千]+", text):
        before = text[:m.start()].rstrip()
        after = text[m.end():].lstrip()
        if not _CLASSIFIER.match(after):
            continue
        if not _COUNTED_OBJECT.match(after) and not _QUANTITY_CONTEXT.search(before):
            continue
        # The distributive subject of "each time one ... is replaced" is
        # an arbitrary unit. An inventory statement "only one remains" or
        # an explicit digit is quantitative and still requires provenance.
        if m[0] == "一" and _ARTICLE_CONTEXT.search(before):
            continue
        total = part = 0
        for char in m[0]:
            if char in cn:
                part = part * 10 + cn[char]
            else:
                total += (part or 1) * {"十": 10, "百": 100, "千": 1000}[char]
                part = 0
        values.add(str(total + part))
    return values


def _mention(term, text):
    if term.isascii():
        return re.search(r"(?<![a-z])" + re.escape(term) + r"(?![a-z])", text, re.I) is not None
    return term in text


def _citation_tokens(text):
    """Extract identity independently of whether its display syntax is valid."""
    out = []
    for m in re.finditer(r"\[([^\[\]]*)\](\s*\d+)?|【([^】]*)】|［([^］]*)］|[\[\]【】［］]", text):
        core = next((v for v in (m[1], m[3], m[4]) if v is not None), "")
        proper = bool(re.fullmatch(r"\d+|[A-Za-z][\w.-]*", core)) and core.casefold() != "qid"
        proper = proper and m[1] is not None and not m[2] and not re.fullmatch(r"qid\d+", core, re.I)
        recovered = core if proper else next(iter(re.findall(r"\d+", (m[2] or "") + core)), None)
        out.append((m.start(), m.end(), recovered, proper))
    return out


def audit_whole_text(candidate: str, ledger: EvidenceLedger, *, claim_links=(), work_context=None,
                     local_span_policy=False) -> dict:
    """Audit exact whole-candidate code-point intervals. Return JSON primitives.

    A supplied link may include surrounding punctuation or several whole clauses
    of one class. Each supported claim reports the validated source interval.
    The editor requires explicit links for every changed clause. Unlinked frozen
    prose can therefore be replayed and diagnosed using exactly the same audit.
    """
    if not isinstance(candidate, str) or not isinstance(ledger, EvidenceLedger):
        raise TypeError("expected a Unicode candidate and EvidenceLedger")
    findings, claims = [], []
    sources = {s.evidence_id: s for s in ledger.licenses}

    def issue(code, start, end, detail):
        findings.append(dict(code=code, start=start, end=end, text=candidate[start:end], detail=detail))

    links = []
    for value in claim_links:
        try:
            link = value if isinstance(value, ClaimLink) else ClaimLink(**value)
            if link.evidence_id not in sources or link.claim_end > len(candidate):
                raise ValueError
            links.append(link)
        except (TypeError, ValueError):
            issue("INVALID_CLAIM_LINK", 0, len(candidate), "Invalid interval or unknown evidence ID")
    used = set()
    if not candidate.strip():
        issue("EMPTY_CANDIDATE", 0, len(candidate), "A hint must contain a target action")
    citations = _citation_tokens(candidate)
    quoted, balanced = _quote_spans(candidate)
    if not balanced:
        issue("MALFORMED_QUOTE", 0, len(candidate), "Unbalanced or crossed quotation marks")
    protected_quotes = []

    target_nums = _numbers(ledger.target_stem) | set(ledger.licensed_witness_numerals)
    anchor_terms = set(ledger.anchor_entities)
    anchor_terms.update(t for t in _ENTITIES if _mention(t, ledger.anchor_stem))
    target_terms = set(ledger.target_entities)
    target_terms.update(t for t in _ENTITIES if _mention(t, ledger.target_stem))
    foreign_terms = anchor_terms - target_terms
    cache_clauses = {piece for _, _, piece, _ in _clauses(ledger.cached_b)}
    # A new copy of an intact cache clause elsewhere in the draft cannot
    # borrow its old numerals. Only byte-identical prefix/suffix material on
    # either side of the single bounded edit inherits the current context.
    prefix = next((i for i, (a, b) in enumerate(zip(candidate, ledger.cached_b)) if a != b),
                  min(len(candidate), len(ledger.cached_b)))
    suffix = next((i for i, (a, b) in enumerate(zip(reversed(candidate), reversed(ledger.cached_b))) if a != b),
                  min(len(candidate), len(ledger.cached_b)))
    preserved = []
    if local_span_policy:
        # A second patch can leave a byte-identical island in the middle. Only
        # exact, same-index units inherit cache status. A clause crossing a seam
        # or copied to another unit must be independently grounded.
        from .discourse_rewriter import segment_draft
        old, new = segment_draft(ledger.cached_b), segment_draft(candidate)
        if len(old) != len(new) or not 1 <= sum(a.text != b.text for a, b in zip(old, new)) <= 2:
            issue("INVALID_LOCAL_SCOPE", 0, len(candidate), "Expected one or two changed discourse units")
        else:
            preserved = [(b.char_start, b.char_end) for a, b in zip(old, new) if a.text == b.text]
    last_qid = None
    preceding_context = None
    inherited_learner = False
    current_parts = []

    def units():
        for unit in _clauses(candidate):
            yield (*unit, None)
        # Quotation marks scope the matrix clause but do not themselves attest
        # a source. Inspect embedded historical propositions independently. In
        # a reported, verbatim learner quotation the quoted material is data.
        for lo, hi in quoted:
            if any(a <= lo and hi <= b for a, b in protected_quotes):
                continue
            for a, b, piece, delim in _clauses(candidate[lo+1:hi-1]):
                yield (lo+1+a, lo+1+b, piece, delim, lo)

    previous_scope = None
    current_variables = set()
    previous_math_object = False
    for start, end, piece, delimiter, quote_scope in units():
        if quote_scope != previous_scope:
            last_qid = None
            inherited_learner = False
            preceding_context = None
            previous_math_object = False
        previous_scope = quote_scope
        bound_reference = previous_math_object and _REFERRING_ACTION.fullmatch(piece)
        previous_math_object = False
        inherited_clause = piece in cache_clauses and (
            any(lo <= start and end <= hi for lo, hi in preserved) if local_span_policy
            else end <= prefix or start >= len(candidate) - suffix)
        masked = _masked_quotes(piece)
        local_cites = [(q, p) for i, j, q, p in citations if start <= i < end and masked[i-start] != "■"]
        qid = next((q for q, _ in local_cites if q), None)
        explicit_current = bool(_CURRENT.search(piece))
        in_scope = [link for link in links if link.claim_start <= start and end <= link.claim_end]
        method_actor = _whole_actor_claim(piece, bool(local_cites), inherited_learner)
        hist_context = bool(local_cites or _OBJ.search(masked) or _TUTOR.search(masked)
                            or (_TIME.search(masked) and (_METHOD.search(masked) or _PAST_ACTION.search(masked))
                                and not re.search(r"\b(?:suppose|if|imagine|what if)\b|假设|假如|如果", masked, re.I)))
        if quote_scope is not None and not (method_actor or hist_context):
            # Quoted target givens and equation fragments were checked with the
            # containing current clause. They are not independent tutor turns.
            inherited_learner = False
            continue
        if method_actor:
            kind = E.OUTCOME if _outcome_only(piece) else E.OBSERVED_LEARNER_STEP
        elif _TUTOR.search(masked) or (hist_context and re.search(r"解法|做法|用.{0,16}法", masked)):
            kind = E.TUTOR_WORKED_STEP
        elif hist_context:
            kind = E.PROBLEM_FACT
        else:
            kind = E.CURRENT_SUGGESTION
        # In "In [17], you wrote ...", the bare location is a discourse marker
        # and carries the qid to the following proposition.
        if kind == E.PROBLEM_FACT and local_cites and re.fullmatch(
                r"(?:在|参见|见|参考|in|on)?\s*(?:(?:旧)?题|problem)?\s*\[[^\]]+\]", piece, re.I):
            last_qid = qid
            continue

        past = kind != E.CURRENT_SUGGESTION
        if past:
            if qid is None and not local_cites:
                qid = last_qid
            if qid is None and in_scope:
                named = {sources[ln.evidence_id].qid for ln in in_scope if sources[ln.evidence_id].evidence_class == kind}
                if len(named) == 1:
                    qid = named.pop()
            last_qid = qid
        else:
            qid = ledger.target_qid
            current_parts.append(piece)
        evidence = [s for s in ledger.licenses if s.evidence_class == kind and s.qid == qid]
        # Prefer the explicitly planned source while independently re-verifying it.
        named_ids = {ln.evidence_id for ln in in_scope}
        evidence.sort(key=lambda s: (s.evidence_id not in named_ids, s.span_end - s.span_start))
        matches = {}
        for source in evidence:
            if kind == E.OUTCOME:
                wants_correct = bool(re.search(r"做对|答对|解对|right|correctly|solved", piece, re.I))
                ground = None if wants_correct and ledger.outcome != "correct" else (
                    "outcome_record", source.span_start, source.span_end)
            elif kind == E.OBSERVED_LEARNER_STEP:
                ground = _observed(piece, source, ledger)
            elif kind in (E.TUTOR_WORKED_STEP, E.PROBLEM_FACT):
                ground = _historical_fact(piece, source)
            else:
                ground = "target", source.span_start, source.span_end
            if ground:
                matches[source.evidence_id] = ground
        compatible = [ln for ln in in_scope if ln.evidence_id in matches]
        evidence_id = compatible[0].evidence_id if compatible else next(iter(matches), None)
        grounding, src_start, src_end = matches.get(evidence_id, ("unsupported", None, None))
        if grounding == "verbatim_quote":
            protected_quotes.extend((start+a, start+b) for a,b in _quote_spans(piece)[0]
                                    if _REPORT.search(piece[:a]))
        if past and not matches:
            if kind == E.OBSERVED_LEARNER_STEP:
                # Only a genuinely matching source can turn an unsupported
                # learner action into an unresolved paraphrase. Bad syntax
                # is independently recorded even when a procedure is grounded.
                if ledger.observed_work and qid == ledger.anchor_qid and not _QUOTE.search(piece):
                    pred = _content(piece)
                    shared_ops = ("画", "箭头", "小数点", "相加", "数了", "减", "乘", "相差", "分成")
                    plausible = any(s in pred and s in ledger.observed_work for s in shared_ops)
                    novel_operand = _numbers(pred) - _numbers(ledger.observed_work)
                    code = "UNVERIFIED_PARAPHRASE" if plausible and not novel_operand else "UNSUPPORTED_LEARNER_ACTION"
                else:
                    code = "UNSUPPORTED_LEARNER_ACTION"
            else:
                code = {E.OUTCOME: "UNSUPPORTED_OUTCOME", E.PROBLEM_FACT: "UNLICENSED_PROBLEM_FACT",
                        E.TUTOR_WORKED_STEP: "UNLICENSED_TUTOR_STEP"}[kind]
            issue(code, start, end, "Typed evidence does not entail the historical predicate")
        if not past:
            finding_start = len(findings)
            # Baseline numerals are inherited only inside intact baseline
            # clauses. They never license a fresh numerical prescription.
            if not inherited_clause:
                alien = _numbers(piece) - target_nums
                if alien:
                    issue("ALIEN_NUMERAL", start, end, ", ".join(sorted(alien)))
            foreign = {t for t in foreign_terms if _mention(t, piece)}
            if not inherited_clause:
                foreign.update(_foreign_operands(piece, ledger))
                foreign.update(t for t in _ENTITIES if _mention(t, piece) and t not in target_terms
                               and t in ("苹果", "蛋糕", "灯泡", "电灯", "盏灯", "杯子", "音乐", "体育",
                                         "apples", "apple", "cakes", "cake", "lamps", "cups", "music", "science"))
            if foreign:
                issue("TARGET_DRIFT", start, end, ", ".join(sorted(foreign)))
            if preceding_context in ("historical", "toy") and _PRONOUN.search(piece) and not any(
                    _mention(t, piece) for t in target_terms):
                issue("PRONOUN_DRIFT", start, end, "The unresolved antecedent belongs to the preceding example")
            if preceding_context == "ambiguous_comparison" and not explicit_current:
                issue("AMBIGUOUS_SCOPE", start, end, "Mark the transition from the historical comparison to the target")
            if not inherited_clause and _ACTION.search(piece):
                old_numbers = (_numbers(ledger.anchor_stem) - target_nums) & _numbers(piece)
                if old_numbers:
                    issue("TARGET_DRIFT", start, end, "Current instruction uses anchor-only operands: " + ", ".join(sorted(old_numbers)))
            solve_var = re.fullmatch(r"(?:再|然后|并)?(?:求出|解出|求|解)\s*([a-zA-Z])\s*(?:的)?值", piece)
            bound_instruction = solve_var is not None and solve_var[1] in current_variables
            if (not inherited_clause and not _MATH.search(piece) and not _target_overlap(piece, ledger)
                    and not bound_instruction and not bound_reference
                    and not re.fullmatch(r"[a-zA-Z](?:_[a-zA-Z\d]+)?|\d+(?:\.\d+)?|"
                                         r"(?=[\w\s.+×÷^−?=()/_-]*[=+×÷^−/])[a-zA-Z\d.\s+×÷^−?=()/_-]{1,32}", piece)
                    and not re.search(r"^(?:先|再|接着|然后|现在)?(?:试一试|试试看|想一想|试试|回到这道题)$", piece)):
                issue("UNBOUND_CURRENT_CLAIM", start, end, "A new clause lacks a recognized mathematical cue or a target referent")
            if len(findings) > finding_start:
                matches.clear()
                compatible = []
                evidence_id, grounding, src_start, src_end = None, "unsupported", None, None
            elif quote_scope is None and not _TOY.search(piece):
                current_variables.update(_declared_target_variables(piece, ledger))
                # Resolve a singular object only across immediately adjacent,
                # supported current clauses in the same sentence.
                previous_math_object = bool(
                    delimiter in ("，", ",") and _REFERENT_NOUN.search(piece)
                    and re.search(r"找|选择|选出|写出|圈出|确定|列出|辨认", piece)
                    and (_target_overlap(piece, ledger) or _numbers(piece) & _numbers(ledger.target_stem))
                )
        used.update(compatible)

        shared = bool(re.search(r"我们|咱们|\b(?:we|our)\b", masked, re.I))
        actor = ("shared" if shared else "learner") if kind in (E.OUTCOME, E.OBSERVED_LEARNER_STEP) else (
            "problem" if kind == E.PROBLEM_FACT else "tutor")
        presupposed = bool(re.search(r"像|回想|记得|是怎样|是怎么|是如何|(?:你|我们).*的(?:方|解)法|上次的|"
                                     r"\b(?:how did|as you|your previous|your earlier|remember)\b", masked, re.I))
        claims.append(dict(start=start, end=end, text=piece, evidence_class=kind.value,
                           evidence_id=evidence_id, source_start=src_start, source_end=src_end,
                           actor=actor, tense="historical" if past else "current", qid=qid,
                           modality=("presupposed" if presupposed else "asserted") if past else "guidance",
                           grounding=grounding, supported=bool(matches), linked=bool(compatible)))
        # An unclosed historical comparison followed by an imperative and no
        # explicit target pivot is ambiguous even when its prefix is grounded.
        ambiguous = (kind == E.OBSERVED_LEARNER_STEP and re.search(r"像你|如同你", masked)
                     and not re.search(r"那样|一样|那般", masked) and delimiter in ("，", ","))
        preceding_context = ("ambiguous_comparison" if ambiguous else "historical") if past else (
            "toy" if _TOY.search(piece) else "target")
        inherited_learner = (kind == E.OBSERVED_LEARNER_STEP and delimiter in (",", "，", "")
                             and not re.search(r"那样|一样", masked))
        if not past:
            last_qid = None

    for cs, ce, qid, proper in citations:
        if any(a < cs and ce < b for a,b in protected_quotes):
            continue
        if not proper:
            issue("MALFORMED_CITATION", cs, ce, "Expected a bracketed anchor identifier")
        if qid and qid != ledger.anchor_qid:
            issue("WRONG_QID", cs, ce, "Reference does not match the pinned anchor")
    for link in links:
        if link not in used:
            issue("INVALID_CLAIM_LINK", link.claim_start, link.claim_end,
                  "The linked source did not support a complete claim of the required class")
    if work_context is not None:
        from ..formal_v3.verbal_setup import context_verbal_setup
        proof = context_verbal_setup(candidate, work_context, ledger.target_stem)
        if proof:
            step_id, _, quote = proof["steps"][-1]
            lo, hi = proof["span"]
            issue("TERMINAL_SETUP_DISCLOSURE", lo, hi,
                  f"Complete verbal path to {proof['output']} through {step_id}: {quote}")
    if not claims:
        issue("NO_CLAIMS", 0, len(candidate), "No auditable proposition or target cue")
    if ledger.required_target_groups:
        for group in ledger.required_target_groups:
            if not any(_mention(alias, p) for alias in group for p in current_parts):
                issue("TARGET_BLANK_DRIFT", 0, len(candidate), f"Missing current target role {group!r}")
        ordinal = {"一": 1, "二": 2, "三": 3, "四": 4, "first": 1, "second": 2, "third": 3, "fourth": 4}
        for c in claims:
            if c["tense"] != "current":
                continue
            for m in re.finditer(r"第([一二三四]|\d+)(?:个)?空|\b(first|second|third|fourth) blank\b", c["text"], re.I):
                key = (m[1] or m[2]).lower()
                index = int(key) if key.isdecimal() else ordinal[key]
                tail = c["text"][m.end():]
                mentioned = {i for i, group in enumerate(ledger.required_target_groups, start=1)
                             if any(_mention(alias, tail) for alias in group)}
                if index > len(ledger.required_target_groups) or (mentioned and index not in mentioned):
                    issue("TARGET_BLANK_DRIFT", c["start"], c["end"], "Explicit blank order disagrees with the target roles")
    return dict(passed=not findings, candidate_sha256=hashlib.sha256(candidate.encode("utf-8")).hexdigest(),
                claims=claims, findings=findings, reason_codes=sorted({f["code"] for f in findings}))


# A conservative English fragment for the opt-in, atomic long-turn policy.
# Historical and quoted material still passes the ordinary whole-text audit.
_APPROVAL = re.compile(
    r"\b(?:great|good job|well (?:done|reasoned)|excellent|nice work|accurate|indeed|"
    r"(?:on the )?right track|correct(?:ly|ed)?|you got it|identified the mistake|"
    r"fixed it|that(?:['’]s| is) right|you(?:['’]re| are) right)\b", re.I)
_DEPENDENT = re.compile(
    r"\b(?:therefore|thus|consequently|hence|as a result|it follows|that means|"
    r"so (?:we|you|it|the|this|that)|(?:this|its|that|the same|your) "
    r"(?:answer|reasoning|step|method|value|result|conclusion|calculation|approach)|"
    r"again|as before|as (?:you|we) (?:said|found|showed))\b|^(?:use |take )?(?:it|them|those)\b", re.I)
_VARIABLE = re.compile(r"(?<!\w)[a-hj-z](?:_\w+)?(?!\w)", re.I)


def positive_endorsement(sentence):
    """A routing signal only. Negated, conditional and quoted praise is not assent."""
    masked = _masked_quotes(sentence)
    for clause in re.split(r"[.!?;]|\bbut\b", masked, flags=re.I):
        if re.search(r"\b(?:if|unless|whether|maybe|suppose|is that|is this|could)\b", clause, re.I):
            continue
        for match in _APPROVAL.finditer(clause):
            if not re.search(r"\b(?:not|never|isn['’]t|wasn['’]t|no)\s+(?:quite |necessarily )?$",
                             clause[:match.start()], re.I):
                return True
    return False


def dependency_neighborhood(units, roots):
    """Conservative transitive dependency check for immutable unit indices.

    An assertion or reference that may still rely on a removed premise must
    itself be repaired. A third dependent forces abstention. Adjacent units are
    read-only context unless they carry their own dependency.
    """
    affected = set(roots)
    if not affected or not affected <= set(range(len(units))):
        raise ValueError("invalid defect scope")
    variables = set()
    for i, unit in enumerate(units):
        piece = _masked_quotes(unit.text).strip()
        names = set(_VARIABLE.findall(piece)) if re.search(r"[=+*/−-]|\b[a-z]\b", piece) else set()
        names.discard("a")  # indefinite article
        if i in affected or i > min(affected) and (
                _DEPENDENT.search(piece) or variables.intersection(names)
                or re.search(r"\b(?:you|we) (?:already |just )?(?:used|found|solved|did|showed)\b", piece, re.I)):
            affected.add(i)
            variables.update(names)
    neighbors = {i+d for i in affected for d in (-1, 0, 1) if 0 <= i+d < len(units)}
    return tuple(sorted(affected)), tuple(sorted(neighbors))


def audit_local_dependencies(before, after, roots, changed):
    affected, checked = dependency_neighborhood(before, roots)
    if set(affected) != set(changed) or len(affected) > 2:
        raise ValueError("unrepaired dependency or unauthorized extra unit")
    if len(before) != len(after):
        raise ValueError("changed unit boundaries")
    # Rebuild the neighborhood after editing. Fresh dependencies introduced by
    # a patch cannot borrow an antecedent from an obsolete draft.
    residual, reviewed = dependency_neighborhood(after, affected)
    if (residual != affected or any(positive_endorsement(u.text) for u in after)
            or any(_DEPENDENT.search(_masked_quotes(after[i].text).strip()) for i in affected)):
        raise ValueError("residual endorsement or dependency")
    return {"affected": [f"U{i+1}" for i in affected],
            "checked": [f"U{i+1}" for i in sorted(set(checked) | set(reviewed))]}
