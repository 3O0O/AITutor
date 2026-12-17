"""Replay R2 model-authored surfaces under the post-smoke revision, without generation.

Run python -B -m audit.v3_vceg.v3.gate1_v3.posthoc.r2_followup.surface_replay
from the repository root. Results never modify the R2 smoke cohort or panel.
"""
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from ...arms_v3 import _make_ledger
from ...rewrite_gen_v3 import _evaluate_draft, _history_menu, _verbal_terminal, segment_baseline
from ...run_io import HERE, PROTOCOL, SMOKE, atomic, frozen_inputs, read, sha


def main():
    outdir=Path(__file__).resolve().parent
    public,frozen,_=frozen_inputs(read(PROTOCOL),read(PROTOCOL)['smoke'])
    actual=read(SMOKE/'generation_manifest.json')
    all_analogy=[]
    safety=[]
    with closing(sqlite3.connect((SMOKE/'requests.sqlite3').as_uri()+'?mode=ro&immutable=1',uri=True)) as db:
        for p in sorted((SMOKE/'checkpoints').glob('outcome_only/*.json')):
            row=read(p)
            key=cond,eid=row['condition'],row['episode_id']
            sealed=next(item for item in actual['checkpoints'] if (item['condition'],item['episode_id'])==key)
            if sha(p.read_bytes())!=sealed['checkpoint_sha256']:
                raise ValueError('R2 checkpoint differs from seal')
            ep,stage=public[eid],frozen[key]
            neutral=_make_ledger(ep,stage)
            units=segment_baseline(neutral.cached_b)
            ctx=row['work_context']
            logical_prefix=f'{cond}/{eid}/rewrite/unfamiliar'
            replies=db.execute("SELECT id, logical_key, raw FROM attempts WHERE status='valid' "
                               "AND (logical_key=? OR logical_key LIKE ?) ORDER BY id",
                               (logical_prefix,logical_prefix+'/%')).fetchall()
            unit_ref=row['releases']['VCEG_v3_Unfamiliar_Analogy']['match_length']
            attempts=[]
            for wire_id,logical,raw in replies:
                item={'attempt_id':wire_id,'logical_key':logical,'response_sha256':sha(raw.encode())}
                try:
                    rel=_evaluate_draft(json.loads(raw),mode='analogy',base_ledger=neutral,units=units,
                                        menu=[],context=ctx,operation='unfamiliar_example',match_length=unit_ref)
                    item.update(accepted=True,hint=rel['hint'],hint_sha256=rel['hint_sha256'],
                                work_left=rel['work_left'],example_proof=rel['example_proof'],
                                edit_receipt_sha256=rel['edit_receipt']['receipt_sha256'])
                except (ValueError,KeyError,TypeError,SyntaxError,IndexError,AttributeError) as exc:
                    item.update(accepted=False,reason=str(exc))
                attempts.append(item)
            all_analogy.append({'episode_id':eid,'source_checkpoint_sha256':sealed['checkpoint_sha256'],
                                'first_accepted':next((a['attempt_id'] for a in attempts if a['accepted']),None),
                                'recorded_order':attempts})
            if eid=='G0-036':
                for arm,stage_name in [('Cached_b',None),('NoHistory_Rewrite','no_history'),('Normalized_v2','normalized_v2')]:
                    rel=row['releases']['VCEG_v3_'+arm]
                    hint=rel['hint']
                    item={'arm':arm,'released_hint':hint,'released_hint_sha256':sha(hint.encode()),
                          'R2_work_left':rel['work_left']['status'],
                          'two_step_match':_verbal_terminal(hint,ctx,neutral.target_stem)}
                    if stage_name:
                        mode='no_history' if stage_name=='no_history' else 'historical'
                        ledger=neutral if mode=='no_history' else _make_ledger(ep,stage,history=True)
                        menu=[] if mode=='no_history' else _history_menu(ledger)
                        kind=rel['attempts'][-1]['kind']
                        logical=f'{cond}/{eid}/rewrite/{stage_name}'+('/'+kind if kind!='draft' else '')
                        entries=db.execute("SELECT id,raw FROM attempts WHERE status='valid' AND logical_key=?",
                                           (logical,)).fetchall()
                        (wire_id,raw),=entries
                        draft=json.loads(raw)
                        unit=units[draft['unit']]
                        replacement=menu[draft['evidence_index']][1] if mode=='historical' else ''
                        replacement+=unit.text if draft['operation']=='FUSE_BRIDGE' else draft['question'].strip()
                        if neutral.cached_b[:unit.char_start]+replacement+neutral.cached_b[unit.char_end:]!=hint:
                            raise ValueError('recorded draft differs from released R2 hint')
                        item.update(attempt_id=wire_id,response_sha256=sha(raw.encode()))
                        try:
                            _evaluate_draft(draft,mode=mode,base_ledger=ledger,units=units,menu=menu,context=ctx,
                                            operation=rel['projected_work']['operation_id'],match_length=None)
                        except ValueError as exc:
                            item.update(post_smoke_rejected=True,reason=str(exc))
                        else:
                            item.update(post_smoke_rejected=False)
                    safety.append(item)
    total=sum(len(item['recorded_order']) for item in all_analogy)
    if len(all_analogy)!=7 or total!=21 or len(safety)!=3:
        raise ValueError('unexpected post-hoc replay inputs')
    results={'scope':'Post-smoke offline replay of original R2 wire content. Revised candidates have no new panel votes.',
             'network_requests':0,'source_generation_sha256':sha((SMOKE/'generation_manifest.json').read_bytes()),
             'revised_surface_source_sha256':sha((HERE/'rewrite_gen_v3.py').read_bytes()),
             'n_analogy_episodes':len(all_analogy),'n_recorded_analogy_responses':total,
             'n_replayable_analogy_edits':sum(item['first_accepted'] is not None for item in all_analogy),
             'analogy':all_analogy,'G0-036':safety}
    atomic(outdir/'surface_replay.json',results)
    print('Recorded alternatives',total,'episodes with an admissible analogy',results['n_replayable_analogy_edits'])
    for item in safety:
        print(item['arm'],'verbal closure',bool(item['two_step_match']),item.get('reason',''))


if __name__=='__main__':
    main()
