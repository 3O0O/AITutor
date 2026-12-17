#!/usr/bin/env python3
"""Build ccfa-paper-figures compliant Figure 1 (M2-soft Architecture, v2 QA-polished).

Strict adherence to ccfa-paper-figures skill:
- Exact ACL double-column physical width: 6.29921 in (no bbox_inches='tight').
- All text >= 9.0 pt at 1:1 final printed size (passes pdfplumber >= 9 bp floor).
- Okabe-Ito colorblind-safe palette with darkened WCAG-AA text ink for high contrast
  across color, grayscale, protanopia, and deuteranopia views.
- Node-anchored coordinates so arrows auto-follow node moves (Pre-DDL 4-Step Gate).
- Exports editable native SVG (svg.fonttype='none') + embedded TrueType PDF (pdf.fonttype=42)
  and freezes SHA-256 manifest.json via paper_style.write_manifest().
"""
import argparse
import sys
from pathlib import Path

SKILL_SCRIPTS = Path.home() / ".gemini/config/skills/ccfa-paper-figures/scripts"
if not SKILL_SCRIPTS.is_dir():
    SKILL_SCRIPTS = Path.home() / ".codex/skills/ccfa-paper-figures/scripts"
sys.path.insert(0, str(SKILL_SCRIPTS))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Arc, FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle

from paper_style import PALETTES, apply_paper_style, venue_width, write_manifest

OUT_DIR = Path(__file__).resolve().parent


def make_theme(palette_name="okabe_ito"):
    """Map semantic roles onto a colorblind-safe skill palette with high-contrast text inks."""
    pal = PALETTES[palette_name]
    if palette_name == "okabe_ito":
        # ["#000000", "#E69F00", "#56B4E9", "#009E73", "#F0E442", "#0072B2", "#D55E00", "#CC79A7"]
        blue, green, purple, orange, verm = pal[5], pal[3], pal[7], pal[1], pal[6]
        # Darkened luminance-matched text inks so gray/protan/deutan remain WCAG AA crisp
        blue_ink, green_ink, purple_ink, orange_ink, verm_ink = (
            "#005587", "#00664B", "#7A2E5C", "#8F5400", "#9E3E00"
        )
        purple_hdr = "#8C3B6C"
    elif palette_name == "tol_bright":
        blue, green, purple, orange, verm = pal[0], pal[2], pal[5], pal[3], pal[1]
        blue_ink, green_ink, purple_ink, orange_ink, verm_ink = (
            "#2B5278", "#165C22", "#772255", "#7A6D14", "#A82838"
        )
        purple_hdr = "#882266"
    else:
        blue, green, purple, orange, verm = pal[1], pal[3], pal[5], pal[2], pal[0]
        blue_ink, green_ink, purple_ink, orange_ink, verm_ink = (
            "#221866", "#0B5524", "#661840", "#7D6E1C", "#8F3344"
        )
        purple_hdr = "#771D4B"
    return {
        "bg": "#FFFFFF",
        "ink": "#0F172A",
        "muted": "#334155",
        "slate_bd": "#334155",
        "slate_bg": "#F8FAFC",
        "blue": blue,
        "blue_ink": blue_ink,
        "blue_bg": "#EEF5FB",
        "green": green,
        "green_ink": green_ink,
        "green_bg": "#ECF8F3",
        "purple": purple_hdr,
        "purple_bd": purple,
        "purple_ink": purple_ink,
        "purple_bg": "#FAF2F7",
        "orange": orange,
        "orange_ink": orange_ink,
        "orange_bg": "#FFF8E8",
        "verm": verm,
        "verm_ink": verm_ink,
        "verm_bg": "#FEF2EB",
    }


def _box(ax, x, y, w, h, fc, ec, lw=1.25, ls="-", r=0.07, z=2, gid=None):
    patch = FancyBboxPatch(
        (x, y), w, h,
        boxstyle=f"round,pad=0.0,rounding_size={r}",
        fc=fc, ec=ec, lw=lw, ls=ls, zorder=z,
    )
    if gid:
        patch.set_gid(gid)
    ax.add_patch(patch)
    return patch


def _header(ax, x, y, w, h, fc, title, gid=None, z=4):
    bar = FancyBboxPatch(
        (x, y), w, h,
        boxstyle="round,pad=0.0,rounding_size=0.06",
        fc=fc, ec="none", zorder=z,
    )
    sq = Rectangle((x, y), w, h * 0.40, fc=fc, ec="none", zorder=z)
    if gid:
        bar.set_gid(f"{gid}_hdr")
        sq.set_gid(f"{gid}_hdr_sq")
    ax.add_patch(bar)
    ax.add_patch(sq)
    ax.text(
        x + w / 2, y + h * 0.50, title,
        ha="center", va="center", fontsize=9.3, fontweight="bold",
        color="#FFFFFF", zorder=z + 1, gid=f"{gid}_title" if gid else None,
    )


def _arrow(ax, p1, p2, color, lw=1.45, ls="-", z=6, gid=None):
    arr = FancyArrowPatch(
        p1, p2,
        arrowstyle="-|>,head_length=5.2,head_width=3.2",
        color=color, lw=lw, ls=ls, zorder=z, shrinkA=0, shrinkB=0,
    )
    if gid:
        arr.set_gid(gid)
    ax.add_patch(arr)
    return arr


def _poly_arrow(ax, pts, color, lw=1.45, ls="-", z=6, gid=None, halo=False):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    if len(pts) >= 2:
        if halo:
            ax.plot(xs, ys, color="#FFFFFF", lw=lw + 2.4, ls="-", zorder=z - 1.2)
        if len(pts) > 2:
            line, = ax.plot(xs, ys, color=color, lw=lw, ls=ls, zorder=z - 1)
            if gid:
                line.set_gid(f"{gid}_path")
    p_prev, p_end = pts[-2], pts[-1]
    dx, dy = p_end[0] - p_prev[0], p_end[1] - p_prev[1]
    seg_len = (dx * dx + dy * dy) ** 0.5
    if seg_len > 1e-6:
        step = min(seg_len, 0.14) if len(pts) > 2 else seg_len
        p_start = (p_end[0] - dx / seg_len * step, p_end[1] - dy / seg_len * step)
        _arrow(ax, p_start, p_end, color=color, lw=lw, ls=ls if len(pts) == 2 else "-", z=z, gid=gid)


def _padlock(ax, cx, cy, color, z=6):
    ax.add_patch(Arc((cx, cy + 0.035), 0.085, 0.095, theta1=0, theta2=180, color=color, lw=1.35, zorder=z))
    ax.add_patch(FancyBboxPatch((cx - 0.06, cy - 0.055), 0.12, 0.095,
                                boxstyle="round,pad=0.0,rounding_size=0.015", fc=color, ec="none", zorder=z))


def _shield(ax, cx, cy, color, z=6):
    pts = [(cx, cy + 0.075), (cx + 0.065, cy + 0.045), (cx + 0.052, cy - 0.02),
           (cx, cy - 0.075), (cx - 0.052, cy - 0.02), (cx - 0.065, cy + 0.045)]
    ax.add_patch(Polygon(pts, closed=True, fc=color, ec="none", zorder=z))


def default_nodes():
    """Return node bounding boxes (x, y, w, h) in exact physical inches (6.29921 x 4.25)."""
    return {
        # Row 1: Input -> Distill -> Gate -> M2-Diag (y: 2.66 .. 4.14, h=1.48)
        "N0": (0.06, 2.66, 1.24, 1.48),
        "N1": (1.50, 2.66, 1.44, 1.48),
        "N2": (3.14, 2.66, 1.38, 1.48),
        "N3": (4.72, 2.66, 1.52, 1.48),
        # Row 2: M2-Teach (Private | Public) -> Verifier -> [wide PASS gap] -> Output (y: 0.60 .. 1.98)
        "N4": (0.06, 0.60, 3.24, 1.38),
        "N5": (3.50, 0.60, 1.30, 1.38),
        "N6": (5.26, 0.60, 0.98, 1.38),
    }


def render(out_dir=OUT_DIR, *, palette="okabe_ito", label_overrides=None, node_offsets=None,
           write_manifest_file=True):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    width_in = venue_width("acl_double")  # 6.29921 in (exact ACL/EMNLP figure*)
    height_in = 4.25
    th = make_theme(palette)

    labels = {
        "N0": "Input",
        "N1": "1. Distill",
        "N2": "2. Gate",
        "N3": "3. M2-Diag",
        "N4": "4. M2-Teach (Visibility Firewall)",
        "N5": "5. Verifier",
        "N6": "Output",
    }
    if label_overrides:
        labels.update(label_overrides)

    nodes = default_nodes()
    if node_offsets:
        for k, (dx, dy) in node_offsets.items():
            x, y, w, h = nodes[k]
            nodes[k] = (x + dx, y + dy, w, h)

    def east(k, f=0.5):
        x, y, w, h = nodes[k]
        return (x + w, y + h * f)

    def west(k, f=0.5):
        x, y, w, h = nodes[k]
        return (x, y + h * f)

    def south(k, f=0.5):
        x, y, w, h = nodes[k]
        return (x + w * f, y)

    def north(k, f=0.5):
        x, y, w, h = nodes[k]
        return (x + w * f, y + h)

    with plt.rc_context():
        apply_paper_style(base_pt=9.0, palette=palette, font_family="sans-serif", usetex=False)
        plt.rcParams["font.sans-serif"] = ["DejaVu Sans"]
        plt.rcParams["figure.constrained_layout.use"] = False
        plt.rcParams["savefig.bbox"] = None

        fig = plt.figure(figsize=(width_in, height_in), dpi=300)
        fig.patch.set_facecolor(th["bg"])
        ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
        ax.set_facecolor(th["bg"])
        ax.set_xlim(0.0, width_in)
        ax.set_ylim(0.0, height_in)
        ax.axis("off")

        hdr_h = 0.28

        # ---------------- N0: Input ----------------
        x, y, w, h = nodes["N0"]
        _box(ax, x, y, w, h, th["slate_bg"], th["slate_bd"], lw=1.25, gid="N0")
        _header(ax, x, y + h - hdr_h, w, hdr_h, th["slate_bd"], labels["N0"], gid="N0")
        ax.text(x + w / 2, y + 0.96, "Wrong [2189]", ha="center", va="center",
                fontsize=9.2, fontweight="bold", color=th["verm_ink"], zorder=5)
        ax.text(x + w / 2, y + 0.65, "24 = 2×(?) + 6", ha="center", va="center",
                fontsize=9.1, color=th["ink"], zorder=5)
        ax.text(x + w / 2, y + 0.30, "199 Turns\n(~25k tok)", ha="center", va="center",
                fontsize=9.1, color=th["muted"], linespacing=1.18, zorder=5)

        # ---------------- N1: Distill (0 LLM) ----------------
        x, y, w, h = nodes["N1"]
        _box(ax, x, y, w, h, th["blue_bg"], th["blue"], lw=1.35, gid="N1")
        _header(ax, x, y + h - hdr_h, w, hdr_h, th["blue"], labels["N1"], gid="N1")
        ax.text(x + w / 2, y + 0.97, "0 LLM · 11× ↓", ha="center", va="center",
                fontsize=9.1, fontweight="bold", color=th["blue_ink"], zorder=5)
        ax.text(x + w / 2, y + 0.65, "3-Dim KC Stats", ha="center", va="center",
                fontsize=9.1, color=th["ink"], zorder=5)
        ax.text(x + w / 2, y + 0.30, "Top-5 Anchors\n[767] ✓", ha="center", va="center",
                fontsize=9.1, fontweight="bold", color=th["green_ink"], linespacing=1.18, zorder=5)

        # ---------------- N2: Gate (Frozen CART) ----------------
        x, y, w, h = nodes["N2"]
        _box(ax, x, y, w, h, th["green_bg"], th["green"], lw=1.35, gid="N2")
        _header(ax, x, y + h - hdr_h, w, hdr_h, th["green"], labels["N2"], gid="N2")
        ax.text(x + w / 2, y + 0.97, "Frozen CART", ha="center", va="center",
                fontsize=9.1, fontweight="bold", color=th["green_ink"], zorder=5)
        ax.text(x + w / 2, y + 0.64, "RF/CG: 32%", ha="center", va="center",
                fontsize=9.1, color=th["ink"], zorder=5)
        ax.text(x + w / 2, y + 0.28, "Defer: 68%\n+ Leaf Priors", ha="center", va="center",
                fontsize=9.1, color=th["purple_ink"], fontweight="bold", linespacing=1.18, zorder=5)

        # ---------------- N3: M2-Diag ----------------
        x, y, w, h = nodes["N3"]
        _box(ax, x, y, w, h, th["purple_bg"], th["purple"], lw=1.35, gid="N3")
        _header(ax, x, y + h - hdr_h, w, hdr_h, th["purple"], labels["N3"], gid="N3")
        ax.text(x + w / 2, y + 0.97, "Op Breakpoint", ha="center", va="center",
                fontsize=9.1, fontweight="bold", color=th["purple_ink"], zorder=5)
        ax.text(x + w / 2, y + 0.64, "[767]: −const", ha="center", va="center",
                fontsize=9.1, color=th["ink"], zorder=5)
        ax.text(x + w / 2, y + 0.30, "[2189]: −6, ÷2\n→ TD (Soft 4W)", ha="center", va="center",
                fontsize=9.1, fontweight="bold", color=th["verm_ink"], linespacing=1.18, zorder=5)

        # ---------------- N4: M2-Teach (Private | Public Firewall) ----------------
        x, y, w, h = nodes["N4"]
        _box(ax, x, y, w, h, "#FFFFFF", th["green"], lw=1.45, gid="N4")
        _header(ax, x, y + h - hdr_h, w, hdr_h, th["green"], labels["N4"], gid="N4")
        body_h = h - hdr_h - 0.14
        sub_w = (w - 0.32) / 2.0
        px, py = x + 0.08, y + 0.08
        _box(ax, px, py, sub_w, body_h, th["orange_bg"], th["orange_ink"], lw=1.4, ls="--", r=0.05, z=4, gid="N4_priv")
        _padlock(ax, px + 0.15, py + body_h - 0.17, th["orange_ink"])
        ax.text(px + 0.25, py + body_h - 0.17, "Private (Hide)", ha="left", va="center",
                fontsize=9.1, fontweight="bold", color=th["orange_ink"], zorder=5)
        ax.text(px + sub_w / 2, py + 0.50, "Solve: 9", ha="center", va="center",
                fontsize=9.1, fontweight="bold", color=th["ink"], zorder=5)
        ax.text(px + sub_w / 2, py + 0.21, "2×9+6=24 ✓", ha="center", va="center",
                fontsize=9.1, color=th["muted"], zorder=5)

        fw_x = x + w / 2
        ax.plot([fw_x, fw_x], [py, py + body_h], color=th["verm_ink"], lw=1.6, ls=":", zorder=5, gid="N4_firewall")

        qx = fw_x + 0.08
        _box(ax, qx, py, sub_w, body_h, th["green_bg"], th["green_ink"], lw=1.4, ls="-", r=0.05, z=4, gid="N4_pub")
        _shield(ax, qx + 0.15, py + body_h - 0.17, th["green_ink"])
        ax.text(qx + 0.25, py + body_h - 0.17, "Public (Send)", ha="left", va="center",
                fontsize=9.1, fontweight="bold", color=th["green_ink"], zorder=5)
        ax.text(qx + sub_w / 2, py + 0.50, "Cite [767] only", ha="center", va="center",
                fontsize=9.1, fontweight="bold", color=th["ink"], zorder=5)
        ax.text(qx + sub_w / 2, py + 0.21, "No leak / x,y", ha="center", va="center",
                fontsize=9.1, color=th["muted"], zorder=5)

        # ---------------- N5: Verifier ----------------
        x, y, w, h = nodes["N5"]
        _box(ax, x, y, w, h, th["verm_bg"], th["verm"], lw=1.45, gid="N5")
        _header(ax, x, y + h - hdr_h, w, hdr_h, th["verm"], labels["N5"], gid="N5")
        ax.text(x + w / 2, y + 0.87, "Valid JSON", ha="center", va="center",
                fontsize=9.1, color=th["ink"], zorder=5)
        ax.text(x + w / 2, y + 0.57, "Anchor ∈ Top5", ha="center", va="center",
                fontsize=9.1, color=th["ink"], zorder=5)
        ax.text(x + w / 2, y + 0.27, "Cite == Anchor", ha="center", va="center",
                fontsize=9.1, fontweight="bold", color=th["verm_ink"], zorder=5)

        # ---------------- N6: Output ----------------
        x, y, w, h = nodes["N6"]
        _box(ax, x, y, w, h, th["green_bg"], th["green"], lw=1.55, gid="N6")
        _header(ax, x, y + h - hdr_h, w, hdr_h, th["green"], labels["N6"], gid="N6")
        ax.text(x + w / 2, y + 0.84, "Verified", ha="center", va="center",
                fontsize=9.2, fontweight="bold", color=th["green_ink"], zorder=5)
        ax.text(x + w / 2, y + 0.54, "Socratic", ha="center", va="center",
                fontsize=9.2, color=th["ink"], zorder=5)
        ax.text(x + w / 2, y + 0.24, "Reply", ha="center", va="center",
                fontsize=9.2, color=th["ink"], zorder=5)

        # ==================================================================
        # EDGES (Dynamically derived from node anchors; 1-to-1 with edges.csv)
        # ==================================================================
        # E1, E2, E4
        _arrow(ax, east("N0", 0.48), west("N1", 0.48), color=th["slate_bd"], lw=1.5, gid="E1")
        _arrow(ax, east("N1", 0.48), west("N2", 0.48), color=th["blue_ink"], lw=1.5, gid="E2")
        _arrow(ax, east("N2", 0.48), west("N3", 0.48), color=th["purple_ink"], lw=1.5, gid="E4")

        # E3: Fast Bypass N2 -> N4 (upper corridor y=2.42)
        p_e3_s = south("N2", 0.35)
        p_e3_t = north("N4", 0.28)
        y_e3 = 2.42
        _poly_arrow(ax, [p_e3_s, (p_e3_s[0], y_e3), (p_e3_t[0], y_e3), p_e3_t],
                    color=th["green_ink"], lw=1.65, ls="-", z=6, gid="E3")
        ax.text((p_e3_s[0] + p_e3_t[0]) / 2, y_e3, "Bypass RF/CG (32%)",
                ha="center", va="center", fontsize=9.1, fontweight="bold", color=th["green_ink"],
                bbox=dict(boxstyle="round,pad=0.13", fc="#FFFFFF", ec=th["green_ink"], lw=0.85), zorder=7)

        # E8b: Pure straight vertical dashed FAIL arrow N5 -> N3 at aligned x = max(N3_x, N5_right - 0.04)
        x_e8b = max(nodes["N3"][0] + 0.04, nodes["N5"][0] + nodes["N5"][2] - 0.04)
        p_e8b_s = (x_e8b, north("N5")[1])
        p_e8b_t = (x_e8b, south("N3")[1])
        _poly_arrow(ax, [p_e8b_s, p_e8b_t], color=th["verm_ink"], lw=1.4, ls="--", z=5, gid="E8b")

        # E5: Neural Diag N3 -> N4 (lower corridor y=2.16, drawn with clean white halo over E8b)
        p_e5_s = south("N3", 0.58)
        p_e5_t = north("N4", 0.74)
        y_e5 = 2.16
        _poly_arrow(ax, [p_e5_s, (p_e5_s[0], y_e5), (p_e5_t[0], y_e5), p_e5_t],
                    color=th["purple_ink"], lw=1.55, ls="-", z=6.5, gid="E5", halo=True)
        ax.text((p_e5_s[0] + p_e5_t[0]) / 2 - 0.16, y_e5, "Diag + Anchor",
                ha="center", va="center", fontsize=9.1, fontweight="bold", color=th["purple_ink"],
                bbox=dict(boxstyle="round,pad=0.13", fc="#FFFFFF", ec=th["purple_ink"], lw=0.85), zorder=7.5)

        # E6: N4 -> N5
        _arrow(ax, east("N4", 0.46), west("N5", 0.46), color=th["slate_bd"], lw=1.5, gid="E6")

        # E7: N5 -> N6 (PASS sits cleanly centered in wide 0.46 in gap!)
        p_e7_s, p_e7_t = east("N5", 0.46), west("N6", 0.46)
        _arrow(ax, p_e7_s, p_e7_t, color=th["green_ink"], lw=1.8, gid="E7")
        ax.text((p_e7_s[0] + p_e7_t[0]) / 2, p_e7_s[1] + 0.22, "PASS",
                ha="center", va="center", fontsize=9.0, fontweight="bold", color=th["green_ink"], zorder=7)

        # E8a: FAIL self-repair loop N5 -> N4 along bottom corridor y=0.26
        p_e8a_s = south("N5", 0.44)
        p_e8a_t = south("N4", 0.50)
        y_e8 = 0.26
        _poly_arrow(ax, [p_e8a_s, (p_e8a_s[0], y_e8), (p_e8a_t[0], y_e8), p_e8a_t],
                    color=th["verm_ink"], lw=1.45, ls="--", z=6, gid="E8a")
        ax.text((p_e8a_s[0] + p_e8a_t[0]) / 2, y_e8, "FAIL: Allowed-QID Repair (≤3)",
                ha="center", va="center", fontsize=9.1, fontweight="bold", color=th["verm_ink"],
                bbox=dict(boxstyle="round,pad=0.13", fc=th["verm_bg"], ec=th["verm_ink"], lw=0.9), zorder=7)

        pdf_path = out_dir / "fig1_m2_method.pdf"
        svg_path = out_dir / "fig1_m2_method.svg"
        fig.savefig(pdf_path, dpi=300)
        fig.savefig(svg_path, dpi=300)
        plt.close(fig)

    if write_manifest_file:
        edges_path = out_dir / "edges.csv"
        write_manifest(
            out_dir / "manifest.json",
            kind="diagram",
            source="fig1_m2_method.svg",
            figure="fig1_m2_method.pdf",
            width_in=width_in,
            edges=edges_path.name,
            extra_files=[Path(__file__).name],
            font_review_bp=9.0,
            venue="acl_double",
            claim="M2-soft compresses 199-turn history (11x), routes high-purity RF/CG via frozen CART, diagnoses TD/PE via operational breakpoint diff, isolates private verification from public provenance-guarded scaffolding, and enforces zero-oracle repair.",
        )
    return pdf_path, svg_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--palette", choices=tuple(PALETTES), default="okabe_ito")
    parser.add_argument("--no-manifest", action="store_true")
    args = parser.parse_args()
    pdf_path, svg_path = render(args.out_dir, palette=args.palette, write_manifest_file=not args.no_manifest)
    print(f"Built {pdf_path} ({pdf_path.stat().st_size} B) and {svg_path} ({svg_path.stat().st_size} B)")


if __name__ == "__main__":
    main()
