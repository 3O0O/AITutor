"""Read publicly distributed labels. Keep no responses or answer text in the derived ledger."""
import csv,hashlib,sys,json
from collections import defaultdict
from pathlib import Path
import pyarrow.parquet as pq
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from roster import INPUT,ROOT,sha,source,stable
from io import StringIO
SIZES={'math500':500,'aime25':30,'aime26':30,'hmmt_feb_2025':30,'hmmt_feb_2026':33}
SUFFIX="\nPlease reason step by step, and put your final answer within \\boxed{}."
def require(cond,key):
    if not cond: raise ValueError(key)
def rows(f):
    b=INPUT/f
    require(sha(b.read_bytes())==pins[f],f)
    return pq.ParquetFile(b).read(use_threads=False).to_pylist()
def record(label,uid,prompt_sha,marks,ends,texts):
    require(len(marks)==len(ends)==len(texts)==32 and all(x in (0,1) for x in marks),uid)
    require(set(ends)<={'stop','length'} and all(isinstance(t,str) for t in texts),uid)
    require(len(prompt_sha)==64 and (label,uid) not in seen,uid)
    seen.add((label,uid))
    writer.writerow((label,uid,prompt_sha,''.join(str(int(t)) for t in marks),
        ''.join('1' if t=='length' else '0' for t in ends),32-len(set(texts)),sum(not t.strip() for t in texts)))
def q35(key):
    data=rows(key+'-000.parquet')
    require(len(data)==len(set(r['problem'] for r in data))==SIZES[key],key)
    for r in data:
        e=r['extra_info']; uid=str(e['id'])
        require(r['benchmark']==key and e['n']==32 and sum(r['results'])==e['num_correct'],uid)
        require(e['messages']==[dict(role='user',content=r['problem'])] and r['problem'].endswith(SUFFIX),uid)
        if key=='math500':
            require(r['problem']==bank[uid]['problem']+SUFFIX and e['gold_answer']==bank[uid]['answer'],uid)
        record('Q35_'+key,uid,sha(r['problem'].encode()),r['results'],e['finish_reasons'],r['responses'])
def q25(yr):
    data=rows('q25-'+yr+'.parquet')
    D=defaultdict(list)
    for row in data:
        require(row['model_repo']=='Qwen/Qwen2.5-7B-Instruct' and row['model_revision']=='a09a35458c702b33eeacc393d103063234e8bc28'
           and row['benchmark']=='aime'+yr and row['pass_name']=='sample32' and row['model_alias']=='student_init'
           and abs(row['temperature']-.7)<1.e-6 and abs(row['top_p']-.95)<1.e-6 and row['max_tokens']==31744,yr)
        D[row['problem_id']].append(row)
    require(len(D)==30 and len({r['prompt_sha256'] for r in data})==30,yr)
    require(sum(r['correct'] for r in data)=={'24':117,'25':67}[yr],yr)
    for uid,v in sorted(D.items()):
        v.sort(key=lambda r:r['seed'])
        require([r['seed'] for r in v]==list(range(32)),uid)
        require(len({(r['prompt_sha256'],r['problem_sha256'],r['gold_answer']) for r in v})==1,uid)
        record('Q25_aime'+yr,uid,v[0]['prompt_sha256'],[r['correct'] for r in v],
               [r['finish_reason'] for r in v],[r['output_text'] for r in v])
if __name__=='__main__':
    pins=json.loads((HERE/'public_sources.json').read_text())['sha256']
    bank=source()
    output=StringIO()
    seen=set()
    writer=csv.writer(output,lineterminator='\n')
    writer.writerow(('panel','uid','prompt_sha256','correct','capped','duplicate_texts','empty_texts'))
    for k in SIZES: q35(k)
    for y in ['24','25']: q25(y)
    ledger=output.getvalue().encode()
    stable(ROOT/'external'/'public_labels.csv',ledger)
    print(len(seen),'items',len(seen)*32,'ratings',sha(ledger))
