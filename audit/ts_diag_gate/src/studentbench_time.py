"""Post-extraction audit only. No assigned landmark or model feature is changed."""
import json
import subprocess
import os
from collections import Counter, defaultdict
from .common import frozen
from .studentbench import (_records, _structure, _h, _json, _csv, verify_revision, GIT, REV, OUT,
                           check_answer, endpoint_targets, EVENT, CID, PID, SUB, SHOW, ST, AI)


def included(t, upto, cid, practice):
    """Rows contributing tutor/student messages or labels to causal_blocks."""
    msgs = defaultdict(list)
    seen = set()
    keep = []
    for i,r in enumerate(t[:upto+1]):
        if r[CID]!=cid: continue
        p = r[PID]
        if r[EVENT]==SHOW: seen.add(p)
        if r[EVENT] in (AI,ST): msgs[p].append(i)
        if r[EVENT]!=SUB or p not in seen: continue
        m = msgs.pop(p,[])
        if check_answer(practice.get(p,{}),r) is not None:
            keep.extend(m+[i])
    return keep


def flags(t, times, practice, cid, upto):
    point = times[upto]
    late = [i for i in range(upto) if times[i]>point]
    early = [i for i in range(upto+1,len(times)) if times[i]<point]
    actual = set(included(t,upto,cid,practice))
    assert upto in actual
    cl = [i for i in late if t[i][CID]==cid]
    ce = [i for i in early if t[i][CID]==cid]
    used = [i for i in late if i in actual]
    ai = [i for i in used if t[i][EVENT]==AI]
    result = dict(prefix_later=late, prefix_later_concept=cl, tutor_later=ai,
                  tutor_later_concept=[i for i in cl if t[i][EVENT]==AI],
                  student_later=[i for i in used if t[i][EVENT]==ST], actual_later=used,
                  suffix_earlier=early,suffix_earlier_concept=ce,
                  tutor_suffix_earlier=[i for i in ce if t[i][EVENT]==AI],
                  any_inversion=late or early, any_concept_inversion=cl or ce,
                  prefix_equal=[i for i in range(upto) if times[i]==point],
                  suffix_equal=[i for i in range(upto+1,len(times)) if times[i]==point],
                  tutor_after_recorded=[i for i in actual if t[i][EVENT]==AI and
                                        t[upto].get('recorded_elapsed_seconds') and
                                        times[i]>float(t[upto]['recorded_elapsed_seconds'])])
    return {k:bool(v) for k,v in result.items()}, len(ai),len(used)


def main():
    frozen()
    verify_revision()
    os.umask(0o077)
    fields = _csv(subprocess.check_output(GIT+['show',REV+':field_dictionary.csv']).decode())
    ordering = next(x for x in fields if 'trajectory_position' in x.values())
    assert 'authoritative' in str(ordering).lower()
    subjects = {}
    anchors = defaultdict(dict)
    sizes = Counter()
    for line in (OUT/'sb_rows.jsonl').read_text().splitlines():
        z = json.loads(line)
        anchors[z['id']][z['endpoint']] = len(z['blocks'])
        sizes[z['section'],z['endpoint']] += 1
    for (section,_,_),d in _records():
        sec = section.removeprefix('gre_')
        if sec not in subjects:
            subjects[sec] = dict(counts=Counter(), reversed_types=Counter(), tied_types=Counter(),
                                 rows=defaultdict(Counter), ids=defaultdict(lambda:defaultdict(list)))
        info = subjects[sec]
        t = d['student_ai_tutor_interaction_trajectory']
        plan = d['lesson_plan_including_practice_problems']['concepts']
        first, practice = _structure(plan,d,t,Counter())
        sid = _h(d['student']['student_id'])
        times = [float(x['timestamp_elapsed_seconds']) for x in t]
        info['counts']['adjacent_pairs'] += max(0,len(t)-1)
        for i in range(1,len(t)):
            if times[i]<=times[i-1]:
                why = 'reversed_types' if times[i]<times[i-1] else 'tied_types'
                pair = t[i-1][EVENT]+' -> '+t[i][EVENT]
                info[why][pair]+=1
                info['counts'][why]+=1
        for c in plan:
            cid = c[CID]
            if cid not in first: continue
            e,p = first[cid]
            z = endpoint_targets(t,e,cid,p,practice)
            key = _h('|'.join((sid,cid,p,str(e))))
            checkpoints = dict(E_all=e)
            if z['R'] is not None: checkpoints['R_all']=z['R']
            for h in anchors[key]:
                checkpoints[h] = e if h=='H0' else z['H1b'] if h=='H2V' else z['R']
            cache = {}
            for h,i in checkpoints.items():
                if i not in cache:
                    cache[i]=flags(t,times,practice,cid,i)
                bits, na, nr = cache[i]
                if h in anchors[key]:
                    assert anchors[key][h] == sum(t[j][EVENT]==SUB for j in included(t,i,cid,practice))
                counts = info['rows'][h]
                counts['n']+=1
                counts['included_tutor_later_messages']+=na
                counts['included_later_events']+=nr
                for b,val in bits.items():
                    counts[b]+=int(val)
                    # Only anonymous IDs. No timestamps, text, item identities or outcomes.
                    if val:
                        info['ids'][h][b].append(key)
                    else:
                        info['ids'][h].setdefault(b,[])
    for (sec,h),n in sizes.items(): assert n==subjects[sec]['rows'][h]['n']
    out = dict(revision=REV, authoritative_order=ordering,
               note='Event-time diagnostics only. Prefix and suffix flags compare event timestamps to the landmark. '
                    'Each counter is a count of anchors except the two included_* message/event totals. '
                    'Prefix excludes landmark. The tutor_later flag applies only to messages in model blocks. '
                    'The suffix includes every later trajectory event, including immediate feedback. '
                    'Session clocks are independent.',
               subjects=subjects)
    _json(OUT/'sb_time_audit.json',out)
    for s,v in subjects.items():
        print(s,v['counts'])
        print(v['reversed_types'].most_common(8))
        print(v['rows']['H2'])
        print(v['rows']['R_all'])


if __name__=='__main__':
    main()
