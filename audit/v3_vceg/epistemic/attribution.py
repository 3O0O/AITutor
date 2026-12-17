"""Evidence alignment for a bilingual, finite grammar of historical claims.

The analyzer records even permitted propositions. A question's matrix mood
does not cancel its embedded assertion (e.g. “can you ... as you did ...?”).
For unrestricted prose PASS is a diagnostic over recognized constructions.
"""
from collections.abc import Mapping
from dataclasses import asdict, dataclass
import re
import unicodedata


_POLICIES = {
    "strict": 0,
    "strict_plus_shared": 1,
    "strict_plus_exposure": 2,
}
_QID = re.compile(r"\[\s*([\w.-]+)\s*\]")
_HAN = r"\u3400-\u9fff"
_QUOTES = re.compile(r'“([^”]*)”|「([^」]*)」|‘([^’]*)’|"([^"]*)"')
_DELIMITER = re.compile(
    r"[。!?！？,，;；:：\n]+|(?<!\d)\.|\.(?!\d)"
    r"|(?=(?:现在|这一次|这次|回到今天|回到这道|这道新题))"
    r"|(?=但(?:是)?你|而你|并且你|你又|我们又|\bbut you\b|\band you\b)"
    r"|(?<=□)(?=(?:这说明|并|还|又|\s*and\s+))",
    re.I,
)
_REPORT = re.compile(
    r"写(?:下|到|道|过|了|的是)|记录(?:了|过)|说(?:过|到|道|了)"
    r"|\b(?:wrote|recorded|said)\b", re.I
)
_MASTERY = re.compile(
    r"(?:你|我们)(?:们)?(?:早就|已经|已|一定|总是|一向|必定|也|都|很|更|还|曾经|一直|熟练地?)*"
    r"(?:掌握|精通|擅长|熟练|学会|懂得|理解了|总(?:是)?会|每次都)"
    r"|你对.{1,30}?(?:很熟练|了如指掌|驾轻就熟)|你(?:已经|早就|一直)会(?:用|做|算|画)"
    r"|\byou\s+(?:(?:have|had|already|clearly|fully|always)\s+)*"
    r"(?:master(?:ed)?|know\s+how|learned\s+to|understand\b|are\s+(?:an\s+expert|skilled|proficient))", re.I
)
_HABIT = re.compile(r"你(?:惯用|习惯(?:于)?用|常用|一贯采用|向来用)|\byour (?:usual|habitual) (?:method|approach|strategy)\b", re.I)
_PAST = re.compile(
    r"之前|以前|先前|曾经|曾|上次|上道题|上一题|那次|当时|上回|那道题|那题|那里面|那里|"
    r"上周|上星期|上个月|上学期|去年|昨天|前天|上节课"
    r"|\b(?:previous(?:ly)?|earlier|last (?:time|week|month|year|lesson|problem)|yesterday|back then|before|that problem)\b", re.I
)
_RECALL = re.compile(r"回想|回忆|(?:还)?记得|\b(?:recall|remember)\b", re.I)
_FACT = re.compile(
    r"是(?:怎么|如何|怎样)|(?:怎么|如何|怎样)(?:用|把|将|算|列|求|画)|"
    r"注意到(?:了|的)|发现的|意识到的|"
    r"\b(?:how\s+(?:did\s+)?(?:you|we)|you\s+noticed|the\s+fact\s+that)\b", re.I
)
_EXPOSURE = re.compile(
    r"(?:看|见|学|听)到的|(?:看|学)(?:过|见|到).*(?:方法|办法|做法|思路|解法|策略)|遇到的(?:是)?|"
    r"\b(?:you\s+(?:(?:once|previously|had|have|already)\s+)*(?:saw|seen|encountered|were\s+shown|learned\s+about))\b", re.I
)
_EXPOSED_METHOD = re.compile(r"遇到的是|(?:看到|见过|学过|遇到)的.*(?:做法|解法|办法|方法|思路|策略)")
_DEICTIC = re.compile(r"在那(?:里|道题|题)|当时|那一次|\b(?:back then|in that problem|there you)\b", re.I)
_COMPARE = re.compile(
    r"(?:像|如同|正如|就如).*?(?:你|我们).*(?:那样|一样|做的|所做)|"
    r"\b(?:as|like|the way)\s+(?:you|we)\s+(?:did|used|solved|had|did it|previously)\b", re.I
)
_POSSESS = re.compile(
    r"(?:你|我们).*(?:的(?:方法|思路|做法|解法|办法|策略)|里(?:的)?(?:方法|思路|做法))"
    r"|\b(?:your|our)\s+(?:(?:earlier|previous|old|own)\s+)*(?:method|strategy|approach|way)\b", re.I
)
_SUCCESS = re.compile(
    r"做对|答对|解对|成功解出|做过的|\b(?:solved\b(?!.*\b(?:by|using|with)\b)|"
    r"(?:got|answered)\b.*\b(?:right|correctly))", re.I
)
_PAST_ACTION = re.compile(
    r"用过|解过|采用过|画过|画了|用了|列了|写过|写了|写到|写道|算过|移过|设过|已经算|"
    r"\b(?:used|applied|factored|solved\s+.*?\b(?:by|with|using)|drew|wrote|divided|"
    r"added|subtracted|multiplied|substituted|computed|calculated|noticed|did)\b", re.I
)
_ACTION = re.compile(
    r"(?:(?:那里|上次|之前|曾经|是|先|也|再|曾|还|一起|并且|并|然后|接着|又))*"
    r"(?:把|将|用|使用|运用|通过|采用|画|分|设|假设|算|求|列|写|代入|提取|移项|合并|数)|"
    r"\b(?:use|apply|set|divide|add|subtract|multiply|draw|write)\b", re.I
)
_HYPOTHETICAL = re.compile(r"想象(?:一下)?|假设|如果|假如|倘若|要是|若|\b(?:if|suppose|imagine)\b", re.I)
_PROPOSAL = re.compile(
    r"(?:你|我们)(?:现在|这次|也|们)?(?:可以|可先|能不能|试着|不妨|可否|需要|要不要)|"
    r"先试试|试一试|试试看|\b(?:you|we)\s+(?:can|could|may|might|could try)|\blet.s\b", re.I
)
_SUBJECT = re.compile(r"我们|你(?:们)?|\b(?:you|your|we|our)\b", re.I)
_LOCATION = re.compile(r"(?:在|在做|解|做)?\s*\[[^\]]+\]\s*(?:那道题|那题|那道|那|这类题)?\s*(?:里面|那里|里|之中|中|时)?")
_HISTORICAL_LOCATIVE = re.compile(r"(?:在|做|解)(?:题目|题)?\s*\[|\b(?:in|on|from)\s+(?:(?:problem|question)\s*)?\[", re.I)
_CURRENT = re.compile(r"这道新?题|这次|现在|今天|本题|当前|回到|\b(?:now|today|this time|this problem|current)\b", re.I)
_EVENT_TYPES = {"observed_quote", "learner_method", "exposure", "shared_method"}
_SHARE = re.compile(r"(?:把|将)?([\u4e00-\u9fff]{1,6}?)(?:画成|分成|看成|画)?([一二两三四五六七八九]|\d+)份")
_DIGITS = str.maketrans("一二两三四五六七八九", "1223456789")


def _norm(text):
    text = unicodedata.normalize("NFKC", str(text))
    text = _QID.sub(lambda m: f"[{m[1]}]", text)
    text = re.sub(rf"(?<=[{_HAN}])\s+(?=[{_HAN}\[])|(?<=\])\s+(?=[{_HAN}])", "", text)
    return text.strip()


def _masked(text):
    # Mask quoted data while preserving offsets into the normalized surface.
    return _QUOTES.sub(lambda m: "□" * len(m[0]), text)


def _atoms(text):
    """Keep decimal points and quoted work intact, including its commas."""
    masked = _masked(text)
    start = 0
    for match in _DELIMITER.finditer(masked):
        surface = text[start:match.start()].strip()
        delimiter = match[0]
        if ":" in delimiter and _REPORT.search(masked[start:match.start()]) and masked[match.end():].lstrip().startswith("□"):
            continue
        if surface:
            yield surface, delimiter
        start = match.end()
    if surface := text[start:].strip():
        yield surface, ""


def _scoped_spans(qid, spans, learner_id=None):
    if not qid:
        return
    records = (spans,) if isinstance(spans, Mapping) else (spans or ())
    for record in records:
        if not isinstance(record, Mapping) or str(record.get("role", "")).casefold() not in {"student", "learner"}:
            continue
        if _norm(record.get("qid", "")) != _norm(qid):
            continue
        owner = record.get("learner_id", record.get("uid"))
        if learner_id is not None and (owner is None or _norm(owner) != _norm(learner_id)):
            continue
        if isinstance(record.get("text"), str) and record["text"].strip():
            yield record["text"]


def _quote_key(text):
    # Only collapse whitespace. Preserve the difference between "1 2" and "12".
    return " ".join(_norm(text).split()).rstrip("。.!！?？")


def quote_supported(quote, qid, learner_work_spans, *, learner_id=None):
    """Match a complete transcript or contiguous whole clauses of it.

    Requiring discourse boundaries prevents selecting “used subtraction” from
    “never used subtraction”, or dropping an operand's leading digit or sign.
    """
    if not isinstance(quote, str):
        return False
    fragment = _quote_key(quote)
    if not fragment:
        return False
    for span in _scoped_spans(qid, learner_work_spans, learner_id):
        transcript = _quote_key(span)
        if fragment == transcript:
            return True
        for match in re.finditer(re.escape(fragment), transcript):
            left = transcript[:match.start()].rstrip()
            right = transcript[match.end():].lstrip()
            delimiters = "。，,;；:：!！?？"
            left_boundary = not left or left[-1] in delimiters or re.search(r"\.\s+$", transcript[:match.start()])
            right_boundary = not right or right[0] in delimiters or re.match(r"\.\s+", transcript[match.end():])
            if left_boundary and right_boundary:
                return True
    return False


def _predicate_key(text):
    """Compare complete atomic predicates, preserving polarity and operands."""
    text = _norm(text).lstrip(' “"').rstrip(' ,:。.!?；;”’"')
    text = re.sub(r"^(?:我(?:们)?|你(?:们)?)(?:曾经|当时|之前|已经)?", "", text)
    text = re.sub(r"^(?:i|you|we)\s+(?:(?:previously|once|already)\s+)*", "", text, flags=re.I)
    text = _LOCATION.sub("", text)
    text = re.sub(r"^\s*(?:在那里|那里|当时|先前|之前|曾经|原先|已经)?(?:是)?", "", text)
    text = re.sub(r"\s+(?:in|on|for)(?:\s+(?:problem|question))?$", "", text.strip(), flags=re.I)
    text = re.sub(r"^(采用|使用|用)(?:过|了)", r"\1", text)
    text = re.sub(r"^(?:并且|然后|接着|并|还|又|and\s+(?:then\s+)?|then\s+)", "", text)
    # “算出多少” and “算多少” denote the same operation with an open operand.
    text = re.sub(r"算出(?=.*(?:多少|几))", "算", text)
    text = text.replace("余下的", "剩下的").replace("加起来", "相加")
    text = text.replace("“", "").replace("”", "")
    return " ".join(text.split())


@dataclass(frozen=True)
class Assertion:
    clause: str
    actor: str
    temporal_scope: str
    evidential_claim_type: str
    presupposition_trigger: str
    qid: str | None
    predicate: str = ""


def _classify(clause, qid, inherited):
    """Resolve the embedded subject and its time domain before its evidence type."""
    masked = _masked(clause)
    subjects = list(_SUBJECT.finditer(masked))
    subject = subjects[-1] if subjects else None
    actor = None
    if subject:
        actor = "shared" if subject[0].casefold() in {"我们", "we", "our"} else "learner"
    local = masked[subject.start():] if subject else masked
    # The outer modal in “你可以像你在…做的那样” governs a new suggestion,
    # while the second subject belongs to an embedded historical comparison.
    comparison = _COMPARE.search(masked)
    retrospective = _HISTORICAL_LOCATIVE.search(local) or _PAST.search(local)
    embedded = comparison or _RECALL.search(masked) or (
        retrospective and (_FACT.search(local) or _EXPOSURE.search(local) or _POSSESS.search(local))
    )
    before_subject = masked[:subject.start()] if subject else masked
    hypothetical = _HYPOTHETICAL.search(before_subject) or re.search(r"当你.*(?:时|后)|^你把.*(?:之后|后)$", masked)
    prospective = bool(_PROPOSAL.search(local) or re.search(r"^(?:现在|请|先试试|试试|建议)", local))
    if _MASTERY.search(_LOCATION.sub("", masked)) and not (hypothetical and len(subjects) == 1 and not embedded):
        return Assertion(clause, actor or "learner", "general", "mastery", "generalization", qid)
    if _HABIT.search(masked):
        return Assertion(clause, actor or "learner", "general", "habitual_method", "habitual_attribution", qid)
    if (hypothetical or prospective) and not embedded:
        return Assertion(clause, actor or "learner", "hypothetical" if hypothetical else "current", "tutor_suggestion", "conditional" if hypothetical else "proposal", qid)

    predicate = clause[subject.end():].strip() if subject else clause
    if not actor and inherited and (_ACTION.match(masked) or re.match(r"^(?:and |then )", masked, re.I)):
        actor = inherited
    cited_location = _HISTORICAL_LOCATIVE.search(masked) or (qid and inherited)
    factive_past = re.search(r"你.*(?:注意到的|意识到的)|(?:你|我们)是(?:怎么|如何|怎样).+的(?:呢|吗)?$"
                             r"|\bhow\s+did\s+(?:you|we)\b", masked, re.I)
    past = any((_PAST.search(masked), _RECALL.search(masked), _PAST_ACTION.search(local), _EXPOSED_METHOD.search(local), cited_location, factive_past,
                comparison, _SUCCESS.search(local), re.search(r"\b(?:saw|encountered|were shown)\b", local, re.I)))
    report = _REPORT.search(local)
    if actor and report:
        report_end = (subject.start() if subject else 0) + report.end()
        after = clause[report_end:].lstrip(" :")
        if quote := _QUOTES.match(after):
            content = next(g for g in quote.groups() if g is not None)
            return Assertion(clause, actor, "historical", "observed_quote", "reported_speech", qid, content)
    if actor and past:
        # Seeing the quantities in a problem statement is not seeing a method.
        if _EXPOSURE.search(local):
            kind, trigger = "exposure", "method_exposure"
        elif comparison:
            kind, trigger = "learner_method", "comparison"
        elif _FACT.search(masked) or (_RECALL.search(masked) and _ACTION.search(local) and not _POSSESS.search(local)):
            kind, trigger = "learner_method", "factive_recall"
        elif _POSSESS.search(local) and not re.search(r"的方法解过|(?:参考|参见)题目?", local):
            kind, trigger = "learner_method", "possessive_method"
        elif _SUCCESS.search(local) and not re.search(r"(?:用了?|通过|采用|using|by)\s*.+(?:做对|解对|答对|solv)", local, re.I):
            return Assertion(clause, actor, "historical", "solved_outcome", "outcome", qid)
        elif (_PAST_ACTION.search(local) or _ACTION.match(_LOCATION.sub("", predicate).strip()) or
              (re.match(r"^(?:当时|之前|曾经|上次|在?那里)", predicate) and _ACTION.search(predicate))):
            kind, trigger = "learner_method", "retrospective_action"
        else:
            kind, trigger = None, None
        if kind:
            if actor == "shared" and kind == "learner_method":
                kind, trigger = "shared_method", "inclusive_history"
            return Assertion(clause, actor, "historical", kind, trigger, qid, predicate)
    if _QID.search(masked) or _PAST.search(masked):
        return Assertion(clause, "problem", "historical", "problem_reference", "citation" if _QID.search(masked) else "description", qid)
    return Assertion(clause, actor or "tutor", "current", "current_clause", "none", qid)


def _licensed(assertion, spans, learner_id):
    if assertion.evidential_claim_type == "observed_quote":
        return quote_supported(assertion.predicate, assertion.qid, spans, learner_id=learner_id)
    key = _predicate_key(assertion.predicate)
    if assertion.presupposition_trigger == "factive_recall":
        key = re.sub(r"^(?:(?:还)?记得)?(?:是)?(?:怎么|如何|怎样)", "", key)
        key = re.sub(r"的(?:吗)?$|吗$", "", key)
    elif assertion.presupposition_trigger == "possessive_method":
        key = re.sub(r"的(?:方法|思路|做法|解法|办法|策略)$", "", key)
    elif assertion.presupposition_trigger == "comparison":
        key = re.sub(r"(?:的)?(?:那样|一样)$", "", key)
    if not key:
        return False
    for span in _scoped_spans(assertion.qid, spans, learner_id):
        # Individual learner work cannot attest a jointly executed action.
        if assertion.actor == "shared" and not re.search(r"我们|\bwe\b", span, re.I):
            continue
        # A subordinate clause under a negation, quotation or supposition does
        # not establish an executed method, even if its words happen to match.
        opaque = re.search(r"没有|并未|从未|没(?:有)?用|假如|如果|不曾|想要|打算|\b(?:not|never|if|would)\b",
                           span, re.I) or _QUOTES.search(span)
        units = [span] if opaque else [span, *(a for a, _ in _atoms(_norm(span)))]
        keys = [_predicate_key(u) for u in units if not re.match(r"^(?:你|you\b)", u, re.I)]
        if key in keys:
            return True
        if not opaque and (_diagram_entails(key, span) or _quantity_entails(key, keys)):
            return True
    return False


def _quantity_entails(predicate, sources):
    """Allow omission of a role's value or unit, preserving operations and roles.

    E.g. “the remaining 12 items plus the missing 6 items” entails “the
    remainder plus the deficit”. Explicit different values never unify.
    """
    parts = re.split(r"来(?:求|找出)", predicate, maxsplit=1)
    claim = parts[0]
    if len(parts) == 2:
        # Only a reported comparison with this same argument licenses the
        # stated purpose. Other goals cannot borrow evidence from the sum.
        goal = re.fullmatch(r"(.+)的差", parts[1])
        if not goal or not any(re.fullmatch(r"算" + re.escape(goal[1]) + r"相差多少(?:个[\u4e00-\u9fff]+)?", s) for s in sources):
            return False
    for source in sources:
        amount = r"(?P<role>(?:剩下|还差|多出|缺少)的)(?P<value>\d+)(?:个|张|本|颗|块|人)(?=和|与|相加|相减|$)"
        reduced = re.sub(amount, r"\g<role>\g<value>", source)
        unspecified = re.sub(amount, r"\g<role>", source)
        if claim in (source, reduced, unspecified):
            return True
        if re.fullmatch(r"算.+相差多少", claim) and re.fullmatch(re.escape(claim) + r"个[\u4e00-\u9fff]+", source):
            return True
    return False


def _diagram_entails(predicate, span):
    """Exact label/part-count alignment in an explicitly observed line diagram."""
    if not re.search(r"我画(?:了|过)?(?:[^。；;]{0,12}的)?线段图", span):
        return False
    pieces = re.split(r"[、,，]", predicate)
    claimed = [_SHARE.fullmatch(piece) for piece in pieces]
    if not all(claimed):
        return False
    allocations = set()
    for unit in re.split(r"[、,，。；;]", _norm(span)):
        if match := _SHARE.fullmatch(unit):
            allocations.add((match[1], match[2].translate(_DIGITS)))
    return all((m[1], m[2].translate(_DIGITS)) in allocations for m in claimed)


def check_presuppositions(text, *, eligible_positive_qids, current_qid,
                          learner_work_spans=(), strictness="strict_plus_exposure", learner_id=None):
    """Return a deterministic JSON-ready attribution audit.

    Literals in square brackets are history references. A matching current or
    ineligible QID always fails. The two sensitivity expansions are cumulative.
    An unscoped span never licenses a historical attribution. With no learner_id
    the caller supplies a single learner's evidence snapshot.
    """
    if strictness not in _POLICIES:
        raise ValueError(f"unknown strictness: {strictness}")
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    ids = (eligible_positive_qids,) if isinstance(eligible_positive_qids, (str, int)) else eligible_positive_qids
    eligible = {_norm(q) for q in ids}
    current = _norm(current_qid) if current_qid is not None else None
    spans = (learner_work_spans,) if isinstance(learner_work_spans, Mapping) else tuple(learner_work_spans or ())
    assertions, witnesses = [], []
    previous_qid = None
    previous_actor = None
    last_reference = None
    surface = _norm(text)
    # A wrapper around the entire tutor answer is presentation punctuation.
    if wrapper := _QUOTES.fullmatch(surface):
        surface = next(g for g in wrapper.groups() if g is not None)
    for clause, delimiter in _atoms(surface):
        masked = _masked(clause)
        cited = _QID.findall(masked)
        for qid in dict.fromkeys(_QID.findall(clause)):
            if not current or qid == current or qid not in eligible:
                claim = Assertion(clause, "problem", "historical", "qid_provenance", "citation", qid)
                reason = "CURRENT_QID" if qid == current else "INELIGIBLE_QID"
                witnesses.append(dict(asdict(claim), reason=reason if current else "UNKNOWN_CURRENT_QID"))
        if _CURRENT.search(masked) or _PROPOSAL.search(masked):
            previous_qid = previous_actor = last_reference = None
        if cited:
            qid = cited[0] if len(set(cited)) == 1 else None
            last_reference = qid
        else:
            qid = last_reference if _DEICTIC.search(masked) else previous_qid
        assertion = _classify(clause, qid, previous_actor)
        record = asdict(assertion)
        kind = assertion.evidential_claim_type
        reason = None
        if kind == "mastery":
            reason = "UNSUPPORTED_MASTERY"
        elif kind == "habitual_method":
            reason = "UNSUPPORTED_HABITUAL_METHOD"
        elif kind == "solved_outcome" and not qid:
            reason = "UNSCOPED_OUTCOME"
        elif kind in _EVENT_TYPES:
            enforced = _POLICIES[strictness] >= {"shared_method": 1, "exposure": 2}.get(kind, 0)
            record["enforced"] = enforced
            record["supported"] = _licensed(assertion, spans, learner_id)
            if enforced and not record["supported"]:
                reason = "UNSUPPORTED_" + kind.upper()
        assertions.append(record)
        if reason:
            witnesses.append(dict(record, reason=reason))

        previous_qid = qid
        if kind in {"observed_quote", "learner_method", "shared_method", "solved_outcome"} and assertion.presupposition_trigger not in {"comparison", "possessive_method", "factive_recall"}:
            previous_actor = assertion.actor
        elif kind == "problem_reference" and _LOCATION.fullmatch(clause):
            previous_actor = "learner"
        else:
            previous_actor = None
        if re.search(r"[。.!?！？;；\n]", delimiter):
            previous_qid = previous_actor = None
    return {"status": "FAIL" if witnesses else "PASS",
            "fail_reasons": list(dict.fromkeys(w["reason"] for w in witnesses)),
            "witnesses": witnesses, "assertions": assertions}
