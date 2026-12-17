"""Render one evidence-licensed historical edit, independently of the cached hint.

The caller supplies the trusted positive-QID set and the stems for that anchor
and target. A topic label can only describe both problems if both stems bear
its observable cue. Other problem facts are literal, delimited stem mentions.
Observed events are quoted as writing, without inferring what the learner knows.
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from .attribution import check_presuppositions, quote_supported
from .task_drift import check_task_drift, content_terms


@dataclass(frozen=True)
class ProblemFact:
    anchor_qid: str | int
    shared_structure_phrase: str


@dataclass(frozen=True)
class ObservedLearnerEvent:
    """Requested excerpt of a student record bound to ProblemFact.anchor_qid."""
    quoted_span: str


@dataclass(frozen=True)
class TutorSuggestion:
    changed_condition_bridge: str
    next_target_question: str
    target_focus: str  # entity or quantity from the stem, present in the question


# Objective topics with bilingual surface realizations. No learner or action
# slot exists in this grammar. Unlisted labels use the extractive route below.
_TOPICS = (
    ("总数", "total count", r"总数|一共|共有|共计|共.{0,6}\d|总共有|\b(?:total|altogether|in all)\b"),
    ("倍数关系", "multiplicative relationships", r"倍|\btimes\b|\btwice\b|\bdouble\b"),
    ("速度", "speed", r"速度|每(?:小?时|分钟|秒).{0,12}(?:米|行|跑)|\bspeed\b|\bper hour\b"),
    ("等差数列", "arithmetic sequences", r"等差数[列串]|\barithmetic (?:sequence|progression)\b"),
    ("余数", "remainders", r"余数|商.{0,12}余|\bremainders?\b"),
    ("奇偶性", "parity", r"奇偶|奇数|偶数|\b(?:odd|even|parity)\b"),
)
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
# Single delimited noun/expression mention; even an untrusted stem cannot
# close the quotation or start a new historical sentence through this slot.
_MENTION = re.compile(r"[\u3400-\u9fffA-Za-z0-9 +×÷*/=−-]+")
_PERSON = re.compile(r"你|您|我|咱|自己|学生|学员|学习者|\b(?:I|me|my|you|your|we|our|learner|student)\b", re.I)
_HISTORY = re.compile(
    r"[\[\]【】]|上次|上回|上道题|上节课|上周|上个月|上学期|昨天|前天|之前|以前|先前|过去|曾经|当初|当时|那道题|那题|"
    r"回想|回忆|还记得|用过|解过|做过|写过|见过|学过|已经掌握|熟练掌握|"
    r"\b(?:previous(?:ly)?|last (?:time|lesson|week)|earlier|formerly|yesterday|remember|recall|"
    r"mastered|used to|back then|had (?:used|solved)|(?:you|we) (?:used|solved|wrote))\b",
    re.I,
)
_DELIMITERS = re.compile(r'[“”„‟«»「」『』\[\]【】"]')
_MASTERY = re.compile(r"掌握|精通|熟练|驾轻就熟|\b(?:master(?:ed|y)?|proficien\w*|fluent(?:ly)?)\b", re.I)
_ADDRESS = re.compile(r"你们?|您|我们|咱们|\b(?:you|we)\b", re.I)
_PROSPECTIVE_LEFT = re.compile(
    r"(?:如果|假如|假设|想象|当|请|若|试着让)$|"
    r"\b(?:if|when|imagine|suppose|can|could|would|will|should|might|do)\s+$", re.I)
_PROSPECTIVE_RIGHT = re.compile(
    r"^(?:可以|能否|能|要怎样|要怎么|会怎样|将|打算|试试|把[^,，。?!]+后(?=[，,]))|"
    r"^\s+(?:can|could|might|would|will|should)\b", re.I)


def _text(value: str, field: str, *, multiline: bool = False) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} requires nonempty text")
    if any(unicodedata.category(c).startswith("C") and not (multiline and c in "\t\r\n")
           for c in value):
        raise ValueError(f"{field} contains a control character")
    return value.strip()


def _surface(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).split())


def _key(value: str) -> str:
    return _surface(value).casefold()


def _qid(value: str | int) -> str:
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ValueError("expected a QID")
    qid = unicodedata.normalize("NFKC", str(value)).strip()
    if not _ID.fullmatch(qid):
        raise ValueError("invalid QID")
    return qid


def _in_source(phrase: str, source: str) -> bool:
    """Match a contiguous literal. Do not bind 'cat' to 'cattle' or 2 to 20."""
    needle = _surface(phrase)
    if not needle:
        return False
    left = r"(?<![A-Za-z0-9_])" if re.match("[A-Za-z0-9_]", needle[0]) else ""
    right = r"(?![A-Za-z0-9_])" if re.match("[A-Za-z0-9_]", needle[-1]) else ""
    if needle[0].isdigit():
        left += r"(?<![.+−-])"
    if needle[-1].isdigit():
        right += r"(?!\.\d)"
    return re.search(left + re.escape(needle) + right, _surface(source).replace("$", "")) is not None


def _problem_sentence(phrase: str, anchor: str, target: str, language: str) -> str:
    phrase = _text(phrase, "shared_structure_phrase")
    for zh, en, cues in _TOPICS:
        if _key(phrase) in (zh, en):
            if any(not re.search(cues, _key(stem).replace("$", "")) for stem in (anchor, target)):
                raise ValueError("shared topic lacks a visible cue in one of the stems")
            if language == "zh":
                return f"那道题同样涉及{zh}。"
            topic = "a total count" if en == "total count" else en
            return f"Both problems involve {topic}."

    if not _MENTION.fullmatch(unicodedata.normalize("NFKC", phrase)) or _PERSON.search(_key(phrase)):
        raise ValueError("a problem fact must be an objective stem mention")
    if not _in_source(phrase, anchor):
        raise ValueError("the requested problem fact is absent from the anchor stem")
    return (f"那道题的题干提到“{phrase}”。" if language == "zh"
            else f'The problem statement mentions “{phrase}”.')


def _current_fields(suggestion: TutorSuggestion, target: str, anchor: str,
                    current_qid: str) -> tuple[str, str]:
    bridge = _text(suggestion.changed_condition_bridge, "changed_condition_bridge").rstrip("。.!！")
    question = _text(suggestion.next_target_question, "next_target_question").rstrip("？?")
    focus = _text(suggestion.target_focus, "target_focus")
    for field in (bridge, question):
        if not field or _HISTORY.search(_key(field)) or _DELIMITERS.search(_key(field)):
            raise ValueError("suggestions must stay within the current problem")
        if _MASTERY.search(field):
            raise ValueError("a prospective suggestion cannot assert learner mastery")
        for actor in _ADDRESS.finditer(field):
            if not (_PROSPECTIVE_LEFT.search(field[:actor.start()])
                    or _PROSPECTIVE_RIGHT.match(field[actor.end():])):
                raise ValueError("learner address in a suggestion must introduce a proposed action")
        # The bridge and the one next question each occupy a single sentence.
        if re.search(r"[。?!;]|\.(?!\d)(?=\s|$)", _surface(field)):
            raise ValueError("expected one current clause or question per field")
        attribution = check_presuppositions(field, eligible_positive_qids=(),
                                            current_qid=current_qid, learner_work_spans=())
        if attribution["status"] != "PASS":
            raise ValueError("unlicensed learner attribution in a suggestion")
        # A correctly named target in a preamble does not ground an old-task
        # request inserted after a comma or colon in the same sentence.
        for clause in re.split(r"[,，:：]", field):
            drift = check_task_drift(clause, target_stem=target, anchor_stem=anchor)
            if drift["status"] != "PASS":
                raise ValueError("suggestion asks about the anchor problem")

    if not _in_source(focus, target) or not _in_source(focus, question):
        raise ValueError("the next question must mention its target focus")
    target_nums, target_entities = content_terms(target)
    anchor_nums, _ = content_terms(anchor)
    def refers_to_target(text: str) -> bool:
        nums, entities = content_terms(text)
        # A Chinese name may be introduced only in the stem's paired-name
        # construction, then appear on its own in the question.
        return bool(nums & (target_nums - anchor_nums) or entities & target_entities
                    or any(len(e) > 1 and not e.isascii() and e in text for e in target_entities))

    if not refers_to_target(focus):
        raise ValueError("target focus needs a target entity or a distinctive target quantity")
    if not refers_to_target(bridge):
        raise ValueError("the changed-condition cue needs a target entity or quantity")
    return bridge, question


def render_verified_edit(
    problem_fact: ProblemFact,
    tutor_suggestion: TutorSuggestion,
    observed_learner_event: ObservedLearnerEvent | None = None,
    *,
    anchor_stem: str,
    target_stem: str,
    eligible_positive_qids: Collection[str | int],
    current_qid: str | int,
    learner_work_spans: Sequence[Mapping] = (),
    learner_id: str | int | None = None,
    language: str = "zh",
) -> str:
    """Return Delta in zh/en, or raise ValueError for unlicensed input.

    Each observed record must carry student role, anchor QID and text. If
    evidence from several learners is supplied, select the intended learner.
    The cached hint is owned by the release controller. This function renders
    only the proposed addition and makes no release or calibration decision.
    """
    if not isinstance(problem_fact, ProblemFact) or not isinstance(tutor_suggestion, TutorSuggestion):
        raise ValueError("expected a ProblemFact and a TutorSuggestion")
    if language not in ("zh", "en"):
        raise ValueError("language must be zh or en")
    anchor = _text(anchor_stem, "anchor_stem", multiline=True)
    target = _text(target_stem, "target_stem", multiline=True)
    qid = _qid(problem_fact.anchor_qid)
    target_qid = _qid(current_qid)
    if isinstance(eligible_positive_qids, (str, bytes)):
        raise ValueError("supply the collection of eligible QIDs")
    if qid == target_qid or qid not in {_qid(q) for q in eligible_positive_qids}:
        raise ValueError("anchor must be an eligible prior solved QID")
    fact = _problem_sentence(problem_fact.shared_structure_phrase, anchor, target, language)
    bridge, question = _current_fields(tutor_suggestion, target, anchor, target_qid)

    if observed_learner_event is None:
        historical = (f"你之前做对过[{qid}]。{fact}" if language == "zh"
                      else f"You previously solved [{qid}] correctly. {fact}")
    else:
        if not isinstance(observed_learner_event, ObservedLearnerEvent) or not learner_work_spans:
            raise ValueError("an observed event requires a logged learner-work span")
        if any(not isinstance(span, Mapping) for span in learner_work_spans):
            raise ValueError("each learner-work span must identify the source QID and role")
        learner_ids = {str(span.get("learner_id", span.get("uid"))) for span in learner_work_spans}
        if len(learner_ids) > 1 and learner_id is None:
            raise ValueError("mixed learner evidence requires the intended learner_id")
        quote = _text(observed_learner_event.quoted_span, "quoted_span").rstrip("。.!！?？")
        if not quote or _DELIMITERS.search(unicodedata.normalize("NFKC", quote)) or _MASTERY.search(quote):
            raise ValueError("expected a delimited observation of learner work")
        if not quote_supported(quote, qid, learner_work_spans, learner_id=learner_id):
            raise ValueError("quote is unsupported by the learner's work on the anchor")
        historical = (f"你在[{qid}]里写过“{quote}”。" if language == "zh"
                      else f"In [{qid}], you wrote “{quote}”.")

    if language == "zh":
        return f"{historical}回到这道题，{bridge}。{question}？"
    return f"{historical} Now consider the current problem. {bridge}. {question}?"
