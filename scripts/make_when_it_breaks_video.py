"""Day 6 LinkedIn video: when the automation breaks (1080x1350, 30 fps, silent, ~34s).

Silent failure -> the error-handler workflow (real node names from n8n/error_handler.json) ->
other safety nets (retries, log file, range checks) -> n8n as conductor, Python as orchestra.

Usage:
    python scripts/make_when_it_breaks_video.py [--theme dark|light] [--preview-only]
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyBboxPatch, Polygon, Rectangle

sys.path.insert(0, str(Path(__file__).resolve().parent))
import video_theme  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "content" / "media"
W, H, FPS = 1080, 1350, 30
MONO = ["Consolas", "DejaVu Sans Mono"]
plt.rcParams["font.family"] = ["Segoe UI", "Segoe UI Symbol", "DejaVu Sans"]
video_theme.apply("dark", globals())


def ink(c):
    return video_theme.ink(c, THEME)


def crit():
    return "#ff6b8a" if THEME == "dark" else "#c62d4a"


T_HOOK_OUT, T_HEAD = 2.7, 3.0
S1, S2, S3, S4 = 3.6, 10.8, 18.6, 25.0
T_CARD, END = 29.0, 34.0
NS = 100


def ease(x):
    x = np.clip(x, 0, 1)
    return 1 - (1 - x) ** 3


def fade(t, s, e, d=0.4):
    return ease((t - s) / d) * (1 - ease((t - (e - d)) / d))


def box(ax, x, y, w, h, a, fc=None, ec=None, r=18, lw=1.5):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}", fc=fc or SURF, ec=ec or AXIS, lw=lw, alpha=a))


def icon(ax, kind, x, y, col, a, s=1.0):
    kw = dict(color=col, alpha=a, lw=3.2 * s, solid_capstyle="round")
    if kind == "clock":
        ax.add_patch(Circle((x, y), 20 * s, fill=False, ec=col, lw=3.2 * s, alpha=a))
        ax.plot([x, x], [y, y + 12 * s], **kw)
        ax.plot([x, x + 9 * s], [y, y - 6 * s], **kw)
    elif kind == "mail":
        ax.add_patch(Rectangle((x - 22 * s, y - 15 * s), 44 * s, 30 * s, fill=False, ec=col, lw=3.2 * s, alpha=a))
        ax.plot([x - 22 * s, x, x + 22 * s], [y + 15 * s, y - 3 * s, y + 15 * s], **kw)
    elif kind == "bolt":
        ax.add_patch(Polygon([[x + 4 * s, y + 22 * s], [x - 12 * s, y - 2 * s], [x, y - 2 * s], [x - 4 * s, y - 22 * s],
                              [x + 12 * s, y + 2 * s], [x, y + 2 * s]], closed=True, fc=col, ec="none", alpha=a))
    else:
        ax.text(x, y - 2, ">_" if kind == "term" else "{ }", color=col, alpha=a, fontsize=23 * s, fontweight="bold", family=MONO, ha="center", va="center")


def row(ax, specs, xs, y, a, reached, failed=None, s=1.0):
    """A chain of nodes. reached = float index the data dot has got to; failed = index of a failed node."""
    ns = NS * s
    for i, (name, ic, col) in enumerate(specs):
        x = xs[i]
        dead = failed is not None and i > failed
        if i < len(specs) - 1:
            x0, x1 = x + ns / 2, xs[i + 1] - ns / 2
            hot = reached > i + 1 and not dead and (failed is None or i < failed)
            lc = ink(TEAL) if hot else MUTED
            ax.plot([x0, x1], [y, y], color=lc, lw=3 if hot else 2, alpha=a * (0.4 if dead or (failed is not None and i == failed) else 1))
            ax.add_patch(Polygon([[x1, y], [x1 - 11 * s, y + 6 * s], [x1 - 11 * s, y - 6 * s]], color=lc, alpha=a))
            if i < reached < i + 1 and (failed is None or i < failed):
                ax.add_patch(Circle((x0 + (x1 - x0) * ease(reached - i), y), 10 * s, color=TEXT, alpha=a))
        is_fail = failed is not None and i == failed and reached >= i
        ec = crit() if is_fail else col
        na = a * (0.35 if dead else 1)
        ax.add_patch(FancyBboxPatch((x - ns / 2, y - ns / 2), ns, ns, boxstyle=f"round,pad=0,rounding_size={16 * s}",
                                    fc=SURF, ec=ec, lw=4 if is_fail or reached >= i else 2, alpha=na))
        icon(ax, ic, x, y, col, na, s)
        ax.text(x, y - ns / 2 - 12, name, color=TEXT if reached >= i and not dead else MUTED, alpha=na, fontsize=14 * s,
                ha="center", va="top", linespacing=1.15)
        badge = None
        if is_fail:
            badge = (crit(), "✗")
        elif reached >= i + 0.6 and not dead:
            badge = (ink(TEAL), "✓")
        if badge:
            ax.add_patch(Circle((x + ns / 2 - 4, y + ns / 2 - 4), 15 * s, color=badge[0], alpha=a, lw=0))
            ax.text(x + ns / 2 - 4, y + ns / 2 - 5, badge[1], color="#ffffff", alpha=a, fontsize=13 * s, fontweight="bold", ha="center", va="center")


DAILY = [("Tue-Sat\n07:00 ET", "clock", TEAL), ("Run daily\npipeline", "term", VIOLET), ("Parse JSON,\nkeep alerts", "code", AMBER), ("Email\nalerts", "mail", PINK)]


def daily_specs():
    return [(n, i, c) for (n, i, _), c in zip(DAILY, [TEAL, VIOLET, AMBER, PINK])]


def scene_silent(ax, u, a):
    reached = min(1.0, max(0, (u - 0.3) / 0.9))
    row(ax, daily_specs(), [165, 415, 665, 915], 985, a, reached, failed=1)
    if u > 1.3:
        p = ease((u - 1.3) / 0.4)
        bx, by = 300, 790
        box(ax, bx, by, 480, 54, a * p, fc=crit(), ec="none", r=12)
        ax.text(bx + 240, by + 27, "✗  FRED API: connection timed out", color="#ffffff", fontsize=17, fontweight="bold", ha="center", va="center", alpha=a * p)
    p = ease((u - 2.0) / 0.5)
    box(ax, 70, 330, 940, 400, a * p)
    ax.text(100, 685, "INBOX", color=MUTED, fontsize=15, fontweight="bold", family=MONO, alpha=a * p)
    ax.text(980, 685, "0 new", color=TEXT, fontsize=24, fontweight="bold", ha="right", alpha=a * p)
    ax.text(540, 560, "No email…", color=MUTED, fontsize=34, ha="center", alpha=a * ease((u - 2.8) / 0.5))
    ax.text(540, 490, "so everything's calm?", color=TEXT, fontsize=34, fontweight="bold", ha="center", alpha=a * ease((u - 3.6) / 0.5))
    ax.text(540, 400, "(You can't tell a quiet day from a broken one.)", color=ink(PINK), fontsize=19, ha="center", alpha=a * ease((u - 4.6) / 0.5))


def scene_handler(ax, u, a):
    row(ax, daily_specs(), [235, 425, 615, 805], 1040, a * 0.9, 1.0, failed=1, s=0.7)
    reached = max(0.0, (u - 0.8) / 0.9)
    specs = [("On workflow\nerror", "bolt", crit()), ("Email\nfailure", "mail", PINK)]
    p = ease((u - 0.2) / 0.5)
    row(ax, specs, [330, 750], 800, a * p, reached)
    ax.text(540, 895, "Macro monitor - error handler  (triggered by the failure)", color=TEXT, fontsize=18, fontweight="bold", ha="center", alpha=a * p)
    q = ease((u - 2.4) / 0.5)
    lift = 25 * (1 - q)
    card = "#ffffff" if THEME == "light" else "#251c3d"
    ex, ey, ew, eh = 70, 300 - lift, 940, 330
    box(ax, ex, ey, ew, eh, a * q, fc=card)
    ax.text(ex + 28, ey + eh - 44, "From:  Macro monitor (n8n)", color=MUTED, fontsize=16, alpha=a * q)
    ax.text(ex + 28, ey + eh - 82, "Subject:  [Macro monitor] FAILED: Macro monitor - daily alerts", color=TEXT, fontsize=17, fontweight="bold", alpha=a * q)
    box(ax, ex + ew - 150, ey + eh - 58, 124, 34, a * q * 0.3, fc=AMBER, ec="none", r=17)
    ax.text(ex + ew - 88, ey + eh - 41, "EXAMPLE", color=ink(AMBER), fontsize=14, fontweight="bold", ha="center", va="center", alpha=a * q)
    ax.plot([ex + 20, ex + ew - 20], [ey + eh - 108, ey + eh - 108], color=AXIS, lw=1.2, alpha=a * q)
    ax.add_patch(Rectangle((ex + 28, ey + 40), 6, 150, color=crit(), alpha=a * q, lw=0))
    for k, (lab, val) in enumerate([("Workflow:", "Macro monitor - daily alerts"), ("Failed node:", "Run daily pipeline"),
                                     ("Error:", "connection timed out")]):
        r = ease((u - 3.0 - 0.35 * k) / 0.35)
        ax.text(ex + 52, ey + 165 - 50 * k, lab, color=TEXT, fontsize=18, fontweight="bold", alpha=a * q * r)
        ax.text(ex + 230, ey + 165 - 50 * k, val, color=MUTED, fontsize=18, alpha=a * q * r)


def scene_nets(ax, u, a):
    ax.text(70, 1000, "More safety nets", color=TEXT, fontsize=32, fontweight="bold", alpha=a)
    cards = [("↻", "Retries", "Every data download tries up to 5 times before giving up.", TEAL),
             ("▤", "A log for every run", "Each run writes what happened to a log file I can check.", VIOLET),
             ("⚠", "Range checks", "Impossible numbers are stopped before they reach an alert.", AMBER)]
    for k, (ic, title, sub, col) in enumerate(cards):
        p = ease((u - 0.3 - 0.45 * k) / 0.4)
        y = 800 - 165 * k
        box(ax, 70, y, 940, 140, a * p, ec=col, lw=2.5, r=22)
        ax.add_patch(Circle((140, y + 70), 38, color=col, alpha=0.18 * a * p, lw=0))
        ax.text(140, y + 68, ic, color=ink(col), fontsize=30, fontweight="bold", ha="center", va="center", alpha=a * p)
        ax.text(205, y + 88, title, color=TEXT, fontsize=23, fontweight="bold", alpha=a * p)
        ax.text(205, y + 45, sub, color=MUTED, fontsize=17, alpha=a * p)
    q = ease((u - 2.6) / 0.5)
    ax.text(70, 395, "Real example: CPI showed prices falling 65% in a year (1988).", color=TEXT, fontsize=18, alpha=a * q)
    ax.text(70, 358, "Not a crash: the index had changed its base year. Now it's blocked.", color=ink(AMBER), fontsize=18, fontweight="bold", alpha=a * q)


def scene_conductor(ax, u, a):
    ax.text(540, 960, "n8n is the conductor,", color=TEXT, fontsize=40, fontweight="bold", ha="center", alpha=a)
    ax.text(540, 895, "not the orchestra.", color=ink(PINK), fontsize=40, fontweight="bold", ha="center", alpha=a * ease((u - 0.5) / 0.4))
    for k, (title, items, col) in enumerate([("n8n", ["schedule", "decide", "notify"], PINK),
                                             ("Python", ["statistics", "models", "backtests", "tests"], VIOLET)]):
        p = ease((u - 1.0 - 0.5 * k) / 0.4)
        x = 70 + 490 * k
        box(ax, x, 400, 450, 400, a * p, ec=col, lw=3, r=26)
        ax.text(x + 225, 730, title, color=ink(col), fontsize=34, fontweight="bold", ha="center", alpha=a * p)
        for j, it in enumerate(items):
            ax.text(x + 225, 650 - 58 * j, it, color=TEXT, fontsize=22, ha="center", alpha=a * p * ease((u - 1.3 - 0.5 * k - 0.15 * j) / 0.3))


def frame(fig, ax, t):
    ax.clear()
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.axis("off")
    ax.add_patch(Rectangle((0, 0), W, H, color=PAGE, zorder=-10))

    ha = ease(t / 0.5) * (1 - ease((t - T_HOOK_OUT) / 0.4))
    if ha > 0:
        ax.text(W / 2, 740, "What happens when my", color=TEXT, alpha=ha, fontsize=44, fontweight="bold", ha="center")
        ax.text(W / 2, 672, "automation breaks?", color=TEXT, alpha=ha, fontsize=44, fontweight="bold", ha="center")
        ax.text(W / 2, 570, "Because it will.", color=ink(PINK), alpha=ha * ease((t - 1.1) / 0.4), fontsize=34, ha="center")

    hd = ease((t - T_HEAD) / 0.6) * (1 - ease((t - T_CARD) / 0.5))
    if hd > 0:
        ax.text(70, 1255, "N8N SERIES · DAY 6", color=ink(VIOLET), alpha=hd, fontsize=16, fontweight="bold", family=MONO)
        ax.text(70, 1188, "When things break", color=TEXT, alpha=hd, fontsize=38, fontweight="bold")
        ax.text(70, 1138, "Websites go down. Data arrives late. Passwords expire.", color=MUTED, alpha=hd, fontsize=17)

    for s, e, cap, fn in [(S1, S2, "The worst failure is the silent one", scene_silent),
                          (S2, S3, "Fix: a third workflow watches the other two", scene_handler),
                          (S3, S4, "Catch problems before they become alerts", scene_nets),
                          (S4, T_CARD, "Use each tool for what it's good at", scene_conductor)]:
        a = fade(t, s, e)
        if a > 0:
            fn(ax, t - s, a)
            ax.text(70, 175, cap, color=TEXT, alpha=a, fontsize=27, fontweight="bold")

    ea = ease((t - T_CARD - 0.3) / 0.6)
    if ea > 0:
        ax.text(W / 2, 810, "Silence should mean", color=TEXT, alpha=ea, fontsize=44, fontweight="bold", ha="center")
        ax.text(W / 2, 742, "\"nothing changed\".", color=ink(TEAL), alpha=ea, fontsize=44, fontweight="bold", ha="center")
        ax.text(W / 2, 650, "Not \"something broke\".", color=ink(PINK), alpha=ease((t - T_CARD - 1.0) / 0.6), fontsize=38, fontweight="bold", ha="center")
        a4 = ease((t - T_CARD - 2.2) / 0.6)
        ax.text(W / 2, 480, "Tomorrow: what this could do for your business", color=ink(VIOLET), alpha=a4, fontsize=24, fontweight="bold", ha="center")

    if t > T_HEAD:
        ax.text(70, 62, "Anita Patience  ·  n8n series, day 6 of 7", color=MUTED, fontsize=14, alpha=ease((t - T_HEAD) / 0.6))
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
        for t in (9.8, 17.0, 23.5, 27.8):
            plt.imsave(OUT_DIR / f"day6_preview{sfx}_{t:04.1f}s.png", frame(fig, ax, t))
        print("wrote previews to", OUT_DIR)
        return 0
    plt.imsave(OUT_DIR / f"day6_cover{sfx}.png", frame(fig, ax, 17.0))
    import imageio_ffmpeg
    out = OUT_DIR / f"day6_when_it_breaks{sfx}.mp4"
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
