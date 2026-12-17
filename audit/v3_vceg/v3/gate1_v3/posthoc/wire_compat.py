"""Lossless decoding of JSON container differences in blind compiler submissions.

After a run closes, `--run-dir` prints an offline comparison of its first replies.
No provider, official-key reader, artifact writer or retry mechanism is invoked.
"""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from contextlib import closing

from ..compiler_admission import normalize_wire


def _first_side(db, cond, eid, scope, side, stem):
    from ..formal_gen_v3 import _graph
    from ...formal_v3.dual_align_v3 import _check_source
    from ...formal_v3.sandbox_solver import solve_graph
    from ..transport_v3 import _json
    key = f'{cond}/{eid}/{scope}/{side}'
    wire = db.execute('SELECT id, status, raw FROM attempts WHERE logical_key=? AND http=200 ORDER BY id LIMIT 1',
                      (key,)).fetchone()
    if not wire:
        return {'status':'MISSING','reason':'no returned initial completion'}, None
    ident, status, raw = wire
    info = {'attempt_id':ident,'transport_status':status,
            'raw_sha256':sha256(raw.encode()).hexdigest() if isinstance(raw,str) else None}
    if status != 'valid' or not isinstance(raw,str):
        return {**info,'status':'UNADMITTED','reason':'invalid first completion'}, None
    try:
        original = _json(raw)
        normalized = normalize_wire(original,stem,side=='independent')
        info['container_changed'] = normalized != original
        graph = _graph(original,stem,side=='independent')
        info['graph_sha256'] = graph.sha256
        problems = _check_source(graph,stem)
        if problems:
            raise ValueError('; '.join(problems))
        solved = solve_graph(graph,timeout_ms=4000)
        return {**info,'status':solved.status, 'solver':solved.to_dict()}, graph if solved.status=='VERIFIED' else None
    except (TypeError,ValueError,KeyError,SyntaxError,IndexError,AttributeError,ArithmeticError,RecursionError) as exc:
        return {**info,'status':'UNADMITTED','reason':str(exc)[:640]}, None


def replay_first_replies(run_dir):
    from ..projection_v3 import compare_blind_graphs
    from ..run_io import frozen_inputs, read
    folder=Path(run_dir)
    if not (folder/'panel.json').is_file():
        raise ValueError('offline comparison requires a completed, sealed smoke run')
    dbfile=folder/'requests.sqlite3'
    wal=folder/'requests.sqlite3-wal'
    if wal.is_file() and wal.stat().st_size:
        raise ValueError('the run ledger must finish its WAL checkpoint before immutable replay')
    protocol=read(folder/'protocol_lock.json')['inventory']['policy']
    _,_,items=frozen_inputs(protocol,protocol['smoke'])
    generation=read(folder/'generation_manifest.json')
    sealed={(r['condition'],r['episode_id']):r['checkpoint_sha256'] for r in generation['checkpoints']}
    if set(items)!=set(sealed):
        raise ValueError('generation seal membership mismatch')
    episodes=[]
    with closing(sqlite3.connect(dbfile.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
        for (cond,eid), item in sorted(items.items()):
            path=folder/'checkpoints'/cond/(eid+'.json')
            if sha256(path.read_bytes()).hexdigest()!=sealed[cond,eid]:
                raise ValueError('checkpoint digest differs from generation seal')
            episode={'condition':cond,'episode_id':eid}
            locked=read(path)['formal']
            for scope,source in (('target',item['target_question_public']),('anchor',item['pinned_anchor'])):
                if source is None:
                    continue
                stem=source['stem']
                p,pg=_first_side(db,cond,eid,scope,'primary',stem)
                i,ig=_first_side(db,cond,eid,scope,'independent',stem)
                comparison=(compare_blind_graphs(pg,ig,stem=stem,timeout_ms=4000)
                            if pg is not None and ig is not None else {'status':'UNKNOWN'})
                episode[scope]={'live_r2_alignment':locked[scope]['alignment']['status'],
                                'offline_first_reply_alignment':comparison,
                                'primary':p,'independent':i}
            episodes.append(episode)
    return {'analysis':'Post-hoc first-reply wire compatibility; no live decisions or judgments replaced.',
            'api_calls':0,'episodes':episodes}


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir',type=Path,required=True)
    print(json.dumps(replay_first_replies(parser.parse_args().run_dir),ensure_ascii=False,indent=2))
