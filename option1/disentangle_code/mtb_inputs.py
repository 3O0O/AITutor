"""CPU-only replay of the frozen Wave 1 MTB assignment. Public projection from splits.py."""
from collections import defaultdict
import json
import random
import re
import unicodedata
from protocol import ROOT, RUN, S0, digest, read, require

ASSIGNMENTS = 'a06040f931179ace589b960573c301985ab7d45c3989cd3cb9bff302b5512cff'
NATURAL = '474facec050d1cf781baac3f040f08a29c18e2ab2257799a71e4ea4c3765f507'
TASK = {'S': 'scaffolding_generation', 'P': 'pedagogy_following',
        'SH': 'scaffolding_generation_hard', 'PH': 'pedagogy_following_hard'}
SEED = 42
PINS = {
    'summary/mtb_prep.json':'ca0cb5e61af5dd52de66fed19b5033942d40808d309ae651239e478b18b991f2',
    'mtb_public.json':'65f66d443520970b7ef2f1c43e0eaea71016190da97eb2ac483e770503443c65',
    'mtb_exclusions.json':'67a19d5932d31843a5a4b38151bd552b4d0735ba6b74a2fd7eb8f664f09e6dfe',
}
PUBLIC = RUN / 'public/mtb.json'
EVAL = RUN / 'sealed/mtb_eval.json'
KEYS = RUN / 'sealed/mtb_blind_keys.json'
MANIFEST = RUN / 'summary/mtb_manifest.json'


def norm(value):
    return ' '.join(unicodedata.normalize('NFKC', value).casefold().split())


# Structural scan on hash-pinned JSON. Tokens are matched without decoding,
# including escaped quotes, brackets or surrogate pairs inside strings.
_TOKEN = re.compile(rb'"(?:[^"\\]+|\\.)*"|[{}\[\],:]|[^\s{}\[\],:"]+')


def members(data):
    """Yield a member at a time as an unparsed byte view's offsets in data."""
    tokens = iter(_TOKEN.finditer(data))
    opening = next(tokens).group()
    assert opening in (b'{', b'[')
    closing = b'}' if opening == b'{' else b']'
    for first in tokens:
        if first.group() == closing:
            return
        key = None
        if opening == b'{':
            key = first.group()
            assert next(tokens).group() == b':'
            first = next(tokens)
        start = first.start()
        depth = 0
        while True:
            flag = data[first.start()]
            depth += (flag in b'[{') - (flag in b']}')
            if not depth:
                break
            first = next(tokens)
        yield key, start, first.end()
        delim = next(tokens).group()
        if delim == closing:
            return
        assert delim == b','
    raise ValueError('Truncated container')


def fields(data, names):
    keys = {b'"' + name.encode() + b'"': name for name in names}
    out = {}
    for key, a, b in members(data):
        if key in keys:
            assert keys[key] not in out
            out[keys[key]] = data[a:b]
        if len(out) == len(keys):
            return out
    raise ValueError('Missing public input')


def scalar(token):
    assert token.startswith(b'"') or token.isdigit()
    return json.loads(token)


def mtb_projection(data):
    for _, start, end in members(data):
        row = fields(data[start:end], ('problem', 'dialog_history'))
        history = row['dialog_history']
        turns = []
        for _, a, b in list(members(history))[:-1]:
            t = fields(history[a:b], ('user', 'text'))
            role = scalar(t['user']).lower()
            assert role in ('student', 'teacher')
            turns.append(dict(role=role, content=scalar(t['text'])))
        assert turns[-1]['role'] == 'student'
        yield scalar(row['problem']), turns


def pools(selection, exclusions):
    fs, prior = exclusions['families'], exclusions['exclusions']
    banned = set().union(*prior.values())
    s0 = selection['primary'] + selection['companions']
    assert digest(prior) == selection['full_exclusion_digest']
    assert digest(s0) == selection['panel_digest']
    assert len(banned) == selection['excluded_keys'] == 1131
    blocked = {fs[k] for k in banned}
    consumed = {fs[k] for k in s0}
    assert len(blocked) == 481 and len(consumed) == 32 and not blocked & consumed
    assert len(set(fs.values())) == selection['all_families'] == 869
    ids = {}
    for c in ('SH', 'S'):
        group = defaultdict(list)
        for k in sorted(fs):
            if k.startswith(TASK[c] + '/') and fs[k] not in blocked | consumed:
                i = int(k.split('/')[1])
                assert fs[k] == fs[TASK['P' + c[1:]] + '/' + str(i)]
                group[fs[k]].append(i)
        assert len(group) == selection['eligible'][c]['remaining']
        ids[c] = group
    return blocked, consumed, ids


def allocate(ids):
    """Draw hard first, then regular without *any* of the 40 hard families."""
    hard, regular = set(ids['SH']), set(ids['S'])
    shared = hard & regular
    pure = regular - hard
    assert (len(hard), len(regular), len(shared), len(pure)) == (40, 317, 1, 316)
    rng = random.Random(SEED)
    ih = rng.sample(sorted(hard-shared), 8)
    nh = sorted(hard-set(ih))
    ir = rng.sample(sorted(pure), 8)
    nr = rng.sample(sorted(pure-set(ir)), 64)
    # Separate stream. Prefix multiplicity cannot affect future family draws.
    pick = random.Random('42|one-prefix')
    return [(panel, cell, fam, pick.choice(sorted(ids[cell][fam])))
            for panel, cell, families in (('interface','SH',ih), ('natural','SH',nh),
                                          ('interface','S',ir), ('natural','S',nr))
            for fam in families]


def history_key(turns):
    return tuple((norm(t['role']), norm(t['content'])) for t in turns)


def rebuild_families(contexts):
    """Reconstruct the Stage 0 linkage by component traversal, not stored IDs."""
    by_feature, features = defaultdict(list), {}
    for k, (s, turns) in contexts.items():
        tokens = [('history', history_key(turns))]
        if norm(s):
            tokens.append(('stem', norm(s)))
        features[k] = tokens
        for token in tokens:
            by_feature[token].append(k)
    found = {}
    for k in sorted(features):
        if k in found:
            continue
        stack = [k]
        while stack:
            node = stack.pop()
            if node not in found:
                found[node] = k
                for token in features[node]:
                    stack.extend(by_feature.pop(token, []))
    return found


_NUM = r'\d+(?:[.]\d+)?'
_OP = r'[-−+*/÷×x]|plus|times|minus|multiplied by|divided by'
_ANCHOR = re.compile(rf'{_NUM}\s*(?:{_OP})\s*{_NUM}\b', re.I)
_MATH = re.compile(r'\b(?:add|subtract|multip\w*|divid\w*|total|difference|fraction|percent|sum|product|'
                   r'each|more|less|left|twice|equation|how many|how much|times|equal|remaining)\b|'
                   r'\d\s*[-−+*/÷×=]', re.I)
_IMAGE = re.compile(r'\b(?:figure|picture|diagram|whiteboard|graph|chart|image|drawing|illustration)\b', re.I)


def visibility(stem, turns):
    """Conservative proxy for the public premises needed for the immediate move."""
    if norm(stem):
        return 'partial' if _IMAGE.search(stem) else 'sufficient'
    teacher = ' '.join(t['content'] for t in turns if t['role']=='teacher')
    history = ' '.join(t['content'] for t in turns)
    if _ANCHOR.search(teacher) and ('?' in teacher or '=' in teacher):
        return 'sufficient'
    if _MATH.search(history) or re.search(_NUM, teacher) or len(re.findall(_NUM, history)) > 1:
        return 'partial'
    return 'missing'


def prompts(configs, contexts, old):
    from jinja2 import Template, StrictUndefined
    import yaml
    specs = {}
    for c, config in configs.items():
        y = yaml.safe_load(config)
        assert y['stop'] == ['Student:', '\n\n', 'Teacher:']
        specs[TASK[c]] = Template(y['system_prompt'], undefined=StrictUndefined), y['stop']
    def render(key):
        template, stops = specs[key.split('/')[0]]
        stem, turns = contexts[key]
        history = '\n'.join(t['role'].title()+': '+t['content'] for t in turns)
        system = template.render(question=stem, dialog_history=history)
        return dict(problem=stem, turns=turns, visibility=visibility(stem, turns),
                    messages=[dict(role='system', content=system)], stop=stops)
    assert len(old) == 64
    for k, earlier in old.items():
        row = render(k)
        serialized = '<|im_start|>system\n'+row['messages'][0]['content']+'<|im_end|>\n<|im_start|>assistant\n'
        assert serialized == earlier['prompt'] and row['stop'] == earlier['stop']
    return render


def pinned(path, expected):
    raw = path.read_bytes()
    require(digest(raw) == expected, 'changed MTB asset ' + str(path))
    return raw


def project():
    """Replicate exact family linkage, draw order, prefix selection and public prompt hashes."""
    require(__debug__, 'optimized mode unsupported')
    prep = json.loads(pinned(S0/'summary/mtb_prep.json', PINS['summary/mtb_prep.json']))
    ex = json.loads(pinned(S0/'mtb_exclusions.json', PINS['mtb_exclusions.json']))
    old = json.loads(pinned(S0/'mtb_public.json', PINS['mtb_public.json']))
    assets = {name: pinned(ROOT/name, sha) for name, sha in prep['source_hashes'].items()}
    cfg = {c:assets['data/MathTutorBench/configs/'+s+'.yaml'] for c,s in TASK.items()}
    ctx = {}
    for suffix, size in (('',1150),('_hard',327)):
        data = assets[f'data/MathTutorBench/datasets/mathdial_bridge{suffix}.json']
        records = list(mtb_projection(data))
        require(len(records) == size, 'MTB public row count')
        for idx, pair in enumerate(records):
            for c in ('S', 'P'):
                ctx[f'{TASK[c]}{suffix}/{idx}'] = pair
    fam = rebuild_families(ctx)
    require(fam == ex['families'], 'MTB family linkage')
    banned, stage0, ids = pools(prep['selection'], ex)
    require(set(old) == set(prep['selection']['primary'] + prep['selection']['companions']),
            'MTB Stage 0 prefix drift')
    render = prompts(cfg, ctx, old)
    chosen = allocate(ids)
    wave = ROOT/'option1-runs/stage1_wave1'
    for suffix in ('', '_v2'):
        panels = read(wave.with_name(wave.name+suffix)/'sealed/mtb_assignments.json')
        require(digest(panels) == ASSIGNMENTS, 'MTB wave assignment drift')
    require(digest([g for g in panels if g['panel']=='natural']) == NATURAL, 'MTB natural split drift')
    blocked = banned | stage0 | {f for p,c,f,i in chosen if p=='interface'}
    for suffix in ('_v3','_v3b'):
        keys = read(wave.with_name(wave.name+suffix)/'sealed/grounded.json')
        used = {k['index'] for k in keys if k['dataset']=='MTB'}
        require(used == {747,731,619,278}, 'MTB later admission drift')
        blocked |= {fam[TASK['S']+'/'+str(i)] for i in used}
    blocked |= {fam[TASK['PH']+'/'+str(i)] for i in (49,65,132,137)}
    public, meta, natural = {}, {}, set()
    for group, (p,c,f,i) in zip(panels, chosen, strict=True):
        require(p == group['panel'], 'MTB panel drift')
        for tag in (c,'P'+c[1:]):
            k = TASK[tag]+'/'+str(i)
            row = render(k)
            rec = group['records'][tag]
            require(fam[k] == f and rec == dict(dataset='MTB', cell=tag, idx=i, move=None,
                    family=digest(f), key=k, prompt_sha256=digest(row)), 'frozen public prefix drift')
            if p == 'natural':
                require(f not in blocked and k not in public, 'family exposure')
                natural.add(f)
                public[k] = row
                meta[k] = dict(family=digest(f), cell=tag, visibility=group['visibility'], blank=group['blank'])
    require(len(public)==192 and len(natural)==96, 'MTB split cardinality')
    return public, meta, prep['source_hashes']


def evaluator(public, hashes):
    """Read hidden targets separately, only after all public prompts have been built."""
    rows = {}
    for suffix in ('','_hard'):
        name = f'data/MathTutorBench/datasets/mathdial_bridge{suffix}.json'
        data = json.loads(pinned(ROOT/name, hashes[name]))
        for k, row in public.items():
            task, idx = k.split('/')
            if task.endswith('_hard') != bool(suffix):
                continue
            raw = data[int(idx)]
            history, teacher = raw['dialog_history'][:-1], raw['dialog_history'][-1]
            turns = [dict(role=t['user'].lower(), content=t['text']) for t in history]
            require(teacher['user']=='Teacher' and teacher['text'].strip() and
                    raw['problem']==row['problem'] and turns==row['turns'], 'MTB teacher boundary')
            rows[k] = dict(question=raw['problem'], history=history, solution=raw['reference_solution'],
                           teacher=teacher['text'])
    require(rows.keys()==public.keys(), 'MTB evaluator roster')
    return rows


def presample(meta):
    """Six family-distinct cases per cell. Balance R vs U left/right within each cell."""
    seen, picked = set(), []
    for cell in TASK:
        candidates = (k for k,m in meta.items() if m['cell']==cell and m['family'] not in seen)
        take = sorted(candidates, key=lambda k:digest([42,'mtb-pair',k]))[:6]
        require(len(take)==6, 'blind sample exhausted')
        for i,k in enumerate(take):
            seen.add(meta[k]['family'])
            picked.append(dict(key=k, order=['U','R'] if i<3 else ['R','U']))
    require(len(seen)==24, 'duplicate MTB blind family')
    return sorted(picked, key=lambda r:digest([42,'mtb-shuffle',r['key']]))
