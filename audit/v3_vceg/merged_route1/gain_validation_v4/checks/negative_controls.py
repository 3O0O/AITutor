"""Synthetic unit tests only. Fixtures remain in memory and never enter external/."""
import copy,hashlib,json,runpy
from pathlib import Path
root=Path(__file__).resolve().parents[1]
test=runpy.run_path(str(root/'protocol'/'audit_draws.py'))
r=test['rule']; verify=test['verify'];d=r['digest']
uids=[f'TEST-ONLY-{i:03d}' for i in range(200)]
pool=('\n'.join(uids)+'\n').encode()
sel=sorted(uids,key=r['h'])[:192]
freeze=('\n'.join(sel)+'\n').encode()
config={k:'unit-test-only' for k in ('dataset_version','model_version','seed_plan','decoder','grader','prompt_version','engine','overlap_audit')}
ch=d(json.dumps(config,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
manifest=dict(configuration=config,pool_sha256=d(pool),frozen_sha256=d(freeze),requests={})
rows=[]
for i,uid in enumerate(sel):
    req={'prompt_sha256':d(uid.encode())};manifest['requests'][uid]=req
    for j,arm in enumerate('AB'):
        req[arm]=list(range(32*i+16*j,32*i+16*(j+1)))
        for k,seed in enumerate(req[arm]):
            text='TEST-'+str(seed)
            rows.append(dict(unique_id=uid,arm=arm,draw=k,seed=seed,prompt=uid,prompt_sha256=req['prompt_sha256'],
                       text=text,text_sha256=d(text.encode()),correct=int(k<8),configuration_sha256=ch,status='complete'))
assert verify(pool,freeze,manifest,rows)==[(8,8)]*192
reject=[]
def bad(label,data,m=manifest):
    try:verify(pool,freeze,m,data)
    except ValueError:reject.append(label);return
    raise AssertionError(label)
bad('missing',rows[:-1]);bad('duplicate',rows+[rows[0]])
for k,v in [('prompt','unfrozen'),('seed',0),('text','modified'),('correct',5),('configuration_sha256',''),('status','error')]:
    bad(k,[rows[0],dict(rows[1],**{k:v})]+rows[2:])
bad('changed pool',rows,dict(manifest,pool_sha256='fake'))
# Equal means cannot rule out overdispersion. One side has fixed count 8, the other is 0 or 16.
adversary=[(8,0),(8,16)]*96
out=r['analyze'](adversary)
alarm=test['audit_dispersion'](adversary)
assert out['raw_B_minus_A_pp']['mean']==0 and out['symmetric_component']['mean']==12.5
assert out['conditional_recommendation_after_protocol_QA'].startswith('ADVANCE')
assert alarm['two_sided_MC_p']<.01
assert test['audit_dispersion']([(0,0)]*192)['two_sided_MC_p']==1
print(json.dumps(dict(status='UNIT_TESTS_ONLY',synthetic_rows=len(rows),bad_inputs_rejected=reject,
                      synthetic_equal_means_dispersion_check=alarm),indent=2))
