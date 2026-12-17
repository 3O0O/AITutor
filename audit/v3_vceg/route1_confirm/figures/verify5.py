"""Read Figure 5 back independently of fig5.py, using only the released estimates."""
import csv
import json
import math
import os

import pdfplumber
from PIL import Image
from pypdf import PdfReader
from pypdf.generic import ContentStream

from paperplot import BLUE, GREEN, ROOT, FONTS, check, digest, local

STEM = 'fig5_confirm_192'
QA = local('qa') / STEM
PDF, PNG = local(STEM + '.pdf'), local(STEM + '.png')
SOURCE = check(ROOT.parent / 'results' / 'decision.json')


def read_csv(name):
    with check(QA/name).open(encoding='utf-8', newline='') as stream:
        return list(csv.DictReader(stream))


def manifest_checks():
    m = json.loads(check(QA/'manifest.json').read_bytes())
    files = [PDF, PNG, SOURCE, ROOT/'paperplot.py', ROOT/'fig5.py', ROOT/'verify5.py']
    files.extend(QA/name for name in ('labels.csv', 'runs.csv', 'artist-marks.csv',
                                      'caption.md', 'gray.png', 'protan.png', 'deutan.png'))
    assert m['sha256'] == {os.path.relpath(f, QA): digest(f) for f in files}
    assert m['font_hashes'] == {str(f): digest(f) for f in FONTS}
    assert m['source'] == '../../fig5.py' and m['figure'] == f'../../{STEM}.pdf'
    assert m['pdf_images'] == 0 and m['min_size_bp'] >= 9
    assert m['render_dpi'] == 300 and m['vector_paths_read'] == 17
    for image in (PNG, QA/'gray.png', QA/'protan.png', QA/'deutan.png'):
        with Image.open(image) as im:
            assert all(abs(x-300) < .1 for x in im.info['dpi'])
            assert list(im.size) == m['pixels']
            assert all(abs(a-b) <= 1 for a,b in zip(im.size, (2025, 2500)))
            im.verify()
    return m


def exported_labels(manifest):
    # PDFPlumber returns characters in PDF content order. Match all text runs, even
    # spaces, signs, descriptive notes and axis ticks, to the planned typesetting.
    with pdfplumber.open(PDF) as doc:
        assert len(doc.pages) == 1
        page = doc.pages[0]
        assert (page.width, page.height) == (486, 600) and not page.images
        chars = page.chars
    assert all(c['size'] >= 8.999 and c['x0'] >= 0 and c['x1'] <= 486
               and c['top'] >= 0 and c['bottom'] <= 600 for c in chars)
    pos, lines = 0, {}
    labels = read_csv('labels.csv')
    assert len(labels) == manifest['text_elements']
    for r in labels:
        text = r['text']
        run = chars[pos:pos+len(text)]
        pos += len(text)
        actual = ''.join(c['text'] for c in run)
        assert actual == text, (actual, text)
        x, y, width, size = (float(r[k]) for k in ('x', 'y', 'width', 'size'))
        assert abs(run[0]['x0']-x) < .02 and abs(run[-1]['x1']-x-width) < .05, text
        assert all(abs(c['size']-size) < .01 and
                   abs((c['top']+c['bottom'])/2-y) < 2.5 for c in run), text
        lines.setdefault(y, []).append((x, width, actual))
    assert pos == len(chars)
    for y, cells in lines.items():
        cells.sort()
        for (x, w, s), (x2, _, t) in zip(cells, cells[1:]):
            assert x+w+1 <= x2, (y, s, t)
    return lines


def exported_paths(manifest):
    reader = PdfReader(PDF)
    page = reader.pages[0]
    fonts = []
    for ref in page['/Resources']['/Font'].get_object().values():
        font = ref.get_object()
        assert font['/Subtype'] == '/TrueType' and '/FontFile2' in font['/FontDescriptor']
        fonts.append(str(font['/BaseFont']))
    assert len(fonts) == 2 and fonts == manifest['embedded_truetype']
    paths, tag = {}, None
    for args, op in ContentStream(page.get_contents(), reader).operations:
        if op == b'BMC':
            tag = str(args[0])
            assert tag not in paths
            paths[tag] = []
        elif op == b'EMC':
            tag = None
        elif tag and op in (b'm', b'l', b'c', b're'):
            coords = list(map(float, args))
            if op == b're':
                x, y, w, h = coords
                coords = [x, y, x+w, y+h]
            paths[tag].extend(zip(coords[::2], coords[1::2]))
    assert set(paths) == {'/Target3pp'} | {f'/{t}{i}' for t in ('Point','Interval') for i in range(17)}
    return paths


def expected_rows():
    yield 'a', 49, 'all', 'closed', 'ACB'
    yield 'a', 66, 'all', 'closed', 'R'
    yield 'a', 83, 'all', 'math', 'ACB'
    for i, policy in enumerate(('CBA', 'random', 'permuted', 'X')):
        yield 'b', 179+16*i, 'all', 'closed', policy
    for i, policy in enumerate(('CBA', 'random', 'permuted')):
        yield 'b', 245+16*i, 'all', 'math', policy
    yield 'b', 295, 'AB', 'math', 'ACB'
    for y, room in ((372, 'closed'), (406, 'n800'), (440, 'n1600')):
        yield 'c', y, 'all', room, 'ACB'
        yield 'c', y+16, 'AB', room, 'ACB'


def text_at(lines, y):
    return [t for _, _, t in lines[y]]


def pp(v):
    return '0.00' if round(v, 2) == 0 else format(v, '+.2f').replace('-', '−')


def compare(groups, lines, paths):
    orders = {'ACB': 'A > C > B', 'R': 'Self-check (R)', 'CBA': 'C > B > A',
              'random': 'Equal odds', 'permuted': 'Within shard', 'X': 'No lesson (X)'}
    rooms = {'closed': 'Closed 800', 'n800': 'Natural 800', 'n1600': 'Natural 1,600'}
    planned, actual = read_csv('runs.csv'), read_csv('artist-marks.csv')
    expected = list(expected_rows())
    assert len(planned) == len(actual) == len(expected) == 17
    for i, (panel, y, group, room, policy) in enumerate(expected):
        r, a = planned[i], actual[i]
        key = f'{panel}_{group}_{room}_{policy}'
        assert r['key'] == a['key'] == key and r['unit'] == a['unit'] == 'pp'
        assert r['color'] == (GREEN if room == 'math' else BLUE)
        assert r['shape'] == ('square' if room == 'math' else 'circle')
        assert r['hollow'] == str(group == 'AB')
        data = groups[group][room]
        assert data['n'] == (576 if group == 'all' else 192)
        stat = data['contrasts'][policy]
        level = 'bonf3' if panel == 'a' else 'ci95'
        path = f'groups.{group}.{room}.contrasts.{policy}'
        assert r['source'] == f'../results/decision.json#{path}.estimate & {path}.{level}["envelope"]'
        ci = stat[level]
        assert ci['envelope'] == [min(ci['family'][0], ci['component'][0]),
                                  max(ci['family'][1], ci['component'][1])]
        assert abs(data['means']['J4'] - data['means'][policy] - stat['estimate']) < 1e-12
        numbers = [100*x for x in [stat['estimate'], *ci['envelope']]]
        for col, val in zip(('value', 'low', 'high'), numbers):
            assert abs(float(r[col])-val) < 1e-10, key
            assert abs(float(a['mean' if col == 'value' else col])-val) < .001, key
        if panel == 'c':
            names = [rooms[room], 'All pairs' if group == 'all' else 'AB only']
        else:
            names = [('Math · '+group) if room == 'math' else 'P · closed 800', orders[policy]]
        assert text_at(lines, y) == names + [pp(v) for v in numbers], key
        assert all(abs(x+w/2-col) < .01 for (x,w,_), col in zip(lines[y][2:], (363,409,455)))
        assert float(r['y']) == y and (float(r['x1']), float(r['x2'])) == (164,327)
        lo, hi = float(r['axis_min']), float(r['axis_max'])
        assert lo < 0 < hi and all(lo <= v <= hi for v in numbers)
        def projected(v):
            return 164 + 163*(v-lo)/(hi-lo)
        ticks = lines[{'a': 99, 'b': 311, 'c': 472}[panel]]
        assert '0' in [s for _,_,s in ticks]
        for x, w, s in ticks:
            assert abs(x+w/2-projected(int(s.replace('−', '-')))) < .001
        xs, ys = zip(*paths[f'/Point{i}'])
        assert abs((min(xs)+max(xs))/2 - projected(numbers[0])) < .001
        assert abs((min(ys)+max(ys))/2 - (600-y)) < .001
        ends = paths[f'/Interval{i}']
        assert len(ends) == 2
        for (x, v), target in zip(ends, numbers[1:]):
            assert abs(x-projected(target)) < .001 and abs(v-(600-y)) < .001
        if i == 0:
            target = paths['/Target3pp']
            assert len(target) == 2 and all(abs(x-projected(3)) < .001 for x,_ in target)
            assert sorted(600-v for _,v in target) == [41,57]


def details(data, lines):
    assert data['families'] == 192 and data['bootstrap']['reps'] == 50000
    assert text_at(lines, 116)[0] == 'Decision   ' + data['decision']['verdict']
    assert '+3 pp' in text_at(lines, 116)[1]
    for y in (31, 161, 354):
        main = ['Outcome','Comparator','J4 minus comparator (pp)']
        budget = ['Readout','Pairs','J4 minus A > C > B (pp)']
        assert text_at(lines, y) == (budget if y == 354 else main) + ['Gain','Lower','Upper']
    assert 'Bonferroni' in text_at(lines, 12)[1]
    assert all(text_at(lines, y)[1] == 'Pointwise 95% CIs' for y in (142,335))
    assert text_at(lines, 516) == ['Pair set','Eligible / all','Coverage','Resolved',
                                   'Correct','J4','A > C > B','C > B > A']
    for y, label, group in ((534,'All pairs','all'), (551,'AB only','AB')):
        t = data['groups'][group]['math']
        e, n, v, k = (t[key] for key in ('eligible','n','valid','strict_correct'))
        assert 0 <= k <= v <= e <= n and abs(e/n-t['coverage']) < 1e-12
        scores = [t['conditional'][s] for s in ('J4','ACB','CBA')]
        if e:
            assert all(0 <= x <= 1 for x in scores)
            assert abs((k + .5*(e-v))/e-scores[0]) < 1e-12
            assert abs((scores[0]-scores[1])*e/n-t['contrasts']['ACB']['estimate']) < 1e-12
        else:
            assert scores == [None]*3
        cells = [label,f'{e} / {n}',f"{t['coverage']*100:.1f}%",str(v),str(k)]
        cells += ['n/a' if x is None else f'{100*x:.1f}%' for x in scores]
        assert text_at(lines, y) == cells


def main():
    if not __debug__:
        raise RuntimeError('Run without -O to keep the verification checks enabled.')
    manifest = manifest_checks()
    data = json.loads(SOURCE.read_bytes())
    labels, paths = exported_labels(manifest), exported_paths(manifest)
    compare(data['groups'], labels, paths)
    details(data, labels)
    print('Figure 5 verified. All 17 points and intervals, the +3 pp target, labels, '
          'conditional scores, source hashes, fonts and 300 dpi exports passed.')


if __name__ == '__main__':
    main()
