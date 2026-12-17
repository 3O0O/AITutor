"""Reproduce local CPU replay, blinded development examples and cache commitments.

Run from h100_benchmarks with ../.venv/bin/python -B -m wave18_candidate.replay_evidence
--fetch --out wave18_candidate/evidence/reproduced. The private input snapshot
exists only in a temporary directory. No pilot reply is exported or generated.
"""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
from unittest.mock import patch

from . import manifest, replay_order6 as offline
from .english_edit import sha
from .pilot128 import Handles, paired, GENERAL, MATH, TUTOR
from .public_cache import PublicSpecCache, canonical
from .wave3_hash import ROOT, code_hash


def cache_check(work):
    from .test_bounded_pilot import Fake, StubTokenizer, record
    stats = {}
    for model in (GENERAL, TUTOR):
        a, b = Fake(MATH), Fake(GENERAL)
        roles = Handles(model, (a, b), b, StubTokenizer())
        path = work / (model+'.sqlite')
        row = record()
        cold, first = paired(row, roles, PublicSpecCache(path), '1'*64)
        row.update(solution='OTHER', teacher='OTHER')
        row['history'][0].update(solution='OTHER', teacher='OTHER')
        warm, second = paired(row, roles, PublicSpecCache(path), '1'*64)
        assert cold['receipt'] and cold['b'] != cold['vceg']
        assert canonical(cold).encode() == canonical(warm).encode()
        assert first['cache_hits'] == 0 and second['cache_hits'] == 1
        assert all('NEVER_' not in p and 'OTHER' not in p for p in a.prompts + b.prompts)
        stats[model] = [dict(full=sha(canonical(r)), receipt=sha(canonical(r['receipt'])),
                             hits=t['cache_hits'], calls=t['costs']['vceg']['calls'])
                        for r,t in ((cold,first),(warm,second))]
    return stats


def run(root, work, out):
    out.mkdir(parents=True, exist_ok=True)
    def save(name, data):
        (out/name).write_text(json.dumps(data,indent=2,ensure_ascii=True,sort_keys=True)+'\n')

    save('cache_equality.json', cache_check(work))
    checks = dict(code_sha256=code_hash(), manifest_sha256=manifest.MANIFEST_SHA256)
    def no_inference(*args):
        raise AssertionError("unexpected compiler request for frozen assignment")
    for model in (GENERAL, TUTOR):
        records = manifest.load_direct(root, model)
        checks[model] = Counter(offline.compile_math_pair(no_inference,'target',r['question'],{})
                                ['alignment']['reason'] for r in records.values())
    save('public_screen.json',checks)
    pilot = set(records)
    propose = offline.propose
    emitted = {}
    def observe(ledger, context, tokenizer, writer):
        result = propose(ledger, context, tokenizer, writer)
        key = context['episode_id']
        if result['receipt'] and key not in pilot:
            emitted[key] = result['hint'],result['receipt']['receipt_sha256']
        return result
    with patch.object(offline, 'propose', observe):
        rows = offline.replay(root)
    save('order6_replay.json', rows)
    assert {r['key']:r['emitted_sha256'] for r in rows['non_pilot_rows'] if r['edited']} == {
        k:sha(v[0]) for k,v in emitted.items()}
    db = root/'outputs/mtb'/GENERAL/'direct/generations.sqlite'
    review, index = [], {}
    with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)) as con:
        for k,(hint,proof) in emitted.items():
            raw, q, history = con.execute("""SELECT json_extract(record,'$.text'),
                json_extract(record,'$.score_context.question'),json_extract(record,'$.score_context.history')
                FROM results WHERE key=?""", (k,)).fetchone()
            public = manifest.public_context(q,json.loads(history))
            uid = sha('wave18-order6-replay/'+code_hash()+k)
            texts = sorted([raw,hint], key=lambda t:sha(uid+t))
            review.append(dict(id=uid,replies=texts,**public))
            index[uid] = dict(key=k,edited_index=texts.index(hint),receipt_sha256=proof)
    save('development_key.private.json',index)
    (out/'development_key.private.json').chmod(0o600)
    (out/'development_blind.jsonl').write_text(''.join(
        canonical(r)+'\n' for r in sorted(review,key=lambda r:r['id'])))
    print(rows['summary'],len(review),'non-pilot pairs')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--snapshot',type=Path)
    group.add_argument('--fetch',action='store_true')
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        work = Path(folder)
        if args.fetch:
            from phase1_sync import fetch
            mtb = Path('outputs/mtb')
            fetch([mtb/m/'direct'/name for m in (GENERAL,TUTOR)
                   for name in ('complete.json','generations.sqlite')] +
                  [mtb/GENERAL/'controllers/receipts.sqlite'], work)
        run(args.snapshot or work, work, args.out)
