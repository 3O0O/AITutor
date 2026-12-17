"""Local only. Optional handoff if funds permit the remaining 56 but the wave window is short."""
from recovery import *
def prepare():
 g=evaluate()
 assert g==get(BASE/'logs/recovery_gate.json') and g['passed']
 assert g['registered_limit']+g['spent']<=2100
 assert not (BASE/'logs/remaining.job').exists()
 p=BASE/'draft_next/remaining'; assert not p.exists()
 z=bundle('remaining',p,T,R/'probe')
 cfg=get(p/'stage.json')
 assert cfg['blocks']==['b%02d'%i for i in range(1,8)] and cfg['spent']+241==g['spent']
 assert cfg['probe_data']==g['original_successful_chain']
 assert cfg['ceiling_seconds']>=g['registered_limit']>=g['original_successful_chain']['projection']
 # Do not create RELEASE.json, do not transfer and do not run sbatch.
 lock=dict(status='NOT_SUBMITTED',application='DISARMED',payload=z,required_prior=cfg['spent']+241,maximum_seconds=g['registered_limit'],forecast=cfg['probe_data']['projection'],issued_at=time.time(),execute_only_with_lower_scheduler_cap=True)
 store(BASE/'draft_next/HANDOFF.json',lock)
 print(json.dumps(lock))
if __name__=='__main__':prepare()
