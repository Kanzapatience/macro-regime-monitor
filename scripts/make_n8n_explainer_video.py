"""Day 1 LinkedIn video: "What is n8n?" in ~27 seconds (1080x1350, 30 fps, silent, captions on screen).

Scenes: hook -> a workflow builds itself node by node (trigger, action, logic, action) -> it runs twice
(no change: stops quietly; a signal switched on: one email) -> end card.

Usage:
    python scripts/make_n8n_explainer_video.py                 # -> content/media/day1_what_is_n8n.mp4
    python scripts/make_n8n_explainer_video.py --theme light   # -> ..._light.mp4
    python scripts/make_n8n_explainer_video.py --preview-only  # a few still frames only
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyBboxPatch, Polygon, Rectangle

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "content" / "media"
W, H, FPS = 1080, 1350, 30

import video_theme  # noqa: E402  (scripts/ is on sys.path when run as a script)

video_theme.apply("dark", globals())


def ink(c):
    return video_theme.ink(c, THEME)

plt.rcParams["font.family"] = ["Segoe UI", "Segoe UI Symbol", "DejaVu Sans"]

# node layout (pixel coords, y up)
NX, NW, NH = 360, 460, 124
def layout():
    global NODES, STOP, POS
    NODES = [  # key, kind label, title, subtitle, colour, centre
        ("trigger", "TRIGGER", "Every morning, 7:00", "decides WHEN it runs", TEAL, (NX, 935)),
        ("action", "ACTION", "Pull fresh data", "run a script, call an API", VIOLET, (NX, 740)),
        ("logic", "LOGIC", "Did anything change?", "decides IF it carries on", AMBER, (NX, 545)),
        ("email", "ACTION", "Email me", "only when it matters", PINK, (NX, 350)),
    ]
    STOP = ("stop", "", "Stop quietly", "nothing to report", GREY, (848, 545))
    POS = {k: c for k, *_, c in NODES + [STOP]}


layout()

# timeline (seconds)
T_HOOK_OUT, T_HEAD = 3.0, 3.3
T_NODE = {"trigger": 4.0, "action": 5.8, "logic": 7.6, "email": 9.4, "stop": 9.4}
T_WIRE = {("trigger", "action"): 5.2, ("action", "logic"): 7.0, ("logic", "email"): 8.8, ("logic", "stop"): 8.8}
RUN1, RUN2, T_CARD, END = 12.0, 16.8, 22.6, 28.0
SEG, GAP = 0.75, 0.25  # seconds per wire, pause on each node
CAPTIONS = [  # (start, end, line1, line2)
    (4.0, 5.8, "1 · A trigger decides when it runs", "a schedule, a new email, a form being sent"),
    (5.8, 7.6, "2 · Actions do the work", "pull data, run code, update a sheet, ask an AI"),
    (7.6, 9.4, "3 · Logic decides if it carries on", "only if a number crossed a limit, or changed"),
    (9.4, 12.0, "4 · Then it tells you", "and only when there is something to say"),
    (12.0, 16.8, "Tuesday: nothing changed", "the workflow stops quietly. No email."),
    (16.8, 22.6, "Wednesday: a warning signal switched on", "one email, straight to your inbox"),
]


def ease(x):
    x = np.clip(x, 0, 1)
    return 1 - (1 - x) ** 3


def pop(x):  # ease-out-back for node entrances
    x = np.clip(x, 0, 1)
    c = 1.70158
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


def wire_pts(a, b):
    (ax_, ay), (bx, by) = POS[a], POS[b]
    if ax_ == bx:  # vertical
        return np.array([[ax_, ay - NH / 2], [bx, by + NH / 2]])
    return np.array([[ax_ + NW / 2, ay], [bx - 160, by]])  # logic -> stop, to the right


def along(pts, f):
    return pts[0] + (pts[1] - pts[0]) * np.clip(f, 0, 1)


# ------------------------------------------------------------------ icons (drawn, so no emoji font needed)
def icon(ax, kind, x, y, col, a):
    kw = dict(color=col, alpha=a, lw=3, solid_capstyle="round")
    if kind == "trigger":  # clock
        ax.add_patch(Circle((x, y), 17, fill=False, ec=col, lw=3, alpha=a))
        ax.plot([x, x], [y, y + 11], **kw)
        ax.plot([x, x + 8], [y, y - 5], **kw)
    elif kind == "action":  # bar chart
        for i, h in enumerate([12, 22, 16]):
            ax.add_patch(Rectangle((x - 15 + i * 11, y - 13), 8, h + 4, color=col, alpha=a, lw=0))
    elif kind == "logic":  # diamond
        ax.add_patch(Polygon([[x, y + 18], [x + 18, y], [x, y - 18], [x - 18, y]], closed=True, fill=False, ec=col, lw=3, alpha=a))
    elif kind == "email":  # envelope
        ax.add_patch(Rectangle((x - 18, y - 12), 36, 24, fill=False, ec=col, lw=3, alpha=a))
        ax.plot([x - 18, x, x + 18], [y + 12, y - 2, y + 12], **kw)
    else:  # stop: circle with a bar
        ax.add_patch(Circle((x, y), 17, fill=False, ec=col, lw=3, alpha=a))
        ax.plot([x - 8, x + 8], [y, y], **kw)


def node(ax, spec, t, lit=0.0, done=False, dim=False):
    key, kind, title, sub, col, (cx, cy) = spec
    p = (t - T_NODE[key]) / 0.55
    if p <= 0:
        return
    s, a = 0.6 + 0.4 * pop(p), ease(p * 1.6)
    if dim:
        a *= 0.35
    w, h = (NW if key != "stop" else 330) * s, NH * s
    if lit > 0:  # executed glow
        ax.add_patch(FancyBboxPatch((cx - w / 2 - 10, cy - h / 2 - 10), w + 20, h + 20, boxstyle="round,pad=0,rounding_size=26",
                                    fc=col, ec="none", alpha=0.25 * lit * a))
    ax.add_patch(FancyBboxPatch((cx - w / 2, cy - h / 2), w, h, boxstyle="round,pad=0,rounding_size=18",
                                fc=SURF, ec=col, lw=2.5 + 2 * lit, alpha=a))
    ix = cx - w / 2 + 52 * s
    ax.add_patch(Circle((ix, cy), 34 * s, color=col, alpha=0.16 * a, lw=0))
    icon(ax, key if key in ("trigger", "logic", "email", "stop") else "action", ix, cy, col, a)
    tx = cx - w / 2 + 104 * s
    if kind:
        ax.text(tx, cy + 30 * s, kind, color=ink(col), alpha=a, fontsize=12 * s, fontweight="bold", va="center")
    ax.text(tx, cy + (2 if kind else 12) * s, title, color=TEXT, alpha=a, fontsize=21 * s, fontweight="bold", va="center")
    ax.text(tx, cy - 30 * s, sub, color=MUTED, alpha=a, fontsize=14 * s, va="center")
    if done:
        ax.add_patch(Circle((cx + w / 2 - 6, cy + h / 2 - 6), 17, color=ink(TEAL if key != "email" else PINK), lw=0))
        ax.text(cx + w / 2 - 6, cy + h / 2 - 7, "✓", color=ON_ACCENT, fontsize=15, fontweight="bold", ha="center", va="center")


def wire(ax, a, b, t, col=MUTED, hot=0.0, label=None):
    p = ease((t - T_WIRE[(a, b)]) / 0.6)
    if p <= 0:
        return
    pts = wire_pts(a, b)
    end = along(pts, p)
    ax.plot([pts[0][0], end[0]], [pts[0][1], end[1]], color=col, lw=3 + 2 * hot, alpha=0.55 + 0.45 * hot, solid_capstyle="round")
    if p >= 1:
        ax.add_patch(Circle(pts[1], 7, color=col, alpha=0.8))
        if label:
            m = along(pts, 0.5)
            off = (22, 0) if pts[0][0] == pts[1][0] else (0, 22)
            ax.text(m[0] + off[0], m[1] + off[1], label, color=ink(col), fontsize=15, fontweight="bold",
                    ha="left" if off[0] else "center", va="center")


def run_state(t, start, branch):
    """Where the 'data' dot is during a run: path trigger->action->logic->(email|stop)."""
    path = [("trigger", "action"), ("action", "logic"), ("logic", branch)]
    u = t - start - 0.6
    lit, done, token = {}, set(), None
    if u < 0:
        lit["trigger"] = ease((t - start) / 0.4)
        return lit, done, token
    done.add("trigger")
    for i, (a, b) in enumerate(path):
        k = u - i * (SEG + GAP)
        if 0 <= k < SEG:
            token = along(wire_pts(a, b), ease(k / SEG))
            return lit, done, token
        if k >= SEG:
            done.add(b)
            lit[b] = max(0.0, 1 - (k - SEG) / 1.2)
    return lit, done, token


def frame(fig, ax, t):
    ax.clear()
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.axis("off")
    ax.add_patch(Rectangle((0, 0), W, H, color=PAGE, zorder=-10))
    # dotted canvas (like the n8n editor), fades in with the header
    ca = ease((t - T_HEAD) / 0.8) * (1 - ease((t - T_CARD) / 0.6))
    if ca > 0:
        gx, gy = np.meshgrid(np.arange(60, W, 40), np.arange(300, 1040, 40))
        ax.scatter(gx.ravel(), gy.ravel(), s=3, color=GRID, alpha=ca, lw=0)

    # hook
    ha = ease(t / 0.5) * (1 - ease((t - T_HOOK_OUT) / 0.4))
    if ha > 0:
        ax.text(W / 2, 760, "Everyone's posting", color=TEXT, alpha=ha, fontsize=46, fontweight="bold", ha="center")
        ax.text(W / 2, 690, "about n8n.", color=TEXT, alpha=ha, fontsize=46, fontweight="bold", ha="center")
        a2 = ha * ease((t - 1.3) / 0.5)
        ax.text(W / 2, 580, "But what actually is it?", color=ink(PINK), alpha=a2, fontsize=32, ha="center")

    # header
    hd = ease((t - T_HEAD) / 0.6) * (1 - ease((t - T_CARD) / 0.6))
    if hd > 0:
        ax.text(70, 1250, "N8N IN 30 SECONDS", color=ink(VIOLET), alpha=hd, fontsize=16, fontweight="bold", family=["Consolas", "DejaVu Sans Mono"])
        ax.text(70, 1180, "A flowchart that runs itself", color=TEXT, alpha=hd, fontsize=38, fontweight="bold")
        ax.text(70, 1128, "Every workflow is built from boxes called nodes.", color=MUTED, alpha=hd, fontsize=17)

    # runs
    lit, done, token, branch, run_label = {}, set(), None, None, None
    if RUN1 <= t < RUN2:
        lit, done, token = run_state(t, RUN1, "stop")
        branch, run_label = "stop", "Tue 07:00"
    elif RUN2 <= t < T_CARD:
        lit, done, token = run_state(t, RUN2, "email")
        branch, run_label = "email", "Wed 07:00"
    if run_label and hd > 0:
        ax.text(W - 70, 1250, f"▶ running · {run_label}", color=ink(TEAL), alpha=hd, fontsize=16, fontweight="bold", ha="right")

    if hd > 0:
        for (a, b) in T_WIRE:
            hot = 1.0 if branch and (b in done or (token is not None and (a, b) == current_wire(t))) and (b != "email" or branch == "email") and (b != "stop" or branch == "stop") else 0.0
            col = (TEAL if b != "email" else PINK) if hot else MUTED
            label = {"email": "Yes", "stop": "No"}.get(b) if a == "logic" else None
            wire(ax, a, b, t, col=col, hot=hot, label=label)
        for spec in NODES + [STOP]:
            k = spec[0]
            dim = branch is not None and ((k == "email" and branch == "stop") or (k == "stop" and branch == "email"))
            node(ax, spec, t, lit=lit.get(k, 0.0), done=k in done, dim=dim)
        if token is not None:
            ax.add_patch(Circle(token, 22, color=TEAL if branch == "stop" else PINK, alpha=0.25))
            ax.add_patch(Circle(token, 11, color=TEXT))
        if branch == "email" and "email" in done:
            sa = ease((t - (RUN2 + 0.6 + 2 * (SEG + GAP) + SEG)) / 0.4)
            ax.text(NX + NW / 2 + 30, POS["email"][1], "1 email sent", color=ink(PINK), alpha=sa, fontsize=20, fontweight="bold", va="center")
        if branch == "stop" and "stop" in done:
            ax.text(POS["stop"][0], POS["stop"][1] - 100, "0 emails", color=MUTED, fontsize=20, fontweight="bold", ha="center")

    # captions
    for s, e, l1, l2 in CAPTIONS:
        if s <= t < e:
            a = ease((t - s) / 0.35) * (1 - ease((t - (e - 0.3)) / 0.3))
            ax.text(70, 225, l1, color=TEXT, alpha=a, fontsize=27, fontweight="bold")
            ax.text(70, 178, l2, color=MUTED, alpha=a, fontsize=19)

    # end card
    ea = ease((t - T_CARD - 0.4) / 0.7)
    if ea > 0:
        ax.text(W / 2, 830, "Trigger → Actions → Logic", color=TEXT, alpha=ea, fontsize=40, fontweight="bold", ha="center")
        a2 = ease((t - T_CARD - 1.1) / 0.6)
        ax.text(W / 2, 745, "That's n8n.", color=ink(PINK), alpha=a2, fontsize=52, fontweight="bold", ha="center")
        a3 = ease((t - T_CARD - 2.0) / 0.6)
        ax.text(W / 2, 620, "Free to run on your own computer.", color=MUTED, alpha=a3, fontsize=22, ha="center")
        ax.text(W / 2, 580, "Your data stays with you.", color=MUTED, alpha=a3, fontsize=22, ha="center")
        a4 = ease((t - T_CARD - 2.8) / 0.6)
        ax.text(W / 2, 450, "Tomorrow: a real workflow, box by box", color=ink(VIOLET), alpha=a4, fontsize=24, fontweight="bold", ha="center")

    if t > T_HEAD:
        ax.text(70, 70, "Anita Patience  ·  n8n series, day 1 of 7", color=MUTED, fontsize=14, alpha=ease((t - T_HEAD) / 0.6))
    fig.canvas.draw()
    return np.asarray(fig.canvas.buffer_rgba())[:, :, :3].copy()


def current_wire(t):
    for start, branch in ((RUN1, "stop"), (RUN2, "email")):
        u = t - start - 0.6
        for i, w in enumerate([("trigger", "action"), ("action", "logic"), ("logic", branch)]):
            k = u - i * (SEG + GAP)
            if 0 <= k < SEG:
                return w
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview-only", action="store_true")
    ap.add_argument("--theme", choices=["dark", "light"], default="dark")
    args = ap.parse_args()
    video_theme.apply(args.theme, globals())
    layout()
    sfx = "" if args.theme == "dark" else "_light"
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor=PAGE)
    ax = fig.add_axes([0, 0, 1, 1])
    if args.preview_only:
        for t in (15.9, 21.5):
            plt.imsave(OUT_DIR / f"day1_preview{sfx}_{t:04.1f}s.png", frame(fig, ax, t))
        print("wrote previews to", OUT_DIR)
        return 0
    plt.imsave(OUT_DIR / f"day1_cover{sfx}.png", frame(fig, ax, 21.5))
    import imageio_ffmpeg
    out = OUT_DIR / f"day1_what_is_n8n{sfx}.mp4"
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
