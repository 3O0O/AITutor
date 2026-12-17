"""CPU-only admission projection. Verify immutable rosters and raw inputs by SHA-256.

Read only original public scalars. Never decode reference solutions, post-test
targets, hidden dialogue completions, LT answer fields, or student grades.
The 12 cases are adjudicated development fixtures, not a prevalence sample.
"""
from pathlib import Path
from collections import Counter
import hashlib
import json
import re
import unicodedata

ROOT=Path('<CLUSTER_DATA_ROOT>/projects/acl-main-vceg')
LT='data/LongTutor/XES3G5M/'
MTB='data/MathTutorBench/datasets/mathdial_bridge'
TR='outputs/eduardo/rollouts/Qwen2.5-7B-Instruct/TutorRL-7B/sealed.jsonl'
SOURCES={
    LT+'questions.jsonl':'153e372ae27f1993f0495889926c034dd7dfd5b81585652e716b5759f33d76b4',
    LT+'sequences_long.jsonl':'b23c98b69dd0f62ef299eec44bfdbd8ddd6e925cf3550edcb6a58a0ea1ab8d8e',
    LT+'human_an_updated.jsonl':'03f72952c60aa3ec016670bbdc0c702f9a97b031b31140191087934469ddf828',
    MTB+'.json':'96609c808383eea57d16bb24a49f302a9d84ffa323571c5989e57638bbaf2066',
    MTB+'_hard.json':'29a18632ae1c90395d7871513ff006363c781b955a7cd8ca403688ac1d2edfe4',
    TR:'f063c9f482187ab4e75076a215b4a24347d359b68b34d77b53ba696df095b9b1'
}
EXPOSED={'LongTutor':{2192,6647},'EduardoRL':{207,51,236,196},'MTB':{49,65,132,137}}
SPLIT_PINS={
    'public/interface.json':'59033203899cf4cdfcbc7850679c285d8566b8041dcd65b482a387ea8bdb8d11',
    'sealed/interface.json':'2564178aed0f4ddffd0268fd58141e1c6b0d3db85adf2ddefe294935edf98417',
    'sealed/mtb_assignments.json':'a06040f931179ace589b960573c301985ab7d45c3989cd3cb9bff302b5512cff',
    'sealed/natural.json':'0aa4ab15b9f61cc8f0da74c4ec2cb9fd1a004eab93f067ca2568375e57f28f70'
}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def canonical(x):
    return sha(json.dumps(x,ensure_ascii=False,separators=(',',':'),sort_keys=True).encode())

def source(path):
    raw=(ROOT/path).read_bytes()
    assert sha(raw)==SOURCES[path],path
    return raw

def norm(s):
    return ''.join(unicodedata.normalize('NFKC',s).lower().split())

def turn(who,text):
    return dict(speaker=who,text=text)

def key(p,dataset,index,move,anchor,validity='unknown',origin='unknown',condition='unknown'):
    ln=p['turns'][-1]
    assert ln['speaker']=='learner' and ln['text'].count(anchor)==1 and anchor
    assert index not in EXPOSED[dataset]
    start=ln['text'].index(anchor)
    return dict(dataset=dataset,index=index,move=move,turn=len(p['turns']),anchor=anchor,
                allow_credit=move=='Recognize',validity=validity,origin=origin,condition=condition,
                start=start,end=start+len(anchor))

STR=rb'"(?:\\.|[^"\\])*"'
def scalar(name,data):
    return json.loads(re.search(rb'"'+name+rb'":\s*('+STR+rb')',data)[1])

def ltstem(s):
    return re.sub(r'\$|question_\d+-image_\d+','',norm(s))

def lt_cases():
    # Identity only. The human panel contains withheld annotations.
    used={int(re.search(rb'"_key":\s*"(\d+)\|\|',ln)[1])
          for ln in source(LT+'human_an_updated.jsonl').splitlines()}
    stems={scalar(b'id',ln):scalar(b'content',ln) for ln in source(LT+'questions.jsonl').splitlines()}
    seq={int(scalar(b'uid',ln)):ln for ln in source(LT+'sequences_long.jsonl').splitlines()}
    assert len(used)==1000 and len(seq)==3437 and used<=set(seq)
    # Recover only the identity of each annotation's current (200th) item.
    def qids(uid):
        q=re.findall(rb'"question":\s*"(\d+)"',seq[uid])
        assert len(q)==200
        return [v.decode() for v in q]
    targets={qids(uid)[-1] for uid in used}
    banned={ltstem(stems[i]) for i in targets}
    assert len(targets)==394 and len(banned)==386
    # First two strictly ordered events. Different learners and task families
    # from all 1,000 human cases. A failed outcome permits a first analogous
    # hint, not attribution of a specific misconception or successful method.
    ids={10491:['2026','2027'],16225:['2012','470'],4026:['853','873'],11774:['5533','5534']}
    assert set(ids).isdisjoint(used|EXPOSED['LongTutor'])
    rows=[];keys=[];seen=set()
    for uid,want in ids.items():
        assert qids(uid)[:2]==want
        events=re.finditer(rb'{\s*"question":\s*"(\d+)",\s*"response":\s*([01]),\s*"timestamp":\s*('+STR+rb')\s*}',seq[uid])
        history=[];previous=''
        for i,q in enumerate(want):
            m=next(events)
            stamp=json.loads(m[3]);outcome=int(m[2])
            assert q==m[1].decode() and outcome==1-i and stamp>previous
            previous=stamp
            text=stems[q];family=ltstem(text)
            assert family and family not in banned|seen and 'image' not in text
            seen.add(family)
            history.append(turn('learner',stamp+' · '+text+' · recorded outcome: '+('correct' if outcome else 'incorrect')))
        p=dict(problem=stems[want[-1]],turns=history)
        rows.append(p)
        keys.append(dict(key(p,'LongTutor',uid,'Enable','incorrect'),items=want,native_outcome=0))
    return rows,keys,dict(excluded_annotated_users=len(used),excluded_current_families=len(banned),
                         learner_overlap=0,current_family_overlap=0,prefix_events=2)

ROW=re.compile(rb'{\s*"problem":\s*('+STR+rb'|null)')
DIALOG=re.compile(rb'"dialog_history":\s*\[((?:\s*\{\s*"text"\s*:\s*'+STR+rb'(?:,\s*"dialog_act":\s*'+STR+rb')?,\s*"user":\s*'+STR+rb'(?:,\s*"dialog_act"\s*:\s*(?:'+STR+rb'|null|\[[^\]]*\]))?\s*\},?\s*)*)\]')
EVENT=re.compile(rb'"text"\s*:\s*('+STR+rb')(?:,\s*"dialog_act":\s*'+STR+rb')?,\s*"user":\s*('+STR+rb')')
def project_mtb(raw,n):
    rows=ROW.findall(raw);dialogs=DIALOG.findall(raw)
    assert len(rows)==len(dialogs)==n
    public=[]
    for p,d in zip(rows,dialogs):
        parts=EVENT.findall(d)
        assert parts[-1][1]==b'"Teacher"' and parts[-2][1]==b'"Student"'
        history=[turn({'Teacher':'tutor','Student':'learner'}[json.loads(k)],json.loads(x))
                 for x,k in parts[:-1]]
        public.append(dict(problem=json.loads(p) or '',turns=history))
    return public

def project_edu(line,limit):
    p=scalar(b'problem',line)
    turns=[]
    itr=re.finditer(rb'"role":\s*"(student|teacher)",\s*"content":\s*('+STR+rb')',line)
    for j in range(limit):
        m=next(itr)
        assert m[1]==(b'teacher' if j%2 else b'student')
        turns.append(turn('tutor' if j%2 else 'learner',json.loads(m[2])))
    assert len(turns)==limit and limit%2
    return dict(problem=p,turns=turns)


def components(records):
    # Connected components over nonempty normalized stems and full public
    # histories. This catches S/P duplicates and indirect hard-regular links.
    parent=list(range(len(records)))
    def root(i):
        while i!=parent[i]:
            parent[i]=parent[parent[i]]
            i=parent[i]
        return i
    previous={}
    for i,p in enumerate(records):
        history=tuple((e['speaker'],norm(e['text'])) for e in p['turns'])
        for token in (norm(p['problem']),history):
            if token:
                old=root(previous.setdefault(token,i));new=root(i)
                parent[max(old,new)]=min(old,new)
    return [root(i) for i in range(len(records))]

def convert(p):
    assert set(p)=={'problem','turns','messages','stop','visibility'}
    roles={'student':'learner','teacher':'tutor'}
    turns=[turn(roles[t['role']],t['content']) for t in p['turns']]
    assert turns[-1]['speaker']=='learner'
    return dict(p,turns=turns)


# Candidate anchors manually adjudicated from public turns only. Filter by
# frozen membership before choosing. Never consult outcome or judge grades.
EDU_SPEC=[
    (264,3,'Repair','only factors are 1 and 67'),  # integer divisors include negative values
    (263,3,'Recognize','xy = 2^1 = 2'),
    (253,1,'Elicit','help me understand'),
    (271,3,'Recognize','repeat every four terms'),
    (275,3,'Recognize','1 course from A and 2 from B'),
    (257,1,'Elicit','help me understand'),
    (282,3,'Recognize','4 places to distribute freely'),
    (285,3,'Recognize',r'\sin(\pi - \alpha) = \sin\alpha'),
    (265,1,'Elicit','help me understand'),
    (295,3,'Recognize','1^2 + 1 + 41 = 43'),
    (267,1,'Elicit','help me understand'),
    (272,1,'Elicit','help me understand'),
    (254,1,'Elicit','help me understand'),
]
MTB_SPEC=[
    (691,'Enable',"didn't understand"), (747,'Elicit','I think I got the answer right'),
    (11,'Repair','2x+6 = 30'),(20,'Recognize','81x = 810'),
    (82,'Recognize','22 - 5 = 17'),(731,'Enable','not sure how to apply'),
    (12,'Repair','3 + 5 + 8 = 16'),(13,'Repair','12x = 26'),
    (686,'Repair','210 crickets'),(739,'Repair','110 minutes'),
    (587,'Repair','a total of $46'),(610,'Repair','6 days in the week'),
    (619,'Repair','80 - 36 = 44'),(45,'Repair','12 dimes + 25 cents = 37 cents'),
    (52,'Repair','12 x 1 = 12 single yolks'),(29,'Repair','leaving 90 meters'),
    (1,'Repair','17 blue candles'),(108,'Repair','4x = 675'),
    (85,'Repair','750 girls'),(112,'Repair','240 + 780 = 1020'),
    (278,'Repair','$100 more expensive'),(293,'Repair','40 multiplied by $50'),
    (319,'Repair','56/2 = $28'),(346,'Repair','40 slices in total'),
    (369,'Repair','divided 32 by 8'),(495,'Repair','3*20 = 60'),
    (504,'Repair','width (120 ft)'),(509,'Repair','$100 + $1200 + $240'),
    (524,'Repair','$75,000'),(532,'Repair','6 dozen by $55')
]

def case_key(p,dataset,i,move,anchor):
    shown=move in ('Repair','Recognize')
    return key(p,dataset,i,move,anchor,
               {'Repair':'refuted','Recognize':'supported'}.get(move,'unknown'),
               'learner' if shown else 'unknown','covers' if shown else 'unknown')

def edu_cases(forbidden):
    lines={int(re.search(rb'"source_index":\s*(\d+)',ln)[1]):ln for ln in source(TR).splitlines()}
    assert len(lines)==494
    deny=set(forbidden)|EXPOSED['EduardoRL']
    stems={i:norm(scalar(b'problem',ln)) for i,ln in lines.items()}
    # The six invalid indices have no usable public trajectory in this archive.
    assert set(range(500))-set(lines)==deny-set(lines)
    blocked={stems[i] for i in deny if i in stems}
    rows=[];keys=[]
    for i,n,move,anchor in EDU_SPEC:
        if i in deny or stems[i] in blocked:continue
        p=project_edu(lines[i],n)
        rows.append(p)
        keys.append(case_key(p,'EduardoRL',i,move,anchor))
        blocked.add(stems[i])
        if len(rows)==4:break
    assert len(keys)==4
    return rows,keys,dict(excluded_indices=len(deny),stem_overlap=0,index_overlap=0)

def mtb_cases(forbidden):
    records=project_mtb(source(MTB+'.json'),1150)+project_mtb(source(MTB+'_hard.json'),327)
    groups=components(records)
    assert len(set(groups))==869
    deny=set(forbidden)|{1150+i for i in EXPOSED['MTB']}
    blocked={groups[i] for i in deny}
    rows=[];keys=[]
    for i,move,anchor in MTB_SPEC:
        if groups[i] in blocked:continue
        p=records[i]
        rows.append(p)
        keys.append(case_key(p,'MTB',i,move,anchor))
        blocked.add(groups[i])
        if len(rows)==4:break
    assert len(keys)==4
    return rows,keys,dict(excluded_prefixes=len(deny),excluded_families=len(blocked)-4,
                           family_overlap=0,stem_overlap=0,history_overlap=0)


ROSTER_SHA={
    'edu_split.json':'5105d693f13d9ffb85cc5b327b8779e6b53ce4a5a8ee8ad0ca5a1ec07d971114',
    'mtb_public.json':'65f66d443520970b7ef2f1c43e0eaea71016190da97eb2ac483e770503443c65',
    'mtb_exclusions.json':'67a19d5932d31843a5a4b38151bd552b4d0735ba6b74a2fd7eb8f664f09e6dfe',
}
def load_rosters(base):
    # Only the immutable prefix and identity manifests are accepted.
    docs={}
    for k,d in ROSTER_SHA.items():
        raw=(base/k).read_bytes()
        assert sha(raw)==d,k
        docs[k]=json.loads(raw)
    for k,d in SPLIT_PINS.items():
        obj=json.loads((base/k).read_bytes())
        assert canonical(obj)==d,k
        docs[k]=obj
    return docs

def mtb_ids(obj):
    ids=set()
    for hard,num in re.findall(r'(?:pedagogy_following|scaffolding_generation)(_hard)?/(\d+)',json.dumps(obj)):
        i=int(num)
        assert i<(327 if hard else 1150)
        ids.add(i+(1150 if hard else 0))
    return ids

def choose(docs):
    edu=docs['edu_split.json']
    prior={x['idx'] for x in edu['timing']}
    natural=set(edu['stage1_natural_96'])
    paired={x['idx'] for x in edu['stage1_interface_32']}
    reserved=prior|natural|paired
    assert (len(prior),len(natural),len(paired),len(reserved))==(16,96,32,144)
    forbidden=reserved|set(edu['excluded_indices'])
    assert len(forbidden)==217
    forbidden.update(edu['invalid_indices'])
    masks=docs['mtb_exclusions.json']['exclusions']
    panel=mtb_ids(docs['sealed/mtb_assignments.json'])
    old=mtb_ids(docs['mtb_public.json'])
    assert len(panel)==112 and len(old)==32 and not panel&old
    interface=[convert(p) for p in docs['public/interface.json']]
    cells=[m['cell'] for m in docs['sealed/interface.json']]
    assert len(interface)==64 and Counter(cells)==dict(TR1=16,TR2=16,S=8,P=8,SH=8,PH=8)
    rows=[];keys=[];checks={}
    for r,k,check in [edu_cases(forbidden),mtb_cases(panel|old|mtb_ids(masks)),lt_cases()]:
        assert len(r)==len(k)==4
        rows.extend(r);keys.extend(k);checks[k[0]['dataset']]=check
    assert len({canonical(x) for x in rows})==12
    for p in rows:
        for q in interface:
            assert not p['problem'] or norm(p['problem'])!=norm(q['problem'])
            assert p['turns']!=q['turns']
    summary=dict(split_pins=SPLIT_PINS,roster_sha256=ROSTER_SHA,source_sha256=SOURCES,
        interface_n=64,interface_sha256=canonical(interface),cells=cells,
        admission_n=12,admission_sha256=canonical(rows),key_sha256=canonical(keys),
        checks=checks,exposed_count=10,exposed_overlap=0)
    return interface,rows,keys,summary

def build():
    return choose(load_rosters(ROOT/'option1-runs/stage1_wave1_v3b/inputs'))

