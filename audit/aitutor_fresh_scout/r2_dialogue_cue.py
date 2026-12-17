"""Precision-biased phrase detection for subjective answer disclosures.
Only run via r2_dialogue.py. Joint counts only, never prints text.
"""
import re, statistics as st,collections as C
def labels(p,tutor,nextrow,pid):
    a=str(p.get("correct_answer","")).strip()
    mcq=p.get("format")=="MCQ" and re.fullmatch(r"[A-F]",a)
    num=p.get("format")=="SPR" and re.fullmatch(r"-?\d+(?:\.\d+)?",a)
    out={'keyok':int(bool(mcq or num)),'cue':0,'postcue':0,'postmsg':int(bool(nextrow and nextrow['event_type']=='ai_tutor_message' and nextrow['practice_problem_id']==pid))}
    if not out['keyok']:return out
    base=r"(?i:\b(?:the\s+)?(?:(?:correct|right|final)\s+)?(?:answer|choice|option)\s*(?:is\s*|:\s*|=\s*)|\b(?:you\s+should\s+|please\s+)?(?:choose|select|pick|enter|submit)\s+)(?i:(?:choice|answer|option)\s*)?\(?\s*"
    suffix=r"(?![\w])" if mcq else r"(?![\w/%+\-]|[.,]\d)"
    regex=re.compile(base+re.escape(a)+suffix)
    def detect(z):
        text=re.sub(r"[*_$`{}]","",z['content'])
        text=re.sub(r"\\(?:text|boxed|mathrm|mathbf|[()])","",text)
        return any(not re.search(r"(?i)\b(?:not|n't|never|if|whether|why|think|is|could|would|don't|do|should|can)\s+(?:the\s+|to\s+)?$",text[max(0,m.start()-21):m.start()]) and '?' not in text[m.end():m.end()+4] for m in regex.finditer(text))
    out['cue']=int(any(detect(z) for z in tutor))
    out['postcue']=int(out['postmsg'] and detect(nextrow))
    return out
def report_cues(allrows,rate=True):
    rec=[r for r in allrows if r['recovered'] and r['keyok']]
    def count(a):
        nn=[r for r in a if r['strictnext']]
        return [len(a),len({r['student'] for r in a}),sum(r['chat'] for r in a),sum(r['try3'] for r in a),sum(r['y'] for r in a) if rate else '-',len(nn),sum(r['nextw'] for r in nn)]
    print('cue summary n/sessions/studentmsg/try3/postfail/next/nextwrong',count(rec))
    for v in ('cue','postcue','postmsg'):
        print(v,'yes/no',count([r for r in rec if r[v]]),count([r for r in rec if not r[v]]))
    for chat in [0,1]:
        print('pre-cue if chat=',chat,'yes/no',count([r for r in rec if r['cue'] and r['chat']==chat]),count([r for r in rec if not r['cue'] and r['chat']==chat]))
