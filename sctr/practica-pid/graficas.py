# graficas.py: figuras de la práctica a partir de los CSV de experimentos.sh
# Uso: python3 graficas.py [dir_datos] [dir_salida]
import csv, os, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

D = sys.argv[1] if len(sys.argv) > 1 else "datos"
O = sys.argv[2] if len(sys.argv) > 2 else "figs"
os.makedirs(O, exist_ok=True)
plt.rcParams.update({"font.family": ["Liberation Sans", "DejaVu Sans"], "font.size": 9})
DK, MD, OR, GN, GR, RD = "#1F4E79", "#2E75B6", "#C55A11", "#548235", "#7F7F7F", "#C00000"


def lee(n):
    r = list(csv.DictReader(open(os.path.join(D, n + ".csv"))))
    return {k: [float(x[k]) for x in r] for k in r[0]}


from matplotlib.ticker import FuncFormatter
COMA = FuncFormatter(lambda x, p: ("%g" % x).replace(".", ",").replace("-", "−"))


def estilo(ax, yl):
    ax.xaxis.set_major_formatter(COMA)
    if ax.get_yscale() == "linear": ax.yaxis.set_major_formatter(COMA)
    ax.set_ylabel(yl); ax.grid(color="#E0E0E0", lw=0.6); ax.spines[["top", "right"]].set_visible(False)


def guarda(f, n):
    f.tight_layout(); f.savefig(os.path.join(O, n + ".png"), dpi=220); plt.close(f)


# 1. Respuesta completa
a = lee("fifo")
f, (ax1, ax2) = plt.subplots(2, 1, figsize=(6.4, 4.0), sharex=True, gridspec_kw={"height_ratios": [3, 2]})
ax1.step(a["t"], a["ref"], where="post", color=GR, ls="--", lw=1.2, label="consigna r")
ax1.plot(a["t"], a["w"], color=MD, lw=1.6, label="velocidad ω")
ax1b = ax1.twinx(); ax1b.step(a["t"], a["carga"], where="post", color=OR, lw=1, alpha=0.8)
ax1b.set_ylim(0, 0.25); ax1b.yaxis.set_major_formatter(COMA); ax1b.set_ylabel("par de carga (N·m)", color=OR); ax1b.tick_params(axis="y", colors=OR)
ax1b.spines[["top"]].set_visible(False)
estilo(ax1, "ω (rad/s)"); ax1.legend(loc="center", bbox_to_anchor=(0.58, 0.5), fontsize=8, frameon=False)
for x, t in [(0.2, "escalón"), (1.5, "perturbación"), (2.5, "escalón")]:
    ax1.annotate(t, (x, 170), fontsize=7.5, color=DK, ha="left")
ax1.set_ylim(-5, 185)
ax2.step(a["t"], a["u"], where="post", color=DK, lw=1.3)
ax2.axhline(12, color=RD, lw=0.8, ls=":"); ax2.axhline(-12, color=RD, lw=0.8, ls=":")
estilo(ax2, "u (V)"); ax2.set_xlabel("tiempo (s)")
guarda(f, "pid_respuesta")

# 2. Anti-windup
a, b = lee("aw"), lee("sin_aw")
f, (ax1, ax2) = plt.subplots(1, 2, figsize=(6.6, 2.6))
for d, c, l in [(b, OR, "sin anti-windup"), (a, MD, "con anti-windup (Tt = Ti)")]:
    ax1.plot(d["t"], d["w"], color=c, lw=1.5, label=l)
    ax2.plot(d["t"], d["v"], color=c, lw=1.3, ls="--")
    ax2.step(d["t"], d["u"], where="post", color=c, lw=1.5)
ax1.axhline(150, color=GR, ls="--", lw=1)
ax1.set_xlim(0.1, 1.3); ax2.set_xlim(0.1, 1.3); ax2.set_ylim(-14, 50)
estilo(ax1, "ω (rad/s)"); estilo(ax2, "u (continua) y v (discontinua) (V)")
ax1.set_xlabel("tiempo (s)"); ax2.set_xlabel("tiempo (s)"); ax1.legend(fontsize=7.5, frameon=False, loc="lower right")
guarda(f, "pid_antiwindup")

# 3. Perturbación con distintas Kp
f, ax = plt.subplots(figsize=(6.0, 2.5))
for n, c, l in [("kp015", OR, "Kp = 0,15"), ("fifo", MD, "Kp = 0,3"), ("kp060", GN, "Kp = 0,6")]:
    d = lee(n); ax.plot(d["t"], d["w"], color=c, lw=1.5, label=l)
ax.axhline(150, color=GR, ls="--", lw=1); ax.set_xlim(1.4, 2.2); ax.set_ylim(144, 151.5)
estilo(ax, "ω (rad/s)"); ax.set_xlabel("tiempo (s)"); ax.legend(fontsize=8, frameon=False, loc="lower right")
ax.annotate("par de carga 0,05 N·m", (1.5, 150.3), (1.56, 151.0), fontsize=7.5, arrowprops=dict(arrowstyle="-|>", color=DK))
guarda(f, "pid_perturbacion")

# 4. Jitter del thread de control
f, ax = plt.subplots(figsize=(6.2, 2.6))
casos = [("aw", "OTHER\nsin carga"), ("fifo", "FIFO\nsin carga"), ("carga_other", "OTHER\ncon carga"), ("carga_fifo", "FIFO\ncon carga")]
datos = [lee(n)["lat_us"] for n, _ in casos]
bp = ax.boxplot(datos, whis=(0, 100), widths=0.5, patch_artist=True, medianprops=dict(color=DK))
for p, c in zip(bp["boxes"], [OR, MD, OR, MD]): p.set_facecolor(c); p.set_alpha(0.5)
ax.set_yscale("log"); estilo(ax, "latencia de activación (µs)")
ax.set_xticks(range(1, 5), [l for _, l in casos])
for i, d in enumerate(datos, 1): ax.text(i + 0.28, max(d), "%.0f µs" % max(d), fontsize=7.5, va="center")
guarda(f, "pid_jitter")
print("figuras en", O)
