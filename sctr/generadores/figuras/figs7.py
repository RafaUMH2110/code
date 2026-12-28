from figbase import *

# cooperantes
f, ax = fig(6.5, 2.2)
ax.text(15, 20.5, "Memoria compartida", ha="center", fontsize=9.5, fontweight="bold", color=DK)
box(ax, -1, 7, 8, 5, "P1", fc=LT2, fs=9); box(ax, 23, 7, 8, 5, "P2", fc=LT2, fs=9)
box(ax, 10.5, 13, 9, 5, "datos", fc="#FBE5D6", ec=OR, fs=9)
arr(ax, 5, 12, 10.5, 15.5, style="<|-|>"); arr(ax, 25, 12, 19.5, 15.5, style="<|-|>")
ax.text(15, 2.5, "ambos leen y escriben la misma zona:\nrápido, pero hay que sincronizar", ha="center", fontsize=8, color=GR)
ax.text(50, 20.5, "Paso de mensajes", ha="center", fontsize=9.5, fontweight="bold", color=DK)
box(ax, 35, 10, 8, 5, "P1", fc=LT2, fs=9); box(ax, 58, 10, 8, 5, "P2", fc=LT2, fs=9)
box(ax, 46.2, 10, 8.6, 5, "SO\n(canal)", fc=MD, tc="white", fs=8.5)
arr(ax, 43, 12.5, 46.2, 12.5); arr(ax, 54.8, 12.5, 58, 12.5)
ax.text(50, 2.5, "send → canal → receive:\nel canal sincroniza; cuesta copiar", ha="center", fontsize=8, color=GR)
save(f, "t7_cooperantes")

# buffer circular
import numpy as np
f, ax = plt.subplots(figsize=(4.2, 2.4)); ax.set_aspect("equal"); ax.axis("off")
N = 8; full = [2, 3, 4, 5]
for k in range(N):
    a0, a1 = 90 - k * 360 / N, 90 - (k + 1) * 360 / N
    from matplotlib.patches import Wedge
    ax.add_patch(Wedge((0, 0), 1, a1, a0, width=0.4, fc=MD if k in full else "white", ec=DK))
ax.annotate("salida", xy=(np.cos(np.radians(90 - 2 * 45)) * 1.0, np.sin(np.radians(90 - 2 * 45)) * 1.0), xytext=(1.5, 0.6), fontsize=8.5, color=GN, arrowprops=dict(arrowstyle="-|>", color=GN))
ax.annotate("entrada", xy=(np.cos(np.radians(90 - 6 * 45)) * 1.0, np.sin(np.radians(90 - 6 * 45)) * 1.0), xytext=(-2.1, 0.6), fontsize=8.5, color=OR, arrowprops=dict(arrowstyle="-|>", color=OR))
ax.text(0, 0, "N = 8\ncontador = 4", ha="center", va="center", fontsize=8)
ax.text(1.5, -0.9, "consumidor\nextrae", fontsize=8, color=GN); ax.text(-2.1, -0.9, "productor\ninserta", fontsize=8, color=OR)
ax.set_xlim(-2.3, 2.3); ax.set_ylim(-1.2, 1.2)
save(f, "t7_buffer")

# estructura sección crítica
f, ax = fig(6.3, 2.2)
for i, (t, c) in enumerate([("Sección de entrada", LT2), ("SECCIÓN CRÍTICA", OR), ("Sección de salida", LT2), ("Sección restante", "white")]):
    box(ax, 2, 17 - i * 4.8, 20, 3.8, t, fc=c, tc="white" if c == OR else "black", fs=8.5, bold=(c == OR))
for j in range(3): arr(ax, 12, 17 - j * 4.8, 12, 15.99 - j * 4.8, lw=1)
ax.plot([22, 24.5, 24.5, 22], [4.5, 4.5, 18.9, 18.9], color=GR, lw=1.2); arr(ax, 24.5, 18.9, 22, 18.9, c=GR)
for i, (a, b) in enumerate([("1. Exclusión mutua", "como mucho un proceso dentro"), ("2. Progreso", "si está libre, alguien entra en tiempo finito"), ("3. Espera limitada", "nadie espera indefinidamente")]):
    ax.text(29, 18 - i * 6, a, fontsize=9, fontweight="bold", color=DK); ax.text(29, 15.6 - i * 6, b, fontsize=8.5, color=GR)
save(f, "t7_seccion")

# interbloqueo
f, ax = fig(5.0, 2.2)
for (x, y, t, c) in [(8, 15, "P1", LT2), (8, 4, "P2", LT2)]:
    ax.add_patch(Circle((x, y), 3, fc=c, ec=DK)); ax.text(x, y, t, ha="center", va="center")
for (x, y, t) in [(36, 15, "S"), (36, 4, "Q")]:
    ax.add_patch(Rectangle((x - 3, y - 3), 6, 6, fc="#FBE5D6", ec=OR)); ax.text(x, y, t, ha="center", va="center")
arr(ax, 33, 15, 11, 15, "asignado", fs=8, off=(0, 1.3), c=GN)
arr(ax, 33, 4, 11, 4, "asignado", fs=8, off=(0, -1.6), c=GN)
arr(ax, 10.5, 13.3, 33, 6, c=RD); arr(ax, 10.5, 5.7, 33, 13, c=RD)
ax.text(41, 9.5, "P1 espera Q\nP2 espera S:\nespera circular", fontsize=8, color=RD, va="center")
save(f, "t7_interbloqueo")

# inversión de prioridad
gantt("t7_inversion", [("H", [("H", 2, 3, RD), ("", 3, 10.5, "idle"), ("H", 10.5, 12.5, RD)]),
                       ("M", [("M", 4, 9, OR)]),
                       ("L", [("L", 0, 1, GN), ("L·R", 1, 2, GN), ("L·R", 3, 4, GN), ("L·R", 9, 10.5, GN)])],
      ticks=[0, 1, 2, 3, 4, 9, 10.5, 12.5], xlabel="H > M > L · R: recurso compartido por H y L · discontinuo: H bloqueada")
print("ok")
