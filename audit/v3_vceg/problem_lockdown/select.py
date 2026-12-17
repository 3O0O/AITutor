from pathlib import Path
import json,random,gzip,hashlib
p=Path('../root_cause_mining')
labels=json.loads((p/'all_labels.json').read_bytes())
known={int(i) for i in json.loads((p/'sealed/source_answers.json').read_bytes())}
assert len(known)==336
a=[];pool={}
for l in gzip.open(p/'allowed.jsonl.gz'):
 r=json.loads(l)
 if r.get('panel') not in ('115316','115424','115721') or r['tutor']!='TR' or r['arm']!='N':continue
 i=r['idx'];assert i in known
 f=labels['%s|TR|N|%d'%(r['panel'],i)]
 if f['E'] not in 'AMGDL':continue
 n=f['turn'];t=r['turns']
 assert n>=3 and n%2 and f['quote'] in t[n-1]['content'] and t[n-1]['role']=='student'
 a.append(dict(idx=i,panel=r['panel'],family=f['family'],problem=r['problem'],quote=f['quote'],turns=t[:n],native=t[n]['content'] if n<len(t) else None))
assert len(a)==len(set(q['idx'] for q in a))==143
rng=random.Random(621041);rng.shuffle(a)
for n,q in enumerate(a):
 token='P%03d'%(n+1);pool[token]=q
for i in range(3):
 packet=[dict(id=k,dialogue=[[t['role'][0],t['content']] for t in q['turns']],quote=q['quote']) for k,q in list(pool.items())[i::3]]
 Path('blind/author%d.json'%i).write_text(json.dumps(packet,ensure_ascii=False))
 print(i,len(packet),sum(len(str(x)) for x in packet))
Path('sealed/pool.json').write_text(json.dumps(pool,ensure_ascii=False))
