#!/usr/bin/env python3
"""Build minimalist, publication-grade CCF-A Figure 1: M2-soft Architecture.

Designed for 5-second visual comprehension: ultra-concise labels, crisp vector
glyphs (stacked history, CART tree, step-block diff, padlock, shield), generous
whitespace, and true scalable vector PDF + high-res PNG output.
"""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Circle, Rectangle, Arc, Polygon

OUT_DIR = Path(__file__).resolve().parent
PDF_PATH = OUT_DIR / "fig1_method_architecture.pdf"
PNG_PATH = OUT_DIR / "fig1_method_architecture.png"

plt.rcParams["pdf.fonttype"] = 42
plt.rcParams["ps.fonttype"] = 42
FONT_SANS = "DejaVu Sans"
FONT_MONO = "DejaVu Sans Mono"

# Muted NeurIPS / ACL publication palette
C_BG = "#FFFFFF"
C_TEXT = "#0F172A"
C_MUTED = "#475569"
C_SUBTLE = "#64748B"

C_SLATE_BG, C_SLATE_BD, C_SLATE_HD = "#F8FAFC", "#94A3B8", "#334155"
C_BLUE_BG, C_BLUE_BD, C_BLUE_HD = "#EFF6FF", "#2563EB", "#1D4ED8"
C_TEAL_BG, C_TEAL_BD, C_TEAL_HD = "#ECFDF5", "#059669", "#047857"
C_INDIGO_BG, C_INDIGO_BD, C_INDIGO_HD = "#F5F3FF", "#6D28D9", "#5B21B6"
C_AMBER_BG, C_AMBER_BD, C_AMBER_HD = "#FFFBEB", "#D97706", "#B45309"
C_GREEN_BG, C_GREEN_BD, C_GREEN_HD = "#F0FDF4", "#16A34A", "#15803D"
C_ROSE_BG, C_ROSE_BD, C_ROSE_HD = "#FFF1F2", "#E11D48", "#BE123C"


def card(ax, x, y, w, h, fc, ec, lw=1.7, ls="-", r=0.16, z=2, shadow=True):
    if shadow:
        ax.add_patch(FancyBboxPatch(
            (x + 0.045, y - 0.05), w, h,
            boxstyle=f"round,pad=0.0,rounding_size={r}",
            fc="#CBD5E1", ec="none", alpha=0.35, zorder=z - 1,
        ))
    ax.add_patch(FancyBboxPatch(
        (x, y), w, h,
        boxstyle=f"round,pad=0.0,rounding_size={r}",
        fc=fc, ec=ec, lw=lw, ls=ls, zorder=z,
    ))


def header_bar(ax, x, y, w, h, fc, title, badge=None, num=None, z=4):
    ax.add_patch(FancyBboxPatch(
        (x, y), w, h,
        boxstyle="round,pad=0.0,rounding_size=0.14",
        fc=fc, ec="none", zorder=z,
    ))
    ax.add_patch(Rectangle((x, y), w, h * 0.38, fc=fc, ec="none", zorder=z))
    tx = x + 0.16
    if num is not None:
        ax.add_patch(Circle((x + 0.30, y + h * 0.50), radius=0.175, fc="#FFFFFF", ec="none", zorder=z + 1))
        ax.text(x + 0.30, y + h * 0.49, str(num), ha="center", va="center",
                fontsize=10.5, fontweight="bold", color=fc, fontfamily=FONT_SANS, zorder=z + 2)
        tx = x + 0.57
    ax.text(tx, y + h * 0.50, title, ha="left", va="center",
            fontsize=10.8, fontweight="bold", color="#FFFFFF", fontfamily=FONT_SANS, zorder=z + 2)
    if badge:
        bw = max(0.75, len(badge) * 0.105 + 0.22)
        bx = x + w - bw - 0.12
        ax.add_patch(FancyBboxPatch(
            (bx, y + h * 0.22), bw, h * 0.56,
            boxstyle="round,pad=0.0,rounding_size=0.09",
            fc="#FFFFFF", ec="none", alpha=0.22, zorder=z + 1,
        ))
        ax.text(bx + bw / 2, y + h * 0.50, badge, ha="center", va="center",
                fontsize=7.6, fontweight="bold", color="#FFFFFF", fontfamily=FONT_SANS, zorder=z + 2)


def pill(ax, x, y, w, h, text, fc, ec, tc, fs=8.5, bold=True, mono=False, z=5, ls="-", r=0.10):
    ax.add_patch(FancyBboxPatch(
        (x, y), w, h,
        boxstyle=f"round,pad=0.0,rounding_size={r}",
        fc=fc, ec=ec, lw=1.15, ls=ls, zorder=z,
    ))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center",
            fontsize=fs, fontweight="bold" if bold else "normal",
            color=tc, fontfamily=FONT_MONO if mono else FONT_SANS, zorder=z + 1)


def arrow(ax, p1, p2, color="#334155", lw=2.0, ls="-", rad=0.0, z=6):
    ax.add_patch(FancyArrowPatch(
        p1, p2,
        connectionstyle=f"arc3,rad={rad}",
        arrowstyle="-|>,head_length=7.5,head_width=4.6",
        color=color, lw=lw, ls=ls, zorder=z, shrinkA=0, shrinkB=0,
    ))


def draw_padlock(ax, cx, cy, color, z=6):
    # Clean vector padlock icon
    ax.add_patch(Arc((cx, cy + 0.08), 0.16, 0.18, angle=0, theta1=0, theta2=180,
                     color=color, lw=1.8, zorder=z))
    ax.add_patch(FancyBboxPatch(
        (cx - 0.11, cy - 0.10), 0.22, 0.18,
        boxstyle="round,pad=0.0,rounding_size=0.03",
        fc=color, ec="none", zorder=z,
    ))
    ax.add_patch(Circle((cx, cy - 0.01), 0.028, fc="#FFFBEB", ec="none", zorder=z + 1))


def draw_shield(ax, cx, cy, color, z=6):
    # Clean vector shield icon
    pts = [
        (cx, cy + 0.14),
        (cx + 0.12, cy + 0.09),
        (cx + 0.10, cy - 0.04),
        (cx, cy - 0.14),
        (cx - 0.10, cy - 0.04),
        (cx - 0.12, cy + 0.09),
    ]
    ax.add_patch(Polygon(pts, closed=True, fc=color, ec="none", zorder=z))
    ax.plot([cx - 0.045, cx - 0.01, cx + 0.055], [cy - 0.005, cy - 0.045, cy + 0.04],
            color="#FFFFFF", lw=1.6, solid_capstyle="round", zorder=z + 1)


def draw_mini_tree(ax, cx, cy, z=5):
    # Crisp 2-level decision tree vector glyph
    root = (cx, cy + 0.34)
    l1, r1 = (cx - 0.34, cy - 0.02), (cx + 0.34, cy - 0.02)
    r2l, r2r = (cx + 0.16, cy - 0.36), (cx + 0.52, cy - 0.36)
    for a, b in ((root, l1), (root, r1), (r1, r2l), (r1, r2r)):
        ax.plot([a[0], b[0]], [a[1], b[1]], color=C_BLUE_BD, lw=1.5, zorder=z)
    ax.add_patch(Circle(root, 0.095, fc="#FFFFFF", ec=C_BLUE_BD, lw=1.4, zorder=z + 1))
    ax.add_patch(Circle(l1, 0.105, fc=C_TEAL_BG, ec=C_TEAL_BD, lw=1.4, zorder=z + 1))
    ax.add_patch(Circle(r1, 0.095, fc="#FFFFFF", ec=C_BLUE_BD, lw=1.4, zorder=z + 1))
    ax.add_patch(Circle(r2l, 0.105, fc=C_INDIGO_BG, ec=C_INDIGO_BD, lw=1.4, zorder=z + 1))
    ax.add_patch(Circle(r2r, 0.105, fc=C_TEAL_BG, ec=C_TEAL_BD, lw=1.4, zorder=z + 1))
    ax.text(l1[0], l1[1], "CG", ha="center", va="center", fontsize=6.0, fontweight="bold", color=C_TEAL_HD, zorder=z + 2)
    ax.text(r2r[0], r2r[1], "RF", ha="center", va="center", fontsize=6.0, fontweight="bold", color=C_TEAL_HD, zorder=z + 2)
    ax.text(r2l[0], r2l[1], "?", ha="center", va="center", fontsize=6.5, fontweight="bold", color=C_INDIGO_HD, zorder=z + 2)


def build():
    fig, ax = plt.subplots(figsize=(17.2, 7.6), dpi=220)
    fig.patch.set_facecolor(C_BG)
    ax.set_facecolor(C_BG)
    ax.set_xlim(0, 17.2)
    ax.set_ylim(0, 7.6)
    ax.axis("off")

    # ------------------------------------------------------------------
    # COL 0: INPUT (x: 0.30 .. 2.40)
    # ------------------------------------------------------------------
    card(ax, 0.30, 1.55, 2.10, 4.95, C_SLATE_BG, C_SLATE_BD, lw=1.6)
    header_bar(ax, 0.30, 5.92, 2.10, 0.58, C_SLATE_HD, "Input")

    # Wrong problem box
    card(ax, 0.45, 4.30, 1.80, 1.40, "#FFFFFF", C_ROSE_BD, lw=1.4, r=0.12, z=4, shadow=False)
    pill(ax, 0.55, 5.26, 1.60, 0.32, "Wrong Q [2189]", C_ROSE_BG, C_ROSE_BD, C_ROSE_HD, fs=7.8, mono=True)
    ax.text(1.35, 4.74, "24 eggs = 2× + 6\nFind sister's eggs", ha="center", va="center",
            fontsize=8.3, color=C_TEXT, fontfamily=FONT_SANS, linespacing=1.35, zorder=5)

    # Stacked raw history icon
    for dx, dy in ((0.12, 0.12), (0.06, 0.06)):
        card(ax, 0.45 + dx, 1.80 + dy, 1.68, 2.02, "#F1F5F9", "#CBD5E1", lw=1.1, r=0.11, z=3, shadow=False)
    card(ax, 0.45, 1.80, 1.68, 2.02, "#FFFFFF", C_SLATE_BD, lw=1.3, r=0.11, z=4, shadow=False)
    ax.text(1.29, 3.45, "199-Turn History", ha="center", va="center",
            fontsize=8.8, fontweight="bold", color=C_TEXT, fontfamily=FONT_SANS, zorder=5)
    pill(ax, 0.62, 2.95, 1.34, 0.30, "~25k tokens", C_ROSE_BG, "#FDA4AF", C_ROSE_HD, fs=7.8, mono=True)
    # Mini stylized log lines
    for ly, wline, col in ((2.62, 1.15, C_TEAL_BD), (2.38, 0.95, C_TEAL_BD), (2.14, 1.22, C_SLATE_BD)):
        ax.plot([0.62, 0.62 + wline], [ly, ly], color=col, lw=2.8, solid_capstyle="round", alpha=0.65, zorder=5)
    ax.text(1.29, 1.94, "Outcomes only", ha="center", va="center",
            fontsize=7.3, style="italic", color=C_SUBTLE, fontfamily=FONT_SANS, zorder=5)

    arrow(ax, (2.43, 4.02), (2.94, 4.02), color=C_SLATE_HD, lw=2.1)

    # ------------------------------------------------------------------
    # COL 1: STAGE 1 — EVIDENCE & LEARNED GATE (x: 2.98 .. 6.18)
    # ------------------------------------------------------------------
    card(ax, 2.98, 1.55, 3.20, 4.95, C_BLUE_BG, C_BLUE_BD, lw=1.8)
    header_bar(ax, 2.98, 5.92, 3.20, 0.58, C_BLUE_HD, "Distill & Gate", badge="0 LLM", num=1)

    # Top block: Evidence Distillation
    card(ax, 3.14, 4.05, 2.88, 1.68, "#FFFFFF", C_BLUE_BD, lw=1.2, r=0.12, z=4, shadow=False)
    ax.text(3.28, 5.47, "Evidence Distill", ha="left", va="center",
            fontsize=8.9, fontweight="bold", color=C_BLUE_HD, fontfamily=FONT_SANS, zorder=5)
    pill(ax, 5.18, 5.33, 0.74, 0.28, "11× ↓", C_TEAL_BG, C_TEAL_BD, C_TEAL_HD, fs=7.8)
    ax.text(3.28, 5.00, "Trajectory: count · acc · days", ha="left", va="center",
            fontsize=7.8, color=C_TEXT, fontfamily=FONT_MONO, zorder=5)
    pill(ax, 3.28, 4.48, 2.60, 0.36, "Top-5 Anchors: [767] 78+x=155 ✓", C_TEAL_BG, C_TEAL_BD, C_TEAL_HD, fs=7.3, mono=True)
    ax.text(3.28, 4.22, "recent_wrong (≤2) → diag only", ha="left", va="center",
            fontsize=7.3, style="italic", color=C_SUBTLE, fontfamily=FONT_SANS, zorder=5)

    # Bottom block: Learned CART Gate with vector tree icon
    card(ax, 3.14, 1.75, 2.88, 2.08, "#FFFFFF", C_BLUE_BD, lw=1.2, r=0.12, z=4, shadow=False)
    ax.text(4.58, 3.56, "S2-LearnedGate (Frozen CART)", ha="center", va="center",
            fontsize=8.2, fontweight="bold", color=C_BLUE_HD, fontfamily=FONT_SANS, zorder=5)
    draw_mini_tree(ax, 3.74, 2.55)
    pill(ax, 4.40, 2.84, 1.50, 0.44, "RF Bypass\ndays>4.5, acc>.80", C_TEAL_BG, C_TEAL_BD, C_TEAL_HD, fs=6.7, mono=True)
    pill(ax, 4.40, 2.30, 1.50, 0.44, "CG Bypass\nacc ≤ 0.49", C_TEAL_BG, C_TEAL_BD, C_TEAL_HD, fs=6.7, mono=True)
    ax.text(4.58, 1.96, "+ Leaf Priors (rf/cg_prob)", ha="center", va="center",
            fontsize=7.4, fontweight="bold", color=C_INDIGO_HD, fontfamily=FONT_SANS, zorder=5)

    # UPPER FAST BYPASS CORRIDOR (glides cleanly OVER Stage 2 straight to Stage 3!)
    ax.plot([4.58, 4.58, 12.10, 12.10], [6.52, 7.12, 7.12, 6.62], color=C_TEAL_BD, lw=2.3, zorder=5)
    arrow(ax, (12.10, 6.76), (12.10, 6.53), color=C_TEAL_BD, lw=2.3, z=6)
    pill(
        ax, 6.20, 6.91, 4.35, 0.42,
        "Fast Bypass (32% · 100% Prec · Skips ②)",
        C_TEAL_BG, C_TEAL_BD, C_TEAL_HD, fs=8.5, bold=True, z=7,
    )

    # Lower arrow Stage 1 -> Stage 2
    arrow(ax, (6.20, 2.78), (6.76, 2.78), color=C_INDIGO_BD, lw=2.2)
    ax.text(6.48, 3.16, "68%\n+ Priors", ha="center", va="center",
            fontsize=7.4, fontweight="bold", color=C_INDIGO_HD, fontfamily=FONT_SANS, linespacing=1.18, zorder=6)

    # ------------------------------------------------------------------
    # COL 2: STAGE 2 — M2-DIAG COMPARATOR (x: 6.80 .. 9.95)
    # ------------------------------------------------------------------
    card(ax, 6.80, 1.55, 3.15, 4.95, C_INDIGO_BG, C_INDIGO_BD, lw=1.8)
    header_bar(ax, 6.80, 5.92, 3.15, 0.58, C_INDIGO_HD, "M2-Diag", badge="LLM", num=2)

    ax.text(8.375, 5.62, "Operational Breakpoint Diff", ha="center", va="center",
            fontsize=9.2, fontweight="bold", color=C_INDIGO_HD, fontfamily=FONT_SANS, zorder=5)

    # Visual step-block comparison diagram!
    card(ax, 6.96, 3.30, 2.83, 2.10, "#FFFFFF", C_INDIGO_BD, lw=1.2, r=0.12, z=4, shadow=False)

    # Anchor row
    pill(ax, 7.08, 4.78, 0.72, 0.38, "[767]", C_TEAL_BG, C_TEAL_BD, C_TEAL_HD, fs=8.0, mono=True)
    arrow(ax, (7.83, 4.97), (8.06, 4.97), color=C_MUTED, lw=1.5)
    pill(ax, 8.08, 4.78, 0.92, 0.38, "− const", "#F1F5F9", C_SLATE_BD, C_TEXT, fs=8.0, mono=True)
    ax.text(9.35, 4.97, "1 step ✓", ha="center", va="center",
            fontsize=7.8, fontweight="bold", color=C_TEAL_HD, fontfamily=FONT_SANS, zorder=5)

    # Target row
    pill(ax, 7.08, 4.10, 0.72, 0.38, "[2189]", C_ROSE_BG, C_ROSE_BD, C_ROSE_HD, fs=7.6, mono=True)
    arrow(ax, (7.83, 4.29), (8.06, 4.29), color=C_MUTED, lw=1.5)
    pill(ax, 8.08, 4.10, 0.72, 0.38, "− 6", "#F1F5F9", C_SLATE_BD, C_TEXT, fs=8.0, mono=True)
    arrow(ax, (8.82, 4.29), (9.02, 4.29), color=C_ROSE_BD, lw=1.6)
    pill(ax, 9.04, 4.10, 0.66, 0.38, "÷ 2", C_ROSE_BG, C_ROSE_BD, C_ROSE_HD, fs=8.2, mono=True, ls="--")

    # Divergence callout pointing cleanly to ÷ 2
    arrow(ax, (9.37, 3.74), (9.37, 4.07), color=C_ROSE_BD, lw=1.6)
    ax.text(8.38, 3.55, "First Divergence: extra ÷2 step", ha="center", va="center",
            fontsize=8.0, fontweight="bold", color=C_ROSE_HD, fontfamily=FONT_SANS, zorder=5)

    # Diagnosis output card
    pill(ax, 7.04, 2.48, 2.67, 0.56, "Diagnosis → Transfer Deficit\n(else \"none\" → Procedural Error)",
         "#EDE9FE", C_INDIGO_BD, C_INDIGO_HD, fs=7.4, bold=True)
    ax.text(8.375, 1.94, "M2-soft: 4-way + leaf priors\n(vs M2-v1.0: TD / PE lock)", ha="center", va="center",
            fontsize=7.6, color=C_MUTED, fontfamily=FONT_SANS, linespacing=1.32, zorder=5)

    arrow(ax, (9.98, 4.02), (10.46, 4.02), color=C_INDIGO_BD, lw=2.2)

    # ------------------------------------------------------------------
    # COL 3: STAGE 3 — M2-TEACH FIREWALL (x: 10.50 .. 13.85)
    # ------------------------------------------------------------------
    card(ax, 10.50, 1.55, 3.35, 4.95, "#FFFFFF", C_GREEN_BD, lw=1.8)
    header_bar(ax, 10.50, 5.92, 3.35, 0.58, C_GREEN_HD, "M2-Teach", badge="LLM", num=3)

    # Top: Private Scratchpad (Hidden)
    card(ax, 10.68, 4.44, 2.99, 1.32, C_AMBER_BG, C_AMBER_BD, lw=1.7, ls="--", r=0.12, z=4, shadow=False)
    draw_padlock(ax, 10.92, 5.47, C_AMBER_HD)
    ax.text(11.12, 5.47, "Private Scratchpad (Hidden)", ha="left", va="center",
            fontsize=8.1, fontweight="bold", color=C_AMBER_HD, fontfamily=FONT_SANS, zorder=5)
    ax.text(12.175, 4.98, "Solve: 9  ·  Check: 2×9+6=24 ✓", ha="center", va="center",
            fontsize=7.5, fontweight="bold", color=C_TEXT, fontfamily=FONT_MONO, zorder=5)
    ax.text(10.84, 4.65, "Locked inside; veto hint if check fails", ha="left", va="center",
            fontsize=7.5, style="italic", color=C_MUTED, fontfamily=FONT_SANS, zorder=5)

    # Bold Visibility Firewall
    ax.plot([10.62, 13.73], [4.16, 4.16], color=C_ROSE_BD, lw=2.0, ls=(0, (4, 3)), zorder=5)
    pill(ax, 11.24, 4.00, 1.88, 0.32, "VISIBILITY FIREWALL", C_ROSE_BG, C_ROSE_BD, C_ROSE_HD, fs=7.4, z=6)

    # Bottom: Public Student Reply (Sent)
    card(ax, 10.68, 1.72, 2.99, 2.14, C_GREEN_BG, C_GREEN_BD, lw=1.6, r=0.12, z=4, shadow=False)
    draw_shield(ax, 10.92, 3.57, C_GREEN_HD)
    ax.text(11.13, 3.57, "Public Reply (Provenance)", ha="left", va="center",
            fontsize=8.4, fontweight="bold", color=C_GREEN_HD, fontfamily=FONT_SANS, zorder=5)

    # Clean speech bubble quote
    card(ax, 10.82, 2.26, 2.71, 1.08, "#FFFFFF", "#86EFAC", lw=1.1, r=0.10, z=5, shadow=False)
    ax.text(12.175, 2.80,
            "\"Like [767], first do 24 − 6.\nNow split that in 2 equal parts:\nwhat number do you get?\"",
            ha="center", va="center", fontsize=8.0, style="italic", color=C_TEXT,
            fontfamily=FONT_SANS, linespacing=1.35, zorder=6)

    pill(ax, 10.82, 1.84, 1.24, 0.30, "0% Answer Leak", "#DCFCE7", C_GREEN_BD, C_GREEN_HD, fs=6.9)
    pill(ax, 12.14, 1.84, 1.39, 0.30, "No Unseen Methods", "#DCFCE7", C_GREEN_BD, C_GREEN_HD, fs=6.7)

    arrow(ax, (13.88, 4.88), (14.42, 4.88), color=C_SLATE_HD, lw=2.1)

    # ------------------------------------------------------------------
    # COL 4: STAGE 4 — ZERO-ORACLE VERIFIER & OUTPUT (x: 14.46 .. 16.90)
    # ------------------------------------------------------------------
    card(ax, 14.46, 3.70, 2.44, 2.80, C_ROSE_BG, C_ROSE_BD, lw=1.8)
    header_bar(ax, 14.46, 5.92, 2.44, 0.58, C_ROSE_HD, "Verifier", badge="Rules", num=4)

    for cy, txt in (
        (5.44, "✓ Valid JSON Schema"),
        (4.82, "✓ Approved Anchor QID"),
        (4.20, "✓ Cited == Selected"),
    ):
        pill(ax, 14.62, cy - 0.22, 2.12, 0.44, txt, "#FFFFFF", C_ROSE_BD, C_TEXT, fs=7.8, bold=True)

    # PASS output card
    arrow(ax, (15.68, 3.68), (15.68, 3.04), color=C_GREEN_BD, lw=2.5)
    pill(ax, 15.84, 3.22, 0.72, 0.30, "PASS", C_GREEN_BG, C_GREEN_BD, C_GREEN_HD, fs=7.6)

    card(ax, 14.46, 1.55, 2.44, 1.44, C_GREEN_BG, C_GREEN_BD, lw=1.9)
    ax.text(15.68, 2.55, "Verified Output", ha="center", va="center",
            fontsize=10.2, fontweight="bold", color=C_GREEN_HD, fontfamily=FONT_SANS, zorder=5)
    ax.text(15.68, 2.00, "Diagnosis + Socratic Hint\n100% Exact Provenance", ha="center", va="center",
            fontsize=8.0, color=C_TEXT, fontfamily=FONT_SANS, linespacing=1.35, zorder=5)

    # ------------------------------------------------------------------
    # CLEAN CORAL FAIL SELF-REPAIR LOOP (y = 0.88)
    # ------------------------------------------------------------------
    ax.plot([14.46, 14.16, 14.16, 8.38, 8.38], [3.98, 3.98, 0.88, 0.88, 1.50],
            color=C_ROSE_BD, lw=2.0, ls="--", zorder=5)
    arrow(ax, (8.38, 1.24), (8.38, 1.53), color=C_ROSE_BD, lw=2.0, z=6)
    arrow(ax, (12.18, 0.88), (12.18, 1.53), color=C_ROSE_BD, lw=2.0, z=6)
    pill(ax, 13.80, 3.22, 0.70, 0.30, "FAIL", C_ROSE_BG, C_ROSE_BD, C_ROSE_HD, fs=7.6, z=7)
    pill(
        ax, 8.95, 0.67, 4.95, 0.42,
        "Allowed-QID Self-Repair Loop (≤3 retries · Fail-Closed)",
        C_ROSE_BG, C_ROSE_BD, C_ROSE_HD, fs=8.0, bold=True, z=7,
    )

    # Subtle 1-line cross-benchmark bracket note on the bottom-left (zero clutter!)
    ax.text(
        0.35, 0.88,
        "Cross-Benchmark Core: Modules ②–③ transfer directly to MathTutorBench (StepVerify & Scaffolding).",
        ha="left", va="center", fontsize=8.3, style="italic", color=C_MUTED, fontfamily=FONT_SANS,
    )

    fig.savefig(PDF_PATH, bbox_inches="tight", pad_inches=0.14, facecolor=C_BG)
    fig.savefig(PNG_PATH, dpi=220, bbox_inches="tight", pad_inches=0.14, facecolor=C_BG)
    plt.close(fig)
    print(f"Wrote {PDF_PATH} ({PDF_PATH.stat().st_size} bytes)")
    print(f"Wrote {PNG_PATH} ({PNG_PATH.stat().st_size} bytes)")


if __name__ == "__main__":
    build()
