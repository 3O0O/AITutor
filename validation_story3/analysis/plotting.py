"""Shared fixed-size Matplotlib style, final artist readback and figure provenance."""
import csv
import hashlib
import json
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.text import Text
from matplotlib.collections import LineCollection, PathCollection
import numpy as np
from PIL import Image

COLORS = ["#0072B2", "#D55E00", "#009E73", "#AA3377", "#E69F00", "#332288", "#56B4E9"]
plt.rcParams.update({
    "pdf.fonttype": 42, "ps.fonttype": 42, "font.family": "DejaVu Sans",
    "font.size": 9, "axes.titlesize": 10, "axes.titleweight": "bold",
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.edgecolor": "#707780", "axes.linewidth": 0.7,
    "text.color": "#1D2839", "axes.labelcolor": "#1D2839",
    "xtick.color": "#354358", "ytick.color": "#354358",
    "xtick.labelsize": 8, "ytick.labelsize": 8, "legend.fontsize": 8,
    "legend.frameon": False, "axes.axisbelow": True,
    "grid.linewidth": 0.6, "grid.color": "#DDE2E9", "lines.linewidth": 1.45,
    "axes.prop_cycle": plt.cycler(color=COLORS),
})


def _csv(path, rows):
    with path.open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for row in rows for k in row)))
        writer.writeheader()
        writer.writerows(rows)


def _marks(fig):
    for i, ax in enumerate(fig.axes):
        for artist in [*ax.lines, *ax.collections, *ax.patches, *ax.images]:
            if not artist.get_visible():
                continue
            if isinstance(artist, LineCollection):
                points = [v.tolist() for v in artist.get_segments()]
            elif isinstance(artist, PathCollection):
                points = artist.get_offsets().tolist()
            elif artist in ax.images:
                points = artist.get_array().tolist()
            elif artist in ax.lines:
                points = artist.get_xydata().tolist()
            elif artist in ax.patches:
                points = artist.get_patch_transform().transform(artist.get_path().vertices).tolist()
            else:
                points = [v.vertices.tolist() for v in artist.get_paths()]
            yield dict(panel=i, title=ax.get_title() or ax.get_title(loc="left"),
                       artist=type(artist).__name__, label=artist.get_label(), data=json.dumps(points))


def _layout(fig):
    # Measure actual displayed strings, including figure-level legends and annotations.
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    issues, boxes = [], []
    for t in fig.findobj(Text):
        if not t.get_visible() or not t.get_text().strip() or t.axes and not t.axes.get_visible():
            continue
        box = t.get_window_extent(renderer)
        if box.width < 1 or box.height < 1:
            continue
        if box.x0 < -1 or box.y0 < -1 or box.x1 > fig.bbox.width + 1 or box.y1 > fig.bbox.height + 1:
            issues.append(["outside", t.get_text()])
        for prev, label in boxes:
            if min(prev.x1, box.x1) - max(prev.x0, box.x0) > 1 and (
                    min(prev.y1, box.y1) - max(prev.y0, box.y0) > 1):
                issues.append(["overlap", label, t.get_text()])
        boxes.append((box, t.get_text()))
    return issues


def _preview(png, dest):
    # Linear-light approximate protan/deutan simulations, alongside original and gray.
    im = Image.open(png).convert("RGB")
    im.thumbnail((820, 1100))
    rgb = np.asarray(im, dtype=float) / 255
    lin = np.where(rgb < .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)
    panel = Image.new("RGB", (im.width * 2, im.height * 2), "white")
    panel.paste(im)
    panel.paste(im.convert("L"), (im.width, 0))
    for i, matrix in enumerate((
            [[.152, 1.053, -.205], [.115, .786, .099], [-.004, -.048, 1.052]],
            [[.367, .861, -.228], [.280, .673, .047], [-.012, .043, .969]])):
        x = np.clip(lin @ np.array(matrix).T, 0, 1)
        srgb = np.where(x <= .0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - .055)
        panel.paste(Image.fromarray(np.rint(srgb * 255).astype("uint8")), (im.width * i, im.height))
    panel.save(dest)


def save_figure(fig, out, stem, runs, seed):
    out = Path(out)
    qa = out / (stem + "_qa")
    qa.mkdir(parents=True, exist_ok=True)
    runs = list(runs)
    issues = _layout(fig)
    _csv(qa / "runs.csv", runs)
    _csv(qa / "artist-marks.csv", list(_marks(fig)))
    png, pdf = (out / f"{stem}.{ext}" for ext in ("png", "pdf"))
    fig.savefig(png, dpi=300)
    fig.savefig(pdf, metadata={"CreationDate": None})
    _preview(png, qa / "preview.png")
    paths = [png, pdf, qa / "runs.csv", qa / "artist-marks.csv", qa / "preview.png",
             Path(__file__), Path(sys.argv[0]), Path(__file__).with_name("common.py")]
    doc = dict(seed=seed, command=sys.argv, matplotlib=matplotlib.__version__, dpi=300,
               size_inches=fig.get_size_inches().tolist(), text_issues=issues,
               review="Pending final manuscript review. Preview order is original, gray, protan, deutan.",
               sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths if p.is_file()})
    (qa / "manifest.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf8")
    if issues:
        print(f"Check {stem} layout in {qa} ({len(issues)} text warnings)", file=sys.stderr)
    plt.close(fig)

