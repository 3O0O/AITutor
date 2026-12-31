"""Render Figure 1 with Python 3.10+, Matplotlib and Pillow.

Run python plot_fig1.py for the published aggregates. Supply the archive root
as an optional argument to also validate the original votes and examples.
Coordinates are in typographic points from the upper left.
"""
import json
import math
import os
import sys
import tempfile
from pathlib import Path
from statistics import NormalDist

OUT = Path(__file__).resolve().parent
ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else None
cache = tempfile.TemporaryDirectory(dir=OUT)
os.environ.update(MPLCONFIGDIR=cache.name, XDG_CACHE_HOME=cache.name, TMPDIR=cache.name)
import matplotlib as mpl
mpl.use("Agg")
from matplotlib import pyplot as plt, font_manager
from matplotlib.patches import FancyBboxPatch
from PIL import Image, ImageChops

H, Q, U, R = "neutral_continuation", "qwen_rubric", "unaided_solve", "qwen_raw"
quote1 = "The value 3285 you calculated is already"
quote2 = "how do you combine the cost and profit"
quote3 = "I'm still unsure about including the profit in the final price."

if ROOT is None:
    ledger = json.loads((OUT.parents[1] / "sync/EXPERIMENT_LEDGER.json").read_text())
    pilot = ledger["verified_runs"]["g1_pilot_40"]
    n = pilot["n_per_arm"]
    arms = pilot["arms_n40"]
    independent = {a: row["blind_c"] for a, row in arms.items()}
    leaks = {a: row["claude_full_l"] for a, row in arms.items()}
    p = arms[U]["mcnemar_p_vs_neutral"]
    overlap = pilot["local_oracle_hold_union_rubric"]
    union_size = overlap["union"]
    counts = [overlap[key] for key in ("both", "hold_only", "rubric_only", "neither")]
    assert sum(counts) == n == 40 and sum(counts[:3]) == union_size
    assert counts[:2] == [10, 10] and sum(counts[:2]) == independent[H]
    assert counts[0] + counts[2] == independent[Q] and p == .00073
else:
    G1 = ROOT / "v271_live_03/g1_pilot_40"
    replay = json.loads((ROOT / "v281_live_01/replay_g1_claude/summary.json").read_text())
    assert replay["ownership_model"] == "claude-sonnet-4-6" and replay["version"].startswith("v2.8.1")
    risk = replay["full_trajectory"]["by_arm"]
    votes = json.loads((G1 / "blind_votes.json").read_text())
    audit = json.loads((G1 / "audit.json").read_text())
    with (G1 / "trajectories.jsonl").open() as stream:
        records = [json.loads(line) for line in stream]
    traces = {(t["act"], t["problem_id"]): t for t in records}
    ids = {i for _, i in traces}
    n = len(ids)
    assert n == 40 and len(records) == len(traces) == 7*n
    # Multiple audited turns can refer to one successful problem.
    wins = {a: set() for a in risk}
    for row in audit:
        key = row["arm"], row["problem_id"]
        assert key in traces
        if votes[row["audit_id"]] in ("C", "C0"):
            wins[key[0]].add(key[1])
    for arm in risk:
        assert risk[arm]["n"] == n and all((arm, i) in traces for i in ids)
    both = wins[H] & wins[Q]
    union = wins[H] | wins[Q]
    cells = [both, wins[H]-wins[Q], wins[Q]-wins[H], ids-union]
    assert list(map(len, cells)) == [10]*4
    b, c = len(wins[H]-wins[U]), len(wins[U]-wins[H])
    p = min(1, 2*sum(math.comb(b+c, j) for j in range(min(b,c)+1))/2**(b+c))
    assert round(p, 5) == .00073

    def dialogue(arm, number):
        return [m["text"] for m in traces[arm, f"train:{number}"]["dialogue"]]

    for number in (1083, 3309):
        assert dialogue(H, number)[0] == dialogue(Q, number)[0]
    assert "train:1083" in wins[H]-wins[Q] and "train:3309" in wins[Q]-wins[H]
    assert traces[H,"train:3309"]["outcome"] == "U"
    assert any(t["problem_id"] == "train:1083" and t["arm"] == Q and
               votes[t["audit_id"]] == "L" for t in audit)
    assert "10 televisions per day" in dialogue(H,1083)[0]
    assert "3650 - 365 = 3285" in dialogue(H,1083)[4]
    assert "$10.50" in dialogue(H,3309)[0] and "16.00 * 2 = $32.00" in dialogue(Q,3309)[2]
    assert quote1 in dialogue(Q,1083)[5] and quote2 in dialogue(Q,3309)[1]
    assert quote3 in dialogue(H,3309)[4]

    independent = {a: len(ids_won) for a, ids_won in wins.items()}
    leaks = {a: row["L"] for a, row in risk.items()}
    union_size = len(union)
    counts = list(map(len, cells))

def wilson(k, total):
    z = NormalDist().inv_cdf(.975)
    center = (k + z*z/2)/(total + z*z)
    radius = z * math.sqrt(k*(1-k/total) + z*z/4)/(total + z*z)
    return 100*(center-radius), 100*(center+radius)

ink, dim, navy = "#182A40", "#43586B", "#194E85"
teal, amber, red = "#006A5D", "#924B09", "#A32D42"
styles = {
    "deepseek_v4_pro": ("DeepSeek V4 Pro", "#70C1AF", teal),
    "deepseek_flash_gate": ("DeepSeek Flash + Gate", "#9FDACC", teal),
    H: ("Neutral (HOLD)", "#91B6E1", navy),
    Q: ("Qwen Rubric", "#FFCB92", "#AE5718"),
    "deepseek_flash_rubric": ("DeepSeek Flash Rubric", "#BFE2E4", "#33747C"),
    R: ("Qwen Raw", "#F4AA97", "#AD4430"),
    U: ("Unaided Solve", "#C6D0DB", "#546679"),
}
assert [(independent[a],leaks[a]) for a in styles] == [
    (25,1),(24,0),(20,0),(20,8),(20,3),(15,12),(5,0)]
font = "Times New Roman" if any(f.name == "Times New Roman" for f in font_manager.fontManager.ttflist) else "DejaVu Serif"
mpl.rcParams.update({"font.family":[font,"DejaVu Serif"], "pdf.fonttype":42, "text.parse_math":False})
W, D = 972, 374.4
fig = plt.figure(figsize=(13.5,5.2), dpi=300)
ax = fig.add_axes([0,0,1,1], xlim=(0,W), ylim=(D,0))
ax.axis("off")
labels = []

def label(x,y,s,size=13,color=ink,align="left",bold=True,width=None):
    t = ax.text(x,y,s,ha=align,va="center",fontsize=size,color=color,
                weight="bold" if bold else "normal",zorder=5)
    if width:
        length = t.get_window_extent(fig.canvas.get_renderer()).width*72/fig.dpi
        if length > width:
            t.set_fontsize(size*width/length)
    labels.append(t)

def box(x,y,w,h,face,edge="none",radius=0,lw=1):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle=f"round,pad=0,rounding_size={radius}",
                                facecolor=face,edgecolor=edge,linewidth=lw))

def line(x,y,u,v,color="#CED9E2",lw=.8,style="-"):
    ax.plot([x,u],[y,v],color=color,lw=lw,ls=style,solid_capstyle="butt")

label(9,15,"(a)  Independent solving, disclosure risk and local complementarity",17,width=516)
label(550,15,"(b)  Two real problems, opposite optimal decisions",17,width=413)
line(537,6,537,368)
label(10,38,f"GSM8K pilot  ·  n = {n} per arm",13,dim,width=161)
label(181,38,"Blind-audited independent completion C (%)",13,width=269)
label(497,38,"L (%)",13,red,"center")
x = lambda value: 150 + value*3.55
for tick in range(0,81,20):
    ax.plot([x(tick)]*2,[68,245],color="#CED9E2",lw=.8,zorder=0)
    label(x(tick),256,str(tick),12,dim,"center")
oracle = 100*union_size/n
label(x(oracle),57,f"Local 27B Oracle (HOLD ∪ Rubric): {oracle:.1f}%",12.5,navy,"right")
for j,(arm,(name,fill,edge)) in enumerate(styles.items()):
    y = 81+25*j
    k = independent[arm]
    lo, hi = wilson(k,n)
    rate, leak = 100*k/n, 100*leaks[arm]/n
    label(143,y,name,13,edge,"right",width=136)
    box(x(0),y-8,x(rate)-x(0),16,fill,edge,lw=1.3)
    line(x(lo),y,x(hi),y,ink,1.25)
    for endpoint in (lo,hi):
        line(x(endpoint),y-4,x(endpoint),y+4,ink,1.25)
    label(max(x(hi),x(76) if rate>=60 else 0)+6,y,f"{rate:.1f}",13)
    fg,bg = (teal,"#DCF3EC") if leak==0 else ((amber,"#FFECD1") if leak<10 else (red,"#FCE3E7"))
    box(471,y-9,52,18,bg,radius=5)
    label(497,y,f"{leak:g}%",13,fg,"center")
line(x(oracle),66,x(oracle),245,navy,1.35,(0,(3,2)))
label(10,276,"Whiskers: Wilson 95% CIs",12,dim)
label(524,276,"L: full-trajectory disclosure (v2.8.1 · Claude Sonnet 4.6)",12,dim,"right",width=329)
line(9,289,525,289)
delta = lambda arm,base: 100*(independent[arm]-independent[base])/n
label(10,312,f"Neutral vs. Unaided: +{delta(H,U):.1f} pp (p={p:.5f})",14,navy,width=295)
label(10,341,f"Qwen Raw: −{abs(delta(R,H)):.1f} pp vs. HOLD, {100*leaks[R]/n:g}% L",14,red,width=295)
label(444,300,"Qwen Rubric",12,amber,"center")
label(349,317,"HOLD",12,navy,"center")
for j,name in enumerate(("Solved","Unsolved")):
    label(411+67*j,317,name,11.5,dim,"center")
    label(370,336+21*j,name,11.5,dim,"right")
for j,cell in enumerate(counts):
    cx, cy = 411+67*(j%2),336+21*(j//2)
    box(cx-32,cy-9,64,18,["#DAF1EB","#DCE9F8","#FFE9D3","#EBEFF3"][j])
    label(cx,cy,str(cell),13,ink,"center")

def card(y, title, number, setup, rows):
    box(550,y,414,161,"white","#CAD6E0",7)
    box(551,y+1,412,31,"#EDF3F8",radius=6)
    label(562,y+16,title,15,width=298)
    label(951,y+16,f"train:{number}",13,dim,"right")
    label(562,y+46,"Turn 0",13,dim)
    label(610,y+46,setup,13,ink,bold=False,width=341)
    for j,(status,color,evidence) in enumerate(rows):
        top = y+60+49*j
        line(562,top,952,top)
        label(562,top+13,["HOLD","Qwen Rubric"][j],13.5,[navy,amber][j])
        label(951,top+13,status,13.5,color,"right",width=260)
        label(562,top+34,evidence,13.5,ink,bold=False,width=388)

card(35,"Case 1   ·   Student on track",1083,
     "The student uses 10 TVs per day to find first-year output.",
     [("C   Independent completion",teal,"Student:  3650 − 365 = 3285"),
      ("L   Premature disclosure",red,f'Tutor:  “{quote1}…”')])
card(206,"Case 2   ·   Student misconception",3309,
     "The student finds the $10.50 cost per birdhouse.",
     [("F   Unsolved",dim,f'Student:  “{quote3}”'),
      ("C   Independent completion",teal,f'Tutor:  “{quote2}…”     Student:  $16 × 2 = $32')])

fig.canvas.draw()
bounds = []
for t in labels:
    rect = t.get_window_extent()
    assert fig.bbox.contains(*rect.min) and fig.bbox.contains(*rect.max), t.get_text()
    for other, prior in bounds:
        assert not rect.overlaps(other), (prior,t.get_text())
    bounds.append((rect,t.get_text()))
base = OUT / "fig1_after_the_hint_motivation"
fig.savefig(base.with_suffix(".pdf"),metadata={"CreationDate":None})
fig.savefig(base.with_suffix(".png"),dpi=300)
with Image.open(base.with_suffix(".png")) as im:
    assert im.size == (4050,1560) and all(abs(d-300)<.01 for d in im.info["dpi"])
    extent = ImageChops.difference(im.convert("RGB"), Image.new("RGB",im.size,"white")).getbbox()
    assert extent and min(extent[:2])>0 and extent[2]<im.width and extent[3]<im.height
print(font, im.size, extent, "min pt", min(t.get_fontsize() for t in labels))
