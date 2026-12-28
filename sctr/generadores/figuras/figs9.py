from figbase import *
import numpy as np

# reloj ideal vs real (escalera)
f, ax = plt.subplots(figsize=(4.6, 2.7))
t = np.linspace(0, 10, 200)
ax.plot([0, 10], [0, 10], color=GR, ls="--", lw=1.2, label="reloj ideal")
xs = np.arange(0, 10.01, 1.0)
for i in range(len(xs) - 1):
    ax.plot([xs[i], xs[i + 1]], [xs[i], xs[i]], color=MD, lw=2)
    ax.plot([xs[i + 1], xs[i + 1]], [xs[i], xs[i + 1]], color=MD, lw=0.8, ls=":")
ax.plot([], [], color=MD, lw=2, label="reloj real")
ax.plot(t, t * 1.12, color=OR, lw=1.2, label="reloj que adelanta (deriva)")
ax.annotate("", (4, 4.05), (4, 2.95), arrowprops=dict(arrowstyle="<|-|>", color=DK, shrinkA=0, shrinkB=0, mutation_scale=8)); ax.text(4.2, 3.25, "∇", color=DK, fontsize=10)
ax.annotate("", (5.95, 5.6), (7.05, 5.6), arrowprops=dict(arrowstyle="<|-|>", color=GN, shrinkA=0, shrinkB=0, mutation_scale=8)); ax.text(6.35, 4.75, "Δ", color=GN, fontsize=10)
ax.set_xlabel("tiempo real t", fontsize=9); ax.set_ylabel("tiempo de reloj c", fontsize=9)
ax.set_xticks([]); ax.set_yticks([]); ax.spines[["top", "right"]].set_visible(False)
ax.set_xlim(0, 10); ax.set_ylim(0, 11); ax.legend(fontsize=7.5, frameon=False, loc="upper left")
f.tight_layout(); save(f, "t9_reloj")

# 2038
f, ax = fig(6.3, 1.3)
ax.plot([3, 62], [6, 6], color="black", lw=1.2)
for x, a, c in [(8, "1970 · época POSIX", MD), (45, "19-1-2038 · desborde de time_t de 32 bits", RD)]:
    ax.plot([x, x], [4.5, 7.5], color=c, lw=2); ax.text(x, 9, a, ha="center", fontsize=8.5, color=c, fontweight="bold")
arr(ax, 8, 3, 45, 3, style="<|-|>", c=DK); ax.text(26.5, 0.5, "2³¹ − 1 s ≈ 68 años", ha="center", fontsize=8.5, color=DK)
save(f, "t9_2038")

# sincronización
f, ax = fig(6.3, 2.2)
ax.text(15, 20.5, "Centralizada (maestro-esclavo)", ha="center", fontsize=9, fontweight="bold", color=DK)
box(ax, 10, 12, 10, 4.5, "maestro", fc=MD, tc="white", fs=8.5)
for i, x in enumerate([2, 12, 22]):
    box(ax, x, 2, 7, 4, f"N{i + 1}", fc=LT2, fs=8.5); arr(ax, 15, 12, x + 3.5, 6)
ax.text(48, 20.5, "Distribuida", ha="center", fontsize=9, fontweight="bold", color=DK)
pos = [(40, 12), (56, 12), (40, 2), (56, 2)]
for i, (x, y) in enumerate(pos):
    box(ax, x - 3.5, y, 7, 4, f"N{i + 1}", fc=LT2, fs=8.5)
for a in range(4):
    for b in range(a + 1, 4):
        (x1, y1), (x2, y2) = pos[a], pos[b]
        ax.plot([x1, x2], [y1 + 2, y2 + 2], color=GR, lw=0.8, zorder=0)
ax.text(48, -1.2, "cada nodo calcula media o mediana sin extremos", ha="center", fontsize=8, color=GR)
save(f, "t9_sincro")

# J C R
f, ax = fig(6.3, 2.1)
ax.plot([2, 60], [6, 6], color="black", lw=1); ax.text(61, 6, "t", fontsize=9, va="center")
arr(ax, 5, 14, 5, 6.3, c=OR); ax.text(5, 15, "activación", ha="center", fontsize=8.5, color=OR)
ax.add_patch(Rectangle((13, 6), 12, 4, fc=MD)); ax.text(19, 8, "C₁", ha="center", va="center", color="white")
ax.add_patch(Rectangle((25, 6), 10, 4, fc="#D9D9D9")); ax.text(30, 8, "otras", ha="center", va="center", fontsize=8)
ax.add_patch(Rectangle((35, 6), 9, 4, fc=MD)); ax.text(39.5, 8, "C₂", ha="center", va="center", color="white")
ax.plot([44, 44], [5, 12], color=GN, lw=1.5); ax.text(44, 13, "fin", ha="center", fontsize=8.5, color=GN)
arr(ax, 5, 3.5, 13, 3.5, style="<|-|>", c=DK); ax.text(9, 1.3, "J", ha="center", fontsize=9.5, color=DK)
arr(ax, 5, 18.5, 44, 18.5, style="<|-|>", c=GN); ax.text(24.5, 19.3, "R", ha="center", fontsize=9.5, color=GN)
ax.plot([52, 52], [4, 12], color=RD, ls="--", lw=1.3); ax.text(52, 13, "plazo D", ha="center", fontsize=8.5, color=RD)
ax.text(48, 1.2, "C = C₁ + C₂ · R ≥ J + C", ha="center", fontsize=8.5, color=DK)
save(f, "t9_jcr")

# patrones de activación
f, axs = plt.subplots(3, 1, figsize=(6.3, 1.9), sharex=True)
pats = [("Periódica (cada T)", np.arange(0, 100, 20)), ("Aperiódica (sin patrón)", [3, 8, 10, 47, 52, 90]), ("Esporádica (separación ≥ s)", [3, 25, 41, 70, 88])]
for ax, (t, xs) in zip(axs, pats):
    ax.set_xlim(-2, 100); ax.set_ylim(0, 1.3); ax.set_yticks([]); ax.spines[["top", "right", "left"]].set_visible(False)
    for x in xs: ax.annotate("", (x, 0), (x, 1.0), arrowprops=dict(arrowstyle="-|>", color=OR, shrinkA=0, shrinkB=0))
    ax.text(101, 0.4, t, fontsize=8.5, color=DK)
axs[-1].set_xticks([])
f.tight_layout(); save(f, "t9_activacion")
print("ok")
