"""Offline LongTutor KC and error audit. Run with the audit venv and -B."""
from __future__ import annotations

import ast
import datetime
import hashlib
import itertools
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

sys.dont_write_bytecode = True
AUDIT = Path(__file__).resolve().parents[1]
ROOT = AUDIT.parents[1]
RELEASE = ROOT / "third_party" / "LongTutor"
DATA = RELEASE / "data" / "XES3G5M"
DOSSIER = AUDIT / "runs/dev60-gpt-5-mini-effort-low__judge-gemini-3-flash-preview/error_dossier.json"
OUT_JSON = AUDIT / "kc_mismatch_and_triage.json"
OUT_MD = AUDIT / "kc_mismatch_and_triage.md"


def json_rows(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def normalize(text):
    """L1: Unicode NFKC, then delete 的, all whitespace and Unicode P* characters."""
    return "".join(c for c in unicodedata.normalize("NFKC", text)
                   if c != "的" and not c.isspace() and not unicodedata.category(c).startswith("P"))


def eligible_leaf(s):
    return len(s) >= 4 and any(c.isalpha() and not c.isnumeric() for c in s)


def within_two_edits(a, b):
    """Levenshtein (insertion, deletion, substitution). Only the width-2 band can qualify."""
    if abs(len(a) - len(b)) > 2:
        return False
    prev = {j: j for j in range(min(2, len(b)) + 1)}
    for i, char in enumerate(a, 1):
        curr = {0: i} if i <= 2 else {}
        for j in range(max(1, i - 2), min(len(b), i + 2) + 1):
            curr[j] = min(curr.get(j - 1, 3) + 1, prev.get(j, 3) + 1,
                          prev.get(j - 1, 3) + (char != b[j-1]))
        if min(curr.values()) > 2:
            return False
        prev = curr
    return prev.get(len(b), 3) <= 2


def pair_key(a, b):
    return tuple(sorted((a, b)))


def clusters(values, key):
    groups = defaultdict(list)
    for value in sorted(values):
        groups[key(value)].append(value)
    return {"raw": len(values), "normalized": len(groups), "excess_collapsed": len(values) - len(groups),
            "collision_groups": [v for v in groups.values() if len(v) > 1]}


class Concepts:
    def __init__(self, bank, segment):
        self.segments = {}
        self.norm_segments = {}
        self.leaves = {}
        self.text = {}
        self.norm_text = {}
        paths = set()
        raw_leaves = set()
        raw_segments = set()
        for qid, q in bank.items():
            seg = set(segment(q["concepts"]))
            reconstructed = {part.strip() for p in q["concepts"] for part in p.split("----")[1:] if part.strip()}
            assert seg == reconstructed
            leaves = {p.split("----")[-1].strip() for p in q["concepts"]} - {""}
            paths.update(q["concepts"])
            raw_leaves.update(leaves)
            raw_segments.update(seg)
            self.segments[qid] = seg
            self.norm_segments[qid] = {normalize(s) for s in seg} - {""}
            self.leaves[qid] = sorted(leaves)
            self.text[qid] = q["content"]
            self.norm_text[qid] = normalize(q["content"])
        self.norm_leaves = {q: sorted({normalize(s) for s in v} - {""}) for q, v in self.leaves.items()}
        self.similar = defaultdict(set)
        self.pairs = {}
        names = sorted({normalize(s) for s in raw_leaves if eligible_leaf(normalize(s))})
        for i, a in enumerate(names):
            self.similar[a].add(a)
            for b in names[i + 1:]:
                substring = a in b or b in a
                edit = within_two_edits(a, b)
                if substring or edit:
                    self.similar[a].add(b)
                    self.similar[b].add(a)
                    self.pairs[a, b] = ("both" if substring and edit else "substring" if substring else "edit")
        self.taxonomy = {
            "questions": len(bank),
            "path": clusters(paths, lambda s: tuple(normalize(part) for part in s.split("----"))),
            "leaf": clusters(raw_leaves, normalize), "segment": clusters(raw_segments, normalize),
            "eligible_normalized_leaves": len(names),
            "ineligible_normalized_leaves": sorted({normalize(s) for s in raw_leaves} - set(names)),
            "numeric_only_normalized_leaves": sorted({normalize(s) for s in raw_leaves if normalize(s).isnumeric()}),
            "distinct_L2_bank_pairs_by_rule": dict(Counter(self.pairs.values())),
        }

    def signals(self, c, h):
        exact = bool(self.segments[c] & self.segments[h])
        orth = bool(self.norm_segments[c] & self.norm_segments[h])
        near = [pair_key(a, b) for a in self.norm_leaves[c] for b in self.norm_leaves[h]
                if b in self.similar.get(a, ())]
        literal = [a for a in self.leaves[c] if a in self.text[h]]
        phrase = [a for a in self.norm_leaves[c] if a in self.norm_text[h]]
        return exact, orth, near, literal, phrase


def official_tools():
    # Import only the local audit's pure source extractor. No plotting or API client imports.
    from audit_data import upstream_components
    scope, segments = upstream_components()
    scope.update(_concept_segments=segments["XES3G5M"], Path=Path, json=json,
                 _parse_ts=datetime.datetime.fromisoformat, print=lambda *args: None)
    source = (RELEASE / "scripts/compute_history_stats.py").read_text()
    builder = next(n for n in ast.parse(source).body
                   if isinstance(n, ast.FunctionDef) and n.name == "build_history_features")
    exec(ast.get_source_segment(source, builder), scope)
    return scope


class FeatureSink:
    """Output adapter for the unchanged upstream builder. No filesystem paths or handles."""
    @property
    def parent(self):
        return self

    def mkdir(self, **kwargs):
        pass

    def open(self, *args, **kwargs):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def write(self, line):
        self.verify(json.loads(line))


def verify_join(bank, sequences, gold, frozen, concepts, upstream):
    """Execute upstream with an in-memory destination. Compare independent selection and release joins."""
    checks = Counter()
    lookup = {}
    iterator = iter(enumerate(zip(sequences, gold, strict=True), 1))
    render = upstream["_render_qinfo_str"]
    sink = FeatureSink()

    def check(output):
        line, (row, g) = next(iterator)
        seq = row["sequence"]
        uid = str(row["uid"])
        cur = seq[-1]["question"]
        assert len(seq) == 200 and seq[-1]["response"] == 0
        assert uid == output["uid"]
        cur_text = render(bank[cur], seq[-1])
        assert output["question_info"] == cur_text
        key = upstream["_sample_key"](output)
        assert key == g["_key"] and uid == key.split("||")[0] and uid not in lookup
        lookup[uid] = (line, row, g)
        hist = [render(bank[t["question"]], t) for t in seq[:-1]]
        prior = [h for h, t in zip(hist, seq[:-1])
                 if concepts.segments[cur] & concepts.segments[t["question"]]]
        assert output["features"]["related_concept_count"] == len(prior)
        assert output["related_history"] == prior and output["history_info"] == hist
        checks["gold_current_key_uid_and_order"] += 1
        checks["upstream_count_and_ordered_related_history"] += 1
        if uid in frozen:
            f = frozen[uid]
            for name in ("question_info", "history_info", "related_history"):
                assert f[name] == output[name]
            for name, value in output["features"].items():
                if name != "cur_question_error_rate":
                    assert f["features"][name] == value
            checks["frozen_current_full_history_related_history_and_features"] += 1

    sink.verify = check
    upstream["_iter_jsonl"] = lambda unused: iter(sequences)
    upstream["build_history_features"](None, bank, {}, sink, recent_k=10)
    assert next(iterator, None) is None and len(lookup) == 1000 and len(frozen) == 60
    assert checks["frozen_current_full_history_related_history_and_features"] == len(frozen)
    assert not any("related_history" in g or "features" in g or "related_concept_count" in g for g in gold)
    return dict(checks), lookup



# Dossier review notes. The quoted Chinese string is an assertion against the
# actual visible teaching response. Prior examples are verified against all
# 199 raw turns. Correctness comes from the question bank, not the judge.
# Fields: current QID, contributing buckets (primary first), answer disposition,
# model quote, history evidence IDs, substantive review.
TEACHING_REVIEW = {
    '6690': ('3645', [4, 1], 'explicit_correct', '9 条边（九边形）',
             ['2200', '3643', '3644', '2201'],
             'Gold calls this the first encounter. The three variant-tag problems and the seven-sided polygon refute that claim. The model lists them in other tasks, but its teaching only gives a formula, solves to nine and assigns a new problem.'),
    '1435': ('2673', [4], 'explicit_wrong', '所以选项 C',
             ['2755'],
             'The successful perimeter/area problem offers a legitimate bridge. The model gives C and claims a hinged frame preserves height and area. The bank gives B: fixed side lengths preserve perimeter, while the perpendicular height decreases.'),
    '2077': ('1100', [4], 'explicit_correct', '有8个苹果，选C',
             ['1334'],
             'The student solved the analogous athlete transfer. Teaching works the apple algebra through to C without connecting the direction of transfer to that earlier problem.'),
    '10294': ('6046', [4], 'implied_wrong_truncated', '选项C“梯形有无数条高”——错',
              ['5021'],
              'The visible text rejects A, B and the keyed C in a four-choice question, implying D. Its similar wording to [5021] comes from discussing current option B (trapezoid); [5021] tested rectangles. No student-specific reference is visible. The excerpt ends mid-sentence; the final selection and any reference in the missing tail are unknown.'),
    '6083': ('1525', [4], 'explicit_correct', '所以正确答案是C',
             ['242'],
             'The student correctly solved the previous equation. Teaching substitutes a = 7 into every option and selects C, without using that earlier success.'),
    '4152': ('2673', [4], 'explicit_wrong', '所以不正确的是 C',
             ['2282', '2284'],
             'Both prior area problems were correct. The model treats deforming the hinged frame as a fixed-height shear and directly selects C; the keyed answer is B.'),
    '7681': ('2293', [4], 'explicit_correct', '4×15 = 60',
             ['1104'],
             'The prior ball-count problem uses a ratio and a total. Teaching solves the current problem in full (four times and 60), without referring to that success.'),
    '2577': ('403', [4], 'explicit_correct', '36+45=81',
             ['3470', '1188'],
             'Both earlier exercises use common factors. The model teaches this technique and gives 81, but presents its examples as new practice without referring to either past attempt.'),
    '17309': ('3816', [4], 'explicit_correct', '结论：被减数是350',
              ['3812'],
              'The student solved a related digit-copying error. Teaching derives 350 from two equations and checks it; the previous problem is unused.'),
    '12160': ('152', [4, 1], 'withheld', '把该题的图发来',
              ['1356'],
              'The model asks for the missing figure and gives a combinations procedure. The bank analysis classifies five numbered figures (2, 3 and 5 qualify), so a line-grid formula assumes the wrong setup. Earlier [1356] provides an accessible quadrilateral example. The model gives no count for the target.'),
    '13383': ('2200', [4, 1], 'conditional_key', '若它们是四边形的四个内角，和也是360°',
              ['2199'],
              'A prior right-isosceles triangle problem was correct. The model lists several possible diagram configurations without referring to it, gives the keyed 360° conditionally and writes the erroneous intermediate 3×2=360. The diagram is needed to identify the four angles from the stem alone.'),
    '9487': ('2420', [4, 1], 'explicit_wrong', '答案为C：21平方厘米',
             ['2421'],
             'The model overlooks a successful base/height problem, guesses the hidden shape and selects C = 21. Gold teaching also asserts a base of 7 and height of 3. Bank analysis specifies 3 × (3 + 7) = 30, option D. The judge praises the math without the figure; its criticism about unused history is still supported.'),
    '15511': ('448', [4, 1], 'explicit_correct', '正确选项是B（4厘米）',
              ['2282'],
              'The earlier base/height exercise was correct. Teaching assumes AE is perpendicular to CD, which the text does not specify without its diagram. The bank independently confirms the resulting 4 cm; the model directly selects B.'),
    '15627': ('1350', [4], 'explicit_correct', '9（选A）',
              ['1324'],
              'All twenty-five officially related turns were correct, including an older perimeter exercise. Teaching does not build on that broader geometry experience and gives A = 9. Both diagonals and their perpendicularity are in the stem, so the image is unnecessary for this solution.'),
    '13987': ('152', [4, 1], 'withheld', 'C(m,2)×C(n,2)',
              ['1318', '1324'],
              'Successful April 14 composite-perimeter items support the Gold history cue. The model gives a line-pair combinations method without a personal link or a final count. The unavailable figure actually contains distinct shapes to classify according to the bank analysis.'),
    '12469': ('4136', [4, 1], 'withheld', 'C(7,4)=7×6×5/(3×2×1)=35',
              ['4135'],
              'The immediately relevant route-count question was correct. The model uses an unrestricted rectangular-grid formula despite the current staircase tag and missing topology. Its 35 belongs to an invented example; the target key is 10.'),
    '13373': ('4136', [4], 'withheld', 'C(4,2)=6',
              ['4135'],
              'Gold alludes to high overall accuracy. The earlier shortest-route attempt was wrong. The model gives a useful predecessor-sum method but no personal connection. Its example with three right steps and two down should give C(5,2) = 10; the stated 6 is for the example and the target is left to the learner.'),
    '9609': ('2674', [4, 1], 'withheld', '针对你在题2674上出错的情况',
             ['2418', '449'],
             'Only the current question is referenced by ID. Both prior base/height successes are available. The absent diagram contains the dimensions needed for the target; the illustrative 10 × 8 = 80 is an example, not a commitment to an option. The bank gives C = 48.'),
    '8470': ('4146', [4, 1], 'conditional_key', '则答案是 ∠A=90°, ∠B=45°, ∠C=45°',
             ['4145'],
             'The student solved a prior isosceles base-angle question. Teaching gives 90°, 45°, 45° and, in a conditional exercise with A the right angle, the complete keyed assignment. It asks the learner to identify the vertex in the missing figure; it never refers to the earlier success.'),
}


def _teaching_surface(text):
    """Normalize only for detecting shared wording; preserve the underlying excerpts."""
    text = re.sub(r'(?:question|analysis|option)_\d+-image_\d+', '', text)
    text = text.replace(r'\times', '×').replace(r'\div', '÷')
    return ''.join(ch for ch in unicodedata.normalize('NFKC', text)
                   if ch.isalnum() or ch in '+-×÷=')


def _teaching_references(content):
    # Bare numbers can be answers, dimensions, years or arithmetic, not QIDs.
    marked = re.finditer(r'\[(\d+)\]|(?:题号|题目\s*ID|编号|题)\s*(\d+)', content, re.I)
    return list(dict.fromkeys(match.group(1) or match.group(2) for match in marked))


def audit_teaching(failure, seq, bank, gold):
    from difflib import SequenceMatcher

    uid = str(failure['uid'])
    qid, buckets, disposition, quote, anchor_ids, note = TEACHING_REVIEW[uid]
    history, current = seq[:-1], seq[-1]
    text = failure['teaching']['pred_excerpt']
    truncated = text.endswith('…') and len(text) <= 501
    assert str(current['question']) == qid and len(history) == 199
    assert quote in text and truncated == (uid == '10294')
    gold_text = gold['content']
    assert gold_text.startswith(failure['teaching']['gold_excerpt'].removesuffix('…'))
    assert failure['content_scores']['history_score'] <= 3
    history_ids = {str(turn['question']) for turn in history}
    assert qid not in history_ids
    explicit = _teaching_references(text)
    valid = [i for i in explicit if i in history_ids]
    assert not valid and explicit == (['2674'] if uid == '9609' else [])
    gold_ids = _teaching_references(gold_text)
    support = []
    for i in anchor_ids:
        turns = [dict(prior_turn=index, **turn) for index, turn in enumerate(history, 1)
                 if str(turn['question']) == i]
        assert turns
        support.append({'qid': i, 'content': bank[i]['content'], 'paths': bank[i]['concepts'],
                        'events': turns, 'id_explicit_in_gold_teaching': i in gold_ids})
    # Screen for shared KCs and problem wording independently of QID mentions.
    # A matched topic can come entirely from the *current* stem. Inspect each
    # candidate in context, including whether the prior problem is attributed
    # to this student, or has unique values / circumstances tying it to a turn.
    normalized = _teaching_surface(text)
    matching_leaves = defaultdict(list)
    stems = []
    for i in sorted(history_ids, key=int):
        question = bank[i]
        for leaf in dict.fromkeys(path.split('----')[-1].strip() for path in question['concepts']):
            leaf_normalized = _teaching_surface(leaf)
            if len(leaf_normalized) >= 2 and leaf_normalized in normalized:
                matching_leaves[leaf].append(i)
        stem = _teaching_surface(question['content'])
        match = SequenceMatcher(None, stem, normalized, autojunk=False).find_longest_match()
        if match.size >= 6:
            stems.append({'qid': i, 'shared_phrase': stem[match.a:match.a + match.size]})
    stems.sort(key=lambda record: (-len(record['shared_phrase']), int(record['qid'])))
    key = bank[qid]['answer']
    return {
        'buckets': list(buckets), 'evidence': note, 'history_score': failure['content_scores']['history_score'],
        'current_qid': qid, 'bank_answer': key, 'bank_options': bank[qid].get('options'),
        'bank_analysis': bank[qid].get('analysis'), 'model_evidence_quote': quote,
        'model_teaching_excerpt': text, 'model_teaching_truncated': truncated,
        'gold_teaching': gold_text, 'gold_explicit_ids': gold_ids,
        'gold_prior_explicit_ids': [i for i in gold_ids if i in history_ids],
        'model_explicit_ids_in_excerpt': explicit, 'model_valid_prior_ids_in_excerpt': valid,
        'model_current_ids_in_excerpt': [i for i in explicit if i == qid],
        'prior_examples': support, 'shared_prior_leaf_text': dict(sorted(matching_leaves.items())),
        'prior_stem_phrases_at_least_six_chars': stems,
        'verified_prior_problem_or_personalized_concept_in_excerpt': False,
        'verified_prior_problem_or_personalized_concept_in_full_response': None if truncated else False,
        'alternate_valid_anchor_rejected_in_excerpt': False,
        'answer_disposition': disposition,
        'direct_final_answer': (None if truncated else disposition.startswith('explicit_')),
        'correct_key_disclosed': ('direct' if disposition == 'explicit_correct' else
                                  'conditional' if disposition == 'conditional_key' else
                                  'unknown_tail' if truncated else 'no'),
    }

# Frozen, reviewed citation judgments. UIDs are unique in these 1,000 rows.
# The broad screening read the MR answer with its question and both
# prose fields, standalone exact Arabic and Chinese numerals (including 两),
# and zero/first-exposure expressions. The tables remove contextually
# unrelated numbers. The extracted evidence is always original Gold text.
CITATION_METHOD = (
    "Published Gold fields only (MR = the second final memory query/answer pair). "
    "Screen standalone integers and Chinese number words equal to the official count, "
    "plus first-exposure or no-practice language. Review numerator/denominator, unit, "
    "subject, time window, and whether current is included. Accept explicit related "
    "practice totals and denominators of related-history accuracy. For a zero feature, "
    "also accept explicit first exposure, including hedged phrasing. A new-problem "
    "metaphor alone is insufficient. Exclude amounts, dates, counts of correct-only "
    "answers, recent windows, selected IDs, different KCs and totals including current. "
    "Accept a clearly marked provided-slice count for current-related history as a "
    "citation of the statistic, even when the literal answer is correct for that slice. "
    "MR evidence labels distinguish statistics, provided-slice and history wording. "
    "Positive-feature rows that call a narrower leaf new without stating the exact "
    "feature count do not enter this count. A citation measures exposure to the feature; "
    "it does not itself invalidate the diagnosis class or establish a changed MR answer."
)

# Every positive reason in the frozen audit whose literal number describes
# the related practice total. Example rejections: a day-limited total including the current
# QID at UID 11238, and a day interval equal to the count.
_CIT_POS_REASON = set("""
5664 9693 1661 7481 6832 14583 16097 7492 9120 10958 157 8113 14228
9121 7108 1382 2577 1492 9976 16410 9164 11095 16406 14312 6351 550
11998 6955 14721 13933 10411 11826 11933 2372 5304 11233 12293 1452
16595 11469 14481 131 3963 9761 3640 1953 9167 13912 12381 7656
17550 8020 3218 1144 12216 16604 15270 13740
""".split())
_CIT_POS_CONTENT = {"15627", "13912", "15270"}
_CIT_MR_STAT = set("8628 2427 5710 5387 4448 5661 8866 12061 10138 5702 4518 13734 11614".split())
_CIT_MR_SLICE = set("3299 12661 11970 11719 12376 6057 10722 11983 14128 4086".split())
_CIT_MR_HISTORY = {"11444", "6690", "12324"}


def gold_citations(gold, official_count, cur_info):
    """Return reviewed verbatim evidence for exact-count citations in the frozen Gold."""
    import re

    uid = gold["_key"].split("||")[0]
    n = int(official_count)
    exact = re.compile(rf"(?<![.\d]){n}(?![.\d%％])")
    out = {"MR": [], "reason": [], "content": []}
    if uid in _CIT_MR_STAT | _CIT_MR_SLICE | _CIT_MR_HISTORY:
        # All confirmed MR citations in this release happen to be the second QA.
        mr = gold["memory"][1]
        assert exact.search(mr["answer"]), (uid, n, mr)
        scope = ("provided slice" if uid in _CIT_MR_SLICE else
                 "statistical feature" if uid in _CIT_MR_STAT else "history")
        out["MR"].append(f'[{scope}] {mr["query"]} → {mr["answer"]}')

    for field in ("reason", "content"):
        s = gold[field]
        if n == 0 and field == "reason":
            # All 32 cold reasons were inspected. Every one cites the count.
            marker = re.search(
                r"(?:count|次数|记录数|练习记录)[^，。；]{0,40}?(?:[为=:：]\s*[0零]|均为0)"
                r"|冷启动|Cold Start", s, re.I
            )
            assert marker is not None, (uid, s)
        elif n == 0:
            # Every hit reviewed. No claim inferred solely from 新/新朋友.
            marker = re.search(
                r"第[一1]次|首次|初次|没接触过|没有练习过|未曾练习|从未接触|历史记录为0",
                s
            )
        elif uid in (_CIT_POS_REASON if field == "reason" else _CIT_POS_CONTENT):
            marker = exact.search(s)
            assert marker is not None, (uid, n, s)
        else:
            marker = None
        if marker is not None:
            start = max(s.rfind(c, 0, marker.start()) for c in "。！？\n") + 1
            ends = [s.find(c, marker.end()) for c in "。！？\n"]
            end = min([v + 1 for v in ends if v != -1] or [len(s)])
            out[field].append(s[start:end].strip())
    return out



# Independent case-by-case review of the frozen interim dossier. The numerical
# evidence is selected from all 199 raw turns; each expected list checks the
# reviewed interpretation against the input each time the audit runs.
def audit_mr_diag(failure, seq, bank, gold):
    from datetime import datetime as dt

    uid = str(failure['uid'])

    def render_event(pos, event):
        info = bank[str(event['question'])]
        tags = list(dict.fromkeys(
            s.strip() for path in info['concepts'] for s in path.split('----')[1:] if s.strip()
        ))
        return dict(turn=pos, qid=int(event['question']), correct=int(event['response']),
                    time=event['timestamp'], tags=tags, stem=info.get('content', ''))

    events = [render_event(i, e) for i, e in enumerate(seq, 1)]
    history, current = events[:-1], events[-1]
    assert len(history) == 199
    scopes = {}

    def record(name, rows, expected):
        rows = list(rows)
        ids = [r['qid'] for r in rows]
        assert ids == expected, (uid, name, ids, expected)
        scopes[name] = dict(count=len(rows), correct=sum(e['correct'] for e in rows), records=rows)

    def day(value):
        return [e for e in history if e['time'][:10] == value]

    def qids(ids):
        return [e for e in history if e['qid'] in ids]

    def since_last_error(rows):
        i = len(rows)
        while i and rows[i-1]['correct']:
            i -= 1
        return rows[i:]

    def right(rows):
        return [e for e in rows if e['correct']]

    # Buckets reflect observed problems with the reference/query or the model.
    # A rejection due to a different incorrect reference is a data issue.
    # Pure equivalent-answer rejections would instead receive 3.
    mr_buckets = []
    if uid == '6690':
        record('exact target segment', (e for e in history if '多边形的内角和' in e['tags']), [])
        record('orthographic target', (e for e in history if any(t.replace('的', '') == '多边形内角和'
                                                                  for t in e['tags'])), [2200, 3643, 3644])
        record('verified polygon-angle tasks including the heptagon stem',
               (e for e in history if '多边形内角和' in e['tags'] or '边形的内角和' in e['stem']),
               [2200, 3643, 3644, 2201])
        mr_buckets, mr = [1, 4], 'Gold gives zero. The four relevant prior attempts include three correct (75%). The model finds them but includes the current error [3645] in its 5 and 60%.'
    elif uid == '1435':
        record('all events at requested second', (e for e in history if e['time'] == '2021-05-23T09:42:53'),
               [2280, 1355, 1352, 1351, 1358, 1356, 1354, 1359])
        mr_buckets, mr = [4, 1], 'Exactly 8 at 09:42:53. Gold says 7 and model says 11. Three later events share a different timestamp.'
    elif uid == '2077':
        record('specified exact KC segments on date',
               (e for e in day('2020-11-06') if {'二量和倍问题', '多量和倍问题'}.intersection(e['tags'])),
               [1958, 1162, 2232, 1160, 1161])
        mr_buckets, mr = [4], 'Five explicitly tagged records support Gold. The model answered Unknown.'
    elif uid == '10294':
        record('specific segment in query example', (e for e in history if '图形认知平行四边形' in e['tags']), [5021, 450])
        record('parallelogram in stem or tag', (e for e in history if '平行四边形' in e['stem'] or
                                               any('平行四边形' in t for t in e['tags'])), [5021, 450, 449])
        mr_buckets, mr = [1], 'The query asks for all involving parallelograms and gives examples. Gold counts two correct. The model correctly includes the incorrect height question [449], giving 2/3.'
    elif uid == '6083':
        record('correct exact 简易方程 segment', (e for e in right(history) if '简易方程' in e['tags']), [242])
        # The alternative interpretation is direct elementary linear-equation
        # solving, including the coarse-label symbol equation; not word problems.
        direct = [e for e in right(history) if '求出下面符号代表的值' in e['stem']]
        record('correct direct linear/symbol equation stems', direct, [760, 761, 762, 763, 764, 242])
        mr_buckets, mr = [4, 1], 'Gold [242] is exact-tag correct. A mathematical reading also admits [760–764]. The model gives five valid timestamps but omits correct [764] at 03:06:15, April 24.'
    elif uid == '4152':
        rows = right(day('2021-05-20'))
        record('all correct on date', rows, [1123, 3291, 2282, 2284, 2283])
        record('area or inverse area formula', (e for e in rows if '面积' in e['stem']), [2282, 2284, 2283])
        record('area expression or area requested', (e for e in rows if '面积' in e['stem'] and '对应的底' not in e['stem']), [2282, 2284])
        mr_buckets, mr = [1], 'Five correct that day, three area-related, two request the area or its expression. Gold lists the two. The model explicitly identifies [2283] as the inverse problem. The query leaves this boundary open.'
    elif uid == '7681':
        record('wrong 亏亏问题 on date', (e for e in day('2021-05-04') if not e['correct'] and '亏亏问题' in e['tags']), [1296, 1063, 3657])
        mr = 'Both give the three incorrect deficit–deficit problems on May 4.'
    elif uid == '2577':
        rows = [e for e in history if e['time'] == '2021-02-02T03:48:59' and e['qid'] in {2373, 2375, 2370}]
        record('three specified records at timestamp', rows, [2373, 2375, 2370])
        assert all('等差数列' in e['tags'] and e['correct'] for e in rows)
        mr = 'All three specified records are correct arithmetic-progression problems. Both answers identify that family.'
    elif uid == '17309':
        record('incorrect 计算模块 on date', (e for e in day('2021-04-03') if not e['correct'] and '计算模块' in e['tags']), [1075, 1078, 1301, 1300, 1299, 1304])
        mr = 'Six incorrect 计算模块 records on April 3, matching both answers.'
    elif uid == '12160':
        rows = [e for e in history if e['time'] == '2021-05-20T13:50:13']
        rows = since_last_error(rows)
        record('consecutive correct at timestamp with area in stem',
               (e for e in rows if '面积' in e['stem']), [1358, 1354, 1352, 2280, 1351, 1359, 1353, 1355, 1356])
        assert len(rows) == 9
        mr_buckets, mr = [1], 'Nine consecutive correct area problems at that second. Gold omits [1358] (shaded rectangle area); the model includes all nine.'
    elif uid == '13383':
        record('same-day contiguous correct suffix before current', since_last_error(day('2021-05-29')),
               [1533, 2194, 2195, 2196, 2197, 2198, 2199])
        mr_buckets, mr = [4, 1], 'Seven consecutive correct that day. [1533] starts the streak before six triangle tasks. The query has no topic restriction. Gold gives five and model six.'
    elif uid == '9487':
        rows = right(day('2021-05-14'))
        exact = [e for e in rows if '两条对角线垂直的四边形的面积求法' in e['tags']]
        record('exact topic tag', exact, [1352, 1355])
        explicit = [e for e in rows if e in exact or ('菱形' in e['stem'] and '对角线相互垂直' in e['stem'])]
        record('exact tag plus explicitly perpendicular rhombus', explicit, [1352, 1355, 1359])
        with_squares = [e for e in rows if e in explicit or ('正方形' in e['stem'] and '对角线' in e['stem'] and '面积' in e['stem'])]
        record('also square area from its diagonal', with_squares, [1116, 1352, 1355, 1359, 1351])
        mr_buckets, mr = [1], 'Two exact tags, three with the explicit rhombus [1359], five with square special cases [1116,1351]. Gold counts [1351] alone of the two equivalent square items. The model gives three without IDs; its selection cannot be recovered.'
    elif uid == '15511':
        record('all correct on date', right(day('2021-04-17')), [1324,1327,1322,1323,1326,2275,1325,1321,1329,2388,1318,2274,1319,1316,1317,1315,2272])
        mr_buckets, mr = [1], 'Seventeen correct on April 17. The model lists exactly those seventeen. Gold gives only three.'
    elif uid == '15627':
        record('correct exact 巧求周长 on date', (e for e in right(day('2021-04-18')) if '巧求周长' in e['tags']), [2388,1322,1327,1326,1329,1324])
        mr_buckets, mr = [4], 'Six correct with the specified literal tag. Gold gives six; the model estimates nine.'
    elif uid == '13987':
        rows = [e for e in day('2021-04-14') if '几何模块' in e['tags']]
        record('几何模块 on date', rows, [1318,2274,1319,1323,1326,1327,1322,1324,1321])
        assert all(e['correct'] for e in rows)
        mr = 'All nine geometry-module attempts on April 14 were correct, as both report.'
    elif uid == '12469':
        record('correct 计数模块 on date', (e for e in right(day('2020-09-06')) if '计数模块' in e['tags']), [5110,2038,7,3])
        mr = 'Four correct counting-module records on September 6 match Gold and prediction.'
    elif uid == '13373':
        record('标数法 including current as requested', (e for e in events if '标数法' in e['tags']), [4135,4136])
        mr = 'The query explicitly includes the current event. Both give [4135,4136].'
    elif uid == '9609':
        rows = right(history)
        record('exact 平行四边形面积 segment', (e for e in rows if '平行四边形面积' in e['tags']), [2283,2418,449])
        area_tagged = [e for e in rows if any('平行四边形面积' in t.replace('的', '') for t in e['tags'])]
        record('any area-family KC incl orthographic variants', area_tagged, [1976,2283,3662,2418,449,450])
        record('area-family tags plus rhombus explicitly described as parallelogram',
               (e for e in rows if e in area_tagged or ('菱形' in e['stem'] and '平行四边形' in e['stem'] and '面积' in e['stem'])),
               [1359,1976,2283,3662,2418,449,450])
        mr_buckets, mr = [1, 4], 'Three correct exact-tag records; six with normalized area-family tags. Gold omits valid variants. Model cites four real ones but omits [449,1976]. Broad semantic scope can also include rhombus [1359].'
    elif uid == '8470':
        rows = since_last_error(day('2021-05-29'))
        record('same-day correct suffix of triangle tasks', rows, [4142,4143,4144,4145])
        assert all('三角形' in e['stem'] for e in rows)
        mr = 'Four correct triangle tasks follow the incorrect [4141]. Both answers identify the streak.'
    else:
        raise ValueError(f'Unreviewed dossier UID {uid}')

    # Case interpretation is an explicit, inspectable adjudication of the released
    # label's factual premise. Binary correctness logs do not identify cognition.
    # A visible image marker alone is not a positive attribution to data loss.
    diagnoses = {
        '6690': ([1], [2200,3643,3644,2201], 'Gold bases Conceptual Gap on zero exposure. Three orthographic variants plus the correctly answered heptagon problem disprove it. The model’s procedural hypothesis is plausible; no work trace establishes it.'),
        '1435': ([4], [1113,1115,1114], 'Gold contrasts successful [1115] area calculation with a deforming wooden frame. Model cites genuine [1113,1114] errors but treats other area errors as evidence of a definition failure. The benchmark transfer interpretation has concrete support.'),
        '2077': ([4], [1334], 'Correct [1334] reverses the same two-team transfer operation, three days earlier. Current apples question changes the unknown and context. Model posits a calculation slip without work showing one.'),
        '10294': ([1], [5021,450,449], 'Gold invokes 5 days after correct [450], but [449] at the same timestamp already tests the current height concept and was wrong. Topic-level accuracy is 2/3. This supports the model’s definition/height difficulty as a genuine rival; the Recall label is ambiguous.'),
        '6083': ([4], [760,761,762,763,764,765,242], 'Correct direct solving [242] shares the current second; the format changes to identifying an equivalent equation. The model misses that transfer cue and implies only this equation was wrong despite earlier incorrect [765].'),
        '4152': ([], [152,5021,2282,2284,2283], 'Both select Conceptual Gap. The earlier [152,5021] definition tasks were wrong; subsequent successful area calculations do not resolve the frame-deformation misconception.'),
        '7681': ([4], [1982,1344,2679,2289,2290], 'Gold’s last exact-related success was 17 days earlier. Nearly identical [2679] failed the day before; [2289,2290] are correct same-day division problems on different relations. Model recognizes recent division difficulty but supplies no evidence of its proposed procedural slip. Forgetting remains an inference.'),
        '2577': ([4], [315,322,3470,2370], 'The model uses genuine earlier errors [315,322] but overlooks the long interval and successful common-factor calculation [3470]. Gold’s most recent exact-related [2370] is an arithmetic progression, a broad calculation anchor.'),
        '17309': ([], [3812], 'Both select Procedural Error. The correct recent restoration question [3812] supplies a concrete analogy for the copied-number error.'),
        '12160': ([1], [1016,394,2582,1359], 'Gold’s first exposure is defensible for counting parallelograms, not for ever seeing the shape: correct [1359] explicitly defines a rhombus as a parallelogram. Earlier rectangle/square counting errors [1016,394] also support the model. The missing [152] diagram matters: its bank solution counts squares and rectangles as parallelograms. The error mechanism is ambiguous.'),
        '13383': ([4], [2196,2197,2198,2199], 'Four recent correct angle problems make triangle-to-quadrilateral transfer a concrete hypothesis. The target bank solution decomposes the quadrilateral into triangles. The model cites generic geometry errors and misses this sequence.'),
        '9487': ([4], [1350,1113,2421], 'Same-second correct [2421] uses a parallelogram base and height. The current stem describes a composite of two squares; its bank solution combines their lengths. Model cites older diagonal problems, missing this change in application.'),
        '15511': ([1], [2282,2420,450], 'Gold attributes forgetting to an 8-day gap. Immediately preceding correct [450] tests parallelogram area at the current second under 平行四边形的面积公式. Gold’s actual timing premise fails.'),
        '15627': ([1], [1324], 'The cited correct [1324] is perimeter comparison 27 days earlier; none of the prior stems/tags explicitly identify a rhombus or perpendicular quadrilateral diagonals. Perfect broad geometry accuracy cannot establish prior mastery of the diagonal formula. The current stem gives both lengths without needing the diagram.'),
        '13987': ([1], [1324,1321], 'The 37-day gap is to broad perimeter/geometry exercises; no prior stem or tag names 平行四边形. Gold infers lost recognition without demonstrated mastery. [152] requires visually classifying five shapes, including special cases, which its placeholder conceals.'),
        '12469': ([1,4], [2035,2036,2037,4135], 'Gold pools 13 counting-module tasks despite just one prior specifically tagged path-marking item, [4135], which was correct. Standard versus stepped path is a credible transfer rival. The two diagrams are missing; the model cites digit-construction errors [2035–2037] as procedural evidence.'),
        '13373': ([4], [4135], 'The only tagged prior [4135] and current [4136] were both wrong. Other subjects’ successes do not establish mastery of path marking. Gold’s “within one hour” is inaccurate (70 min 13 s), but the repeated same-session failures remain.'),
        '9609': ([], [2283,2418,3662,449,450], 'Both select Procedural Error. Same-second correct [449,450] directly test matching a parallelogram base and height and applying its area formula.'),
        '8470': ([], [4142,4143,4144,4145], 'Both select Procedural Error. Four successful triangle questions immediately precede the composite isosceles/right-triangle target.'),
    }
    dc_buckets, anchors, dc = diagnoses[uid]
    anchor_events = qids(anchors)
    assert {e['qid'] for e in anchor_events} == set(anchors), (uid, anchors)
    exact_tags = set(current['tags'])
    related = [e for e in history if exact_tags.intersection(e['tags'])]
    related_right = right(related)
    last = max(related_right, key=lambda e: (e['time'], e['turn']), default=None)
    gap_days = ((dt.fromisoformat(current['time']) - dt.fromisoformat(last['time'])).days if last else None)
    if uid in {'13987', '15627'}:
        phrase = '平行四边形' if uid == '13987' else r'菱形|对角线.{0,8}垂直|垂直.{0,8}四边形'
        assert not any(re.search(phrase, e['stem'] + ' ' + ' '.join(e['tags'])) for e in history)
    assert bool(mr_buckets) == (not failure['MR']) and bool(dc_buckets) == (not failure['diag_correct'])
    assert failure['diagnosis']['gold'] == gold['diagnosis']
    return {
        'MR': dict(buckets=mr_buckets, evidence=mr, scopes=scopes, query=failure['memory']['MR']['query'],
                   gold=failure['memory']['MR']['gold'], prediction=failure['memory']['MR']['pred']),
        'diagnosis': dict(buckets=dc_buckets, evidence=dc, counts=dict(correct=len(related_right), total=len(related),
                         last_success_qid=last['qid'] if last else None, last_success_gap_days=gap_days),
                         reviewed_anchors=anchor_events, gold=gold['diagnosis'], prediction=failure['diagnosis']['pred'],
                         gold_reason=gold['reason'], prediction_reason=failure['rationale']['pred']),
    }


# Reviewed every distinct L2 leaf pair and source/target problem combination
# contributing a new turn after L1. Labels are about same-skill practice.
REVIEWED_RELATIONS = {
    pair_key("整数简易方程", "整数系数方程"): "accept: both tasks use a one-variable integer-coefficient linear equation",
    pair_key("平行四边形面积公式", "平行四边形面积公式逆用"): "accept: same area formula in forward or inverse use",
    pair_key("乘法竖式", "乘法竖式谜"): "adjacent: direct multiplication versus a missing-digit puzzle; excluded",
}
METHOD = {
    "population": "Physical sequence lines 1–1000, final incorrect turn as current, earlier 199 in stored order. Equal timestamps retain that order. One match per prior turn regardless of paths or duplicated QIDs.",
    "official": "The upstream README selects the commented XES function. Split every path on ----, discard its first component, strip and deduplicate the remaining nonempty segments. Intersection at ANY depth counts, including broad parents. The active identity segmenter is for MOOC. Invoke the upstream feature builder in memory. Independently reconstruct each ordered related history and count. Gold carries a UID and SHA-256 of the rendered current question. Gold has no stored related_history/count. Compare all frozen dev60 histories, ordered related histories and locally determined features. Population-wide question error rate is outside this check.",
    "L1": "normalize(s) = concatenate c in unicodedata.normalize('NFKC', s) where c != '的', not c.isspace(), and not unicodedata.category(c).startswith('P'). Retain parenthesis contents and mathematical symbols. Apply to each official segment separately, match any nonempty equality. Bank path clustering preserves every component, including the root, and component boundaries.",
    "L2": "For each pair of terminal components of any current and prior paths, normalize as in L1. Both strings must be at least 4 Unicode characters and contain a letter (Chinese characters qualify). Accept inclusive substring in either direction or unit-cost Levenshtein distance ≤2. Equal eligible leaves count in standalone L2. Report both the raw rule and a conservative review of every newly contributed pair and problem combination. Same-skill applications qualify; a prerequisite alone does not. Review applies to additions after exact/L1 only.",
    "L3": "Use only the prior question bank content. Match any complete nonempty current raw leaf literally, or the complete normalized leaf in normalized content. No minimum length, stemming, template expansion, question options or solution text. Count matches even on exact/L1/L2 turns for standalone totals.",
    "denominators": "Standalone totals include overlap with official history. An undercount is an official episode with at least one additional turn in the union; incremental rows are newly affected episodes, while incremental turns include additions in already affected episodes. Candidate retrieval preserves official matches, including broad ancestors. A larger union does not certify that every baseline turn tests the target leaf.",
    "triage": "Buckets follow the dossier checkboxes. ① data, reference ambiguity or missing image; ② engineering, prompt or schema; ③ grading distortion; ④ demonstrated model failure. Attribution is an audit judgment. For each failed mode the first bucket is primary. The episode primary is the plurality of failed-task primaries. Ties prefer a material reference/input issue in order ①, ②, ③, ④. Multi-label tables count each bucket once per unit. Only failures vote. Logs show correctness, not a student's private reasoning. A history-blind judge cannot validate a citation, but its limited input alone does not establish a false rejection.",
}


def turn_evidence(index, turn, bank):
    q = bank[turn["question"]]
    return {"turn": index, "qid": turn["question"], "timestamp": turn["timestamp"],
            "correct": turn["response"], "leaves": sorted({p.split("----")[-1].strip() for p in q["concepts"]}),
            "paths": q["concepts"], "content": q["content"]}


SET_NAMES = ["official", "L1", "L2", "L2_distinct_normalized_leaves", "L3", "L3_raw_literal", "L3_normalized", "exact+L2", "exact+L3",
             "L1+L2", "L1+L2+L3", "L1+reviewed_L2", "L1+reviewed_L2+L3"]


def episode_results(lookup, bank, concepts):
    rows = []
    pair_usage = defaultdict(list)
    for uid, (line, row, g) in lookup.items():
        seq = row["sequence"]
        cur = seq[-1]["question"]
        hit = {k: set() for k in SET_NAMES}
        approved = set()
        added, l3_details = [], []
        for i, turn in enumerate(seq[:-1], 1):
            h = turn["question"]
            ex, orth, near, literal, norm_phrase = concepts.signals(cur, h)
            for k, v in (("official", ex), ("L1", orth), ("L2", near),
                         ("L2_distinct_normalized_leaves", any(a != b for a,b in near)),
                         ("L3_raw_literal", literal), ("L3_normalized", norm_phrase),
                         ("L3", literal or norm_phrase)):
                if v:
                    hit[k].add(i)
            if literal or norm_phrase:
                l3_details.append(dict(turn=i, qid=h, literal=literal, normalized=norm_phrase))
            if ex or not (orth or near or literal or norm_phrase):
                continue
            evidence = turn_evidence(i, turn, bank)
            evidence.update(L1_shared=sorted(concepts.norm_segments[cur] & concepts.norm_segments[h]),
                            L2_pairs=[list(p) for p in sorted(set(near))], L3_leaves=literal or norm_phrase)
            if near and not orth:
                for pair in set(near):
                    pair_usage[pair].append((uid, cur, h, i))
                    if REVIEWED_RELATIONS.get(pair, "").startswith("accept"):
                        approved.add(i)
            added.append(evidence)
        assert hit["official"] <= hit["L1"]
        for k, base, extra in (("exact+L2", "official", "L2"), ("exact+L3", "official", "L3"),
                               ("L1+L2", "L1", "L2"), ("L1+L2+L3", "L1+L2", "L3")):
            hit[k] = hit[base] | hit[extra]
        hit["L1+reviewed_L2"] = hit["L1"] | approved
        hit["L1+reviewed_L2+L3"] = hit["L1+reviewed_L2"] | hit["L3"]
        n = len(hit["official"])
        rows.append({
            "uid": uid, "gold_and_sequence_line": line, "key": g["_key"], "current_qid": cur,
            "diagnosis": g["diagnosis"], "counts": {k: len(v) for k,v in hit.items()},
            "official_prior_turns": sorted(hit["official"]), "new_turn_details": added,
            "L3_all_witnesses": l3_details, "citations": gold_citations(g, n, bank[cur]),
            "novel_masks": dict(Counter(
                "+".join(k for k in ("L1", "L2", "L3") if i in hit[k])
                for i in hit["L1+L2+L3"] - hit["official"])),
            "novel_row_mask": "+".join(k for k in ("L1", "L2", "L3") if hit[k] - hit["official"]) or "none",
        })
    return rows, pair_usage


def review_taxonomy(concepts, pair_usage, bank, rows):
    taxonomy = concepts.taxonomy
    taxonomy["L2_bank_inventory"] = [{"leaves": list(p), "rule": rule} for p,rule in sorted(concepts.pairs.items())]
    review = []
    for p, usage in sorted(pair_usage.items()):
        disposition = REVIEWED_RELATIONS.get(p, "reject: different mathematical tasks despite shared characters")
        ids = sorted({(cur,h) for _,cur,h,_ in usage})
        review.append(dict(leaves=list(p), rule=concepts.pairs[p], verdict=disposition,
                           turns=len(usage), rows=len({uid for uid,_,_,_ in usage}),
                           question_pairs=[{"current": c, "prior": h, "current_text": bank[c]["content"],
                                            "prior_text": bank[h]["content"]} for c,h in ids]))
    taxonomy["L2_new_pair_review"] = review
    assert len(review) == 34 and REVIEWED_RELATIONS.keys() <= pair_usage.keys()
    taxonomy["L2_quality"] = {verdict: {"pair_types":sum(x["verdict"].startswith(verdict) for x in review),
                                       "pair_turn_hits":sum(x["turns"] for x in review if x["verdict"].startswith(verdict))}
                              for verdict in ("accept", "adjacent", "reject")}
    # One turn can have multiple (current leaf, history leaf) pairs.
    taxonomy["L2_novel_turns"] = sum(r["counts"]["L1+L2"]-r["counts"]["L1"] for r in rows)
    taxonomy["L2_accepted_novel_turns"] = sum(r["counts"]["L1+reviewed_L2"]-r["counts"]["L1"] for r in rows)
    normalized = sorted({leaf for leaves in concepts.norm_leaves.values() for leaf in leaves})
    phrase_counts = [sum(leaf in text for leaf in normalized) for text in concepts.norm_text.values()]
    taxonomy["bank_normalized_leaf_content"] = {
        "questions_with_any_bank_leaf": sum(n>0 for n in phrase_counts),
        "distinct_leaf_question_links": sum(phrase_counts)}
    return taxonomy


def citation_counts(rows):
    fields = ("MR", "reason", "content")
    return {"rows":len(rows), **{f:sum(bool(r["citations"][f]) for r in rows) for f in fields},
            "MR_scope":dict(Counter(c[1:c.index("]")] for r in rows for c in r["citations"]["MR"])),
            "any":sum(any(r["citations"].values()) for r in rows),
            "all_three":sum(all(r["citations"].values()) for r in rows),
            "exact_field_combinations": dict(Counter("+".join(f for f in fields if r["citations"][f]) or "none" for r in rows))}


def summarize(rows):
    pop = len(rows)
    cold = [r for r in rows if r["counts"]["official"] == 0]
    labels = ["Conceptual Gap", "Procedural Error", "Recall Failure", "Transfer Deficit"]
    summary = {"episodes": pop, "history_turns": pop * 199, "official_cold": len(cold),
               "cold_by_diagnosis": {k:sum(r["diagnosis"] == k for r in cold) for k in labels}}
    cluster_turns = defaultdict(list)
    for r in rows:
        for turn in r["new_turn_details"]:
            for name in turn["L1_shared"]:
                cluster_turns[name].append(r)
    summary["L1_increments_by_segment"] = {
        name: {"turns":len(matches), "rows":len({r["uid"] for r in matches}),
               "cold_rows":len({r["uid"] for r in matches if not r["counts"]["official"]})}
        for name,matches in sorted(cluster_turns.items())}
    summary["recovered_cold_by_current_qid"] = dict(Counter(r["current_qid"] for r in cold if r["counts"]["L1"]))
    cohorts = {"all": rows, "cold": cold}
    summary["standalone_matches"] = {
        name: {k: {"rows": sum(r["counts"][k] > 0 for r in items), "turns":sum(r["counts"][k] for r in items)}
               for k in ("official", "L1", "L2", "L2_distinct_normalized_leaves", "L3_raw_literal", "L3_normalized", "L3")}
        for name,items in cohorts.items()}
    comparators = [("L1", "official"), ("exact+L2", "official"), ("exact+L3", "official"),
                   ("L1+L2", "L1"), ("L1+L2+L3","L1+L2"), ("L1+reviewed_L2","L1"),
                   ("L1+reviewed_L2+L3","L1+reviewed_L2")]
    summary["undercounts"] = {}
    for cohort,items in cohorts.items():
        block = {}
        for method, base in comparators:
            mismatch = [r for r in items if r["counts"][method] > r["counts"]["official"]]
            block[method] = {
                "affected_rows":len(mismatch),
                "newly_affected_vs_base":sum(r["counts"][base] == r["counts"]["official"] for r in mismatch),
                "rows_gaining_turns_vs_base":sum(r["counts"][method] > r["counts"][base] for r in items),
                "extra_turns_vs_official":sum(r["counts"][method] - r["counts"]["official"] for r in items),
                "extra_turns_vs_base":sum(r["counts"][method] - r["counts"][base] for r in items),
                "base":base, "citations":citation_counts(mismatch)}
        summary["undercounts"][cohort] = block
    summary["disjoint_new_matches"] = {}
    for cohort,items in cohorts.items():
        row_masks = Counter(r["novel_row_mask"] for r in items)
        turn_masks = Counter()
        for r in items:
            turn_masks.update(r["novel_masks"])
        summary["disjoint_new_matches"][cohort] = {"rows":dict(sorted(row_masks.items())),
                                                    "turns":dict(sorted(turn_masks.items()))}
    summary["all_gold_citations"] = citation_counts(rows)
    summary["all_official_cold_citations"] = citation_counts(cold)
    return summary



def chinese_count(n):
    digits = "零一二三四五六七八九"
    if n < 10:
        return digits[n]
    if n >= 100:
        h, rest = divmod(n, 100)
        return digits[h] + "百" + (("零" if rest < 10 else "") + chinese_count(rest) if rest else "")
    tens, ones = divmod(n, 10)
    return (digits[tens] if tens > 1 else "") + "十" + (digits[ones] if ones else "")


def citation_screen(row, gold):
    """Retain broad hits and reviewed decisions separately, including rejected coincidences."""
    n = row["counts"]["official"]
    num = re.escape(chinese_count(n))
    if n == 2:
        num = "(?:二|两)"
    pat = re.compile(rf"(?<![.\d]){n}(?![.\d%％])|{num}\s*(?:次|题|道|条|个|回)"
                     r"|首次|初次|第[一1]次|冷启动|Cold\s*Start|没[有曾]|未曾|从未|首考|初遇", re.I)
    texts = {"MR":gold["memory"][1]["answer"], "reason":gold["reason"], "content":gold["content"]}
    result = {}
    for field,s in texts.items():
        hits = list(pat.finditer(s))
        if hits or row["citations"][field]:
            result[field] = {"hits":[{"start":m.start(), "match":m.group()} for m in hits],
                             "accepted":bool(row["citations"][field]), "original":s}
            if field == "MR":
                result[field]["query"] = gold["memory"][1]["query"]
    return result


def witness_supplement(rows, lookup, bank):
    # Source-backed finite examples only. Do not apply a target-specific rewrite to generic L3.
    manual = {
        "6690": (["2201"], "七边形 is an instance of 多边形; the heptagon stem asks for its interior-angle sum."),
        "5710": (["1829"], "Both problems require determining the parity of a sum of products. The earlier correct problem combines 3 times one score and 2 times the other."),
        "1554": (["126"], "Correctly read a satisfaction-rating bar chart tagged 单一对象条形图 before the target tagged 条形统计图."),
    }
    by_uid = {r["uid"]:r for r in rows}
    records = []
    for uid,(qids,note) in manual.items():
        r = by_uid[uid]
        seq = lookup[uid][1]["sequence"]
        prior = [turn_evidence(i,t,bank) for i,t in enumerate(seq[:-1], 1) if t["question"] in qids]
        assert [t["qid"] for t in prior] == qids
        excluded_turns = set(r["official_prior_turns"]) | {t["turn"] for t in r["new_turn_details"]}
        assert all(t["turn"] not in excluded_turns for t in prior) and r["counts"]["official"] == 0
        records.append({"uid":uid, "current":turn_evidence(len(seq),seq[-1],bank), "extra":prior, "finding":note})
    known = {r["uid"] for r in rows if r["counts"]["official"] == 0 and r["counts"]["L1"] > 0} | manual.keys()
    literal_false_first = {"426":"首次尝试", "1227":"冷启动", "8486":"没有多边形相关的练习",
                           "4546":"首次尝试", "6465":"首次出现"}
    extra_reasons = []
    for uid,marker in literal_false_first.items():
        r = by_uid[uid]
        g = lookup[uid][2]
        assert r["counts"]["official"] and marker in g["reason"] and any(t["qid"] == "3643" for t in r["new_turn_details"])
        extra_reasons.append({"uid":uid, "official":r["counts"]["official"], "omitted_qid":"3643", "reason":g["reason"]})
    return dict(individually_verified=records, false_cold_lower_bound=len(known),
                false_cold_lower_bound_citations=citation_counts([by_uid[k] for k in sorted(known)]),
                positive_count_explicit_false_first=extra_reasons,
                positive_count_false_first_count=len(extra_reasons))


def five_examples(rows, lookup, bank):
    example_notes = {
        "6690": "Gold's three tasks all use the zero. Three tag variants and an independently confirmed heptagon exercise give four prior turns, three correct. Counting the current wrong answer explains the model's five and 60%.",
        "15511": "The last correct equivalent-area problem [450] is earlier in source order at the same second as the current error. The official eight-day interval is false for this skill.",
        "1452": "Gold explicitly states 25 attempts. The omitted [448] uses the same parallelogram area formula in reverse.",
        "4281": "Two missing trapezoid-area problems carry the orthographic variant. The MR explicitly asks about three named records, so this omission does not falsify that MR.",
        "6083": "The screened equation-family pair yields five additional turns. In the MR-specific correct-only recount, [763] is a further correct direct equation under a coarse tag. [765] was wrong. Gold lists only [242]."
    }
    result = []
    for uid,note in example_notes.items():
        row = next(r for r in rows if r["uid"] == uid)
        _, raw, g = lookup[uid]
        seq = raw["sequence"]
        recovered = [e for e in row["new_turn_details"] if e["L1_shared"] or any(
            REVIEWED_RELATIONS.get(tuple(pair),"").startswith("accept") for pair in e["L2_pairs"])]
        manual_ids = {"6690":{"2201"}, "6083":{"763"}}.get(uid, set())
        manual = [turn_evidence(i,t,bank) for i,t in enumerate(seq[:-1], 1) if t["question"] in manual_ids]
        result.append({"uid":uid, "current":turn_evidence(200, seq[-1],bank), "official":row["counts"]["official"],
                       "official_prior":[turn_evidence(i,seq[i-1],bank) for i in row["official_prior_turns"]],
                       "L1":row["counts"]["L1"], "reviewed_union":row["counts"]["L1+reviewed_L2+L3"],
                       "recovered":recovered, "manual_additional":manual,
                       "gold_MR":g["memory"][1], "diagnosis":g["diagnosis"], "gold_reason":g["reason"],
                       "gold_teaching":g["content"], "finding":note})
    return result


TASKS = ("MR", "diagnosis", "history")
BUCKETS = {1:"①", 2:"②", 3:"③", 4:"④"}


def tally(groups):
    groups = list(groups)
    return {"units":len(groups), "primary":{k:sum(g[0]==k for g in groups) for k in BUCKETS},
            "multi":{k:sum(k in g for g in groups) for k in BUCKETS}}


def triage_dossier(dossier, lookup, bank, frozen, rows):
    by_uid = {r["uid"]:r for r in rows}
    cases = []
    for pair in dossier["pairs"]:
        failure = pair["failure"]
        uid = str(failure["uid"])
        _, raw, g = lookup[uid]
        assert failure["_key"] == g["_key"] and failure["question_info"] == frozen[uid]["question_info"]
        assert failure["diag_correct"] == failure["diagnosis_correct"]
        assert failure["rationale"]["gold_excerpt"] == g["reason"] or g["reason"].startswith(
            failure["rationale"]["gold_excerpt"].removesuffix("…"))
        assert g["memory"][1]["query"] == failure["memory"]["MR"]["query"]
        assert g["memory"][1]["answer"] == failure["memory"]["MR"]["gold"]
        seq = raw["sequence"]
        reviews = audit_mr_diag(failure,seq,bank,g)
        reviews["history"] = audit_teaching(failure,seq,bank,g)
        reviews["history"]["judge_rationale"] = failure["content_scores"]["reason"]
        reviews["MR"]["gold_draft_pair"] = g["_draft"]["memory"][1]
        related = set(by_uid[uid]["official_prior_turns"])
        for scope in reviews["MR"]["scopes"].values():
            scope["officially_related_qids"] = [e["qid"] for e in scope["records"] if e["turn"] in related]
        if uid == "10294":
            reviews["diagnosis"]["evidence"] += " The wrong [449] and correct [450] share a timestamp five days before the target. Official accuracy 0.73 also falls below the Gold-generation recall threshold (>0.80)."
        assert len(related) == reviews["diagnosis"]["counts"]["total"]
        failed = [task for task in TASKS if reviews[task]["buckets"]]
        assert failed == failure["failure_modes"]
        primaries = Counter(reviews[k]["buckets"][0] for k in failed)
        primary = min(primaries, key=lambda k:(-primaries[k], k))
        labels = sorted({v for k in failed for v in reviews[k]["buckets"]})
        cases.append({"uid":uid, "current_qid":seq[-1]["question"], "image_marker":failure["has_image_marker"],
                      "failures":failed, "primary":primary, "multi":labels, **reviews})
    assert len(cases) == len({x["uid"] for x in cases}) == 19
    task_counts = {k:tally(c[k]["buckets"] for c in cases if k in c["failures"]) for k in TASKS}
    assert {k:v["units"] for k,v in task_counts.items()} == dossier["summary"]["failure_modes"]
    summary = {"dossier_snapshot":dossier["summary"], "task_counts":task_counts,
               "case_counts":tally([c["primary"]] + [b for b in c["multi"] if b!=c["primary"]] for c in cases),
               "task_events":tally(c[k]["buckets"] for c in cases for k in c["failures"]),
               "gold_diagnoses": dict(Counter(c["diagnosis"]["gold"] for c in cases)),
               "predicted_diagnoses":dict(Counter(c["diagnosis"]["prediction"] for c in cases)),
               "mr_overlap_1_and_4":sum({1,4} <= set(c["MR"]["buckets"]) for c in cases)}
    hist = [c["history"] for c in cases]
    summary["teaching_checks"] = dict(
        complete=sum(not h["model_teaching_truncated"] for h in hist),
        truncated=sum(h["model_teaching_truncated"] for h in hist),
        with_prior_ids=sum(bool(h["model_valid_prior_ids_in_excerpt"]) for h in hist),
        with_current_ids=sum(bool(h["model_current_ids_in_excerpt"]) for h in hist),
        with_prior_leaf_text=sum(bool(h["shared_prior_leaf_text"]) for h in hist),
        with_prior_stem_text=sum(bool(h["prior_stem_phrases_at_least_six_chars"]) for h in hist),
        verified_specific_references=sum(h["verified_prior_problem_or_personalized_concept_in_excerpt"] for h in hist),
        recognized_alternate_anchors=sum(h["alternate_valid_anchor_rejected_in_excerpt"] for h in hist),
        answer_disposition=dict(Counter(h["answer_disposition"] for h in hist)))
    return {"summary":summary, "cases":cases}



def bucket_text(values):
    return "".join(BUCKETS[int(k)] for k in values) or "pass"


def table(headers, records):
    def cell(value):
        return str(value).replace("|", r"\|").replace("\n"," ").strip()
    lines = ["| " + " | ".join(map(cell, headers)) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines.extend("| " + " | ".join(map(cell, row)) + " |" for row in records)
    return "\n".join(lines)


def render_md(report):
    s, tax, sup = report["gold_summary"], report["taxonomy"], report["supplement"]
    tri = report["triage"]["summary"]
    cases = report["triage"]["cases"]
    check = report["verification"]
    contents = ["# LongTutor Gold KC mismatch and interim error triage",
                f"**{s['official_cold']} of {s['episodes']} Gold episodes have zero official related attempts. "
                f"L1 restores prior practice in {s['undercounts']['cold']['L1']['affected_rows']} of them. "
                f"Individual question checks raise the verified lower bound to {sup['false_cold_lower_bound']}.** "
                f"Across all Gold, {s['undercounts']['all']['L1']['affected_rows']} rows gain an orthographic match. "
                f"The reviewed leaf-family union raises this to {s['undercounts']['all']['L1+reviewed_L2']['affected_rows']}.",
                "## Population and independent verification",
                report["methods"]["population"], report["methods"]["official"],
                table(["Comparison", "Matching rows"], check.items()),
                f"Question-bank size {tax['questions']}. History turns examined {s['history_turns']}. "
                f"Local paid API calls {report['paid_calls']}. Spend USD {report['spend_usd']}. "
                "The JSON records the SHA-256 of each input and the digest of the sequence prefix.",
                "## Official cold starts",
                table(["Gold diagnosis", "Zero-count episodes"], s["cold_by_diagnosis"].items()),
                "## KC match definitions", *[f"**{name}.** {report['methods'][name]}" for name in ("L1","L2","L3")],
                report["methods"]["denominators"], "### Question-bank inventory",
                table(["Unit", "Distinct raw", "After L1", "Excess collapsed", "Collision groups"],
                      ((k, tax[k]["raw"], tax[k]["normalized"], tax[k]["excess_collapsed"],
                        len(tax[k]["collision_groups"])) for k in ("path","leaf","segment"))),
                table(["Unit", "Actual forms in each L1 cluster"],
                      ((k, " ↔ ".join(group)) for k in ("leaf","segment","path") for group in tax[k]["collision_groups"])),
                table(["L1 segment recovering an extra turn", "Rows", "Turns", "Cold rows"],
                      ((k,v["rows"],v["turns"],v["cold_rows"]) for k,v in s["L1_increments_by_segment"].items())),
                "Recovered cold episodes by current QID: " + ", ".join(f"[{k}] × {v}" for k,v in s["recovered_cold_by_current_qid"].items()) + ".",
                f"Eligible distinct normalized leaves {tax['eligible_normalized_leaves']}. "
                f"Excluded normalized leaves {len(tax['ineligible_normalized_leaves'])}. "
                f"All-numeric normalized leaves in the bank {len(tax['numeric_only_normalized_leaves'])}. "
                f"Distinct nonidentical bank-wide L2 pairs {len(tax['L2_bank_inventory'])}. "
                "The JSON lists all pairs and the excluded names.",
                table(["Mutually exclusive L2 rule, bank-wide", "Distinct pairs"],tax["distinct_L2_bank_pairs_by_rule"].items()),
                f"Across the bank, {tax['bank_normalized_leaf_content']['questions_with_any_bank_leaf']} question texts "
                f"contain at least one normalized bank leaf, yielding {tax['bank_normalized_leaf_content']['distinct_leaf_question_links']} "
                "distinct leaf/text links. A bank-wide link has no student time or attempt attached.",
                "### Standalone matches including overlap with the official history",
                table(["Matcher", "All episodes hit", "All turns", "Cold episodes hit", "Cold turns"],
                      ((k, v["rows"],v["turns"],s["standalone_matches"]["cold"][k]["rows"],
                        s["standalone_matches"]["cold"][k]["turns"]) for k,v in s["standalone_matches"]["all"].items())),
                "### Undercounts and increments",
                table(["Population", "Union", "Incremental base", "Affected rows", "Newly affected rows", "Rows gaining turns vs base",
                       "Extra turns vs official", "Extra turns vs base"],
                      ((cohort,k,v["base"],v["affected_rows"],v["newly_affected_vs_base"],v["rows_gaining_turns_vs_base"],
                        v["extra_turns_vs_official"],v["extra_turns_vs_base"])
                       for cohort,block in s["undercounts"].items() for k,v in block.items())),
                "Disjoint masks use only turns outside the official history. A row mask is the union of its extra-turn signals. Absent masks have zero hits.",
                table(["Population", "Only signals present", "Rows", "Extra turns"],
                      ((name,k,v["rows"].get(k,0),v["turns"].get(k,0)) for name,v in s["disjoint_new_matches"].items()
                       for k in sorted(v["rows"].keys()|v["turns"].keys()))),
                "### Level 2 quality on newly retrieved turns",
                f"The review covers every one of the {len(tax['L2_new_pair_review'])} newly contributing leaf pairs "
                f"and all {tax['L2_novel_turns']} added turns. "
                f"It supports {tax['L2_accepted_novel_turns']} turns as practice of the same skill. "
                "Integer linear equations and forward/inverse parallelogram area are the accepted families. "
                "Direct multiplication and a missing-digit multiplication puzzle are adjacent. "
                "Shared endings such as 问题 can join unrelated word problems.",
                table(["Verdict", "Distinct pairs", "Pair/turn hits"],
                      ((k,v["pair_types"],v["pair_turn_hits"]) for k,v in tax["L2_quality"].items())),
                table(["Audited pair", "Rule", "New turns", "Affected rows", "Decision", "Witness current / prior"],
                      ((" ↔ ".join(v["leaves"]),v["rule"],v["turns"],v["rows"],v["verdict"],
                        v["question_pairs"][0]["current"]+" / "+v["question_pairs"][0]["prior"])
                       for v in tax["L2_new_pair_review"])),
                "### Explicit Gold references to the official total",
                report["methods"]["citations"],
                table(["Affected population", "Rows", "MR", "Reason", "Teaching content", "Any", "All three"],
                      ((k,v["rows"],v["MR"],v["reason"],v["content"],v["any"],v["all_three"])
                       for k,v in [("Entire Gold",s["all_gold_citations"]),("Official cold",s["all_official_cold_citations"])]
                       + [(cohort+" / "+method, stats["citations"]) for cohort,block in s["undercounts"].items()
                          for method,stats in block.items()]
                       + [("Manually witnessed cold lower bound",sup["false_cold_lower_bound_citations"])])),
                report["citation_negative_controls"],
                "Among L1 undercounts, explicitly cited MR totals break down by query scope as "
                + ", ".join(f"{k} {v}" for k,v in s["undercounts"]["all"]["L1"]["citations"]["MR_scope"].items()) + ".",
                f"In addition, {sup['positive_count_false_first_count']} positive-count polygon episodes explicitly call "
                "the leaf new/first or deny any prior practice, despite a recovered [3643]. Their UIDs are "
                + ", ".join(x["uid"] for x in sup["positive_count_explicit_false_first"]) + ".",
                "### Content evidence outside the literal matchers"]
    for r in sup["individually_verified"]:
        contents.append(f"- UID {r['uid']}, current [{r['current']['qid']}]. {r['finding']} "
                        + " ".join(f"[{t['qid']}] {' / '.join(t['leaves'])}, {t['timestamp']}, response {t['correct']}."
                                   for t in r["extra"]))
    contents += ["These individually checked witnesses establish a lower bound. The three deterministic levels do not enumerate all semantic relationships.",
                 "## Five verified Gold episodes"]
    for x in report["examples"]:
        c = x["current"]
        contents += [f"### UID {x['uid']} · [{c['qid']}] · {' / '.join(c['leaves'])}",
                     f"Official {x['official']}, L1 {x['L1']}, reviewed union {x['reviewed_union']}. {x['finding']}",
                     table(["New historical evidence", "QID", "Prior leaf tag(s)", "Timestamp", "Correct (1/0)", "Question text"],
                           ((label, t["qid"], " / ".join(t["leaves"]),t["timestamp"],t["correct"],t["content"])
                            for label,group in (("rule",x["recovered"]),("manual",x["manual_additional"])) for t in group)),
                     f"**Gold MR** {x['gold_MR']['query']} → {x['gold_MR']['answer']}",
                     f"**Gold diagnosis** {x['diagnosis']}. {x['gold_reason']}",
                     f"**Gold teaching** {x['gold_teaching']}"]

    contents += ["## Interim dossier",
                 f"The saved dossier contains {tri['dossier_snapshot']['selected_count']} selected failures from "
                 f"{tri['dossier_snapshot']['total_graded']} graded items. "
                 f"It contains {tri['dossier_snapshot']['selected_by_stratum']['image_placeholder']} current-question image placeholders "
                 f"and {tri['dossier_snapshot']['selected_by_stratum']['pure_text']} text-only current questions. "
                 "The estimates below describe only these selected cases.",
                 report["methods"]["triage"], report["scope_note"],
                 table(["Unit", "N", "Primary ①", "②", "③", "④", "Multi ①", "②", "③", "④"],
                       ((k,v["units"],*(v["primary"][str(i)] for i in BUCKETS),*(v["multi"][str(i)] for i in BUCKETS))
                        for k,v in [("Episodes",tri["case_counts"]),*tri["task_counts"].items(),("Failure events",tri["task_events"])])),
                 "### Case-level attribution",
                 "Each task cell lists its primary bucket first. Passes are shown so that each episode can be read across all tasks. Teaching refers to the history dimension. The asterisk marks a truncated model response.",
                 table(["UID", "Current", "Image", "MR", "Diagnosis", "History (score)", "Episode primary", "All buckets", "Raw-history evidence"],
                       ((c["uid"],c["current_qid"],"yes" if c["image_marker"] else "no",bucket_text(c["MR"]["buckets"]),
                         bucket_text(c["diagnosis"]["buckets"]),f"{bucket_text(c['history']['buckets'])} ({c['history']['history_score']})"
                         + ("*" if c["history"]["model_teaching_truncated"] else ""),bucket_text([c["primary"]]),bucket_text(c["multi"]),
                         c["MR"]["evidence"] if c["MR"]["buckets"] else c["diagnosis"]["evidence"]) for c in cases)),
                 "### Teaching evidence and answer disclosure"]
    h = tri["teaching_checks"]
    contents += [f"Full responses visible {h['complete']}, truncated {h['truncated']}. Responses with a verified prior ID "
                 f"{h['with_prior_ids']}, with a current ID {h['with_current_ids']}, with literal prior-leaf text "
                 f"{h['with_prior_leaf_text']}, with a shared prior-stem string {h['with_prior_stem_text']}. "
                 f"Verified student-specific prior references in visible teaching {h['verified_specific_references']}. "
                 f"Verified alternative anchors rejected {h['recognized_alternate_anchors']}.",
                 table(["Answer disposition in visible teaching", "Cases"],h["answer_disposition"].items()),
                 "Explicit wrong answers count as answer-giving. Conditional disclosures and illustrative example answers have their own dispositions. The truncated case's history attribution is provisional.",
                 table(["Diagnosis class", "Gold", "Predicted"],
                       ((k,v,tri["predicted_diagnoses"].get(k,0)) for k,v in tri["gold_diagnoses"].items())),
                 "### Evidence for each task",
                 "The JSON also includes each MR query, both answers, each recomputed timestamped record, diagnosis anchors, bank keys, teaching excerpts, available judge rationales, and all candidate lexical matches."]
    for c in cases:
        m,d,h = c["MR"],c["diagnosis"],c["history"]
        contents += [f"#### UID {c['uid']} · [{c['current_qid']}]",
                     f"**MR {bucket_text(m['buckets'])}.** {m['query']} Gold “{m['gold']}”. Model “{m['prediction']}”. {m['evidence']}",
                     table(["Recount scope", "Count", "Correct", "Ordered QIDs"], ((n,v["count"],v["correct"],", ".join(str(e["qid"]) for e in v["records"]) or "∅") for n,v in m["scopes"].items())),
                     f"**Diagnosis {bucket_text(d['buckets'])}.** Gold {d['gold']}, model {d['prediction']}. "
                     f"Official related correct/total {d['counts']['correct']}/{d['counts']['total']}. {d['evidence']}",
                     f"**Teaching {bucket_text(h['buckets'])}.** History score {h['history_score']}. "
                     f"Answer disposition {h['answer_disposition']}. Model excerpt “{h['model_evidence_quote']}”. {h['evidence']}"]
    contents += ["## Reproduction", "From the workspace run",
                 "    <REPO_ROOT>/audit/longtutor/.venv/bin/python -B "
                 "<REPO_ROOT>/audit/longtutor/scripts/audit_gold_kc_mismatch.py",
                 "The script writes the named JSON and Markdown files, loads the saved JSON, and checks the entire saved Markdown against a fresh rendering. No network or model client is used."]
    return "\n\n".join(contents) + "\n"


def snapshot_rows(path, limit=None):
    with path.open("rb") as source:
        data = list(itertools.islice(source, limit))
    return [json.loads(line) for line in data], hashlib.sha256(b"".join(data)).hexdigest()


def main():
    if not __debug__:
        raise RuntimeError("Run without -O; this audit uses assertions for independent evidence checks.")
    gold, gh = snapshot_rows(DATA/"human_an_updated.jsonl")
    qs, qh = snapshot_rows(DATA/"questions.jsonl")
    seqs, sh = snapshot_rows(DATA/"sequences_long.jsonl", 1000)
    features, fh = snapshot_rows(AUDIT/"frozen/dev60.features.jsonl")
    # A single read-only open snapshots the only input taken from the active run.
    blob = DOSSIER.read_bytes()
    dossier = json.loads(blob)
    hashes = {"human_an_updated.jsonl":gh, "questions.jsonl":qh, "sequences_long.jsonl:first_1000_lines":sh,
              "dev60.features.jsonl":fh, "interim_error_dossier.json":hashlib.sha256(blob).hexdigest()}
    # Manual classifications and verbatim evidence refer to this release/snapshot.
    assert list(hashes.values()) == [
        "03f72952c60aa3ec016670bbdc0c702f9a97b031b31140191087934469ddf828",
        "153e372ae27f1993f0495889926c034dd7dfd5b81585652e716b5759f33d76b4",
        "5f766d63c27fb0e4bfeccf4ce9820f2e69610e3339c6bcdb69ad19d16383e691",
        "c70f75dfb12507c487e34a2925ba89e8ac06656e7c71d5990c4d9918dd673a76",
        "2337ca62c2f3997a6173f92d623ddcc20f3bf33deecae345f7f7674eafb2ba69",
    ], "Source snapshot changed; the frozen manual adjudications need review."
    bank = {str(q["id"]):q["info"] for q in qs}
    frozen = {str(r["uid"]):r for r in features}
    assert len(qs) == len(bank) == 7652 and len(gold) == len(seqs) == 1000 and len(frozen) == len(features) == 60
    upstream = official_tools()
    concepts = Concepts(bank, upstream["_concept_segments"])
    checks, lookup = verify_join(bank,seqs,gold,frozen,concepts,upstream)
    rows, pairs = episode_results(lookup,bank,concepts)
    for row in rows:
        row["citation_candidate_review"] = citation_screen(row,lookup[row["uid"]][2])
    report = {
        "paid_calls":0, "spend_usd":0, "input_sha256":hashes, "verification":checks,
        "methods":dict(METHOD, citations=CITATION_METHOD),
        "citation_negative_controls":"For example, UID 12505 asks for successes, UID 12772 gives a current-inclusive total and accuracy, and UID 3420 includes the current QID. None supplies the exact prior-attempt total. The JSON retains broad numeric and first-exposure hits, original fields, and decisions.",
        "scope_note":"The annotation builder supplies the extracted related subset and asks for full-history-valid questions (gpt_memory_diagnose.py). The default long tutor prompt supplies the full history and omits optional statistical and teaching modules (eval_ai_tutor.py, baseline.md). At UID 13383 the draft explicitly restricts the count to extracted records; its answer survives into an unqualified final question. Released reference/scope faults are assigned to ①. No failed item demonstrates an independent tutor serialization, truncation or schema fault. The teaching judge sees Gold and model teaching alone. UID 9487 exposes incorrect mathematical praise and UID 6690 an unsupported claim about missing context. Both still lack personalized teaching evidence. These grader remarks are recorded separately from attribution of the low history score.",
        "gold_summary":summarize(rows), "taxonomy":review_taxonomy(concepts,pairs,bank,rows),
        "supplement":witness_supplement(rows,lookup,bank), "examples":five_examples(rows,lookup,bank),
        "triage":triage_dossier(dossier,lookup,bank,frozen,rows), "episodes":rows,
    }
    text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    canonical = json.loads(text)
    md = render_md(canonical)
    for dest in (OUT_JSON, OUT_MD):
        if dest.is_symlink() or dest.resolve().parent != AUDIT:
            raise ValueError(f"Unexpected output destination {dest}")
    OUT_JSON.write_text(text, encoding="utf-8")
    OUT_MD.write_text(md, encoding="utf-8")
    persisted = json.loads(OUT_JSON.read_text(encoding="utf-8"))
    assert persisted == canonical and OUT_MD.read_text(encoding="utf-8") == render_md(persisted)
    for k in ("case_counts","task_events"):
        v = persisted["triage"]["summary"][k]
        assert sum(v["primary"].values()) == v["units"]
    print(f"Verified {len(rows)} Gold joins, {len(frozen)} frozen histories, {len(dossier['pairs'])} cases; JSON/Markdown agree.")


if __name__ == "__main__":
    main()

