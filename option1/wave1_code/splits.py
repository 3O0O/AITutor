"""Wave 1 input preparation only. Never import this module into the model worker.

The frozen Stage 0 assignment files lack the newly assigned public text. Verify
immutable containers by digest and decode only explicitly named public scalars.
In particular, skip the final MTB turn *before* decoding any dialogue fields,
and bound the TR turn list by the frozen move before decoding content.
"""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
import json
import os
from pathlib import Path
import random
import re
import unicodedata


PROJECT = Path('<CLUSTER_DATA_ROOT>/projects/acl-main-vceg')
S0 = PROJECT / 'option1-runs/stage0'
RUN = PROJECT / 'option1-runs/stage1_wave1'
MTB = PROJECT / 'data/MathTutorBench'
TR = PROJECT / 'outputs/eduardo/rollouts/Qwen2.5-7B-Instruct/TutorRL-7B/sealed.jsonl'
TUTOR = PROJECT / ('data/EduardoRL-e75a257c710a19d674b72267008613f8b7be09bc/'
                   'eduardo/configs/prompts/teacher_prompt.txt')
FROZEN = '87fe9158162da4a10b40153fd49be7d215e661d822c8852496bd362cef1942e4'
TUTOR_SHA = 'd1fdc593889ebbe1ff5c2c89201919b4ca0b71f389a50361043f9c7f464ea1c4'
TASK = {'S': 'scaffolding_generation', 'P': 'pedagogy_following',
        'SH': 'scaffolding_generation_hard', 'PH': 'pedagogy_following_hard'}
SEED = 42


def sha(data):
    return sha256(data.encode() if isinstance(data, str) else data).hexdigest()


def digest(value):
    return sha(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')))


def verified(path, expected):
    data = path.read_bytes()
    assert sha(data) == expected, f'Changed input {path.name}'
    return data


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


def tr_projection(data, moves):
    for line in data.splitlines():
        idx = scalar(fields(line, ('source_index',))['source_index'])
        if idx not in moves:
            continue
        row = fields(line, ('problem', 'source_sha256', 'turns'))
        history = row['turns']
        turns = []
        for _, a, b in members(history):
            t = fields(history[a:b], ('role', 'content'))
            turns.append(dict(role=scalar(t['role']), content=scalar(t['content'])))
            if len(turns) == 2*moves[idx]-1:
                break  # never iterate the next tutor turn
        assert len(turns) == 2*moves[idx]-1
        assert all(t['role'] == ('student', 'teacher')[i % 2] for i, t in enumerate(turns))
        yield idx, scalar(row['source_sha256']), scalar(row['problem']), turns


def frozen_inputs():
    """Hash-check Stage 0 assignments, public prompt parity data and source pins."""
    pre = dict()
    for line in verified(S0/'frozen.sha256', FROZEN).decode().splitlines():
        sig, relative = line.split('  ')
        pre[PROJECT/relative] = sig
    def read(name):
        return json.loads(verified(S0/name, pre[S0/name]))
    split = read('edu_split.json')
    prep_path, edu_path = S0/'summary/mtb_prep.json', S0/'summary/edu_cpu.json'
    prep = {k: json.loads(v) for k, v in fields(
        verified(prep_path, pre[prep_path]), ('selection','source_hashes')).items()}
    edu = fields(verified(edu_path, pre[edu_path]), ('split', 'replay'))
    assert scalar(fields(edu['split'], ('manifest_sha256',))['manifest_sha256']) == pre[S0/'edu_split.json']
    pins = {k: v for k, v in prep['source_hashes'].items()
            if k.startswith(('data/MathTutorBench/configs/', 'data/MathTutorBench/datasets/'))}
    tr = fields(edu['replay'], ('TutorRL-7B',))['TutorRL-7B']
    pins[str(TR.relative_to(PROJECT))] = scalar(fields(tr, ('phase',))['phase'])
    pins[str(TUTOR.relative_to(PROJECT))] = TUTOR_SHA
    pins.update({str(p.relative_to(PROJECT)): v for p, v in pre.items()
                 if p in (S0/'summary/mtb_prep.json', S0/'summary/edu_cpu.json', S0/'edu_split.json',
                          S0/'mtb_exclusions.json', S0/'mtb_public.json', S0/'edu_prefix_TR.json')})
    pins[str((S0/'frozen.sha256').relative_to(PROJECT))] = FROZEN
    def source(path):
        return verified(path, pins[str(path.relative_to(PROJECT))])
    contexts = {}
    for suffix, n in (('', 1150), ('_hard', 327)):
        path = MTB / f'datasets/mathdial_bridge{suffix}.json'
        projected = list(mtb_projection(source(path)))
        assert len(projected) == n
        for idx, context in enumerate(projected):
            for cell in ('S', 'P'):
                contexts[f'{TASK[cell]}{suffix}/{idx}'] = context
    configs = {c: source(MTB/f'configs/{task}.yaml') for c, task in TASK.items()}
    moves = {idx: 1 for idx in split['stage1_natural_96'] + split['excluded_indices']}
    moves.update({r['idx']: r['move'] for r in split['stage1_interface_32'] + split['timing']})
    prefixes = {i: (f, s, t) for i, f, s, t in tr_projection(source(TR), moves)}
    assert prefixes.keys() == moves.keys()
    for t in read('edu_prefix_TR.json'):
        assert prefixes[t['idx']][1:] == (t['problem'], t['turns'])
    return (prep['selection'], read('mtb_exclusions.json'), contexts, configs, read('mtb_public.json'),
            split, prefixes, source(TUTOR).decode().strip(), pins)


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


def check_panels(panels):
    """Compare disjoint assignments, including *all* prefixes of assigned MTB families."""
    stats, warnings = {}, []
    for kind in ('family','key','stem','history'):
        groups = {}
        for name, panel in panels.items():
            vals = set()
            for key, family, stem, turns in panel:
                token = dict(family=family, key=key, stem=norm(stem), history=history_key(turns))[kind]
                if token:
                    vals.add(digest(token))
            groups[name] = vals
        overlap = {i+'|'+j:len(groups[i] & groups[j]) for i,j in combinations(groups,2)}
        assert not any(overlap.values()), (kind, overlap)
        stats[kind] = dict(overlap=overlap, unique={k:len(v) for k,v in groups.items()},
                           sha256={k:digest(sorted(v)) for k,v in groups.items()})
    # Non-binding screen for repeated terminal dialogue and small surface changes.
    seen = {}
    for name, panel in panels.items():
        for key, family, stem, turns in panel:
            seq = history_key(turns)
            if (name, seq) in seen:
                continue
            tail = '\n'.join(t[1] for t in seq)[-300:]
            grams = {tail[i:i+5] for i in range(len(tail)-4)} if len(tail) >= 24 else set()
            seen[name, seq] = (sha(key), grams)
    values = list(seen.items())
    for ((a,x),(k,ga)), ((b,y),(l,gb)) in combinations(values, 2):
        if a == b:
            continue
        repeated = len(x) >= 2 and x[-2:] == y[-2:]
        score = 0
        if ga and gb and min(len(ga),len(gb)) >= .85 * max(len(ga),len(gb)):
            common = len(ga & gb)
            score = common / (len(ga)+len(gb)-common)
        if repeated or score >= .85:
            warnings.append(dict(groups=[a,b], sha256=[k,l], last_two_equal=repeated,
                                 tail_jaccard=score if score >= .85 else None))
    return dict(checks=stats, suffix_warnings=warnings)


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


def tr_prompt(teacher, stem, turns):
    messages = [dict(role='system', content=teacher.format(problem=stem))]
    messages += [dict(role='user' if t['role']=='student' else 'assistant', content=t['content']) for t in turns]
    return dict(problem=stem, turns=turns, messages=messages, visibility=visibility(stem, turns), stop=[])


def validate_public(records):
    assert len(records) == 64 and len({digest(x) for x in records}) == 64
    for row in records:
        assert row.keys() == {'problem','turns','messages','stop','visibility'}
        assert row['visibility'] == visibility(row['problem'], row['turns'])
        assert row['turns'][-1]['role'] == 'student' and row['messages'][0]['role'] == 'system'
        assert all(t.keys() == {'role','content'} and isinstance(t['content'], str)
                   for t in row['turns']+row['messages'])
        assert all(t['role'] in ('student','teacher') for t in row['turns'])
        assert all(t['role'] in ('system','assistant','user') for t in row['messages'])
        assert not re.search(r'<\|(?:im_start|im_end|endoftext)\|>', json.dumps(row))


def prepare():
    sel, ex, contexts, configs, old, split, prefixes, teacher, pins = frozen_inputs()
    fs = rebuild_families(contexts)
    assert fs == ex['families']
    assert set(old) == set(sel['primary']+sel['companions'])
    blocked, consumed, ids = pools(sel, ex)
    shared = ids['S'].keys() & ids['SH'].keys()
    assert shared == {fam for fam, indices in ids['SH'].items()
                      if any(norm(contexts[TASK['SH']+'/'+str(i)][0]) for i in indices)}
    drawn = allocate(ids)
    assert len(set(f for _,_,f,_ in drawn)) == len(drawn) == 112
    assert {f for p,c,f,_ in drawn if p=='natural' and c=='SH'} >= shared
    assert {f for _,c,f,_ in drawn if c=='SH'} == ids['SH'].keys()
    assert set(f for _,c,f,_ in drawn if c=='S').isdisjoint(ids['SH'])
    assert Counter((p,c) for p,c,_,_ in drawn) == {
        ('interface','S'):8, ('interface','SH'):8, ('natural','SH'):32, ('natural','S'):64}
    render = prompts(configs, contexts, old)
    assigned = {**dict.fromkeys(blocked, 'quarantine'), **dict.fromkeys(consumed, 'stage0'),
                **{f:p for p,c,f,_ in drawn}}
    mtb_groups, tr_groups = defaultdict(list), defaultdict(list)
    for k, f in fs.items():
        if f in assigned:
            mtb_groups[assigned[f]].append((k,f,*contexts[k]))
    panels, natural, public, blind = [], [], [], []
    for p,c,f,i in drawn:
        m = {}
        for tag in (c,'P'+c[1:]):
            key = TASK[tag]+'/'+str(i)
            row = render(key)
            assert fs[key] == f
            meta = dict(dataset='MTB', cell=tag, idx=i, move=None, family=sha(f), key=key)
            m[tag] = dict(**meta, prompt_sha256=digest(row))
            if p=='interface':
                public.append(row)
                blind.append(meta)
        group = dict(panel=p, records=m, visibility=row['visibility'], blank=not bool(norm(row['problem'])))
        panels.append(group)
        if p=='natural':
            natural.append(group)
    assert len(natural) == 96
    # Natural and excluded TR identities are checked at their opening student turn.
    # Interface and Stage 0 timing prefixes use exactly their reserved move numbers.
    cohort = {'quarantine': split['excluded_indices'], 'natural': split['stage1_natural_96'],
              'stage0': [x['idx'] for x in split['timing']],
              'interface': [x['idx'] for x in split['stage1_interface_32']]}
    assert [len(cohort[g]) for g in ('natural','stage0','interface')] == [96,16,32]
    assert Counter(x['move'] for x in split['stage1_interface_32']) == {1:16,2:16}
    assert all(len(v) == len(set(v)) for v in cohort.values())
    for name, indices in cohort.items():
        for i in indices:
            f, s, t = prefixes[i]
            tr_groups[name].append(('TR/'+str(i), f, s, t))
    for item in split['stage1_interface_32']:
        i, move = item['idx'], item['move']
        f, s, t = prefixes[i]
        assert len(t) == 2*move-1
        blind.append(dict(dataset='EduardoRL', cell=f'TR{move}', idx=i, move=move, family=f, key=f'TR/{i}'))
        public.append(tr_prompt(teacher,s,t))
    order = random.Random('42|interface').sample(range(64),64)
    public, blind = [public[i] for i in order], [blind[i] for i in order]
    validate_public(public)
    assert Counter(x['cell'] for x in blind) == dict(S=8,SH=8,P=8,PH=8,TR1=16,TR2=16)
    assert len(set(x['family'] for x in blind)) == 48
    tr = check_panels(tr_groups)
    assert all(tr['checks']['family']['unique'][k] == len(v) for k,v in cohort.items() if k!='quarantine')
    mtb = check_panels(mtb_groups)
    counts = {}
    for p in ('interface','natural'):
        for cell in ('S','SH'):
            choices = [g for g in panels if g['panel']==p and cell in g['records']]
            counts[f"{p}_{'hard' if cell=='SH' else 'regular'}"] = dict(
                n=len(choices), blank=sum(g['blank'] for g in choices), visibility=Counter(g['visibility'] for g in choices))
    files = {'public/interface.json':public, 'sealed/interface.json':blind,
             'sealed/natural.json':dict(MTB=natural, EduardoRL=cohort['natural']),
             'sealed/mtb_assignments.json':panels}
    summary = dict(seed=SEED, source_sha256=pins, stage0_mtb_prompt_parity=len(old),
                   stage0_tr_prefix_parity=len(split['timing']), mtb_family_rebuild=len(fs),
                   mtb_pool=dict(quarantine=len(blocked), stage0=len(consumed), hard=len(ids['SH']),
                                 regular_before=len(ids['S']), shared=len(shared),
                                 regular_after=len(ids['S'].keys()-ids['SH'].keys())),
                   mtb_draw_sha256=digest(drawn), mtb_by_family=counts,
                   interface=Counter(x['cell'] for x in blind), interface_n=len(public),
                   visibility_rule='Public nonblank stem without image marker or explicit numerical teacher question. '
                    'Blank with partial numerical or operation context, or stem with image marker, is partial. '
                    'Otherwise missing. Heuristic, not human annotation.',
                   suffix_rule='Exact two-turn tail or >=0.85 Jaccard over character 5-grams of final 300 '
                    'normalized characters (min 24), cross-panel, unique histories. Warnings only.',
                   MTB=mtb, EduardoRL=tr, edu_identity_rule='Reserved moves for interface and timing, opening '
                   'learner turns only for natural and quarantined. Stage 0 source hashes also checked.',
                   canonical_sha256={k:digest(v) for k,v in files.items()})
    return files, summary


# Canonical hashes from the read-only, pre-inference CPU projection dry run.
# Recompute separately from the stored JSON rather than trusting summary fields.
PINS = {
    'public/interface.json':'59033203899cf4cdfcbc7850679c285d8566b8041dcd65b482a387ea8bdb8d11',
    'sealed/interface.json':'2564178aed0f4ddffd0268fd58141e1c6b0d3db85adf2ddefe294935edf98417',
    'sealed/natural.json':'0aa4ab15b9f61cc8f0da74c4ec2cb9fd1a004eab93f067ca2568375e57f28f70',
    'sealed/mtb_assignments.json':'a06040f931179ace589b960573c301985ab7d45c3989cd3cb9bff302b5512cff',
}


def independent_replay(files):
    """Reproduce the ordered assignment from the *paired P keys* and Stage 0 manifest."""
    assert {k:digest(v) for k,v in files.items()} == PINS
    sel, ex, contexts, configs, old, split, prefixes, teacher, _ = frozen_inputs()
    fs = ex['families']
    exclude = {fs[k] for ks in ex['exclusions'].values() for k in ks}
    exclude.update(fs[k] for k in old)
    candidates = defaultdict(lambda:defaultdict(list))
    for k, f in fs.items():
        if f not in exclude and k.startswith('pedagogy_following'):
            task, idx = k.split('/')
            candidates['PH' if task.endswith('hard') else 'P'][f].append(int(idx))
    h, r = map(set,(candidates['PH'], candidates['P']))
    rng, picks = random.Random(42), random.Random('42|one-prefix')
    first = rng.sample(sorted(h-r),8)
    regular = rng.sample(sorted(r-h),8)
    later = rng.sample(sorted(r-h-set(regular)),64)
    roster = []
    for p, c, families in [('interface','PH',first),('natural','PH',sorted(h-set(first))),
                            ('interface','P',regular),('natural','P',later)]:
        for f in families:
            i = picks.choice(sorted(candidates[c][f]))
            roster.append((p,c,i,sha(f)))
    expected = []
    for g in files['sealed/mtb_assignments.json']:
        for c, rec in g['records'].items():
            if c.startswith('P'):
                expected.append((g['panel'],c,rec['idx'],rec['family']))
    assert expected == roster
    assert split['stage1_natural_96'] == files['sealed/natural.json']['EduardoRL']
    assert {(r['idx'],r['move']) for r in files['sealed/interface.json'] if r['dataset']=='EduardoRL'} == {
        (t['idx'],t['move']) for t in split['stage1_interface_32']}
    for row, meta in zip(files['public/interface.json'],files['sealed/interface.json']):
        if meta['dataset']=='EduardoRL':
            f,s,t = prefixes[meta['idx']]
            assert f == meta['family'] and row == tr_prompt(teacher,s,t)
        else:
            assert contexts[meta['key']] == (row['problem'], row['turns'])
            assert sha(fs[meta['key']]) == meta['family']
    return dict(paired_replay=len(roster), matched_pins=len(PINS), edu_reserved_rows=len(split['stage1_interface_32']))


def main():
    from common import save
    assert __debug__ and not os. environ.get('CUDA_VISIBLE_DEVICES')
    assert Path(os. environ['WAVE1']).resolve() == RUN
    files, summary = prepare()
    assert summary['canonical_sha256'] == PINS
    for path, value in files.items():
        save(path,value)
    summary['replay'] = independent_replay({k:json.loads((RUN/k).read_text()) for k in PINS})
    summary['file_sha256'] = {k:sha((RUN/k).read_bytes()) for k in PINS}
    save('summary/splits.json',summary)
    print('Verified assignments',summary['replay'],summary['interface'])


if __name__ == '__main__':
    main()
