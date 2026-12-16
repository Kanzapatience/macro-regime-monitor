"""Day 4 LinkedIn video: an AI-written weekly brief for $0 extra (1080x1350, 30 fps, silent, ~33s).

Numbers come from the latest reports/weekly/*_facts.json, and the workflow node names from the weekly
n8n workflow. The brief shown at the end is an illustration written from those facts (labelled as such).

Usage:
    python scripts/make_ai_brief_video.py [--theme dark|light] [--preview-only]
"""
import argparse
import json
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


# ------------------------------------------------------------------ facts
def load_facts():
    f = sorted((ROOT / "reports" / "weekly").glob("*_facts.json"))[-1]
    return json.loads(f.read_text(encoding="utf-8"))


def fnum(s):
    return float(str(s).replace("pp", "").replace("%", "").replace(",", "").replace("+", ""))


def content(F):
    m = {r["metric"]: r for r in F["markets"]}
    sp, vix, spx, hy = m["10y-3m spread"], m["VIX"], m["S&P 500"], m["High-yield OAS"]
    reg, rm = F["regime"], F["recession_model"]
    p, p0 = rm["p_recession_12m_ahead"], rm["p_3_months_earlier"]
    table = [("10y-3m spread", sp["level"], sp["change_1w"]),
             ("VIX", vix["level"], vix["change_1w"]),
             ("S&P 500", spx["level"], spx["change_1w"]),
             ("High-yield spread", hy["level"], hy["change_1w"]),
             ("Regime (HMM)", reg["hmm_out_of_sample"], f"{reg['weeks_in_current_state']} wks"),
             ("Recession prob., 12m", f"{p:.0%}", f"{p0:.0%} 3m ago")]
    gap = 30 - fnum(vix["level"])
    brief = [
        ("Rates and curve", f"The 10y-3m spread narrowed {abs(fnum(sp['change_1w'])):.2f} to {sp['level']}. Still positive: no inversion."),
        ("Credit and volatility", f"VIX jumped {fnum(vix['change_1w']):.1f} to {vix['level']}; high-yield spreads widened {fnum(hy['change_1w']):.2f}."),
        ("Regime and recession risk", f"Still '{reg['hmm_out_of_sample']}'. Recession probability {p:.0%}, up from {p0:.0%}."),
        ("What to watch", f"VIX is {gap:.1f} points below its 30 alert. No alerts fired this week."),
    ]
    return table, brief, F["week_ending"]


# ------------------------------------------------------------------ timeline + layout
T_HOOK_OUT, T_HEAD = 2.7, 3.0
S1, S2, S3, S4 = 3.6, 8.8, 15.0, 23.4
T_CARD, END = 28.2, 33.4
NODE_X, NODE_Y, NS = [165, 415, 665, 915], 990, 100
NAMES = [("Saturday\n09:00 ET", "clock"), ("Run weekly\npipeline", "term"), ("Parse\nJSON", "code"), ("Email facts\nand prompt", "mail")]
PANEL = (70, 260, 940, 600)


def ease(x):
    x = np.clip(x, 0, 1)
    return 1 - (1 - x) ** 3


def fade(t, s, e, d=0.4):
    return ease((t - s) / d) * (1 - ease((t - (e - d)) / d))


def icon(ax, kind, x, y, col, a):
    kw = dict(color=col, alpha=a, lw=3.2, solid_capstyle="round")
    if kind == "clock":
        ax.add_patch(Circle((x, y), 20, fill=False, ec=col, lw=3.2, alpha=a))
        ax.plot([x, x], [y, y + 12], **kw)
        ax.plot([x, x + 9], [y, y - 6], **kw)
    elif kind == "mail":
        ax.add_patch(Rectangle((x - 22, y - 15), 44, 30, fill=False, ec=col, lw=3.2, alpha=a))
        ax.plot([x - 22, x, x + 22], [y + 15, y - 3, y + 15], **kw)
    else:
        ax.text(x, y - 2, ">_" if kind == "term" else "{ }", color=col, alpha=a, fontsize=23, fontweight="bold", family=MONO, ha="center", va="center")


def workflow(ax, t, a):
    cols = [TEAL, VIOLET, AMBER, PINK]
    run = (t - S1 - 0.4) / 0.9  # node index reached by the data dot
    for i, ((name, ic), col) in enumerate(zip(NAMES, cols)):
        x = NODE_X[i]
        if i < 3:
            hot = run > i + 1
            x0, x1 = x + NS / 2, NODE_X[i + 1] - NS / 2
            ax.plot([x0, x1], [NODE_Y] * 2, color=ink(TEAL) if hot else MUTED, lw=3 if hot else 2, alpha=a)
            ax.add_patch(Polygon([[x1, NODE_Y], [x1 - 11, NODE_Y + 6], [x1 - 11, NODE_Y - 6]], color=ink(TEAL) if hot else MUTED, alpha=a))
            if i < run < i + 1:
                f = ease(run - i)
                ax.add_patch(Circle((x0 + (x1 - x0) * f, NODE_Y), 10, color=TEXT, alpha=a))
        lit = run >= i
        ax.add_patch(FancyBboxPatch((x - NS / 2, NODE_Y - NS / 2), NS, NS, boxstyle="round,pad=0,rounding_size=16",
                                    fc=SURF, ec=col, lw=3.5 if lit else 2, alpha=a))
        icon(ax, ic, x, NODE_Y, col, a)
        ax.text(x, NODE_Y - NS / 2 - 14, name, color=TEXT if lit else MUTED, alpha=a, fontsize=14, ha="center", va="top", linespacing=1.15)
        if run >= i + 0.6:
            ax.add_patch(Circle((x + NS / 2 - 4, NODE_Y + NS / 2 - 4), 14, color=ink(TEAL), alpha=a, lw=0))
            ax.text(x + NS / 2 - 4, NODE_Y + NS / 2 - 5, "✓", color=ON_ACCENT, alpha=a, fontsize=12, ha="center", va="center")


def box(ax, x, y, w, h, a, fc=None, ec=None, r=18, lw=1.5):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}", fc=fc or SURF, ec=ec or AXIS, lw=lw, alpha=a))


def scene_facts(ax, u, a, table, week):
    x, y, w, h = PANEL
    box(ax, x, y + 120, w, 470, a)
    ax.text(x + 30, y + 545, f"THE WEEK'S FACTS  ·  week ending {week}", color=ink(VIOLET), fontsize=15, fontweight="bold", family=MONO, alpha=a)
    for k, (lab, lev, chg) in enumerate(table):
        p = ease((u - 1.2 - 0.32 * k) / 0.35)
        ry = y + 480 - 62 * k
        ax.plot([x + 30, x + w - 30], [ry - 30, ry - 30], color=GRID, lw=1, alpha=a * p)
        ax.text(x + 30, ry, lab, color=MUTED, fontsize=19, va="center", alpha=a * p)
        ax.text(x + 600, ry, lev, color=TEXT, fontsize=21, fontweight="bold", va="center", ha="right", alpha=a * p)
        ax.text(x + w - 30, ry, chg, color=MUTED, fontsize=18, va="center", ha="right", alpha=a * p)


PROMPT = [
    ("Please draft my weekly macro monitor email.", "t"),
    ("", "t"),
    ("Rules:", "h"),
    ("- Use only numbers that appear in the facts.", "r"),
    ("- Plain language, 250-400 words, short sections.", "r"),
    ("- Don't overstate: an inversion is a warning,", "r"),
    ("  not a timing signal.", "r"),
    ("- If an alert fired this week, lead with it.", "r"),
    ("", "t"),
    ('Facts: { "week_ending": "...", "markets": [...] }', "c"),
]


def scene_email(ax, u, a, week):
    x, y, w, h = PANEL
    p = ease((u - 0.2) / 0.5)
    lift = 30 * (1 - p)
    card = "#ffffff" if THEME == "light" else "#251c3d"
    box(ax, x, y + 20 - lift, w, 580, a * p, fc=card)
    ax.text(x + 30, y + 555 - lift, "From:  Macro monitor (n8n)", color=MUTED, fontsize=16, alpha=a * p)
    ax.text(x + 30, y + 518 - lift, f"Subject:  [Macro monitor] Weekly facts + Claude prompt, {week}", color=TEXT,
            fontsize=16, fontweight="bold", alpha=a * p)
    ax.text(x + 30, y + 470 - lift, "✓ facts table (as above)", color=ink(TEAL), fontsize=16, fontweight="bold", alpha=a * p)
    px_, py_, pw, ph = x + 30, y + 50 - lift, w - 60, 395
    box(ax, px_, py_, pw, ph, a * p, fc="#0d0918", ec="none", r=12)
    ax.text(px_ + 22, py_ + ph - 30, "PROMPT FOR CLAUDE  (ready to paste)", color="#c9b8f7", fontsize=14, fontweight="bold", family=MONO, alpha=a * p)
    for k, (ln, kind) in enumerate(PROMPT):
        q = ease((u - 0.9 - 0.22 * k) / 0.25)
        col = {"t": "#f3ecff", "h": "#f5b041", "r": "#f3ecff", "c": "#8f86a8"}[kind]
        ax.text(px_ + 22, py_ + ph - 72 - 32 * k, ln, color=col, fontsize=16, family=MONO, alpha=a * p * q,
                fontweight="bold" if kind == "h" else "normal")
    cp = ease((u - 4.0) / 0.4)
    if cp > 0:
        bx, by = px_ + pw - 150, py_ + ph - 46
        box(ax, bx, by, 130, 34, a * cp, fc=PINK if THEME == "dark" else ink(PINK), ec="none", r=17)
        ax.text(bx + 65, by + 17, "Copy", color="#ffffff", fontsize=15, fontweight="bold", ha="center", va="center", alpha=a * cp)


def scene_chat(ax, u, a, brief):
    x, y, w, h = PANEL
    box(ax, x, y - 40, w, 640, a)
    ax.text(x + 30, y + 565, "Claude", color=TEXT, fontsize=18, fontweight="bold", alpha=a)
    ax.text(x + w - 30, y + 565, "chat", color=MUTED, fontsize=15, ha="right", alpha=a)
    ax.plot([x + 20, x + w - 20], [y + 545, y + 545], color=AXIS, lw=1, alpha=a)
    # pasted prompt (user bubble)
    p = ease((u - 0.2) / 0.4)
    bx, bw = x + w - 30 - 560, 560
    box(ax, bx, y + 455, bw, 70, a * p, fc=VIOLET, ec="none", r=16)
    ax.text(bx + 20, y + 500, "Please draft my weekly macro monitor email.", color="#ffffff", fontsize=15, alpha=a * p, fontweight="bold")
    ax.text(bx + 20, y + 474, "Rules: …   Facts: { … }", color="#ffffff", fontsize=14, alpha=a * p * 0.85)
    # reply, typed section by section
    ry = y + 410
    for k, (head, body) in enumerate(brief):
        s = 1.0 + 1.4 * k
        hp = ease((u - s) / 0.3)
        n = int(len(body) * np.clip((u - s - 0.2) / 1.0, 0, 1))
        ax.text(x + 40, ry - 92 * k, head, color=TEXT, fontsize=18, fontweight="bold", alpha=a * hp)
        ax.text(x + 40, ry - 92 * k - 34, body[:n], color=MUTED, fontsize=16, alpha=a * hp)
    ax.text(x + 30, y - 22, "Illustrative brief, written from this week's real facts (shortened).", color=MUTED, fontsize=14, alpha=a * 0.9)


def scene_why(ax, u, a):
    x, y, w, h = PANEL
    ax.text(x, y + 560, "The rules travel with the facts", color=TEXT, fontsize=30, fontweight="bold", alpha=a)
    rules = ["Only the numbers provided", "Plain language, 250-400 words", "Don't overstate", "Lead with any alert"]
    for k, r in enumerate(rules):
        p = ease((u - 0.3 - 0.3 * k) / 0.35)
        cx, cy = x + (k % 2) * 475, y + 450 - (k // 2) * 80
        box(ax, cx, cy, 455, 62, a * p, fc=SURF, ec=VIOLET, r=31, lw=2)
        ax.text(cx + 28, cy + 31, "✓  " + r, color=TEXT, fontsize=18, fontweight="bold", va="center", alpha=a * p)
    for k, (title, sub, col) in enumerate([("Copy-paste (what I do)", "$0 extra on Claude Pro · 30 seconds", PINK),
                                           ("Fully automatic", "one switch: the Claude API · small cost per run", TEAL)]):
        p = ease((u - 1.8 - 0.5 * k) / 0.4)
        cy = y + 170 - 120 * k
        box(ax, x, cy, w, 100, a * p, ec=col, lw=2.5, r=20)
        ax.text(x + 30, cy + 64, title, color=ink(col), fontsize=21, fontweight="bold", alpha=a * p)
        ax.text(x + 30, cy + 28, sub, color=MUTED, fontsize=17, alpha=a * p)


# ------------------------------------------------------------------ frame
def frame(fig, ax, t, table, brief, week):
    ax.clear()
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.axis("off")
    ax.add_patch(Rectangle((0, 0), W, H, color=PAGE, zorder=-10))

    ha = ease(t / 0.5) * (1 - ease((t - T_HOOK_OUT) / 0.4))
    if ha > 0:
        ax.text(W / 2, 770, "Every Saturday I get a market", color=TEXT, alpha=ha, fontsize=42, fontweight="bold", ha="center")
        ax.text(W / 2, 705, "brief written by AI.", color=TEXT, alpha=ha, fontsize=42, fontweight="bold", ha="center")
        ax.text(W / 2, 595, "It costs me $0 extra.", color=ink(PINK), alpha=ha * ease((t - 1.1) / 0.4), fontsize=36, fontweight="bold", ha="center")

    hd = ease((t - T_HEAD) / 0.6) * (1 - ease((t - T_CARD) / 0.5))
    if hd > 0:
        ax.text(70, 1255, "N8N SERIES · DAY 4", color=ink(VIOLET), alpha=hd, fontsize=16, fontweight="bold", family=MONO)
        ax.text(70, 1188, "An AI market brief for $0", color=TEXT, alpha=hd, fontsize=38, fontweight="bold")
        ax.text(70, 1138, "n8n does the data work. Claude does the writing.", color=MUTED, alpha=hd, fontsize=17)

    wa = fade(t, S1, S3)
    if wa > 0:
        workflow(ax, t, wa)
    for s, e, cap, fn in [(S1, S2, "1 · Saturday 09:00: n8n runs the weekly analysis", lambda u, a: scene_facts(ax, u, a, table, week)),
                          (S2, S3, "2 · It emails me the facts + a ready-made prompt", lambda u, a: scene_email(ax, u, a, week)),
                          (S3, S4, "3 · I paste the prompt into Claude", lambda u, a: scene_chat(ax, u, a, brief)),
                          (S4, T_CARD, "Good facts + clear rules = a brief you can trust", lambda u, a: scene_why(ax, u, a))]:
        a = fade(t, s, e)
        if a > 0:
            fn(t - s, a)
            ax.text(70, 160, cap, color=TEXT, alpha=a, fontsize=26, fontweight="bold")

    ea = ease((t - T_CARD - 0.3) / 0.6)
    if ea > 0:
        ax.text(W / 2, 800, "Automate the boring 95%.", color=TEXT, alpha=ea, fontsize=46, fontweight="bold", ha="center")
        ax.text(W / 2, 725, "Keep the cheap 5% manual.", color=ink(PINK), alpha=ease((t - T_CARD - 0.9) / 0.6), fontsize=46, fontweight="bold", ha="center")
        a3 = ease((t - T_CARD - 1.8) / 0.6)
        ax.text(W / 2, 610, "Until it's worth paying for.", color=MUTED, alpha=a3, fontsize=26, ha="center")
        a4 = ease((t - T_CARD - 2.6) / 0.6)
        ax.text(W / 2, 470, "Tomorrow: what the monitor actually found", color=ink(VIOLET), alpha=a4, fontsize=24, fontweight="bold", ha="center")

    if t > T_HEAD:
        ax.text(70, 62, "Anita Patience  ·  n8n series, day 4 of 7", color=MUTED, fontsize=14, alpha=ease((t - T_HEAD) / 0.6))
    fig.canvas.draw()
    return np.asarray(fig.canvas.buffer_rgba())[:, :, :3].copy()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview-only", action="store_true")
    ap.add_argument("--theme", choices=["dark", "light"], default="dark")
    args = ap.parse_args()
    video_theme.apply(args.theme, globals())
    sfx = "" if args.theme == "dark" else "_light"
    table, brief, week = content(load_facts())
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor=PAGE)
    ax = fig.add_axes([0, 0, 1, 1])
    fr = lambda t: frame(fig, ax, t, table, brief, week)  # noqa: E731
    if args.preview_only:
        for t in (7.5, 13.8, 21.5, 27.0):
            plt.imsave(OUT_DIR / f"day4_preview{sfx}_{t:04.1f}s.png", fr(t))
        print("wrote previews to", OUT_DIR)
        return 0
    plt.imsave(OUT_DIR / f"day4_cover{sfx}.png", fr(21.5))
    import imageio_ffmpeg
    out = OUT_DIR / f"day4_ai_brief{sfx}.mp4"
    wr = imageio_ffmpeg.write_frames(str(out), (W, H), fps=FPS, codec="libx264", macro_block_size=2,
                                     output_params=["-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart"])
    wr.send(None)
    n = int(END * FPS)
    for k in range(n):
        wr.send(fr(k / FPS))
        if k % 150 == 0:
            print(f"  frame {k}/{n}", flush=True)
    wr.close()
    print(f"wrote {out} ({END:.1f}s, {out.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
