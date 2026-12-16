"""Yield curve time-lapse video for social media (LinkedIn portrait, 1080x1350, 30 fps, silent).

Monthly-average Treasury curve from Jun 1976 (when the 2y starts) to the latest month, with an
inverted / NBER-recession readout and a 10y-3m timeline underneath. Inverted and recession months play
slower so the viewer can see them. Ends on a summary card.

Usage:
    python scripts/make_curve_video.py                 # -> content/media/day5_yield_curve.mp4 (+ preview PNGs)
    python scripts/make_curve_video.py --theme light   # -> ..._light.mp4
    python scripts/make_curve_video.py --preview-only  # just the preview frames, no video
Needs: matplotlib, imageio-ffmpeg (pip install imageio-ffmpeg).
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import db  # noqa: E402
from src.dashboard import curve_history  # noqa: E402

OUT_DIR = ROOT / "content" / "media"
W, H, FPS = 1080, 1350, 30
INTRO_S, MAIN_S, HOLD_S, FADE_S, CARD_S = 1.5, 22.0, 1.0, 0.8, 4.5
SLOW = 2.5  # inverted or recession months get this much more screen time

# dashboard dark theme
sys.path.insert(0, str(Path(__file__).resolve().parent))
import video_theme  # noqa: E402


def ink(c):
    return video_theme.ink(c, THEME)

MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
TENORS = ["3-month", "2-year", "5-year", "10-year", "30-year"]

def set_theme(name):
    video_theme.apply(name, globals())
    plt.rcParams.update({"font.family": ["Segoe UI", "DejaVu Sans"], "text.color": TEXT, "axes.edgecolor": AXIS,
                         "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED})


set_theme("dark")


def load():
    conn = db.connect()
    h = curve_history(conn)
    conn.close()
    y = np.array([[np.nan if v is None else v for v in row] for row in h["y"]], dtype=float)
    return h["date"], y, np.array(h["rec"], dtype=bool)


def lerp(a, b, f):
    return a + (b - a) * f  # nan stays nan: a missing 30y point is simply not drawn


def build(dates, y, rec):
    n = len(dates)
    spread = y[:, 3] - y[:, 0]
    years = np.array([int(d[:4]) + (int(d[5:7]) - 0.5) / 12 for d in dates])
    w = np.where((spread < 0) | rec, SLOW, 1.0)
    cum = np.concatenate([[0], np.cumsum(w)])  # month i spans cum[i]..cum[i+1]
    n_main = int(MAIN_S * FPS)
    # float month index for each main frame (time-warped), ending exactly on the last month
    pos = np.interp(np.linspace(0, cum[-2], n_main), cum[:-1], np.arange(n))

    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor=PAGE)
    fig.text(0.07, 0.955, f"THE US TREASURY YIELD CURVE · {dates[0][:4]} → {dates[-1][:4]}", color=ink(VIOLET),
             fontsize=15, fontweight="bold", family=["Consolas", "DejaVu Sans Mono"])
    fig.text(0.07, 0.912, "Watch it flip before recessions", fontsize=36, fontweight="bold")
    fig.text(0.07, 0.882, "Monthly average yields. When short-term rates rise above long-term rates,",
             fontsize=15, color=MUTED)
    fig.text(0.07, 0.862, "the curve inverts: markets expect the economy to slow.", fontsize=15, color=MUTED)

    # main curve panel
    ax = fig.add_axes([0.10, 0.43, 0.84, 0.39], facecolor=SURF)
    ax.set_xlim(-0.3, 4.3)
    ax.set_ylim(0, 17.5)
    ax.set_xticks(range(5), TENORS, fontsize=15)
    ax.set_yticks(range(0, 18, 4), [f"{v}%" for v in range(0, 18, 4)], fontsize=14)
    ax.grid(axis="y", color=GRID, lw=1)
    ax.tick_params(length=0, pad=8)
    for s in ax.spines.values():
        s.set_visible(False)
    today = y[-1]
    ax.plot(range(5), today, ls=(0, (2, 3)), lw=2, color=MUTED, marker="o", ms=5, zorder=2)
    ax.text(4.12, today[4] + 0.6, "today", color=MUTED, fontsize=13, ha="right")
    glow, = ax.plot([], [], lw=14, alpha=0.18, solid_capstyle="round", zorder=3)
    line, = ax.plot([], [], lw=4, marker="o", ms=13, mec=SURF, mew=3, solid_capstyle="round", zorder=4)
    date_txt = ax.text(0.97, 0.93, "", transform=ax.transAxes, ha="right", va="top", fontsize=46, fontweight="bold")

    # readout row
    spread_txt = fig.text(0.07, 0.375, "", fontsize=20)
    pill_inv = fig.text(0.47, 0.375, "▼ INVERTED", fontsize=15, fontweight="bold", color="#ffffff",
                        bbox=dict(boxstyle="round,pad=0.45,rounding_size=0.9", fc=ink(PINK), ec="none"))
    pill_rec = fig.text(0.68, 0.375, "■ RECESSION", fontsize=15, fontweight="bold", color="#1a1328",
                        bbox=dict(boxstyle="round,pad=0.45,rounding_size=0.9", fc=SHADE, ec="none"))

    # 10y-3m timeline
    fig.text(0.07, 0.325, "10y − 3m spread, percentage points  ·  shaded = NBER recession", fontsize=13, color=MUTED)
    tl = fig.add_axes([0.10, 0.12, 0.84, 0.19], facecolor=SURF)
    tl.set_xlim(years[0] - 0.3, years[-1] + 0.3)
    lo, hi = np.nanmin(spread), np.nanmax(spread)
    tl.set_ylim(lo - 0.6, hi + 0.6)
    tl.axhline(0, color=PINK, lw=1, ls=(0, (2, 3)))
    starts = np.flatnonzero(rec & ~np.r_[False, rec[:-1]])
    ends = np.flatnonzero(rec & ~np.r_[rec[1:], False])
    for a, b in zip(starts, ends):
        tl.axvspan(years[a] - 0.04, years[b] + 0.04, color=SHADE, alpha=SHADE_ALPHA, lw=0)
    tl.set_xticks(range(1980, int(years[-1]) + 1, 10))
    tl.set_yticks([-2, 0, 2, 4])
    tl.tick_params(length=0, labelsize=13, pad=6)
    tl.grid(axis="y", color=GRID, lw=1)
    for s in tl.spines.values():
        s.set_visible(False)
    tline, = tl.plot([], [], color=VIOLET, lw=2)
    tdot, = tl.plot([], [], "o", ms=10, mec=SURF, mew=2)

    fig.text(0.07, 0.045, "Data: FRED (St. Louis Fed), NBER recession dates  ·  Anita Patience",
             fontsize=13, color=MUTED)
    fig.text(0.93, 0.045, "Not investment advice", fontsize=13, color=MUTED, ha="right")

    # end card (faded in at the end)
    veil = fig.add_artist(Rectangle((0, 0), 1, 1, transform=fig.transFigure, fc=PAGE, alpha=0, zorder=10))
    card = [
        fig.text(0.5, 0.60, "Inverted before all 8", fontsize=48, fontweight="bold", ha="center", zorder=11),
        fig.text(0.5, 0.555, "US recessions since 1962", fontsize=48, fontweight="bold", ha="center", zorder=11),
        fig.text(0.5, 0.48, "Median warning: 12 months (range 6 to 17)", fontsize=24, color=ink(VIOLET), ha="center", zorder=11),
        fig.text(0.5, 0.44, "Two false alarms: 1966-67 and 2022-24", fontsize=24, color=ink(PINK), ha="center", zorder=11),
        fig.text(0.5, 0.38, "A warning light, not a countdown.", fontsize=22, color=MUTED, ha="center", zorder=11),
        fig.text(0.5, 0.30, "Research project · not investment advice", fontsize=15, color=MUTED, ha="center", zorder=11),
    ]

    def show(p, card_alpha=0.0):
        i = min(int(p), n - 1)
        j, f = min(i + 1, n - 1), p - int(p)
        cy = lerp(y[i], y[j], f)
        sp = lerp(spread[i], spread[j], f)
        inv = sp < 0
        col = PINK if inv else VIOLET
        for art in (line, glow):
            art.set_data(range(5), cy)
            art.set_color(col)
        line.set_markerfacecolor(col)
        k = int(round(p))
        date_txt.set_text(f"{MONTHS[int(dates[k][5:7]) - 1]} {dates[k][:4]}")
        spread_txt.set_text(f"10y − 3m spread:  {sp:+.2f} pp")
        pill_inv.set_visible(bool(inv))
        pill_rec.set_visible(bool(rec[k]))
        tline.set_data(np.r_[years[: i + 1], lerp(years[i], years[j], f)], np.r_[spread[: i + 1], sp])
        tdot.set_data([lerp(years[i], years[j], f)], [sp])
        tdot.set_color(col)
        veil.set_alpha(0.94 * card_alpha)
        for t in card:
            t.set_alpha(card_alpha)
        fig.canvas.draw()
        return np.asarray(fig.canvas.buffer_rgba())[:, :, :3].copy()

    plan = [(0.0, 0.0)] * int(INTRO_S * FPS) + [(p, 0.0) for p in pos] + [(n - 1, 0.0)] * int(HOLD_S * FPS)
    plan += [(n - 1, a) for a in np.linspace(0, 1, int(FADE_S * FPS))] + [(n - 1, 1.0)] * int(CARD_S * FPS)
    return fig, show, plan, dates


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview-only", action="store_true")
    ap.add_argument("--theme", choices=["dark", "light"], default="dark")
    args = ap.parse_args()
    set_theme(args.theme)
    sfx = "" if args.theme == "dark" else "_light"
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    dates, y, rec = load()
    fig, show, plan, dates = build(dates, y, rec)

    # stills: a cover frame (1980 inversion + recession), today, and the end card
    for name, p, a in [("cover_1980", dates.index("1980-04"), 0), ("today", len(dates) - 1, 0), ("endcard", len(dates) - 1, 1)]:
        plt.imsave(OUT_DIR / f"day5_{name}{sfx}.png", show(p, a))
    print("wrote preview PNGs to", OUT_DIR)
    if args.preview_only:
        return 0

    import imageio_ffmpeg
    out = OUT_DIR / f"day5_yield_curve{sfx}.mp4"
    wr = imageio_ffmpeg.write_frames(str(out), (W, H), fps=FPS, codec="libx264", macro_block_size=2,
                                     output_params=["-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart"])
    wr.send(None)
    for k, (p, a) in enumerate(plan):
        wr.send(show(p, a))
        if k % 150 == 0:
            print(f"  frame {k}/{len(plan)}", flush=True)
    wr.close()
    print(f"wrote {out} ({len(plan) / FPS:.1f}s, {out.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
