"""Day 7 LinkedIn video: the same pattern for your business (1080x1350, 30 fps, silent, ~34s).

Pattern -> four use cases (lenders, fraud, marketing, e-commerce; example alerts labelled as examples)
-> what a client gets -> call to action.

Usage:
    python scripts/make_business_pattern_video.py [--theme dark|light] [--preview-only]
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Ellipse, FancyBboxPatch, Polygon, Rectangle

sys.path.insert(0, str(Path(__file__).resolve().parent))
import video_theme  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "content" / "media"
W, H, FPS = 1080, 1350, 30
MONO = ["Consolas", "DejaVu Sans Mono"]
plt.rcParams["font.family"] = ["Segoe UI", "Segoe UI Symbol", "DejaVu Sans"]
video_theme.apply("dark", globals())
CALENDLY = "calendly.com/anita-analyticss/30min"


def ink(c):
    return video_theme.ink(c, THEME)


T_HOOK_OUT, T_HEAD = 3.0, 3.3
S1, S2, S3 = 3.8, 8.0, 22.4
CASE_S = 3.6
T_CARD, END = 27.2, 34.5
NODE_X, NODE_Y, NS = [165, 415, 665, 915], 985, 104


def cases():
    return [
        ("Lenders", "Loan book", TEAL, ["Loans sliding from 30 to 60 days late",
                                        "Arrears building up in one branch or product"],
         "[Loan monitor] Branch 12: 30+ day arrears crossed 5%"),
        ("Fraud teams", "Transactions", PINK, ["A sudden spike in flagged transactions",
                                               "A rule that stops catching anything"],
         "[Fraud monitor] Rule R7: 0 cases caught in 7 days"),
        ("Marketing", "Ads + GA4", VIOLET, ["Cost per sale jumping on a campaign",
                                           "Spend running ahead of budget"],
         "[Ads monitor] Campaign 'Summer': cost per sale up 40%"),
        ("E-commerce", "Orders + stock", AMBER, ["Best-sellers running low on stock",
                                                "Refund rate creeping up"],
         "[Store monitor] 3 best-sellers under 7 days of stock"),
    ]


def ease(x):
    x = np.clip(x, 0, 1)
    return 1 - (1 - x) ** 3


def fade(t, s, e, d=0.4):
    return ease((t - s) / d) * (1 - ease((t - (e - d)) / d))


def box(ax, x, y, w, h, a, fc=None, ec=None, r=18, lw=1.5):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}", fc=fc or SURF, ec=ec or AXIS, lw=lw, alpha=a))


def icon(ax, kind, x, y, col, a):
    kw = dict(color=col, alpha=a, lw=3.2, solid_capstyle="round")
    if kind == "data":
        ax.plot([x - 20, x - 20], [y - 14, y + 14], **kw)
        ax.plot([x + 20, x + 20], [y - 14, y + 14], **kw)
        for yy in (y + 14, y - 14):  # database cylinder
            ax.add_patch(Ellipse((x, yy), 40, 13, fill=False, ec=col, lw=3.2, alpha=a))
    elif kind == "check":
        ax.add_patch(Polygon([[x, y + 20], [x + 20, y], [x, y - 20], [x - 20, y]], closed=True, fill=False, ec=col, lw=3.2, alpha=a))
    elif kind == "mail":
        ax.add_patch(Rectangle((x - 22, y - 15), 44, 30, fill=False, ec=col, lw=3.2, alpha=a))
        ax.plot([x - 22, x, x + 22], [y + 15, y - 3, y + 15], **kw)
    else:  # weekly summary: document
        ax.add_patch(Rectangle((x - 16, y - 21), 32, 42, fill=False, ec=col, lw=3.2, alpha=a))
        for k in range(3):
            ax.plot([x - 8, x + 8], [y + 9 - 9 * k, y + 9 - 9 * k], color=col, alpha=a, lw=2.5)


def pattern(ax, t, a, data_label, case_col):
    specs = [(data_label, "Your data", "data", case_col), ("Check", "every morning", "check", AMBER),
             ("Alert", "only on change", "mail", PINK), ("Summary", "once a week", "doc", TEAL)]
    for i, (name, sub, ic, col) in enumerate(specs):
        p = ease((t - S1 - 0.3 * i) / 0.5)
        x = NODE_X[i]
        if i < 3:
            q = ease((t - S1 - 0.3 * i - 0.3) / 0.4)
            x0, x1 = x + NS / 2, NODE_X[i + 1] - NS / 2
            ax.plot([x0, x0 + (x1 - x0) * q], [NODE_Y] * 2, color=MUTED, lw=2.5, alpha=a)
            if q >= 1:
                ax.add_patch(Polygon([[x1, NODE_Y], [x1 - 11, NODE_Y + 6], [x1 - 11, NODE_Y - 6]], color=MUTED, alpha=a))
        box(ax, x - NS / 2, NODE_Y - NS / 2, NS, NS, a * p, ec=col, lw=3, r=18)
        icon(ax, ic, x, NODE_Y, col, a * p)
        ax.text(x, NODE_Y - NS / 2 - 14, name, color=TEXT, fontsize=17, fontweight="bold", ha="center", va="top", alpha=a * p)
        ax.text(x, NODE_Y - NS / 2 - 42, sub, color=MUTED, fontsize=14, ha="center", va="top", alpha=a * p)


def case_card(ax, u, a, case):
    title, _, col, watches, alert = case
    x, y, w, h = 70, 330, 940, 470
    box(ax, x, y, w, h, a, ec=col, lw=3, r=24)
    ax.text(x + 36, y + h - 64, title, color=ink(col), fontsize=36, fontweight="bold", alpha=a)
    ax.text(x + 36, y + h - 115, "It could watch for:", color=MUTED, fontsize=18, alpha=a)
    for k, wtxt in enumerate(watches):
        p = ease((u - 0.3 - 0.3 * k) / 0.3)
        ax.add_patch(Circle((x + 52, y + h - 168 - 50 * k), 6, color=col, alpha=a * p))
        ax.text(x + 72, y + h - 168 - 50 * k, wtxt, color=TEXT, fontsize=21, va="center", alpha=a * p)
    q = ease((u - 1.1) / 0.4)
    card = "#ffffff" if THEME == "light" else "#251c3d"
    box(ax, x + 36, y + 36, w - 72, 120, a * q, fc=card)
    ax.add_patch(Rectangle((x + 36, y + 36), 7, 120, color=col, alpha=a * q, lw=0))
    ax.text(x + 64, y + 122, "1 new email", color=MUTED, fontsize=15, alpha=a * q)
    ax.text(x + 64, y + 80, alert, color=TEXT, fontsize=18, fontweight="bold", alpha=a * q)
    box(ax, x + w - 186, y + 108, 124, 32, a * q * 0.3, fc=AMBER, ec="none", r=16)
    ax.text(x + w - 124, y + 124, "EXAMPLE", color=ink(AMBER), fontsize=13, fontweight="bold", ha="center", va="center", alpha=a * q)


def offer(ax, u, a):
    ax.text(70, 880, "What you get", color=TEXT, fontsize=34, fontweight="bold", alpha=a)
    items = [("Built on your own systems", "Your data stays with you.", TEAL),
             ("Checks before any alert", "No alert from a bad number.", AMBER),
             ("A proper handover", "Your team can run and adjust it.", PINK)]
    for k, (t1, t2, col) in enumerate(items):
        p = ease((u - 0.3 - 0.45 * k) / 0.4)
        y = 680 - 150 * k
        box(ax, 70, y, 940, 125, a * p, ec=col, lw=2.5, r=22)
        ax.add_patch(Circle((135, y + 62), 28, color=ink(col), alpha=a * p, lw=0))
        ax.text(135, y + 60, "✓", color="#ffffff", fontsize=22, fontweight="bold", ha="center", va="center", alpha=a * p)
        ax.text(190, y + 78, t1, color=TEXT, fontsize=23, fontweight="bold", alpha=a * p)
        ax.text(190, y + 38, t2, color=MUTED, fontsize=18, alpha=a * p)


def frame(fig, ax, t):
    ax.clear()
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.axis("off")
    ax.add_patch(Rectangle((0, 0), W, H, color=PAGE, zorder=-10))

    ha = ease(t / 0.5) * (1 - ease((t - T_HOOK_OUT) / 0.4))
    if ha > 0:
        ax.text(W / 2, 780, "All week I showed you a system", color=TEXT, alpha=ha, fontsize=40, fontweight="bold", ha="center")
        ax.text(W / 2, 718, "that watches the economy.", color=TEXT, alpha=ha, fontsize=40, fontweight="bold", ha="center")
        a2 = ha * ease((t - 1.3) / 0.4)
        ax.text(W / 2, 600, "Now replace \"the economy\"", color=ink(PINK), alpha=a2, fontsize=34, fontweight="bold", ha="center")
        ax.text(W / 2, 548, "with your business.", color=ink(PINK), alpha=a2, fontsize=34, fontweight="bold", ha="center")

    hd = ease((t - T_HEAD) / 0.6) * (1 - ease((t - T_CARD) / 0.5))
    if hd > 0:
        ax.text(70, 1255, "N8N SERIES · DAY 7", color=ink(VIOLET), alpha=hd, fontsize=16, fontweight="bold", family=MONO)
        ax.text(70, 1188, "Now imagine it watching", color=TEXT, alpha=hd, fontsize=38, fontweight="bold")
        ax.text(70, 1138, "your business. Same pattern, your numbers.", color=MUTED, alpha=hd, fontsize=17)

    # pattern row (stays through the use cases); its data label follows the current case
    pa = fade(t, S1, S3)
    if pa > 0:
        i = int(np.clip((t - S2) // CASE_S, 0, 3)) if t >= S2 else None
        label, col = ("Data", VIOLET) if i is None else (cases()[i][1], cases()[i][2])
        pattern(ax, t, pa, label, col)
    if S1 <= t < S2:
        a = fade(t, S1, S2)
        ax.text(70, 700, "The pattern is always the same:", color=MUTED, fontsize=24, alpha=a)
        ax.text(70, 630, "data → check → alert only on change", color=TEXT, fontsize=30, fontweight="bold", alpha=a)
        ax.text(70, 580, "→ a short summary once a week", color=TEXT, fontsize=30, fontweight="bold", alpha=a)
        ax.text(70, 175, "Works on any number you care about", color=TEXT, fontsize=27, fontweight="bold", alpha=a)
    for k, case in enumerate(cases()):
        s = S2 + CASE_S * k
        a = fade(t, s, s + CASE_S, d=0.3)
        if a > 0:
            case_card(ax, t - s, a, case)
            ax.text(70, 175, f"{k + 1} of 4 · {case[0]}", color=TEXT, fontsize=27, fontweight="bold", alpha=a)
    oa = fade(t, S3, T_CARD)
    if oa > 0:
        offer(ax, t - S3, oa)
        ax.text(70, 175, "Built for your team, not just for me", color=TEXT, fontsize=27, fontweight="bold", alpha=oa)

    ea = ease((t - T_CARD - 0.3) / 0.6)
    if ea > 0:
        ax.text(W / 2, 880, "Is there a number you wish", color=TEXT, alpha=ea, fontsize=42, fontweight="bold", ha="center")
        ax.text(W / 2, 815, "someone checked every morning?", color=TEXT, alpha=ea, fontsize=42, fontweight="bold", ha="center")
        a2 = ease((t - T_CARD - 1.0) / 0.6)
        ax.text(W / 2, 700, "Let's talk.", color=ink(PINK), alpha=a2, fontsize=56, fontweight="bold", ha="center")
        a3 = ease((t - T_CARD - 1.8) / 0.6)
        bw = 560
        box(ax, W / 2 - bw / 2, 500, bw, 90, a3, fc=ink(PINK), ec="none", r=45)
        ax.text(W / 2, 545, "Book a free 30-minute call", color="#ffffff", fontsize=26, fontweight="bold", ha="center", va="center", alpha=a3)
        ax.text(W / 2, 450, CALENDLY, color=TEXT, fontsize=22, ha="center", alpha=a3, family=MONO)
        a4 = ease((t - T_CARD - 2.6) / 0.6)
        ax.text(W / 2, 330, "Anita Patience  ·  Anita Analytics", color=MUTED, fontsize=22, ha="center", alpha=a4)
        ax.text(W / 2, 290, "Business intelligence & data analytics", color=MUTED, fontsize=18, ha="center", alpha=a4)

    if T_HEAD < t < T_CARD + 0.5:
        ax.text(70, 62, "Anita Patience  ·  n8n series, day 7 of 7", color=MUTED, fontsize=14,
                alpha=ease((t - T_HEAD) / 0.6) * (1 - ease((t - T_CARD) / 0.5)))
    fig.canvas.draw()
    return np.asarray(fig.canvas.buffer_rgba())[:, :, :3].copy()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview-only", action="store_true")
    ap.add_argument("--theme", choices=["dark", "light"], default="dark")
    args = ap.parse_args()
    video_theme.apply(args.theme, globals())
    sfx = "" if args.theme == "dark" else "_light"
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor=PAGE)
    ax = fig.add_axes([0, 0, 1, 1])
    if args.preview_only:
        for t in (7.5, 10.8, 17.9, 26.0, 33.5):
            plt.imsave(OUT_DIR / f"day7_preview{sfx}_{t:04.1f}s.png", frame(fig, ax, t))
        print("wrote previews to", OUT_DIR)
        return 0
    plt.imsave(OUT_DIR / f"day7_cover{sfx}.png", frame(fig, ax, 33.5))
    import imageio_ffmpeg
    out = OUT_DIR / f"day7_your_business{sfx}.mp4"
    wr = imageio_ffmpeg.write_frames(str(out), (W, H), fps=FPS, codec="libx264", macro_block_size=2,
                                     output_params=["-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart"])
    wr.send(None)
    n = int(END * FPS)
    for k in range(n):
        wr.send(frame(fig, ax, k / FPS))
        if k % 150 == 0:
            print(f"  frame {k}/{n}", flush=True)
    wr.close()
    print(f"wrote {out} ({END:.1f}s, {out.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
