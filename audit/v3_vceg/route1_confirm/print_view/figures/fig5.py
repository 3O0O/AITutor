"""Figure 5. Run once, after release, with python3 -B fig5.py then verify5.py."""
import json
import math
from pathlib import Path

from paperplot import BLUE, GREEN, HAIR, INK, MUTED, ROOT, VERM, Paper, check, local

STEM = 'fig5_confirm_192'
SOURCE = ROOT.parent / 'results' / 'decision.json'
W, H = 486, 600
X1, X2 = 164, 327
COLS = (363, 409, 455)
MATH_COLS = (95, 154, 213, 268, 324, 384, 448)
ORDERS = {'ACB': 'A > C > B', 'CBA': 'C > B > A', 'random': 'Equal odds',
          'permuted': 'Within shard', 'R': 'Self-check (R)', 'X': 'No lesson (X)'}
ROOMS = {'closed': 'Closed 800', 'n800': 'Natural 800', 'n1600': 'Natural 1,600'}
SETS = {'all': 'All pairs', 'AB': 'AB only'}

# Each tuple is (PDF y in points, pair set, outcome, comparator).
PRIMARY = [(49, 'all', 'closed', 'ACB'), (66, 'all', 'closed', 'R'),
           (83, 'all', 'math', 'ACB')]
OTHER = [(179, 'all', 'closed', 'CBA'), (195, 'all', 'closed', 'random'),
         (211, 'all', 'closed', 'permuted'), (227, 'all', 'closed', 'X'),
         (245, 'all', 'math', 'CBA'), (261, 'all', 'math', 'random'),
         (277, 'all', 'math', 'permuted'), (295, 'AB', 'math', 'ACB')]
BUDGET = [(372 + 34*i + 16*j, group, room, 'ACB')
          for i, room in enumerate(ROOMS) for j, group in enumerate(SETS)]


def signed(pp):
    return ('0.00' if round(pp, 2) == 0 else f'{pp:+.2f}').replace('-', '−')


def pct(value):
    return 'n/a' if value is None else f'{100*value:.1f}%'


def row_values(groups, row, level):
    _, group, room, policy = row
    entry = groups[group][room]['contrasts'][policy]
    limits = entry[level]['envelope']
    values = (entry['estimate'], *limits)
    assert len(values) == 3 and all(math.isfinite(x) and abs(x) <= 1.0000001 for x in values)
    assert limits[0] <= limits[1]
    return tuple(100*x for x in values)


def scale(triples, primary):
    values = [x for triple in triples for x in triple] + [0]
    if primary:
        values.append(3)
    lo, hi = min(values), max(values)
    # Include zero, use a common scale within each panel, and leave room for caps.
    if hi - lo < 2:
        lo, hi = min(lo, -1), max(hi, 1)
    step = next(s for s in (1, 2, 3, 4, 5, 10, 15, 20, 25, 30, 40, 50, 60)
                if hi - lo <= 4*s)
    first, last = math.floor(lo/step)*step, math.ceil(hi/step)*step
    return first - .25*step, last + .25*step, list(range(first, last+1, step))


def heading(p, y, title, note):
    p.text(8, y, title, size=10.8, bold=True)
    p.text(W-8, y, note, color=MUTED, align='right')


def forest(p, groups, panel, rows, header, title):
    primary = panel == 'a'
    budget = panel == 'c'
    level = 'bonf3' if primary else 'ci95'
    heading(p, header-19, f'({panel})  {title}',
            'Simultaneous 95% CIs (Bonferroni)' if primary else 'Pointwise 95% CIs')
    p.text(8, header, 'Readout' if budget else 'Outcome', bold=True)
    p.text(84, header, 'Pairs' if budget else 'Comparator', bold=True)
    axis_label = 'J4 minus A > C > B (pp)' if budget else 'J4 minus comparator (pp)'
    p.text((X1+X2)/2, header, axis_label, bold=True, align='center')
    for x, label in zip(COLS, ('Gain', 'Lower', 'Upper')):
        p.text(x, header, label, align='center', bold=True)
    p.line(7, header+9, W-7, header+9)
    for j, (y, group, room, policy) in enumerate(rows):
        if j % 2:
            p.rect(7, y-7.5, W-14, 15, '#F1F5F7')
        if j and y - rows[j-1][0] == 18:
            p.line(7, y-9, W-7, y-9)
    values = [row_values(groups, row, level) for row in rows]
    bottom = rows[-1][0] + 8
    axis = p.axis(X1, X2, rows[0][0]-8, bottom, *scale(values, primary))
    if primary:
        # Only the primary transfer contrast has a practical threshold.
        y = rows[0][0]
        p.c.addLiteral('/Target3pp BMC')
        p.line(axis(3), y-8, axis(3), y+8, color=VERM, width=1.6, dash=[3, 2])
        p.c.addLiteral('EMC')
    for (y, group, room, policy), triple in zip(rows, values):
        math_row = room == 'math'
        label = f'Math · {group}' if math_row else 'P · closed 800'
        p.text(8, y, ROOMS[room] if budget else label)
        p.text(84, y, SETS[group] if budget else ORDERS[policy])
        path = f'groups.{group}.{room}.contrasts.{policy}'
        p.point(axis, y, *triple, color=GREEN if math_row else BLUE,
                shape='square' if math_row else 'circle', open=(group == 'AB'),
                key=f'{panel}_{group}_{room}_{policy}', unit='pp',
                source=f'../results/decision.json#{path}.estimate & {path}.{level}["envelope"]')
        for j, (x, value) in enumerate(zip(COLS, triple)):
            p.text(x, y, signed(value), bold=(j == 0), align='center',
                   color=INK if j == 0 else MUTED)
    divider = bottom + (38 if primary else 22)
    p.line(7, divider, W-7, divider)


def math_panel(p, groups):
    heading(p, 496, '(d)  Math choices on eligible pairs', 'Last three columns show conditional scores')
    labels = ('Eligible / all', 'Coverage', 'Resolved', 'Correct', 'J4', ORDERS['ACB'], ORDERS['CBA'])
    p.text(8, 516, 'Pair set', bold=True)
    for x, label in zip(MATH_COLS, labels):
        p.text(x, 516, label, align='center', bold=True)
    p.line(7, 525, W-7, 525)
    p.rect(7, 543, W-14, 16, '#F1F5F7')
    p.line(295, 508, 295, 559)
    for y, group in zip((534, 551), SETS):
        data = groups[group]['math']
        p.text(8, y, SETS[group])
        cells = [f"{data['eligible']} / {data['n']}", pct(data['coverage']),
                 data['valid'], data['strict_correct']]
        cells += [pct(data['conditional'][s]) for s in ('J4', 'ACB', 'CBA')]
        for x, cell in zip(MATH_COLS, cells):
            p.text(x, y, cell, align='center', bold=(x == 324))
    p.text(8, 573, 'An eligible pair has two S ratings for one reply and two E ratings for the other.', color=MUTED)
    p.text(8, 587, 'Correct counts resolved choices of the S reply. Unresolved choices earn half credit.', color=MUTED)


def describe(groups, verdict):
    caption = (
        '**Figure 5. Transfer and mathematical selection in 192 new problem families.** '
        'J4 (Qwen3-32B with SymPy) selects between anonymized replies in both orders. '
        'The selection is resolved when both orders favor the same reply. Otherwise each reply gets half weight. '
        'All-pair estimates average AB, AC and BC within each family and weight families equally. '
        'A is TutorRL-7B, B is Eduardo-4b and C is the archived demonstration. '
        'Each fixed order chooses the higher-ranked available reply. '
        'A positive difference favors J4. Points give estimates in percentage points (pp). '
        'Circles denote transfer, squares math and hollow markers the AB subset. '
        'Each panel has its own horizontal scale.\n\n'
        '**(a)** P measures exact-answer accuracy on an unseen variant with a forced close at 800 tokens. '
        'Each family and arm contributes eight draws from each of two lessons. '
        'R is self-check. The dashed +3 pp target belongs only to P versus A > C > B. '
        'For each primary contrast the bar spans the outer limits of two Bonferroni-adjusted '
        '98.33% percentile intervals (tail probability 0.05/6), targeting 95% simultaneous coverage. '
        'Both paired bootstraps use 50,000 draws. One resamples families within four domains, '
        'the other resamples 149 broad components and reweights domains equally. '
        f'The prespecified decision is **{verdict}**. Narrow requires a positive lower bound on the math gain and a transfer upper bound below +3 pp, both relative to A > C > B. Decisions use unrounded estimates. In b, the four transfer rows use smaller circles and taller end caps to keep the shortest intervals visible. Marker size carries no statistical weight.\n\n'
        '**(b)** Equal odds splits weight evenly. Within shard assigns the mean choice probabilities '
        'for the same pair type within each original eight-family shard, including the focal family. '
        'X is the independent no-lesson control. Math gains use all 576 pairs (192 for AB alone), '
        'with zero difference on ineligible pairs. **(c)** Natural readouts use the 800-token cutoff '
        'and 1,600-token limit on the same trajectories. The closed readout uses the prespecified ending. '
        'Bars in b and c span the outer limits of two pointwise 95% intervals. The repeated first '
        'estimate in c uses these pointwise intervals. Only panel a informs the decision.\n\n'
        '**(d)** Two blind LLM reviews must both rate one reply reliable (S) and the other '
        'mathematically wrong (E) for the pair to qualify. Coverage is the eligible fraction. '
        'Resolved and correct are counts on eligible pairs. Conditional scores use every eligible '
        'pair, with 1 for selecting S, 0 for E and 0.5 for an unresolved choice. '
        'An empty eligible set yields n/a.'
    )
    primary = []
    for label, row in zip(('P vs A > C > B', 'P vs self-check', 'Math vs A > C > B'), PRIMARY):
        value, lo, hi = row_values(groups, row, 'bonf3')
        primary.append(f'{label} {signed(value)} pp [{signed(lo)}, {signed(hi)}]')
    coverage = []
    for group, label in SETS.items():
        data = groups[group]['math']
        scores = data['conditional']
        coverage.append(f"{label} has {data['eligible']} eligible pairs out of {data['n']}. "
                        f"J4 scores {pct(scores['J4'])} and A > C > B scores {pct(scores['ACB'])}.")
    alt = ('Three primary differences with simultaneous confidence intervals. ' + '. '.join(primary)
           + f'. Decision {verdict}. Secondary rows compare other baselines, token limits and the AB subset. '
           + ' '.join(coverage))
    return caption, alt


def main():
    if not __debug__:
        raise RuntimeError('Run without -O to keep the verification checks enabled.')
    for filename in (STEM+'.pdf', STEM+'.png', Path('qa')/STEM):
        if local(filename).exists():
            raise FileExistsError(filename)
    data = json.loads(check(SOURCE).read_bytes())
    groups, verdict = data['groups'], data['decision']['verdict']
    assert data['families'] == 192 and data['bootstrap']['reps'] == 50000
    assert verdict in {'Go', 'Narrow', 'Stop'}
    assert groups['all']['math']['n'] == 576 and groups['AB']['math']['n'] == 192
    p = Paper(STEM, H, 'Transfer and mathematical selection in 192 new problem families', W)
    forest(p, groups, 'a', PRIMARY, 31, 'Primary comparisons across 192 families')
    p.text(8, 116, f'Decision   {verdict}', bold=True)
    p.text(W-8, 116, 'The dashed line marks +3 pp for P vs A > C > B only.', color=MUTED, align='right')
    forest(p, groups, 'b', OTHER, 161, 'Other comparisons and AB math')
    forest(p, groups, 'c', BUDGET, 354, 'Transfer by token budget and pair set')
    math_panel(p, groups)
    caption, alt = describe(groups, verdict)
    p.finish(sources=[ROOT/'fig5.py', ROOT/'verify5.py', SOURCE], caption=caption, alt=alt)


if __name__ == '__main__':
    main()
