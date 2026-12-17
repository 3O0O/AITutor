"""No score or plaintext access. Audit copied job accounting and throughput locally."""
from gate import *
from lineage import checksum
def sacct(path,kind):
 # Supplied AFTER authorized job. File layout JobIDRaw|State|ExitCode|ElapsedRaw|AllocTRES, no header.
 rows=[v.rstrip('|').split('|')for v in path.read_text().splitlines()if v.strip()]
 rows=[x for x in rows if '.'not in x[0] or x[0].endswith('.batch')]
 assert len(rows)==2
 (job,state,exit,sec,tres),(step,state2,exit2,sec2,tres2)=sorted(rows)
 assert job.isdigit()and step==job+'.batch' and state==state2=='COMPLETED'and exit==exit2=='0:0'
 assert 'gres/gpu=1'in tres.split(',') and 0<int(sec)<=dict(teach=900,probe=240,remaining=2100)[kind] and 0<=int(sec2)<=int(sec)+1
 return dict(job=job,seconds=int(sec),accounting=checksum(path))
def audit_run(p,kind):
 t=sacct(p/'accounting.psv',kind)
 cfg=get(p/'stage.json')
 seal=dict((v,u)for u,v in (row.split('  ',1)for row in (p/'results.sha256').read_text().splitlines()))
 assert checksum(p/'run_record.json')==seal['run_record.json']
 assert get(p/'run_record.json')==dict(job=t['job'],stage=kind,bundle=checksum(p/'stage.sha256'))
 if kind=='probe':assert checksum(p/'probe_metrics.json')==seal['probe_metrics.json']
 assert cfg['stage']==kind and t['seconds']<=cfg['ceiling_seconds']
 return t
def throughput(teach,probe):
 a=audit_run(teach,'teach');b=audit_run(probe,'probe')
 assert a['job']!=b['job']
 r=get(probe/'probe_metrics.json')
 assert r['n']==960 and 0<=r['truncated']<=960 and 0<=r['closed']<=960
 assert 0<r['tokens']<=960*1664 and 0<r['peak_mib']<81920
 assert checksum(probe/'outputs/b00.json')==r['sha256']
 elapsed=r['elapsed_block_s']
 assert 0<elapsed<=b['seconds']+1
 overhead=max(0,b['seconds']-elapsed)
 forecast=math.ceil(overhead+7*elapsed*1.10+30)
 spent=a['seconds']+b['seconds']
 limit=((2120-spent-20)//60)*60
 return dict(teach=a,probe=b,elapsed_block_s=elapsed,peak_mib=r['peak_mib'],truncated=r['truncated'],closed=r['closed'],tokens=r['tokens'],probe_sha=checksum(probe/'probe_metrics.json'),projection=forecast,spent=spent,remaining_limit=limit,passed=forecast<=limit)
if __name__=='__main__':print(json.dumps(throughput(Path(sys.argv[1]),Path(sys.argv[2])),sort_keys=True))
