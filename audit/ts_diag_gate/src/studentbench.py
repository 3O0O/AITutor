"""StudentBench extraction. The blind audit and identifier linkage never enter model features.

Run from audit/ts_diag_gate using python -m src.studentbench. Output represents
independent within-section session clusters. The pinned README explicitly says
student_id is a session key, so never link the two subjects by task number.
"""
import csv
import hashlib
import io
import json
import os
import random
import re
import subprocess
import tarfile
import unicodedata
from collections import Counter, defaultdict
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'audit'
CFG = json.loads((ROOT / 'config.yaml').read_text())
REV = '304c8d63c726e72b60510bba3a44454fc0726721'
REPO = '<STUDENTBENCH_MIRROR_GIT>'
GIT = ['git', '--git-dir', REPO]
PID = 'practice_problem_id'
CID = 'concept_id'
EVENT = 'event_type'
SUB = 'practice_answer_submitted'
SHOW = 'practice_problem_shown'
SKIP = 'practice_problem_skipped'
AI = 'ai_tutor_message'
ST = 'student_message'
PRACTICE = 'practice_question_text'
META = ('subskill', 'skill', 'difficulty', 'format')


def verify_revision():
    assert CFG['revision'] == REV and CFG['git_dir'] == REPO
    got = subprocess.check_output(GIT + ['rev-parse', '--verify', REV+'^{commit}']).decode().strip()
    if got != REV:
        raise ValueError('Wrong pinned revision')
    return got


def _h(x):
    return hashlib.sha256(x.encode()).hexdigest()[:24]


def _csv(s):
    return list(csv.DictReader(io.StringIO(s, newline='')))


def _records():
    """Read only the requested tree and six session members directly from the pinned commit."""
    names = {'lesson_plan_including_practice_problems.json', 'student.json',
             'practice_problems_created_during_tutoring.csv', 'student_ai_tutor_interaction_trajectory.csv',
             'pretest_responses.csv', 'posttest_responses.csv'}
    process = subprocess.Popen(GIT + ['archive', REV, '1_main_leaderboard_data'], stdout=subprocess.PIPE)
    prev = None
    d = {}
    try:
        with tarfile.open(fileobj=process.stdout, mode='r|') as archive:
            for f in archive:
                if not f.isfile() or '/ai_arm_' not in f.name:
                    continue
                parts = f.name.split('/')
                n = parts[-1]
                if n not in names:
                    continue
                key = tuple(parts[1:4])
                if key != prev:
                    if prev:
                        yield prev, d
                    prev, d = key, {}
                s = archive.extractfile(f).read().decode('utf-8')
                nm = n.split('.')[0]
                assert nm not in d
                d[nm] = json.loads(s) if n.endswith('.json') else _csv(s)
        if prev:
            yield prev, d
    finally:
        process.stdout.close()
        status = process.wait()
    if status:
        raise RuntimeError('Incomplete pinned Git archive')


def _by_id(rows):
    d = {r['question_id']: r for r in rows}
    if len(d) != len(rows):
        raise ValueError('Question ID collision')
    return d


def bank_for(section):
    filename = 'question_bank_' + section + '.csv'
    data = _by_id(_csv(subprocess.check_output(GIT+['show', REV+':'+filename]).decode()))
    return data


def canonical_evidence(plan, pre, bank):
    """Resolve IDs through pretest records. Disallow ambiguities and reused evidence."""
    aliases = defaultdict(set)
    for q in pre:
        aliases[q].add(q)
        source = bank[q].get('source_question_id')
        if source:
            aliases[source].add(q)
    count, result = Counter(), {}
    for c in plan:
        refs = [aliases[e] for e in c.get('pretest_evidence', [])]
        ids = set().union(*refs)
        count.update(ids)
        if len(ids) == 1 and all(len(r) == 1 for r in refs):
            result[c[CID]] = next(iter(ids))
    return {cid: q for cid, q in result.items() if count[q] == 1}


def _options(item):
    options = item.get('options')
    if options is None:
        try:
            options = json.loads(item.get('options_json') or '{}')
        except (ValueError, TypeError):
            return {}
    return options if isinstance(options, dict) else {}


def _numeric(s):
    v = str(s).strip().replace('−', '-')
    if len(v) > 100 or not re.fullmatch(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+|[0-9]+/[0-9]+)', v):
        return None
    try:
        return Fraction(v)
    except (ZeroDivisionError, ValueError):
        return None


def _norm(s):
    return ' '.join(unicodedata.normalize('NFKC', str(s)).lower().split())


def _check(item, submission):
    """Return verified binary label and mechanical exclusion reason."""
    fmt = item.get('format')
    key = str(item.get('correct_answer', '')).strip()
    ans = str(submission.get('submitted_answer', '')).strip()
    if fmt == 'MCQ':
        options = _options(item)
        texts = {_norm(t) for t in options.values() if isinstance(t, str) and t.strip()}
        if len(options) < 2 or len(texts) != len(options) or not all(re.fullmatch('[A-Z]', k) for k in options):
            return None, 'malformed_options'
        if key not in options:
            return None, 'malformed_key'
        if ans not in options:
            return None, 'invalid_submission'
        label = int(key == ans)
    elif fmt == 'SPR':
        keynum, ansnum = _numeric(key), _numeric(ans)
        if keynum is None:
            return None, 'malformed_key'
        if ansnum is None:
            return None, 'invalid_submission'
        label = int(keynum == ansnum)
    else:
        return None, 'unsupported_format'
    logged = str(submission.get('is_correct'))
    if logged not in ('True', 'False'):
        return None, 'unscored'
    if label != int(logged == 'True'):
        return None, 'score_conflict'
    return label, 'ok'


def check_answer(item, submission):
    return _check(item, submission)[0]


# Precision-oriented rule derived from the local r2_dialogue_cue.py.
_CUE = (r'(?i:\b(?:the\s+)?(?:(?:correct|right|final)\s+)?(?:answer|choice|option)'
        r'\s*(?:is\s*|:\s*|=\s*)|\b(?:you\s+should\s+|please\s+)?'
        r'(?:choose|select|pick|enter|submit)\s+)(?i:(?:choice|answer|option)\s*)?\(?\s*'
        r'([A-Z](?!\w)|[+-]?(?:\d+/\d+|\d*\.\d+|\d+)(?![\w/%+\-]|[.,]\d))')
_CUE_RE = re.compile(_CUE)
_NEG = re.compile(r"(?i)\b(?:not|n't|never|if|whether|why|think|is|could|would|don't|do|should|can)\s+(?:the\s+|to\s+)?$")


@lru_cache(maxsize=384)
def _claims(message):
    text = re.sub(r'[*_$' + chr(96) + r'{}]', '', message)
    text = re.sub(r'\\(?:text|boxed|mathrm|mathbf|[()])', '', text)
    return tuple(m[1] for m in _CUE_RE.finditer(text)
                 if not _NEG.search(text[max(0, m.start()-21):m.start()]) and '?' not in text[m.end():m.end()+4])


def _matches(claim, item):
    key = str(item.get('correct_answer', '')).strip()
    if item.get('format') == 'MCQ':
        return key == claim
    num = _numeric(key)
    return num is not None and num == _numeric(claim)


def _has_cue(msg, item):
    return any(_matches(s, item) for s in _claims(msg))


def _cue_before_student_conflict(messages, item):
    """Flag clear student-first announcements and tutor claims conflicting with the key."""
    student_first = repeat = conflict = False
    for r in messages:
        s = r.get('content', '')
        if r[EVENT] == ST:
            student_first |= _has_cue(s, item) or _matches(s.strip().strip('.'), item)
        if r[EVENT] == AI:
            repeat |= student_first and _has_cue(s, item)
            for claim in _claims(s):
                valid = (claim in _options(item) if item.get('format') == 'MCQ' else _numeric(claim) is not None)
                conflict |= valid and not _matches(claim, item)
    return repeat, conflict


def causal_blocks(trajectory, upto, cid, practice):
    """Concept prefix only. Each submitted response ends an item-local message block.

    pid is encounter-local and has no meaning across sessions. Distinct IDs are
    assigned only when submitted. Unsupported labels cannot update the states.
    """
    messages, local, seen = defaultdict(list), {}, set()
    blocks = []
    for row in trajectory[:upto+1]:
        if row.get(CID) != cid:
            continue
        p, event = row[PID], row[EVENT]
        if event == SHOW:
            seen.add(p)
        if event in (AI, ST):
            messages[p].append(row)
        if event != SUB or p not in seen:
            continue
        msg = messages.pop(p, [])
        item = practice.get(p, {})
        y = check_answer(item, row)
        if y is None:
            continue
        ts = [r.get('content', '') for r in msg if r[EVENT] == AI]
        ss = [r.get('content', '') for r in msg if r[EVENT] == ST]
        a = 1.0 if any(_has_cue(z, item) for z in ts) else (0.5 if ts else 0.0)
        blocks.append(dict(y=y, a=a, pid=local.setdefault(p, len(local)),
                           tn=len(ts), sn=len(ss), tc=sum(len(z.strip()) for z in ts),
                           sc=sum(len(z.strip()) for z in ss), first=str(row['answer_attempt_number']) == '1'))
    return blocks


def fixture():
    def p(pid, key):
        return {PID:pid, 'format':'MCQ', 'correct_answer':key, 'options':{'A':'one','B':'two'}, PRACTICE:'Question '+pid}
    def r(event, pid='p', ans='', n=1, correct=False, text=''):
        return {EVENT:event, PID:pid, CID:'c', 'submitted_answer':ans, 'answer_attempt_number':str(n),
                'is_correct':str(correct), 'content':text}
    practice = {'p':p('p', 'A'), 'q':p('q','B'), 'w':p('w','A')}
    trajectory = [r(SHOW), r(SUB, ans='B'), r(AI, text='Think again.'), r(SUB, ans='A', n=2, correct=True),
                  r(SHOW, 'q'), r(SUB, 'q', 'A'), r(SHOW, 'w'), r(SUB, 'w','A',correct=True)]
    return trajectory, practice, 'c', 'p', 1


def _near(a, b):
    """Conservative lexical duplication screen, not a semantic alignment check."""
    a, b = _norm(a), _norm(b)
    if not a or not b:
        return ''
    if a == b:
        return 'exact'
    if min(len(a), len(b)) < 20:
        return ''
    def grams(s):
        return {s[i:i+5] for i in range(len(s)-4)}
    x, y = grams(a), grams(b)
    return 'near' if len(x & y) / len(x | y) >= .90 else ''


def endpoint_targets(trajectory, E, cid, pid, practice):
    """Indices for outcomes. Never pass this entire object to a predictor."""
    o = {'R':None, 'H0':None, 'H1a':None, 'H1b':None,
         'strict_clean':False, 'reason':'not_recovered'}
    n = 1
    for i in range(E+1, len(trajectory)):
        r = trajectory[i]
        if r[PID] != pid:
            continue
        if r[EVENT] == SKIP:
            o['reason'] = 'index_skipped'
            return o
        if r[EVENT] != SUB:
            continue
        n += 1
        y = check_answer(practice.get(pid, {}), r)
        if y is None or str(r['answer_attempt_number']) != str(n) or r[CID] != cid:
            o['reason'] = 'broken_retry'
            return o
        if n == 2:
            o['H0'] = i
        if y:
            o['R'] = i
            break
    R = o['R']
    if R is None:
        return o

    prior = {r[PID] for r in trajectory[:R+1] if r[EVENT] in (SHOW, SUB, SKIP)}
    s = next((i for i in range(R+1,len(trajectory)) if trajectory[i][CID] == cid
              and trajectory[i][EVENT] == SHOW and trajectory[i][PID] not in prior), None)
    if s is None:
        o['reason'] = 'no_new_show'
        return o
    q = trajectory[s][PID]
    o['new_show'] = s
    p = practice.get(q,{})
    # Do not search ahead if first presented item was skipped or lost.
    o['reason'] = 'no_answer'
    for i in range(s+1,len(trajectory)):
        r = trajectory[i]
        if r[EVENT] == SKIP and r[PID] == q:
            o['reason'] = 'next_skipped'
            return o
        if r[EVENT] == SHOW and r[PID] != q:
            o['reason'] = 'replaced'
            return o
        if r[EVENT] != SUB:
            continue
        if r[PID] != q or r[CID] != cid or str(r['answer_attempt_number']) != '1':
            o['reason'] = 'interleaved'
            return o
        if check_answer(p, r) is None:
            o['reason'] = 'broken_first'
            return o
        o['H1a'] = i
        between = trajectory[R+1:i]
        ai = [(j,z) for j,z in enumerate(between, R+1) if z[EVENT] == AI]
        o['new_ai'] = any(z[PID] == q for z in trajectory[:i] if z[EVENT] == AI)
        o['new_chat'] = any(z[PID] == q for z in trajectory[:i] if z[EVENT] == ST)
        o['cross'] = any(j>=s or not z[PID] or z[PID] != pid or _has_cue(z.get('content',''), p)
                         for j,z in ai if z[PID] != q)
        o['duplicate'] = _near(p.get(PRACTICE,''), practice[pid].get(PRACTICE,''))
        backtrack = any(z[EVENT] in (SHOW,SKIP) and z[PID] in prior for z in between)
        if o['new_ai']:
            o['reason'] = 'prior_tutor_on_new'
        elif o['cross']:
            o['reason'] = 'possible_cross_help'
        elif backtrack:
            o['reason'] = 'return'
        elif o['duplicate']:
            o['reason'] = 'similar_retry'
        else:
            o['H1b'] = i
            o['strict_clean'] = not ai
            o['reason'] = 'clean'
        return o
    return o


def _state(t, upto, cid, pid, practice):
    """Only a prefix enters help attribution, independently of outcomes."""
    b = causal_blocks(t, upto, cid, practice)
    prefix = t[:upto+1]
    p = practice[pid]
    ix = next(j for j,r in enumerate(prefix) if r[PID]==pid and r[EVENT]==SHOW)
    interval = prefix[ix:]
    messages = [r for r in prefix if r[PID]==pid and r[EVENT] in (AI, ST)]
    attempts = [j for j,r in enumerate(prefix) if r[PID]==pid and r[EVENT]==SUB]
    prehelp = any(r[PID]==pid and r[EVENT]==AI for r in prefix[:attempts[0]])
    repeat, conflict = _cue_before_student_conflict(messages, p)
    has_cue = any(r[EVENT]==AI and _has_cue(r.get('content',''),p) for r in messages)
    has_help = any(r[EVENT]==AI for r in messages)
    # Unassigned/cross-item tutor turns during the active item or multiple
    # displays make the scope of the observed assistance uncertain.
    ambiguous = (any(r[EVENT]==AI and r[PID]!=pid for r in interval)
                 or any(r[EVENT]==SHOW and r[PID]!=pid for r in interval))
    group = ('GX' if ambiguous or len(attempts)<2 else 'G3' if has_cue else
             'G2' if len(attempts)>=3 else 'G1' if has_help else 'G0')
    assert b and b[-1]['y'] == int(prefix[-1]['is_correct']=='True')
    flags = dict(pre_first_tutor=prehelp, cue=has_cue, help=has_help,
                 student_first_repeat=repeat, contradictory_claim=conflict, ambiguous=ambiguous)
    order = len({(z['y'],z['a']) for z in b[:-1]}) >= 2
    return dict(blocks=b, group=group, ord=order), flags


def _legacy(t, plan, practice, pre, post, bank, stats):
    """Reconstruct the previously reported denominator chain only. No features returned."""
    first = defaultdict(list)
    for i,r in enumerate(t):
        if (r[EVENT]==SUB and r['answer_attempt_number']=='1' and r['is_correct'] in ('True','False')
                and practice.get(r[PID],{}).get('format','') not in ('','open')):
            first[r[CID]].append((i,r[PID],r['is_correct']=='False'))
    paired = {bank[q]['pair']:post[q] for q in post}
    prem = {bank[q]['source_question_id']:q for q in pre}
    f = Counter(e for c in plan for e in set(c.get('pretest_evidence',[])))
    linked = 0
    for c in plan:
        a = first[c[CID]]
        if not a: continue
        stats['closed_concepts'] += 1
        e = next(((i,p) for i,p,wrong in a if wrong),None)
        if not e: continue
        E, pid = e
        R = next((j for j in range(E+1,len(t)) if t[j][PID]==pid and t[j][EVENT]==SUB
                  and t[j]['is_correct']=='True'), None)
        if R is None: continue
        stats['recovered'] += 1
        nxt = next(((j,p,w) for j,p,w in a if j>R and p!=pid), None)
        if nxt:
            j,p,w = nxt
            shown = next((i for i,r in enumerate(t[:j]) if r[PID]==p and r[EVENT]==SHOW),None)
            if shown is not None and shown>R:
                stats['strictnext'] += 1
                stats['strictnext_error'] += int(w)
        ev = set(c.get('pretest_evidence',[]))
        if len(ev)!=1: continue
        ref = next(iter(ev))
        q = ref if ref in pre else prem.get(ref)
        if not q or f[ref]!=1 or pre[q]['skipped']=='True' or pre[q]['is_correct']!='0': continue
        postr = paired[bank[q]['pair']]
        if postr['skipped']=='True': continue
        stats['recovered_post'] += 1
        stats['recovered_post_error'] += int(postr['is_correct']=='0')
        linked += 1
    stats['recovered_post_sessions'] += int(linked>0)


def blind_fields():
    return ('blind_id','pretest_prompt','pretest_response','pretest_key',
            'practice_prompt','practice_key','observed_prefix')


def _sanitize(text):
    """Avoid printing identities or aliases inadvertently in local reviewer material."""
    text = re.sub(r'(?i)\b[\w.%-]+@[\w.-]+\.[A-Za-z]{2,}\b|https?://\S+','[redacted]',str(text))
    text = re.sub(r'(?i)\b(?:openai|gemini|gpt|deepseek|anthropic|claude|chatgpt|llama)[a-zA-Z0-9.\-]*\b',
                  '[model]',text)
    # Avoid spreadsheet formulas without dropping the original text.
    return "'" + text if text.startswith(('=', '+', '-', '@')) else text


def _blind(pre_row, bankrow, item, prefix, cid, practice):
    """Reviewer view contains only the observed concept context, never the testing form."""
    def format_item(item):
        text = item.get(PRACTICE,item.get('question',''))
        if _options(item):
            text += '\n' + ' | '.join(f'{k}. {v}' for k,v in _options(item).items())
        if item.get('figure_path'):
            text += '\n[Figure required]'
        return _sanitize(text)
    trace, ids = [], {}
    for r in prefix:
        if r[CID]!=cid: continue
        event = r[EVENT]
        if event not in (SHOW,SUB,SKIP,AI,ST): continue
        p = r[PID]
        index = ids.setdefault(p, len(ids)+1) if p else '?'
        if event==SHOW:
            z = format_item(practice.get(p, {PRACTICE:r.get('content','')}))
        elif event==SUB:
            z = f"{r['submitted_answer']} (judged {r['is_correct']})"
        else:
            z = r.get('content','')
        trace.append(f'[{index}] {event} | {_sanitize(z)}')
    return dict(pretest_prompt=format_item(bankrow), pretest_response=_sanitize(pre_row['student_answer']),
                pretest_key=_sanitize(bankrow['correct_answer']), practice_prompt=format_item(item),
                practice_key=_sanitize(item['correct_answer']), observed_prefix='\n'.join(trace))


def _write_csv(path, fields, rows):
    with open(path, 'w', encoding='utf-8',newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def _json(path, data):
    with open(path,'w', encoding='utf-8') as f:
        json.dump(data,f,ensure_ascii=False,indent=2,sort_keys=True)
        f.write('\n')


def _packet(choices):
    """Random session-unique selection by target stratum and proportionate reallocation."""
    rng = random.Random(CFG['seed_split'])
    by_g = {g:[x for x in choices if x['group']==g] for g in ('G0','G1','G2','G3')}
    for z in by_g.values(): rng.shuffle(z)
    used, selected = set(), []
    def pick(g):
        while by_g[g]:
            x = by_g[g].pop()
            if x['sid'] not in used:
                used.add(x['sid'])
                selected.append(x)
                return
        raise ValueError('Insufficient unique review sessions')
    for g in sorted(by_g,key=lambda k:len(by_g[k])):
        for j in range(15):
            if not any(x['sid'] not in used for x in by_g[g]): break
            pick(g)
    while len(selected)<60:
        rem = [sum(x['sid'] not in used for x in coll) for coll in by_g.values()]
        pick(rng.choices(list(by_g),weights=rem,k=1)[0])
    rng.shuffle(selected)
    packet, key, template = [], {}, []
    for j,x in enumerate(selected):
        bid = 'B%02d' % (j+1)
        display = dict(x['display'])
        if x['pre_graphic']:
            # Only a matched pretest illustration may accompany the packet.
            rel = x['pre_graphic']
            assert re.fullmatch(r'assessment_figures/quant/[PQ][0-9]+(?:-[PQ][0-9]+)?[.]svg',rel)
            svg = subprocess.check_output(GIT + ['show', REV+':'+rel])
            assert svg.startswith(b'<svg ') and not re.search(rb'(?i)<script|href=|onload=|<foreignobject|<!DOCTYPE',svg)
            asset = f'gate0_pre_{bid}.svg'
            (OUT/asset).write_bytes(svg)
            display['pretest_prompt'] = display['pretest_prompt'].replace('[Figure required]',f'[See {asset}]')
        packet.append(dict(blind_id=bid,**display))
        key[bid] = {q:x[q] for q in ('sid','id','group','y','skip')}
        for rater in ('A','B'):
            template.append(dict(blind_id=bid,reviewer=rater,key_valid='',same_operation='',
                                 source_student_tutor_mixed_unknown='',independent_action='',
                                 decision_viable='',notes=''))
    assert len(selected)==len(used)==len(key)==60
    for row in packet:
        assert row['observed_prefix'].endswith('(judged True)')
        assert not re.search(r'(?i)post-?test|student_id|task_id_|quant:main:|verbal:main:', json.dumps(row))
    _write_csv(OUT/'gate0_blind60.csv',blind_fields(),packet)
    _write_csv(OUT/'gate0_annotation_template.csv',template[0].keys(),template)
    _json(OUT/'gate0_key_sealed.json',key)
    total = Counter(x['group'] for x in choices)
    observed = Counter(x['group'] for x in selected)
    return {g:dict(eligible=total[g], sampled=observed[g], sample_share=observed[g]/60,
                   population_share=total[g]/len(choices)) for g in sorted(total)}


def _structure(plan, d, t, stats):
    practice, cids = {}, {}
    def register(record, cid):
        p = record[PID]
        if p in practice:
            raise ValueError('Duplicate planned or generated practice id')
        practice[p] = record
        cids[p] = cid
    for c in plan:
        for record in c['practice_problems']:
            register(record, c[CID])
    for record in d.get('practice_problems_created_during_tutoring', []):
        register(record, record[CID])
    assert len({c[CID] for c in plan})==len(plan)
    first_wrong, seen, attempts = {}, set(), Counter()
    for ix,r in enumerate(t):
        assert int(r['trajectory_position'])==ix+1
        p,c = r[PID],r[CID]
        if ix>0:
            stats['time.inversions']+=int(float(r['timestamp_elapsed_seconds'])<float(t[ix-1]['timestamp_elapsed_seconds']))
        stats['time.events']+=1
        if r[EVENT]==AI:
            stats['tutor.messages']+=1
            stats['tutor.no_pid']+=int(not p)
        if r[EVENT]==SHOW: seen.add(p)
        if r[EVENT]!=SUB: continue
        attempts[p]+=1
        stats['submissions']+=1
        item = practice.get(p,{})
        y, why = _check(item,r)
        stats['key.'+why]+=1
        stats['format.'+item.get('format','missing')]+=1
        if p not in seen:
            stats['sub.unshown']+=1
            continue
        if cids.get(p)!=c:
            stats['sub.unmapped_concept']+=1
            continue
        if not item.get(PRACTICE):
            stats['sub.no_prompt']+=1
            continue
        if str(attempts[p])!=r['answer_attempt_number']:
            stats['sub.attempt_conflict']+=1
            continue
        if attempts[p]==1:
            if y is not None: stats['sub.eligible_first']+=1
            if y==0:
                first_wrong.setdefault(c,(ix,p))
    return first_wrong,practice


def extract_session(key, d, bank, counts, old, slots):
    section,arm,task = key
    sec = section.removeprefix('gre_')
    s = d['student']
    assert s['instrument_id']==section and s['ai_model_preset_id']==arm.removeprefix('ai_arm_')
    assert s['student_id']==f'{sec}:main:{task}'
    sid = _h(s['student_id'])
    t = d['student_ai_tutor_interaction_trajectory']
    plan = d['lesson_plan_including_practice_problems']['concepts']
    pre,post = (_by_id(d[name+'_responses']) for name in ('pretest','posttest'))
    assert not set(pre).intersection(post)
    paired = {bank[q]['pair']:q for q in post}
    assert len(paired)==len(post)
    ev = canonical_evidence(plan,pre,bank)
    counts['sessions']+=1
    counts['concepts']+=len(plan)
    counts['single_canonical_evidence']+=len(ev)
    counts['multi_repeated_or_unresolved_evidence']+=len(plan)-len(ev)
    first, practice = _structure(plan,d,t,counts)
    _legacy(t,plan,practice,pre,post,bank,old)
    out=[]
    linked=set()
    for c in plan:
        cid = c[CID]
        if cid not in first: continue
        E,p = first[cid]
        target = endpoint_targets(t,E,cid,p,practice)
        counts['first_error']+=1
        counts['target.'+target['reason']]+=1
        rid = _h('|'.join((sid,cid,p,str(E))))
        q = ev.get(cid)
        ix = practice[p]
        x = dict(section=sec, sid=sid, id=rid, pair=int(bank[q]['pair']) if q else 0,
                 pre=sum(v['is_correct']=='1' for v in pre.values()),
                 diff=int(bank[q]['difficulty']) if q else 0,
                 hard={'Easy':1,'Medium':2,'Hard':3}.get(ix.get('difficulty'),0),
                 fmt=ix['format'], arm=arm)
        def rec(name, state, y, skip=False):
            z = dict(x, **state, endpoint=name, y=y, skip=skip)
            if name=='H1b': z['strict_clean']=target['strict_clean']
            out.append(z)
        if target['H0'] is not None:
            rec('H0',_state(t,E,cid,p,practice)[0],check_answer(ix,t[target['H0']]))
        R = target['R']
        if R is None: continue
        counts['recovered']+=1
        sR,flags = _state(t,R,cid,p,practice)
        for k,v in flags.items(): counts['R.'+k]+=int(v)
        counts['R.group.'+sR['group']]+=1
        if 'new_show' in target: counts['R.first_new_shown']+=1
        if target['H1a'] is not None:
            r = t[target['H1a']]
            y1 = check_answer(practice[r[PID]],r)
            rec('H1a',sR,y1)
            counts['H1a.eligible']+=1
            for f in ('new_ai','new_chat','cross','strict_clean'):
                counts['H1a.'+f]+=int(target[f])
            if target['duplicate']: counts['H1a.'+target['duplicate']]+=1
            if target['H1b'] is not None: rec('H1b',sR,y1)
        if q is None:
            counts['post_filter.ambiguous_evidence']+=1
            continue
        if pre[q]['skipped']!='False' or pre[q]['is_correct']!='0':
            counts['post_filter.pre_not_actual_wrong']+=1
            continue
        pq = paired.get(bank[q]['pair'])
        if not pq or bank[q]['form']==bank[pq]['form'] or any(bank[q][a]!=bank[pq][a] for a in META):
            counts['post_filter.bank_mismatch']+=1
            continue
        if post[pq]['skipped'] not in ('True','False') or post[pq]['is_correct'] not in ('0','1'):
            counts['post_filter.unscored']+=1
            continue
        if pq in linked: raise ValueError('Multiple uses of a posttest outcome')
        linked.add(pq)
        for label,i in (('pre',q),('post',pq)):
            kind=_near(ix[PRACTICE],bank[i]['question'])
            counts['H2.'+label+'_'+(kind or 'different')]+=1
        skipped = post[pq]['skipped']=='True'
        y2 = 0 if skipped else int(post[pq]['is_correct'])
        rec('H2',sR,y2,skipped)
        counts['H2.skipped']+=int(skipped)
        for k,v in flags.items(): counts['H2.'+k]+=int(v)
        counts['H2.group.'+sR['group']]+=1
        counts['H2.history_len.'+str(len(sR['blocks']))]+=1
        if sec=='quant':
            slots.append(dict(sid=sid,id=rid,y=y2,skip=skipped,group=sR['group'],
                              pre_graphic=bank[q].get('figure_path'),
                              display=_blind(pre[q],bank[q],ix,t[:R+1],cid,practice)))
        if target['H1b'] is not None:
            V = target['H1b']
            sV = dict(sR, blocks=causal_blocks(t,V,cid,practice))
            sV['ord'] = len({(z['y'],z['a']) for z in sV['blocks'][:-1]})>=2
            rec('H2V',sV,y2,skipped)
    return sid,out


def _summary(rows):
    return dict(n=len(rows),N=len({r['sid'] for r in rows}),errors=sum(1-r['y'] for r in rows),
                skipped=sum(r['skip'] for r in rows),permutable=sum(r['ord'] for r in rows),
                permutable_students=len({r['sid'] for r in rows if r['ord']}))


def main():
    from .common import frozen
    frozen()
    os.umask(0o077)
    verify_revision()
    banks = {sec:bank_for(sec) for sec in ('quant','verbal')}
    stats, old, bysec = defaultdict(Counter),defaultdict(Counter),defaultdict(list)
    slots, seen = [],set()
    for key,d in _records():
        sec = key[0].removeprefix('gre_')
        sid,rows = extract_session(key,d,banks[sec],stats[sec],old[sec],slots)
        if sid in seen: raise ValueError('Session duplication in main study')
        seen.add(sid)
        bysec[sec].extend(rows)
    report = dict(commit=REV, cluster='Within-section student_id session. No person linkage across sections.',
                  chronology='trajectory_position. Elapsed fields mix clocks and contain reversals.',
                  loss_unit='binary success. H2 skips count as failures.',
                  packet=_packet(slots), human='PENDING HUMAN AUDIT', subjects={})
    long_rows = []
    for sec,b in banks.items():
        out = bysec[sec]
        pairs = defaultdict(list)
        for q in b.values(): pairs[q['pair']].append(q)
        matches = {k:sum(len(v)==2 and v[0][k]==v[1][k] for v in pairs.values()) for k in META}
        stats[sec]['bank.pairs']=len(pairs)
        for k,v in matches.items(): stats[sec]['bank.'+k+'_matched']=v
        def items(h):
            return [r for r in out if r['endpoint']==h]
        summary={h:_summary(items(h)) for h in ('H0','H1a','H1b','H2','H2V')}
        summary['H1b_strict']=_summary([r for r in items('H1b') if r['strict_clean']])
        summary['H2_attempted']=_summary([r for r in items('H2') if not r['skip']])
        unique = {(r['id'],r['endpoint']) for r in out}
        assert len(unique)==len(out)
        assert all(r['y'] in (0,1) for r in out)
        a = stats[sec]
        assert a['recovered']==summary['H2']['n']+sum(v for k,v in a.items() if k.startswith('post_filter.'))
        assert len({(r['sid'],r['pair']) for r in items('H2')})==len(items('H2'))
        stats_rates={}
        for numerator,denominator in [('R.cue','recovered'),('R.student_first_repeat','recovered'),
                ('R.contradictory_claim','recovered'),('R.pre_first_tutor','recovered'),
                ('H1a.new_chat','H1a.eligible'),('H1a.new_ai','H1a.eligible'),('H1a.cross','H1a.eligible'),
                ('R.ambiguous','recovered'),('single_canonical_evidence','concepts'),
                ('key.ok','submissions'),('sub.unshown','submissions')]:
            if a[denominator]:
                stats_rates[numerator]={'hits':a[numerator],'base':a[denominator],'rate':a[numerator]/a[denominator]}
        malformed=sum(a['key.'+s] for s in ('malformed_key','malformed_options','score_conflict'))
        n=a['submissions']-a['key.unsupported_format']
        stats_rates['mechanically_broken']={'hits':malformed,'base':n,'rate':malformed/n}
        gate_checks=dict(h2_sessions=summary['H2']['N']>=250, h2_failures=summary['H2']['errors']>=75,
                         h2_permutable=summary['H2']['permutable']>=100, h1b=summary['H1b']['n']>=100)
        z=dict(rows=summary,counts=a,rates=stats_rates,legacy=old[sec],automated_checks=gate_checks)
        report['subjects'][sec]=z
        for k,v in sorted(a.items()): long_rows.append((sec,k,v))
        for h,summ in summary.items():
            for k,v in summ.items(): long_rows.append((sec,h+'.'+k,v))
        print(sec, json.dumps(z,sort_keys=True))
    _write_csv(OUT/'cohort_flow.csv',['section','measure','count'],
               (dict(section=s,measure=k,count=v) for s,k,v in long_rows))
    _json(OUT/'gate0_diagnostics.json', report)
    with open(OUT/'sb_rows.jsonl.part','w',encoding='utf8') as f:
        for sec in ('quant','verbal'):
            for r in bysec[sec]:
                f.write(json.dumps(r,separators=(',',':'))+'\n')
    (OUT/'sb_rows.jsonl.part').replace(OUT/'sb_rows.jsonl')
    print('Audit sample strata:',report['packet'])


if __name__=='__main__':
    main()
