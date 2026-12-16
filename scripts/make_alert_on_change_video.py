"""Day 3 LinkedIn video: "only alert on change" (1080x1350, 30 fps, silent, ~31s).

The same 20 days of (illustrative) VIX readings are run through two alert designs:
  1. email every day the value is above the limit  -> 7 near-identical emails
  2. email only when the alert switches on/off, with a buffer (on at 30, off below 25,
     the thresholds the monitor really uses for its VIX rule)  -> 2 emails

Usage:
    python scripts/make_alert_on_change_video.py [--theme dark|light] [--preview-only]
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyBboxPatch, Rectangle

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


VALS = np.array([21, 23, 24, 27, 31, 33, 32, 29.5, 31, 34, 32, 29, 30.5, 28, 26, 24.5, 23, 22, 21.5, 21.0])
ON, OFF = 30, 25
DAYS = np.arange(1, len(VALS) + 1)


def naive_emails():
    return [(d, "VIX at or above 30") for d, v in zip(DAYS, VALS) if v >= ON]


def change_emails():
    out, active = [], False
    for d, v in zip(DAYS, VALS):
        if not active and v >= ON:
            active = True
            out.append((d, "VIX at or above 30  ·  switched ON"))
        elif active and v < OFF:
            active = False
            out.append((d, "VIX back below 25  ·  switched OFF"))
    return out


# timeline
T_HOOK_OUT, T_HEAD = 2.6, 2.9
A0, B0 = 3.6, 12.6          # start of each scene's day-by-day run
DAY_S = 0.36                # seconds per day
A_END, B_END = 12.2, 21.8
T_CMP, T_CARD, END = 21.8, 26.4, 31.4
CH = (110, 790, 880, 270)   # chart x, y, w, h  (pixels)
INBOX = (70, 255, 940, 460)


def ease(x):
    x = np.clip(x, 0, 1)
    return 1 - (1 - x) ** 3


def fade(t, s, e, d=0.4):
    return ease((t - s) / d) * (1 - ease((t - (e - d)) / d))


def px(day, v):
    x, y, w, h = CH
    return x + (day - 1) / (len(VALS) - 1) * w, y + (v - 15) / (38 - 15) * h


def chart(ax, t, start, a, buffer):
    x, y, w, h = CH
    ax.add_patch(FancyBboxPatch((x - 40, y - 25), w + 80, h + 65, boxstyle="round,pad=0,rounding_size=20", fc=SURF, ec=AXIS, lw=1.5, alpha=a))
    for v in (20, 25, 30, 35):
        ax.plot([x, x + w], [px(1, v)[1]] * 2, color=GRID, lw=1, alpha=a)
        ax.text(x - 14, px(1, v)[1], str(v), color=MUTED, fontsize=13, ha="right", va="center", alpha=a)
    if buffer:
        ax.add_patch(Rectangle((x, px(1, OFF)[1]), w, px(1, ON)[1] - px(1, OFF)[1], color=TEAL, alpha=0.12 * a, lw=0))
        ax.text(x + w - 8, (px(1, OFF)[1] + px(1, ON)[1]) / 2, "buffer", color=ink(TEAL), fontsize=14, fontweight="bold",
                ha="right", va="center", alpha=a)
        ax.plot([x, x + w], [px(1, OFF)[1]] * 2, color=TEAL, lw=2, ls=(0, (4, 4)), alpha=a)
        ax.text(x + 6, px(1, OFF)[1] + 8, "clear below 25", color=ink(TEAL), fontsize=13, alpha=a)
    ax.plot([x, x + w], [px(1, ON)[1]] * 2, color=PINK, lw=2, ls=(0, (4, 4)), alpha=a)
    ax.text(x + 6, px(1, ON)[1] + 10, "alert at 30", color=ink(PINK), fontsize=13, alpha=a)
    ax.text(x - 30, y + h + 16, "VIX (illustrative data)  ·  day by day", color=MUTED, fontsize=13, alpha=a)
    # line drawn up to the current day
    f = (t - start) / DAY_S
    if f <= 0:
        return 0
    k = min(len(VALS) - 1, int(f))
    fr = min(1.0, f - k) if k < len(VALS) - 1 else 0.0
    xs = list(DAYS[: k + 1]) + ([DAYS[k] + fr] if fr > 0 else [])
    vs = list(VALS[: k + 1]) + ([VALS[k] + (VALS[k + 1] - VALS[k]) * fr] if fr > 0 else [])
    pts = np.array([px(d, v) for d, v in zip(xs, vs)])
    ax.plot(pts[:, 0], pts[:, 1], color=VIOLET, lw=3.5, alpha=a, solid_capstyle="round")
    ax.add_patch(Circle(pts[-1], 9, color=PINK if vs[-1] >= ON else VIOLET, alpha=a))
    return k + 1  # days completed (1-based count)


def inbox(ax, emails, days_done, a, spam):
    x, y, w, h = INBOX
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=20", fc=SURF, ec=AXIS, lw=1.5, alpha=a))
    shown = [e for e in emails if e[0] <= days_done]
    ax.text(x + 30, y + h - 42, "INBOX", color=MUTED, fontsize=15, fontweight="bold", family=MONO, alpha=a)
    n = len(shown)
    ax.text(x + w - 30, y + h - 42, f"{n} email{'s' if n != 1 else ''}", color=ink(PINK) if spam and n > 3 else TEXT,
            fontsize=24, fontweight="bold", ha="right", alpha=a)
    for i, (d, subj) in enumerate(shown[-7:]):
        ry = y + h - 105 - 50 * i
        idx = len(shown) - len(shown[-7:]) + i
        ignored = spam and idx >= 3
        on = "ON" in subj
        col = (MUTED if ignored else PINK) if spam else (PINK if on else TEAL)
        ra = a * (0.45 if ignored else 1.0)
        ax.add_patch(FancyBboxPatch((x + 24, ry - 20), w - 48, 42, boxstyle="round,pad=0,rounding_size=10", fc=PAGE, ec="none", alpha=ra))
        ax.add_patch(Rectangle((x + 24, ry - 20), 6, 42, color=col, alpha=ra, lw=0))
        ax.text(x + 48, ry, subj, color=TEXT, fontsize=17, va="center", alpha=ra, fontweight="normal" if ignored else "bold")
        ax.text(x + w - 44, ry, "unread" if ignored else f"day {d}", color=MUTED, fontsize=14, ha="right", va="center", alpha=ra)


def frame(fig, ax, t):
    ax.clear()
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.axis("off")
    ax.add_patch(Rectangle((0, 0), W, H, color=PAGE, zorder=-10))

    ha = ease(t / 0.5) * (1 - ease((t - T_HOOK_OUT) / 0.4))
    if ha > 0:
        ax.text(W / 2, 760, "My automation has sent me", color=TEXT, alpha=ha, fontsize=44, fontweight="bold", ha="center")
        ax.text(W / 2, 690, "almost no emails.", color=TEXT, alpha=ha, fontsize=44, fontweight="bold", ha="center")
        ax.text(W / 2, 585, "That's the point.", color=ink(PINK), alpha=ha * ease((t - 1.1) / 0.4), fontsize=34, ha="center")

    hd = ease((t - T_HEAD) / 0.6) * (1 - ease((t - T_CARD) / 0.5))
    if hd > 0:
        ax.text(70, 1255, "N8N SERIES · DAY 3", color=ink(VIOLET), alpha=hd, fontsize=16, fontweight="bold", family=MONO)
        ax.text(70, 1188, "Only alert on change", color=TEXT, alpha=hd, fontsize=38, fontweight="bold")
        ax.text(70, 1138, "Same data, two ways to send alerts.", color=MUTED, alpha=hd, fontsize=17)

    for start, end, emails, spam, tag, c1, c2 in [
        (A0, A_END, naive_emails(), True, "THE USUAL WAY", "Email every day it's above the limit",
         "By day 4 you stop reading. The one that matters gets lost."),
        (B0, B_END, change_emails(), False, "MY WAY", "Email only when the alert switches",
         "On at 30, off only once it's clearly back below 25."),
    ]:
        a = fade(t, start - 0.5, end)
        if a > 0:
            ax.text(W - 70, 1255, tag, color=ink(PINK if spam else TEAL), alpha=a, fontsize=16, fontweight="bold", ha="right", family=MONO)
            done = chart(ax, t, start, a, buffer=not spam)
            inbox(ax, emails, done, a, spam)
            ax.text(70, 175, c1, color=TEXT, alpha=a, fontsize=27, fontweight="bold")
            ax.text(70, 132, c2, color=MUTED, alpha=a * ease((t - start - 3.0) / 0.4), fontsize=19)

    ca = fade(t, T_CMP, T_CARD)
    if ca > 0:
        ax.text(W / 2, 960, "Same 20 days of data", color=MUTED, alpha=ca, fontsize=24, ha="center")
        for i, (num, lab, sub, col) in enumerate([(len(naive_emails()), "emails", "alert every day", PINK),
                                                  (len(change_emails()), "emails", "alert on change", TEAL)]):
            cx = W / 2 + (-230 if i == 0 else 230)
            p = ease((t - T_CMP - 0.3 - 0.5 * i) / 0.5)
            ax.add_patch(FancyBboxPatch((cx - 200, 470), 400, 400, boxstyle="round,pad=0,rounding_size=28", fc=SURF, ec=col, lw=3, alpha=ca * p))
            ax.text(cx, 720, str(num), color=ink(col), alpha=ca * p, fontsize=130, fontweight="bold", ha="center", va="center")
            ax.text(cx, 590, lab, color=TEXT, alpha=ca * p, fontsize=28, fontweight="bold", ha="center")
            ax.text(cx, 545, sub, color=MUTED, alpha=ca * p, fontsize=20, ha="center")
        ax.text(W / 2, 175, "Fewer emails. Every one of them matters.", color=TEXT, alpha=ca * ease((t - T_CMP - 1.5) / 0.4),
                fontsize=27, fontweight="bold", ha="center")

    ea = ease((t - T_CARD - 0.3) / 0.6)
    if ea > 0:
        ax.text(W / 2, 800, "An alert is only useful", color=TEXT, alpha=ea, fontsize=46, fontweight="bold", ha="center")
        ax.text(W / 2, 730, "if people still read it.", color=ink(PINK), alpha=ease((t - T_CARD - 0.9) / 0.6), fontsize=46, fontweight="bold", ha="center")
        a3 = ease((t - T_CARD - 1.8) / 0.6)
        ax.text(W / 2, 610, "Works for arrears, ad spend, stock levels…", color=MUTED, alpha=a3, fontsize=24, ha="center")
        a4 = ease((t - T_CARD - 2.6) / 0.6)
        ax.text(W / 2, 470, "Tomorrow: an AI-written weekly brief for $0", color=ink(VIOLET), alpha=a4, fontsize=24, fontweight="bold", ha="center")

    if t > T_HEAD:
        ax.text(70, 62, "Anita Patience  ·  n8n series, day 3 of 7", color=MUTED, fontsize=14, alpha=ease((t - T_HEAD) / 0.6))
        ax.text(W - 70, 62, "Illustrative data, real alert thresholds", color=MUTED, fontsize=14, ha="right",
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
        for t in (11.0, 20.5, 24.5):
            plt.imsave(OUT_DIR / f"day3_preview{sfx}_{t:04.1f}s.png", frame(fig, ax, t))
        print("wrote previews to", OUT_DIR)
        return 0
    plt.imsave(OUT_DIR / f"day3_cover{sfx}.png", frame(fig, ax, 24.5))
    import imageio_ffmpeg
    out = OUT_DIR / f"day3_alert_on_change{sfx}.mp4"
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
