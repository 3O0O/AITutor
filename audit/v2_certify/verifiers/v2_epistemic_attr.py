"""Verify tutor attributions against explicitly supplied, learner-visible evidence.

`eligible_positive_qids` is the caller's per-learner snapshot immediately before
this turn (latest visible attempt correct, excluding the current problem).
A mapping of QID to all visible prior correct ISO dates also grounds dated
success claims. A plain QID collection grounds undated success claims.
`learner_work_spans` are verbatim, visible *student* work. Prefer records such
as {"qid": 242, "learner_id": "s", "text": "I used substitution"}. A missing
learner_id means the caller has already selected this learner. A plain string
is unscoped and cannot justify a claim about a particular problem or a prior
attempt. Method matching licenses the complete recognized predicate, including
its operands. It intentionally does not guess whether paraphrases are entailed.

This is a bilingual controlled-language recognizer. Passing a candidate means
there was no violation among its recognized claims.
"""

import re
import unicodedata
from collections.abc import Mapping
from datetime import date

_ID = r'(?:\[\s*(?:qid\s*[:#]?\s*)?(\d+)\s*\]|\bqid\s*[:#]?\s*(\d+)|第\s*(\d+)\s*题|\b(?:problem|question)\s*#?\s*(\d+))'
_QID = re.compile(_ID, re.I)
_SOLVED = re.compile(
    r'(?:你|上次|之前|以前|曾经|回顾一下).{0,28}?(?:做对|答对|解对|正确地?解答|成功解出)'
    r'|(?:\byou\b.{0,55}?\b(?:solved\b(?!\s+(?:it\s+)?by)|(?:got|answered)\b.{0,40}?\b(?:right|correct(?:ly)?)))'
    r'|\b(?:problem|question)\b.{0,20}?\byou\s+(?:solved|got right)\b', re.I)
_NEGATIVE_SUCCESS = re.compile(r'(?:没(?:有)?|未(?:能)?|没有能够|不曾)\s*(?:做对|答对|解对|解出|正确)|\b(?:never|not|incorrectly)\b|n.t\b', re.I)
_CN_TIME = r'(?:上次|那次|之前|先前|刚才|刚刚|当时|以前|曾经|曾|已经|刚|原来)'
_CN_LOCATION = (r'(?:(?:在|在做|做|解)\s*(?:\[[^\]]{1,20}\]|第\s*\d+\s*题|'
                r'(?:上|那|这)(?:一)?(?:道|个)?题(?:目)?)(?:当中|中|里|时)?\s*)')
_CN_ACTION = (
    r'(?:用了?|用过|使用|采用|应用|运用|通过|设(?:置|定)?|列(?:出)?|画(?:出)?|移项|'
    r'分解|把|根据|写(?:出|下)|合并|代入|代换|分配|配方|计算(?:了|过)(?=[^。！？]{0,80}[=+*/×÷·%−-])|'
    r'(?:算出|求得|推出|求出)(?:了|过)?|学会了)'
)
_CN_HEAD = re.compile(r'你(?:们)?\s*(?:' + _CN_TIME + r'|'+ _CN_LOCATION + r'|也|先是|是|成功地?|熟练地?|正确地?)*\s*(?P<method>'+_CN_ACTION+r'.*)', re.I)
_EN_VERB = r'(?:used|applied|solved\s+(?:it\s+|this\s+|that\s+|.{1,20}?\s+)?by|factored|drew|wrote|set(?:\s+up)?|moved|substituted|multiplied|divided|added|subtracted|simplified|expanded|(?:calculated|computed)(?=.{0,100}(?:[=+*/×÷−]|\d\s*-\s*\d|(?:was|is|to be|as)\s+\d)))'
_EN_HEAD = re.compile(r"\byou(?:'ve|\s+(?:had|have))?\s+(?:(?:previously|last\s+time|already|then|first|also|correctly|once)\s+)*(?P<method>"+_EN_VERB+r'\b.+)', re.I)
# An explicitly completed predicate may inherit the learner subject of the
# immediately preceding callback. A problem description ("那题里用的是…") cannot.
# Naming the previous task ("计算了四边形内角和", "识别了一个等腰三角形")
# reports its objective/result. A method requires procedural content.
_ELLIPTIC = re.compile(r'^(?:你)?(?:也)?(?P<method>用(?:过|了).+|计算(?:了|过).+[=+*/×÷·%−-].+)')
_AMBIGUOUS = re.compile(r'^也用.+来(?:检验|计算|求解)$')
_CONTINUED = re.compile(r'^(?:并(?:且)?|然后|再|从而|接着|得到|被除数为|商为|and\s+then\b|then\b)', re.I)
_TUTOR = re.compile(r'我们(?:现在|这次)?(?:一起|来|可以|可|试着|要)|老师(?:来|建议|可以)|\b(?:we\s+(?:can|could|will)|let.s\s+try|I\s+(?:suggest|will))\b', re.I)
_REQUEST_PREFIX = re.compile(r'(?:请|建议|如果|假如|假设|让|若|要是|希望|需要|现在|这次|不如|等|写出|写下|算算|告诉我|把|用)\s*$|\b(?:can|could|would|will|if|did|have|should)\s*$', re.I)
_REQUEST_TAIL = re.compile(r'(?:好吗|行吗|可以吗|对吗|了吗|过吗|吗|试试|试一下|吧)\s*$|(?:什么方法|哪种方法|哪个方法|能不能|会怎样|会怎么样|会得到什么|需要多少)')
_PAST = re.compile(_CN_TIME + r'|那(?:道)?题|回想|回忆|\b(?:previously|last time|before|earlier)\b', re.I)
_SWITCH = re.compile(r'现在|本题|这次|当前|这道题|\b(?:now|this time|current problem)\b', re.I)
# Periods between digits are decimal points. Keep the original clause for
# witnesses; NFKC is applied only to the text used for matching.
_BOUNDARY = re.compile(r'[。！？!?；;，,\n]+|(?<!\d)\.(?!\d)|(?<=\d)\.(?!\d)')
_SENTENCE_END = re.compile(r'[。！？!?；;.\n]')


_MONTHS = 'January February March April May June July August September October November December'.lower().split()
_MONTH = {alias: number for number, name in enumerate(_MONTHS, 1) for alias in (name, name[:3])}
_MONTH_NAMES = '|'.join(_MONTH)
_MONTH_DAY = rf'(?:{_MONTH_NAMES})\s+\d{{1,2}}(?:st|nd|rd|th)?'
_DATE = re.compile(
    r'(?<!\d)(?P<year>\d{4})[-/年](?P<month>\d{1,2})[-/月](?P<day>\d{1,2})(?:日|号)?(?!\d)'
    rf'|(?P<month1>{_MONTH_NAMES})\s+(?P<day1>\d{{1,2}})(?:st|nd|rd|th)?(?:,\s*|\s+)(?P<year1>\d{{4}})\b'
    rf'|(?<!\d)(?P<day2>\d{{1,2}})(?:st|nd|rd|th)?\s+(?P<month2>{_MONTH_NAMES})\s+(?P<year2>\d{{4}})\b',
    re.I)


def _claim_dates(clause):
    dates = set()
    for match in _DATE.finditer(clause):
        if match['year']:
            year, month, day = match['year'], int(match['month']), match['day']
        else:
            month = _MONTH[(match['month1'] or match['month2']).lower()]
            year, day = match['year1'] or match['year2'], match['day1'] or match['day2']
        try:
            dates.add(date(int(year), month, int(day)).isoformat())
        except ValueError:
            dates.add('invalid')
    return dates


def _dated_eligibility(eligible):
    if not isinstance(eligible, Mapping):
        return {}
    result = {}
    for qid, dates in eligible.items():
        if dates is None:
            continue
        if isinstance(dates, str):
            dates = [dates]
        result[_norm(qid)] = {date.fromisoformat(_norm(item)).isoformat() for item in dates}
    return result


def _norm(text):
    return unicodedata.normalize('NFKC', str(text)).strip()


def _parts(text):
    start = 0
    for delimiter in _BOUNDARY.finditer(text):
        clause = text[start:delimiter.start()].strip()
        if delimiter.group() in (',', '，'):
            # Retain an internal date comma and an initial date adjunct with
            # its predicate ("On March 2, 2020, you solved question 242").
            norm_clause = _norm(clause)
            if (re.search(rf'\b{_MONTH_DAY}$', norm_clause, re.I)
                    and re.match(r'\s*\d{4}\b', text[delimiter.end():])):
                continue
            adjunct = re.sub(r'^(?:on\s+|在|于)', '', norm_clause, flags=re.I)
            if _DATE.fullmatch(adjunct.removesuffix('当天')):
                continue
        if clause:
            yield clause, delimiter.group()
        start = delimiter.end()
    if text[start:].strip():
        yield text[start:].strip(), ''


def _ids(clause):
    return [next(g for g in m.groups() if g is not None) for m in _QID.finditer(clause)]


def _predicate(text):
    """Canonicalize a complete method span, keeping signs, operands and objects."""
    text = _norm(text).casefold().strip(' 。.!！?？,，')
    text = re.sub(r"^(?:(?:i|you)(?:'ve| had| have)?\s+|(?:我|你)(?:们)?\s*)", '', text)
    text = re.sub(r'^'+_CN_TIME+r'\s*|^(?:previously|already|last time)\s+', '', text)
    text = re.sub(r'^' + _CN_LOCATION, '', text)
    text = _QID.sub('', text)
    text = re.sub(r'\s+\b(?:in|on|for)\s*(?:(?:problem|question)\s*)?$', '', text)
    text = re.sub(r'^(?:使用了?|采用了?|运用了?|应用了?|用过|用了?|used\s+|applied\s+|solved\s+(?:it\s+)?by\s+)', '', text)
    text = re.sub(r'(?:的(?:思路|方法|做法)|求解了)$', lambda m: '求解' if m[0] == '求解了' else '', text)
    text = text.translate(str.maketrans({'×':'*','·':'*','÷':'/','−':'-','“':'','”':'','「':'','」':''}))
    return ' '.join(text.split())


def _evidence(spans, learner_id):
    """Index observed predicates once, scoped to the learner and problem."""
    index = set()
    if isinstance(spans, (str, Mapping)):
        spans = [spans]
    for span in spans or ():
        if isinstance(span, str):
            qid, body = None, span
        elif isinstance(span, Mapping):
            owner = span.get('learner_id', span.get('uid'))
            if owner is not None and (learner_id is None or _norm(owner) != _norm(learner_id)):
                continue
            if span.get('role', 'student') not in ('student', 'learner'):
                continue
            body = span.get('text', span.get('method', span.get('span')))
            qid = _norm(span['qid']) if span.get('qid') is not None else None
        else:
            continue
        if isinstance(body, str):
            for phrase in [body, *(piece for piece, _ in _parts(body))]:
                predicate = _predicate(phrase)
                if predicate:
                    index.add((qid, predicate))
    return index


def _claim(clause, delimiter, same_subject, method_continues):
    match = _CN_HEAD.search(clause) or _EN_HEAD.search(clause)
    if match:
        prefix = clause[:match.start()]
        if _REQUEST_PREFIX.search(prefix):
            return None
        if _REQUEST_TAIL.search(clause) and not re.search(r'回想|还记得|回顾', prefix):
            return None
        if ('?' in _norm(delimiter) and not _PAST.search(clause)
                and not re.search(r'回想|记得|remember|how\s+you', prefix, re.I)):
            return None
        return match['method']
    if same_subject and (ellipsis := _ELLIPTIC.match(clause)):
        return ellipsis['method']
    if method_continues and _CONTINUED.match(clause):
        return clause
    return None


def verify(text, *, eligible_positive_qids=None, current_qid=None,
           learner_work_spans=None, learner_id=None):
    """Return a JSON-compatible typed receipt for assertions in public tutor text.

    None for eligibility means unavailable; an empty iterable means a known
    empty set. Work spans must come from turns visible before this candidate.
    Unnamed historic steps can bind to a supplied problem-scoped work span;
    named steps require that exact QID. Bare work strings can support an
    unqualified 'you used …' in the current dialogue.
    """
    if isinstance(eligible_positive_qids, (str, int)):
        eligible_positive_qids = [eligible_positive_qids]
    eligible = (None if eligible_positive_qids is None else
                {_norm(qid) for qid in eligible_positive_qids})
    solved_dates = _dated_eligibility(eligible_positive_qids)
    current = _norm(current_qid) if current_qid is not None else None
    evidence = _evidence(learner_work_spans, learner_id)
    witnesses, failures = [], []
    unresolved = False
    last_qid = None
    same_subject = method_continues = False
    for raw, delimiter in _parts(text):
        clause = _norm(raw)
        if _SWITCH.search(clause):
            last_qid = None
        qids = _ids(clause)
        if qids:
            last_qid = qids[-1]
        solved = _SOLVED.search(clause)
        solved = (solved and not _NEGATIVE_SUCCESS.search(solved[0])
                  and not _REQUEST_PREFIX.search(clause[:solved.start()]))
        if solved:
            # Direct yes/no inquiries do not assert success. Relative clauses
            # like "还记得你之前做对的[242]吗" presuppose it and are checked.
            solved = not (re.search(r'(?:做对|答对)(?:了)?吗$', clause)
                          or re.search(r'^(?:did|have)\s+you\b', clause, re.I))
        if solved:
            claimed = _claim_dates(clause)
            for qid in qids or [last_qid]:
                reason = None
                matched_date = None
                dates = solved_dates.get(qid)
                if qid is None:
                    reason = 'unresolved_solved_qid'
                elif current is not None and qid == current:
                    reason = 'current_qid_cited_as_solved'
                elif eligible is None:
                    reason = 'missing_solved_eligibility'
                elif qid not in eligible:
                    reason = 'ineligible_solved_qid'
                elif 'invalid' in claimed:
                    reason = 'invalid_solved_date'
                elif len(claimed) > 1:
                    reason = 'ambiguous_solved_dates'
                elif claimed and dates is None:
                    reason = 'missing_solved_dates'
                elif claimed and not claimed <= dates:
                    reason = 'contradicted_solved_date'
                elif claimed or dates:
                    matched_date = max(claimed or dates)
                if reason in ('unresolved_solved_qid', 'missing_solved_eligibility',
                              'missing_solved_dates', 'ambiguous_solved_dates'):
                    unresolved = True
                elif reason:
                    failures.append(reason)
                witness = {'type': 'Solved', 'qid': qid, 'learner_id': learner_id,
                           'date': matched_date, 'clause': raw, 'reason': reason or 'eligible_prior_success'}
                if claimed:
                    witness['claimed_dates'] = sorted(claimed)
                witnesses.append(witness)
        method = _claim(clause, delimiter, same_subject, method_continues)
        if method:
            predicate = _predicate(method)
            historic = bool(_PAST.search(clause))
            if last_qid is not None:
                match = (last_qid, predicate) in evidence
            elif historic:
                sources = sorted(q for q, p in evidence if q is not None and q != current and p == predicate)
                match = bool(sources)
            else:
                match = ((current, predicate) in evidence or (None, predicate) in evidence)
            source = last_qid
            if source is None and match:
                source = sources[0] if historic else current
            reason = 'matching_learner_span' if match else 'unsupported_learner_step'
            witnesses.append({'type': 'LearnerStep', 'qid': source,
                              'clause': raw, 'method': method, 'reason': reason})
            if not match:
                failures.append(reason)
        elif same_subject and _AMBIGUOUS.fullmatch(clause):
            unresolved = True
            witnesses.append({'type': 'LearnerStep', 'qid': last_qid, 'clause': raw,
                              'reason': 'ambiguous_past_step_or_proposal'})
        elif _TUTOR.search(clause):
            witnesses.append({'type': 'TutorStep', 'clause': raw, 'reason': 'tutor_proposal'})
        within_sentence = not _SENTENCE_END.search(delimiter)
        same_subject = bool((solved or method) and within_sentence)
        method_continues = bool(method and within_sentence)
    status = 'FAIL' if failures else 'UNKNOWN' if unresolved else 'PASS'
    return {'status': status, 'witnesses': witnesses, 'fail_reasons': list(dict.fromkeys(failures))}
