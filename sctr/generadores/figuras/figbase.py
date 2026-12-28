import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Circle, Rectangle
import os, sys
import numpy as np

OUT = sys.argv[1] if len(sys.argv) > 1 else "figs"
os.makedirs(OUT, exist_ok=True)
plt.rcParams.update({"font.family": ["Liberation Sans", "DejaVu Sans"], "font.size": 10})

DK = "#1F4E79"; MD = "#2E75B6"; LT = "#DEEBF7"; LT2 = "#BDD7EE"; OR = "#C55A11"; GR = "#7F7F7F"; GN = "#548235"; RD = "#C00000"


def fig(w, h, k=1):
    """Lienzo de w x h (décimas de pulgada x 10). Con k > 1 la letra queda k veces mayor respecto al dibujo."""
    f, ax = plt.subplots(figsize=(w / k, h / k))
    ax.set_xlim(0, w * 10); ax.set_ylim(0, h * 10); ax.axis("off")
    return f, ax


def comprueba(f, name):
    """Avisa de textos que se pisan, que se salen de su caja o que cruza una línea o flecha."""
    f.canvas.draw(); R = f.canvas.get_renderer()
    from matplotlib.path import Path
    for ax in f.axes:
        ts = [(t, t.get_window_extent(R).shrunk(0.97, 0.80)) for t in ax.texts if t.get_text().strip()]
        ts = [(t, b) for t, b in ts if b.width > 0]
        n = lambda t: t.get_text().replace("\n", "/")
        for i, (t, b) in enumerate(ts):
            for u, c in ts[i + 1:]:
                if b.overlaps(c): print(f"  {name}: «{n(t)}» pisa «{n(u)}»")
            cx, cy = (b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2
            for p in ax.patches:
                if isinstance(p, FancyArrowPatch):
                    rutas = p._get_path_in_displaycoord()[0]
                    rutas = rutas if isinstance(rutas, (list, tuple)) else [rutas]
                    if any(r.intersects_bbox(b, filled=False) for r in rutas): print(f"  {name}: flecha sobre «{n(t)}»")
                    continue
                e = p.get_window_extent(R)
                if e.width > 3 and e.contains(cx, cy) and (b.x0 < e.x0 or b.x1 > e.x1 or b.y0 < e.y0 or b.y1 > e.y1):
                    print(f"  {name}: «{n(t)}» no cabe en su caja")
            for l in ax.lines:
                if len(l.get_xdata()) > 60 or t.get_bbox_patch(): continue
                q = l.get_transform().transform(np.column_stack([np.asarray(l.get_xdata(), float), np.asarray(l.get_ydata(), float)]))
                if len(q) > 1 and Path(q).intersects_bbox(b, filled=False): print(f"  {name}: línea sobre «{n(t)}»")


def save(f, name):
    # Los dibujos (ejes ocultos) no se recortan en el borde: la imagen crece hasta incluirlos enteros.
    for ax in f.axes:
        if not ax.axison:
            for a in ax.get_children(): a.set_clip_on(False)
    if os.environ.get("COMPRUEBA"): comprueba(f, name)
    f.savefig(os.path.join(OUT, name + ".png"), dpi=220, bbox_inches="tight", pad_inches=0.05)
    plt.close(f)


def box(ax, x, y, w, h, txt, fc=LT, ec=DK, fs=10, bold=False, tc="black", r=0.6, lw=1.2):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}", fc=fc, ec=ec, lw=lw))
    ax.text(x + w / 2, y + h / 2, txt, ha="center", va="center", fontsize=fs,
            fontweight="bold" if bold else "normal", color=tc, wrap=True)


def arr(ax, x1, y1, x2, y2, txt=None, c=DK, fs=9, off=(0, 1.2), style="-|>", ls="-", rad=0, lw=1.3):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle=style, mutation_scale=11, color=c, lw=lw, zorder=4, shrinkA=1, shrinkB=1,
                                 linestyle=ls, connectionstyle=f"arc3,rad={rad}"))
    if txt:
        ax.text((x1 + x2) / 2 + off[0], (y1 + y2) / 2 + off[1], txt, ha="center", va="center", fontsize=fs, color=c)



PAL = {"P1": MD, "P2": GN, "P3": DK, "P4": OR, "P5": "#7030A0", "τ1": MD, "τ2": GN, "τ3": DK, "A": MD, "B": GN, "C": DK, "H": RD, "M": OR, "L": GN}


def gantt(name, rows, ticks=None, title=None, w=6.3, rowh=0.40, xlabel=None, marks=None, deadlines=None, idle_label=None, xmax=None):
    """rows: lista de (etiqueta_fila, [(texto, ini, fin[, color])]). marks: [(x, fila, color)] flechas de activación."""
    n = len(rows)
    f, ax = plt.subplots(figsize=(w, 0.36 + rowh * n + (0.3 if title else 0) + (0.17 * (1 + xlabel.count("\n")) if xlabel else 0) + (0.12 if marks else 0)))
    for i, (lab, segs) in enumerate(rows):
        y = n - 1 - i
        for sg in segs:
            t, a, b = sg[:3]
            c = sg[3] if len(sg) > 3 else PAL.get(t, MD)
            if c == "idle":
                ax.barh(y, b - a, left=a, height=0.6, color="white", edgecolor=GR, ls="--")
            else:
                ax.barh(y, b - a, left=a, height=0.6, color=c, edgecolor="white")
                if t: ax.text((a + b) / 2, y, t, ha="center", va="center", color="white", fontsize=9)
    ax.set_yticks(range(n), [r[0] for r in rows][::-1], fontsize=9)
    xmax = xmax or max(sg[2] for _, segs in rows for sg in segs)
    if ticks is None: ticks = sorted({sg[1] for _, s in rows for sg in s} | {sg[2] for _, s in rows for sg in s})
    ax.set_xticks(ticks, [("%g" % t).replace(".", ",") for t in ticks]); ax.tick_params(axis="x", labelsize=8)
    ax.set_xlim(0, xmax * 1.01); ax.set_ylim(-0.55, n - 0.55 + (0.4 if marks else 0))
    ax.spines[["top", "right", "left"]].set_visible(False); ax.tick_params(axis="y", length=0)
    for (x, r, c) in (marks or []):
        y = n - 1 - r
        ax.annotate("", (x, y + 0.28), (x, y + 0.86), arrowprops=dict(arrowstyle="-|>", color=c, lw=1.3, shrinkA=0, shrinkB=0, mutation_scale=9), zorder=5)
    for (x, r, c) in (deadlines or []):
        y = n - 1 - r
        ax.plot([x, x], [y - 0.45, y + 0.45], color=c, lw=1.5, ls="--")
    if title: ax.set_title(title, fontsize=9.5, color=DK, loc="left")
    if xlabel: ax.set_xlabel(xlabel, fontsize=8.5)
    f.tight_layout(); save(f, name)
