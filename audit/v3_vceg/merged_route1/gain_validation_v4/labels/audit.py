"""Assessment robustness checks. No responses or answer strings leave extraction.
Default: from the pinned reduced counts, verify summary. --extract: also verify parquet.
--write deliberately regenerates only the local derived outputs.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
from fractions import Fraction as F
from functools import lru_cache

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RAW = ROOT/'external/inputs'
ROSTER = ROOT/'external/roster/frozen.txt'
LEDGER = HERE/'projection.jsonl'
REPORT = HERE/'audit.json'
HASH = {
    'math500.jsonl': '35dc41080a3680858b27fa7e0533d2d547825316fc5dafe5d316f4ccc5a06132',
    'hazy8.parquet': '35d7ee96d920c999f97b4dfc105548c0756b6b65149e8f4b0bea121e991bd66d',
    'hazy70.parquet': '702475f8d7d4795492f725ba9069fff334a3be1efc3a9163549660595c26f886',
    'frozen.txt': '5760c7fbdf4c614241e07ce27ee535df5134933e621ffc90825302acdebf7fc9',
}
MODELS = ('8', '70')
SLOTS = (16, 32, 64, 80)
MEASURES = ('B_minus_A_pp', 'G_forward', 'G_reverse', 'G_half_sum')
UNKNOWN = frozenset(['none', 'null', 'n/a', 'unknown', 'cannot determine', 'not enough information',
                     'not provided', 'not available', 'no answer', 'undetermined', 'indeterminate'])


def check(test, msg):
    if not test:
        raise ValueError(msg)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def verify(f):
    b = f.read_bytes()
    check(sha(b) == HASH[f.name], f.name)
    return b


def kind(s):
    if s is None:
        return 'null'
    if not s.strip():
        return 'empty'
    if s.strip().casefold() in UNKNOWN:
        return 'placeholder'
    return 'other_text'


def number(s):
    if not isinstance(s, str):
        return None
    t = s.strip()
    if len(t) > 150 or not re.fullmatch(r'[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)', t):
        return None
    return F(t)


def bits(values):
    return ''.join('1' if x else '0' for x in values)


def reduced(r, bank):
    """Project the complete 100 slots. Conflict indices are 0-based within item."""
    prefix = 'Problem: '
    suffix = "\n\nPlease solve this step by step, then output your answer on a new line as 'The answer is: X'"
    prompt = r['instruction']
    stem = prompt.removeprefix(prefix).removesuffix(suffix)
    check(prompt == prefix+stem+suffix and stem in bank, 'unmatched prompt')
    q = bank[stem]
    check(r['answer'] == q['solution'] and r['level'] == q['level'], 'reference solution/level')
    if 'problem' in r:
        check(r['problem'] == prompt, 'wrapped problem')
    for name in ['solution','unique_id','subject']:
        if name in r:
            check(r[name] == q[name], 'reference '+name)
    gold = q['answer'].strip()
    check(len(gold) > 0, 'reference short answer')
    samples, ext, marks = (r[k] for k in ['samples','extracted_answers','answer_correct'])
    check(len(samples) == len(ext) == len(marks) == 100, 'slots')
    check(all(isinstance(s, str) and s.strip() for s in samples) and
          all(x is None or isinstance(x, str) for x in ext) and
          all(type(v) is bool for v in marks), 'slot schema')
    check(len(set(zip(samples, marks))) == len(set(samples)), 'same full text, different mark')
    groups = defaultdict(list)
    for i, s in enumerate(ext):
        groups[s].append(i)
    conflicts = [ii for s, ii in groups.items() if len({marks[i] for i in ii}) > 1]
    check(all(kind(ext[ii[0]]) == 'other_text' for ii in conflicts), 'unexpected conflict on missing values')
    missing = {t:[i for i, e in enumerate(ext) if kind(e)==t] for t in ['null','empty','placeholder']}
    integer_gold = re.fullmatch('-?(?:0|[1-9][0-9]*)',gold) is not None
    numeric = ''.join('?' if not integer_gold or number(s) is None else str(int(number(s)==F(gold)))
                      for s in ext)
    return dict(id=q['unique_id'], groups=len(groups), conflicts=conflicts,
                missing=missing, duplicate_full_text=100-len(set(samples)),
                integer_gold=integer_gold, published=bits(marks),
                exact=bits((s or '').strip()==gold for s in ext), numeric=numeric)


def extract():
    import pyarrow.parquet as pq
    bank = {r['problem']:r for r in map(json.loads, verify(RAW/'math500.jsonl').splitlines())}
    check(len(bank) == len({r['unique_id'] for r in bank.values()}) == 500, 'MATH-500 IDs')
    projected = []
    for m in MODELS:
        f = RAW/('hazy'+m+'.parquet')
        verify(f)
        p = pq.ParquetFile(f)
        cols = ['instruction','answer','level','samples','answer_correct','extracted_answers']
        if m == '70':
            cols += ['unique_id','subject','problem','solution']
        check(p.metadata.num_rows == 500, 'Parquet coverage')
        for batch in p.iter_batches(batch_size=20, columns=cols, use_threads=False):
            for r in batch.to_pylist():
                projected.append(dict(model=m, **reduced(r, bank)))
    projected.sort(key=lambda r:(int(r['model']), r['id']))
    return ''.join(json.dumps(x, separators=(',',':'))+'\n' for x in projected).encode()


def counts(string):
    return tuple(string[i:i+16].count('1') for i in SLOTS)


@lru_cache(None)
def score(a, b):
    check(0 <= a <= 16 and 0 <= b <= 16, 'slot counts')
    d = F(b-a,16)*100
    g = F(100*(b-a), 16-a if b > a else 16)
    rev = F(100*(a-b), 16-b if a > b else 16)
    return d, g, rev, (g+rev)/2


@lru_cache(None)
def both(c):
    return tuple((x+y)/2 for x,y in zip(score(*c[:2]), score(*c[2:])))


def sensitivity(r):
    """Exact range over every itemwise resolution of discordant exact groups."""
    base = list(r['published'])
    for indices in r['conflicts']:
        for i in indices:
            base[i] = '0'
    options = {counts(''.join(base))}
    for indices in r['conflicts']:
        inc = tuple(sum(j<=i<j+16 for i in indices) for j in SLOTS)
        options |= {tuple(a+b for a,b in zip(c,inc)) for c in options}
    bounds = tuple((min(v),max(v)) for v in zip(*(both(c) for c in options)))
    return bounds


def means(scores):
    return {k:round(float(sum(x)/len(x)),8) for k,x in zip(MEASURES,zip(*scores))}


UNIT = 720720  # LCM(1,...,16), represent 1/UNIT of a gain unit (not point).
OBJECTIVES = (1,3)


@lru_cache(None)
def integer_score(a,b,index):
    return int(score(a,b)[index]*(2*UNIT)/100)


@lru_cache(None)
def changes(a,b,index):
    """Pareto frontier over reachable slot counts. No need for canceling flips."""
    current = integer_score(a,b,index)
    best = [0]*33
    for x in range(17):
        for y in range(17):
            k = abs(x-a)+abs(y-b)
            best[k] = max(best[k],current-integer_score(x,y,index))
    best_so_far = 0
    frontier = []
    for cost,gain in enumerate(best):
        if gain>best_so_far:
            frontier.append((cost,gain))
            best_so_far = gain
    return current,tuple(frontier)


def minimum_flips(cells,index,threshold_points=2):
    """Minimum arbitrary label changes to obtain mean score <= threshold.
    No access to which labels are wrong. This is an adversarial sensitivity only.
    """
    check(index in OBJECTIVES and threshold_points>=0, 'invalid flip target')
    profiles = [changes(a,b,index) for a,b in cells]
    original = sum(x for x,_ in profiles)
    cutoff = (threshold_points*len(cells)*(2*UNIT))//100
    if original<=cutoff:
        return 0
    budget=64
    while True:
        # dp[k] is the best reduction with AT MOST k changes so far.
        dp=[0]*(budget+1)
        for _,frontier in profiles:
            prev=dp[:]
            for cost,gain in frontier:
                for k in range(cost,budget+1):
                    dp[k]=max(dp[k], prev[k-cost]+gain)
        for k,d in enumerate(dp):
            if original-d<=cutoff:
                return k
        check(budget < len(cells)*16, 'can always tie both sides')
        budget*=2


def panel(rows):
    by = defaultdict(list)
    for r in rows:
        old = r['published']
        n = r['numeric']
        def add(name, values):
            by[name].append(counts(values))
        add('original', old)
        add('exact_string', r['exact'])
        add('numeric_override', ''.join(v if v!='?' else u for u,v in zip(old,n)))
        if r['integer_gold']:
            add('integer_gold_published', old)
            add('integer_gold_numeric_else_miss', n.replace('?', '0'))
        if '?' not in n:
            add('all_numeric_published', old)
            add('all_numeric_regraded', n)
        if not r['conflicts']:
            add('no_conflicts', old)
            if not r['duplicate_full_text'] and not any(r['missing'].values()):
                add('strict_subset', old)
        if not r['duplicate_full_text']:
            add('no_duplicates', old)
    by_group = {}
    for name,c in by.items():
        by_group[name] = dict(items=len(c),
                              block1=means(score(*x[:2]) for x in c),
                              block2=means(score(*x[2:]) for x in c),
                              average=means(both(x) for x in c))
    uncertain = [sensitivity(r) for r in rows]
    limits = {key:[round(float(sum(v)/len(rows)),8) for v in zip(*col)]
              for key,col in zip(MEASURES,zip(*uncertain))}
    gs = [[r['published'][i] for i in grp] for r in rows for grp in r['conflicts']]
    absent = {}
    for t in ['null','empty','placeholder']:
        h = [r['published'][i] for r in rows for i in r['missing'][t]]
        absent[t] = dict(n=len(h), hits=h.count('1'))
    pairs = Counter(x+y for r in rows for x,y in zip(r['numeric'],r['published']))
    cells=[pair for c in by['original'] for pair in (c[:2],c[2:])]
    edits={MEASURES[j]:minimum_flips(cells,j) for j in OBJECTIVES}
    return dict(items=len(rows), prompt_solution_match=len(rows), records=100*len(rows),
                measured_slots=len(rows)*64, minimum_arbitrary_flips_to_at_most_two_points=edits,
                published_hits=sum(r['published'].count('1') for r in rows), missing=absent,
                items_duplicate=sum(bool(r['duplicate_full_text']) for r in rows),
                extra_duplicate_texts=sum(r['duplicate_full_text'] for r in rows),
                items_conflicting=sum(bool(r['conflicts']) for r in rows),
                extraction_groups=sum(r['groups'] for r in rows), groups_conflicting=len(gs),
                slots_conflicting=sum(map(len,gs)),
                min_changes_for_consistency=sum(min(x.count('1'),x.count('0')) for x in gs),
                compare_numeric_published=dict(sorted(pairs.items())),
                scores=by_group, consistent_reassignment_extrema=limits)


def audit(blob):
    frozen = set(verify(ROSTER).decode().splitlines())
    check(len(frozen) == 192, 'roster')
    ledger = list(map(json.loads, blob.splitlines()))
    check(len(ledger)==1000 and len({(r['model'],r['id']) for r in ledger})==1000,'duplicate ID')
    result = dict(source_pins=HASH, projection_sha256=sha(blob),models={})
    for m in MODELS:
        all_rows = [r for r in ledger if r['model']==m]
        sub = [r for r in all_rows if r['id'] in frozen]
        check(len(all_rows)==500 and len(sub)==192,'missing roster rows')
        for r in all_rows:
            check(len(r['published'])==len(r['exact'])==len(r['numeric'])==100 and
                  not (set(r['published']+r['exact'])-set('01')) and
                  not (set(r['numeric'])-set('01?')), 'ledger schema')
            seen = set()
            for group in r['conflicts']:
                check(len(set(group)) == len(group) and set(group) <= set(range(100)) and
                      not (seen & set(group)) and {r['published'][i] for i in group} == {'0','1'},
                      'invalid conflict slots')
                seen.update(group)
        result['models'][m] = {'frozen':panel(sub),'all':panel(all_rows)}
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--extract',action='store_true')
    p.add_argument('--write',action='store_true')
    args = p.parse_args()
    blob = extract() if args.extract else LEDGER.read_bytes()
    report = json.dumps(audit(blob),indent=2,allow_nan=False)+'\n'
    if args.write:
        check(args.extract, 'writing requires extraction')
        LEDGER.write_bytes(blob)
        REPORT.write_text(report)
    else:
        check(LEDGER.read_bytes()==blob and REPORT.read_text()==report, 'projection or summary drift')
    print('OK',sha(blob),sha(report.encode()))


if __name__=='__main__':
    main()
