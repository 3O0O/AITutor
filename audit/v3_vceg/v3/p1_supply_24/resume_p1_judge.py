"""Finish sealed judge assignments with longer output only after observed truncation."""
from contextlib import closing
from common import HERE,read,sha,encoded
from audit.v3_vceg.v3.gate1_v3 import eval_v3 as ev
from p1_transport import Transport, InvalidModelReply, TransportError
import run_p1_judge as panel

class ResumeTransport(Transport):
    def ask(self,key,model,system,payload,*,validate=None):
        jid=key.rsplit('_',1)[-1]
        ident=read('panel_plan.json')['jobs'][jid]
        if model!=ident['model'] or system!=(ev.FLAG_SYSTEM if ident['kind']=='flags' else ev.PAIR):
            raise ValueError('Judge assignment mismatch')
        try:
            return super().ask(key,model,system,payload,validate=validate)
        except (InvalidModelReply,TransportError):
            with closing(self._db()) as db:
                outcomes=db.execute('select status,finish_reason,prompt_sha256 from attempts where logical_key=? and model=?',(key,model)).fetchall()
            digest=sha(encoded([dict(role='system',content=system),dict(role='user',content=encoded(payload).decode())]))
            if len(outcomes)<4 or any(status not in ('transient_http','invalid_reply','valid')
                                         for status,_,_ in outcomes) or any(d!=digest for _,_,d in outcomes) or not any(
                status=='invalid_reply' and reason=='length' for status,reason,_ in outcomes):
                raise
        # Keep the same rubric, evidence, side assignment, model and JSON parser.
        # The transport keys the retry separately by its wire payload and reuses it on restart.
        return super().ask(key,model,system,payload,validate=validate,max_tokens=4400)

if __name__=='__main__':
    panel.Transport=ResumeTransport
    jobs=panel.prepare()
    if any(not (HERE/'judgments'/(jid+'.json')).exists() for jid in jobs):
        panel.main(2,2)
