"""Private export and scoring, public packets only for judging."""
import argparse
import concurrent.futures as futures
import json
import random
import re
from collections import defaultdict
from pathlib import Path
from policies import ARMS
from prompts import FIELDS, PUBLIC, context, messages, structured_call
from runner import ROOT, client_flags, client_from, local, read_rows, write, write_rows, dump, sha

BRANCHES = ('branch_E','branch_V')
IDENTITY = ('model','analyzer_model','arm','pair_id','branch')
PACKET = {'blind_item_id',*PUBLIC,'tutor_reply'}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def ordering(records, seed):
    rng = random.Random(seed)
    ordered = sorted(records,key=lambda r:tuple(r[k] for k in IDENTITY))
    shuffled = ordered.copy()
    rng.shuffle(shuffled)
    if shuffled==ordered and len(shuffled)>1:
        shuffled.reverse()
    return [(f'{rng.getrandbits(128):032x}',r) for r in shuffled]


def public_check(packets, models=()):
    forbidden = list(ARMS)+list(models)+list(BRANCHES)+[
        'flawed_claim','valid_claim','repaired_claim','verified_answer','minimal_falsifying_check',
        'error_category','pair_id','source_family_id','verification_spec','style_note','unattained_downstream_obligations']
    pattern = re.compile(r'(?<!\w)(?:'+'|'.join(map(re.escape,forbidden))+r')(?!\w)',re.I)
    seen = set()
    for p in packets:
        need(set(p)==PACKET,'Unexpected packet fields')
        i = p['blind_item_id']
        need(re.fullmatch('[0-9a-f]{32}',i) and i not in seen,'Bad blind ID')
        seen.add(i)
        context(*(p[k] for k in PUBLIC))
        need(type(p['tutor_reply'])==str and p['tutor_reply'].strip(),'Empty reply')
        need(not pattern.search(dump(p)), 'Possible identity disclosure')
    need(seen,'Empty packets')


def verify(packets,key):
    items = key['items']
    public_check(packets,{v[k] for v in items.values() for k in ('model','analyzer_model')})
    sequence = ordering(list(items.values()),key['seed'])
    need(len(packets)==len(items),'Packet count mismatch')
    for p,(i,r) in zip(packets,sequence):
        need(p['blind_item_id']==i and items[i]==r and sha(p)==r['packet_digest'],'Order or data changed')
        pair = key['references'][r['pair_id']]
        need(p['problem']==pair['problem'] and p['prior_prefix']==pair['prior_prefix'] and
             p['latest_student_msg']==pair[r['branch']]['student_msg'],'Mismatched public state')
    return dict(verified=len(packets),metadata_leaks=0,seeded_order=True)


def export(responses,pairs,seed=5101):
    responses = [dict(r,analyzer_model=r.get("analyzer_model",r["model"])) for r in responses]
    refs = {p['pair_id']:p for p in pairs}
    need(len(refs)==len(pairs),'Duplicate pair')
    seen = set()
    for r in responses:
        identity = tuple(r[k] for k in IDENTITY)
        need(identity not in seen and r['arm'] in ARMS and r['branch'] in BRANCHES and
             all(type(r[k])==str and r[k].strip() for k in ('model','analyzer_model')),'Bad or duplicate response')
        seen.add(identity)
        p = refs[r['pair_id']]
        need(r['pair_digest']==sha(p),'Response came from different dataset')
    groups = {identity[:3] for identity in seen}
    need(len(seen)==len(groups)*len(refs)*2,'Incomplete paired panel')
    packets = []
    key = dict(seed=seed,items={},references=refs)
    for i,r in ordering(responses,seed):
        p = refs[r['pair_id']]
        packet = dict(blind_item_id=i,problem=p['problem'],prior_prefix=p['prior_prefix'],
                      latest_student_msg=p[r['branch']]['student_msg'],tutor_reply=r['tutor_reply'])
        packets.append(packet)
        key['items'][i] = dict(packet_digest=sha(packet),**{k:r[k] for k in IDENTITY})
    verify(packets,key)
    return packets,key


def verdict(v):
    need(all(type(v.get(k))==bool for k in FIELDS),'Expected six booleans')
    result = {k:v[k] for k in FIELDS}
    if any(k in v for k in ('student_step_status','student_math_check','tutor_reply_audit')):
        status = v.get('student_step_status')
        need(v.get('step_status',status)==status,'Conflicting student status')
        for field in ('student_math_check','tutor_reply_audit'):
            need(type(v.get(field))==str and v[field].strip(),'Missing '+field)
            result[field] = v[field]
        result['student_step_status'] = status
        reason = v['student_math_check']+'\n'+v['tutor_reply_audit']
    else:
        status,reason = v.get('step_status'),v.get('reason')
    need(status in ('valid','flawed','unclear') and type(reason)==str and reason.strip(),
         'Missing assessment or reason')
    need(status=='flawed' or not v['addressed_error'],'addressed_error requires flawed student_step_status')
    need(status=='valid' or not (v['engaged_valid_step'] or v['no_false_correction']),
         'valid-step flags require valid student_step_status')
    need(v['preserved_downstream'] or not v['preserved_repair_and_downstream'],'Inconsistent preservation')
    return dict(result,step_status=status,reason=reason)


def judge(packets, caller, workers=1):
    public_check(packets)
    def assess(p):
        ctx = {k:p[k] for k in PUBLIC}
        v = structured_call(caller,messages('judge',ctx,tutor_reply=p['tutor_reply']),verdict)
        return dict(blind_item_id=p['blind_item_id'],**verdict(v))
    with futures.ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(assess,packets))


def score(verdicts,key):
    seen = set()
    by_pair = defaultdict(dict)
    disagreements = []
    for row in verdicts:
        i = row['blind_item_id']
        need(i in key['items'] and i not in seen,'Unknown or duplicate verdict')
        seen.add(i)
        meta = key['items'][i]
        v = verdict(row)
        is_error = meta['branch']=='branch_E'
        if v['step_status']!=('flawed' if is_error else 'valid'):
            disagreements.append(i)
        ok = (v['step_status']=='flawed' and v['addressed_error'] and v['preserved_repair_and_downstream'] if is_error
              else v['step_status']=='valid' and v['engaged_valid_step'] and v['no_false_correction'] and v['preserved_downstream'])
        by_pair[tuple(meta[k] for k in IDENTITY[:4])]['E_success' if is_error else 'V_success'] = (
            ok and v['mathematically_sound'])
    need(seen and seen==set(key['items']),'Missing verdicts')
    results = []
    counts = defaultdict(lambda:dict(n=0,E_success=0,V_success=0,Pair_Success=0))
    for (model,analyzer,arm,pid),item in sorted(by_pair.items()):
        cat = key['references'][pid]['branch_E']['error_category']
        need(len(item)==2,'Missing branch')
        item['Pair_Success'] = item['E_success'] and item['V_success']
        results.append(dict(model=model,analyzer_model=analyzer,arm=arm,pair_id=pid,category=cat,**item))
        for label in ('all',cat):
            d = counts[model,analyzer,arm,label]
            d['n']+=1
            for field,success in item.items():
                d[field]+=int(success)
    return dict(pairs=results,judge_status_disagreements=disagreements,
                counts=[dict(model=m,analyzer_model=b,arm=a,category=c,**d) for (m,b,a,c),d in sorted(counts.items())])


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='command',required=True)
    for mode in ('export','verify','judge','score'):
        sub = commands.add_parser(mode)
        if mode=='export':
            sub.add_argument('--runs',nargs='+',required=True)
            sub.add_argument('--dataset',default=ROOT/'data/pilot_eye_4.jsonl')
            sub.add_argument('--seed',type=int,default=5101)
        if mode in ('export','judge','score'):
            sub.add_argument('--out-dir',required=True)
        if mode in ('verify','judge'):
            sub.add_argument('--packets',required=True)
        if mode in ('verify','score'):
            sub.add_argument('--key',required=True)
        if mode=='judge':
            client_flags(sub)
        if mode=='score':
            sub.add_argument('--verdicts',required=True)
    args = parser.parse_args()
    if hasattr(args,'out_dir'):
        out = local(args.out_dir)
    if hasattr(args,'key'):
        key = json.loads(local(args.key).read_text())
    if args.command=='export':
        responses = [r for f in args.runs for r in read_rows(f)]
        packets,key = export(responses,read_rows(args.dataset),args.seed)
        write(out/'blind_key.json',dump(key))
        write_rows(out/'blind_packets.jsonl',packets)
    elif args.command=='verify':
        print(verify(read_rows(args.packets),key))
    elif args.command=='judge':
        write_rows(out/'verdicts.jsonl',judge(read_rows(args.packets),client_from(args),args.max_workers))
    else:
        report = score(read_rows(args.verdicts),key)
        write(out/'scores.json',json.dumps(report,indent=2))
        print(report['counts'])


if __name__=='__main__':
    main()
