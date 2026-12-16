"""Day 2 LinkedIn video: anatomy of the real daily n8n workflow (1080x1350, 30 fps, silent, ~30s).

The four nodes and the Code node's logic come from n8n/daily_alerts.json. Each node is opened in turn:
schedule -> pipeline run -> 3-line decision -> email (an example alert, labelled as one).

Usage:
    python scripts/make_workflow_anatomy_video.py [--theme dark|light] [--preview-only]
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


# timeline (seconds)
T_HOOK_OUT, T_HEAD, T_NODES = 2.6, 2.9, 3.3
STEPS = [4.8, 10.0, 15.6, 21.0]
T_CARD, END = 26.6, 31.5
NODE_X = [165, 415, 665, 915]
NODE_Y, NS = 985, 112
PANEL = (70, 300, 940, 540)  # x, y, w, h


def nodes():
    return [  # name under the node (as in n8n), icon, colour, step caption, panel title
        ("Tue-Sat\n07:00 ET", "clock", TEAL, "1 · When: a schedule", "SCHEDULE TRIGGER"),
        ("Run daily\npipeline", "term", VIOLET, "2 · Do: run the analysis", "EXECUTE COMMAND"),
        ("Parse JSON,\nkeep alerts", "code", AMBER, "3 · Decide: anything to report?", "CODE · 3 LINES"),
        ("Email\nalerts", "mail", PINK, "4 · Tell: one email, only if needed", "SEND EMAIL"),
    ]


def ease(x):
    x = np.clip(x, 0, 1)
    return 1 - (1 - x) ** 3


def fade(t, start, end, d=0.35):
    return ease((t - start) / d) * (1 - ease((t - (end - d)) / d))


def step_at(t):
    for i in range(len(STEPS) - 1, -1, -1):
        if t >= STEPS[i]:
            return i
    return -1


# ------------------------------------------------------------------ canvas
def icon(ax, kind, x, y, col, a, s=1.0):
    kw = dict(color=col, alpha=a, lw=3.5, solid_capstyle="round")
    if kind == "clock":
        ax.add_patch(Circle((x, y), 22 * s, fill=False, ec=col, lw=3.5, alpha=a))
        ax.plot([x, x], [y, y + 13 * s], **kw)
        ax.plot([x, x + 10 * s], [y, y - 6 * s], **kw)
    elif kind == "mail":
        ax.add_patch(Rectangle((x - 24 * s, y - 16 * s), 48 * s, 32 * s, fill=False, ec=col, lw=3.5, alpha=a))
        ax.plot([x - 24 * s, x, x + 24 * s], [y + 16 * s, y - 3 * s, y + 16 * s], **kw)
    else:
        ax.text(x, y - 2, ">_" if kind == "term" else "{ }", color=col, alpha=a, fontsize=26 * s, fontweight="bold",
                family=MONO, ha="center", va="center")


def canvas(ax, t, cur, done):
    ca = ease((t - T_NODES) / 0.6) * (1 - ease((t - T_CARD) / 0.5))
    if ca <= 0:
        return
    for i, (name, ic, col, *_rest) in enumerate(nodes()):
        a = ca * ease((t - T_NODES - 0.25 * i) / 0.5)
        x = NODE_X[i]
        if i < 3:  # wire to next node
            x0, x1 = x + NS / 2, NODE_X[i + 1] - NS / 2
            hot = i < cur
            ax.plot([x0, x1], [NODE_Y, NODE_Y], color=ink(TEAL) if hot else MUTED, lw=3 if hot else 2, alpha=a)
            ax.add_patch(Polygon([[x1, NODE_Y], [x1 - 12, NODE_Y + 7], [x1 - 12, NODE_Y - 7]], color=ink(TEAL) if hot else MUTED, alpha=a))
        active = i == cur
        if active:
            ax.add_patch(FancyBboxPatch((x - NS / 2 - 9, NODE_Y - NS / 2 - 9), NS + 18, NS + 18,
                                        boxstyle="round,pad=0,rounding_size=24", fc=col, ec="none", alpha=0.28 * a))
        ax.add_patch(FancyBboxPatch((x - NS / 2, NODE_Y - NS / 2), NS, NS, boxstyle="round,pad=0,rounding_size=18",
                                    fc=SURF, ec=col, lw=4 if active else 2.5, alpha=a))
        icon(ax, ic, x, NODE_Y, col, a)
        ax.text(x, NODE_Y - NS / 2 - 18, name, color=TEXT if active or cur < 0 else MUTED, alpha=a, fontsize=15,
                fontweight="bold" if active else "normal", ha="center", va="top", linespacing=1.15)
        if i in done:
            ax.add_patch(Circle((x + NS / 2 - 4, NODE_Y + NS / 2 - 4), 15, color=ink(TEAL), alpha=a, lw=0))
            ax.text(x + NS / 2 - 4, NODE_Y + NS / 2 - 5, "✓", color=ON_ACCENT, alpha=a, fontsize=13, ha="center", va="center")


# ------------------------------------------------------------------ detail panel
def panel_frame(ax, i, a):
    x, y, w, h = PANEL
    col = nodes()[i][2]
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=22", fc=SURF, ec=col, lw=2.5, alpha=a))
    nx = NODE_X[i]  # notch pointing up at the active node
    ax.add_patch(Polygon([[nx - 18, y + h - 1], [nx + 18, y + h - 1], [nx, y + h + 22]], fc=SURF, ec="none", alpha=a))
    ax.plot([nx - 18, nx, nx + 18], [y + h, y + h + 22, y + h], color=col, lw=2.5, alpha=a)
    ax.text(x + 36, y + h - 48, f"INSIDE BOX {i + 1}  ·  {nodes()[i][4]}", color=ink(col), alpha=a, fontsize=15,
            fontweight="bold", family=MONO)


def panel_schedule(ax, u, a):
    x, y, w, h = PANEL
    ax.text(x + 36, y + h - 125, "Tuesday – Saturday", color=TEXT, alpha=a, fontsize=40, fontweight="bold")
    ax.text(x + 36, y + h - 180, "07:00, New York time", color=TEXT, alpha=a, fontsize=28)
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    for k, d in enumerate(days):
        on = 1 <= k <= 5
        p = ease((u - 0.6 - 0.18 * k) / 0.3) if on else 1.0
        cx = x + 36 + k * 124
        fc = ink(TEAL) if on else SURF
        ax.add_patch(FancyBboxPatch((cx, y + 175), 108, 74, boxstyle="round,pad=0,rounding_size=16",
                                    fc=fc, ec=TEAL if on else AXIS, lw=2, alpha=a * (0.25 + 0.75 * p if on else 0.6)))
        ax.text(cx + 54, y + 212, d, color=ON_ACCENT if on and p > 0.5 else MUTED, alpha=a, fontsize=19,
                fontweight="bold" if on else "normal", ha="center", va="center")
    ax.text(x + 36, y + 115, "The morning after each US trading day, once the new data is out.", color=MUTED, alpha=a, fontsize=17)
    ax.text(x + 36, y + 60, "cron   0 7 * * 2-6", color=MUTED, alpha=a, fontsize=17, family=MONO)


TERM = [
    ("> scripts\\run_daily.cmd", None),
    ("Federal Reserve data (19 series) ....", "ok"),
    ("S&P 500 prices ......................", "ok"),
    ("Recalculate indicators ..............", "ok"),
    ("Check 7 warning signals .............", "ok"),
    ('{"alert_count": 0, "alerts": []}', None),
]


def panel_pipeline(ax, u, a):
    x, y, w, h = PANEL
    tx, ty, tw, th = x + 36, y + 120, w - 72, 300
    ax.add_patch(FancyBboxPatch((tx, ty), tw, th, boxstyle="round,pad=0,rounding_size=14", fc="#0d0918", ec="none", alpha=a))
    for k, c in enumerate(["#ff6b8a", "#f5b041", "#3aaabf"]):
        ax.add_patch(Circle((tx + 26 + 22 * k, ty + th - 24), 6.5, color=c, alpha=a))
    for k, (line, ok) in enumerate(TERM):
        p = (u - 0.4 - 0.62 * k) / 0.45
        if p <= 0:
            break
        n = int(len(line) * min(1, p))
        last = k == len(TERM) - 1
        ax.text(tx + 26, ty + th - 70 - 38 * k, line[:n], color="#b9f0ff" if last else "#e9e3f5", alpha=a, fontsize=17, family=MONO)
        if ok and p >= 1:
            ax.text(tx + tw - 30, ty + th - 70 - 38 * k, ok, color="#3ad0a0", alpha=a, fontsize=17, family=MONO,
                    fontweight="bold", ha="right")
    ax.text(x + 36, y + 62, "Python does the heavy lifting. n8n starts it and reads the answer.", color=MUTED, alpha=a, fontsize=17)


CODE = [
    ("// the script prints one JSON object", "c"),
    ("const out = JSON.parse($input.first().json.stdout);", "k"),
    ("// quiet day: nothing to send, stop here", "c"),
    ("if (!out.alert_count) return [];", "k"),
    ("return [{ json: out }];", "k"),
]


def panel_code(ax, u, a):
    x, y, w, h = PANEL
    tx, ty, tw, th = x + 36, y + 195, w - 72, 225
    ax.add_patch(FancyBboxPatch((tx, ty), tw, th, boxstyle="round,pad=0,rounding_size=14", fc="#0d0918", ec="none", alpha=a))
    for k, (line, kind) in enumerate(CODE):
        p = ease((u - 0.3 - 0.35 * k) / 0.3)
        hl = k == 3 and u > 2.2
        if hl:
            ax.add_patch(Rectangle((tx + 12, ty + th - 50 - 38 * k - 12), tw - 24, 36, color=AMBER, alpha=0.22 * a, lw=0))
        ax.text(tx + 24, ty + th - 50 - 38 * k, line, color="#8f86a8" if kind == "c" else "#f3ecff", alpha=a * p,
                fontsize=17.5, family=MONO, va="center")
    for k, (txt, col) in enumerate([("alert_count = 0   →   stop. No email.", MUTED),
                                    ("alert_count ≥ 1   →   pass it to the email box", PINK)]):
        p = ease((u - 2.6 - 0.7 * k) / 0.4)
        cy = y + 135 - 62 * k
        ax.add_patch(FancyBboxPatch((x + 36, cy - 24), 620, 48, boxstyle="round,pad=0,rounding_size=24",
                                    fc=col, ec="none", alpha=0.16 * a * p))
        ax.text(x + 60, cy, txt, color=ink(col) if col != MUTED else TEXT, alpha=a * p, fontsize=19, fontweight="bold", va="center")


def panel_email(ax, u, a):
    x, y, w, h = PANEL
    ex, ey, ew, eh = x + 36, y + 40, w - 72, 395
    p = ease((u - 0.3) / 0.5)
    lift = 30 * (1 - p)
    card = "#ffffff" if THEME == "light" else "#251c3d"
    ax.add_patch(FancyBboxPatch((ex, ey - lift), ew, eh, boxstyle="round,pad=0,rounding_size=14", fc=card, ec=AXIS, lw=1.5, alpha=a * p))
    yy = ey + eh - 45 - lift
    ax.text(ex + 26, yy, "From:  Macro monitor (n8n)", color=MUTED, alpha=a * p, fontsize=16)
    ax.text(ex + 26, yy - 38, "Subject:  [Macro monitor] 1 alert: 10y-3m yield curve INVERTED", color=TEXT, alpha=a * p,
            fontsize=16.5, fontweight="bold")
    ax.add_patch(FancyBboxPatch((ex + ew - 150, yy - 14), 124, 34, boxstyle="round,pad=0,rounding_size=17", fc=AMBER, ec="none", alpha=0.25 * a * p))
    ax.text(ex + ew - 88, yy + 3, "EXAMPLE", color=ink(AMBER), alpha=a * p, fontsize=14, fontweight="bold", ha="center", va="center")
    ax.plot([ex + 20, ex + ew - 20], [yy - 68, yy - 68], color=AXIS, lw=1.2, alpha=a * p)
    by = yy - 120
    ax.add_patch(Rectangle((ex + 26, by - 150), 6, 175, color="#c2761d", alpha=a * p, lw=0))
    lines = [("10y-3m yield curve INVERTED  —  -0.12pp (5-day avg)", True),
             ("The 10y-3m inversion preceded all 8 US recessions", False),
             ("since 1962, by 6-17 months (median 12).", False),
             ("False alarms: 1966-67 and 2022-24.", False)]
    for k, (ln, bold) in enumerate(lines):
        q = ease((u - 0.9 - 0.3 * k) / 0.35)
        ax.text(ex + 50, by - 44 * k, ln, color=TEXT if bold else MUTED, alpha=a * p * q, fontsize=17.5 if bold else 17,
                fontweight="bold" if bold else "normal")
    ax.text(x + 36, y - 40, "Example alert, for illustration. On a quiet day, no email is sent at all.",
            color=MUTED, alpha=a, fontsize=15)


PANELS = [panel_schedule, panel_pipeline, panel_code, panel_email]


# ------------------------------------------------------------------ frame
def frame(fig, ax, t):
    ax.clear()
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.axis("off")
    ax.add_patch(Rectangle((0, 0), W, H, color=PAGE, zorder=-10))

    ha = ease(t / 0.5) * (1 - ease((t - T_HOOK_OUT) / 0.4))
    if ha > 0:
        ax.text(W / 2, 760, "4 boxes.", color=TEXT, alpha=ha, fontsize=56, fontweight="bold", ha="center")
        ax.text(W / 2, 680, "Runs every morning.", color=TEXT, alpha=ha * ease((t - 0.5) / 0.4), fontsize=46, fontweight="bold", ha="center")
        ax.text(W / 2, 580, "Here's what's inside each one.", color=ink(PINK), alpha=ha * ease((t - 1.2) / 0.4), fontsize=30, ha="center")

    hd = ease((t - T_HEAD) / 0.6) * (1 - ease((t - T_CARD) / 0.5))
    if hd > 0:
        gx, gy = np.meshgrid(np.arange(60, W, 40), np.arange(880, 1080, 40))
        ax.scatter(gx.ravel(), gy.ravel(), s=3, color=GRID, alpha=hd, lw=0)
        ax.text(70, 1255, "N8N SERIES · DAY 2", color=ink(VIOLET), alpha=hd, fontsize=16, fontweight="bold", family=MONO)
        ax.text(70, 1188, "Anatomy of a real workflow", color=TEXT, alpha=hd, fontsize=38, fontweight="bold")
        ax.text(70, 1138, "My daily macro monitor in n8n, box by box.", color=MUTED, alpha=hd, fontsize=17)

    cur = step_at(t) if t < T_CARD else -1
    done = set(range(cur)) if cur >= 0 else set()
    canvas(ax, t, cur, done)

    for i, f in enumerate(PANELS):
        end = STEPS[i + 1] if i + 1 < len(STEPS) else T_CARD
        a = fade(t, STEPS[i], end)
        if a > 0:
            panel_frame(ax, i, a)
            f(ax, t - STEPS[i], a)
            ax.text(70, 175, nodes()[i][3], color=TEXT, alpha=a, fontsize=27, fontweight="bold")

    ea = ease((t - T_CARD - 0.3) / 0.6)
    if ea > 0:
        ax.text(W / 2, 800, "Python does the analysis.", color=TEXT, alpha=ea, fontsize=42, fontweight="bold", ha="center")
        a2 = ease((t - T_CARD - 0.9) / 0.6)
        ax.text(W / 2, 725, "n8n runs the show.", color=ink(PINK), alpha=a2, fontsize=50, fontweight="bold", ha="center")
        a3 = ease((t - T_CARD - 1.8) / 0.6)
        ax.text(W / 2, 600, "When · Do · Decide · Tell", color=MUTED, alpha=a3, fontsize=26, ha="center")
        a4 = ease((t - T_CARD - 2.6) / 0.6)
        ax.text(W / 2, 470, "Tomorrow: why it only emails", color=ink(VIOLET), alpha=a4, fontsize=24, fontweight="bold", ha="center")
        ax.text(W / 2, 432, "when something changes", color=ink(VIOLET), alpha=a4, fontsize=24, fontweight="bold", ha="center")

    if t > T_HEAD:
        ax.text(70, 70, "Anita Patience  ·  n8n series, day 2 of 7", color=MUTED, fontsize=14, alpha=ease((t - T_HEAD) / 0.6))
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
        for t in (1.8, 8.5, 14.5, 19.8, 25.5, 30.5):
            plt.imsave(OUT_DIR / f"day2_preview{sfx}_{t:04.1f}s.png", frame(fig, ax, t))
        print("wrote previews to", OUT_DIR)
        return 0
    plt.imsave(OUT_DIR / f"day2_cover{sfx}.png", frame(fig, ax, 19.8))
    import imageio_ffmpeg
    out = OUT_DIR / f"day2_workflow_anatomy{sfx}.mp4"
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
