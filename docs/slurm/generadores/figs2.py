"""Figuras del documento técnico avanzado de SLURM."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle, Circle
plt.rcParams["font.family"] = ["Carlito", "DejaVu Sans"]

NAVY = "#1F3A5F"; BLUE = "#2E6DA4"; LB = "#DCEAF6"
TEAL = "#1D7A6E"; LT = "#D8EFEA"
AMB = "#B7791F"; LA = "#FCEFD3"
GR = "#5F6B76"; LG = "#EEF1F4"
RED = "#A63D40"; LR = "#F6DEDF"
PUR = "#6B4E9B"; LP = "#E8E1F5"
W = "#FFFFFF"
OUT = "/home/claude/slurm/fig/"


def canvas(h, w=6.5):
    fig = plt.figure(figsize=(w, h))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w * 100); ax.set_ylim(0, h * 100); ax.axis("off")
    return fig, ax


def box(ax, x, y, w, h, title, sub=None, fc=LB, ec=BLUE, ts=10.5, ss=8.5, tc=NAVY, lw=1.2, ls="-"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=6",
                                fc=fc, ec=ec, lw=lw, ls=ls))
    if sub:
        ax.text(x + w / 2, y + h - 12, title, ha="center", va="center",
                fontsize=ts, fontweight="bold", color=tc)
        ax.text(x + w / 2, y + (h - 20) / 2, sub, ha="center", va="center",
                fontsize=ss, color="#222222", linespacing=1.25)
    else:
        ax.text(x + w / 2, y + h / 2, title, ha="center", va="center",
                fontsize=ts, fontweight="bold", color=tc, linespacing=1.25)


def arrow(ax, a, b, color=GR, style="-|>", ls="-", rad=0, lw=1.2):
    ax.annotate("", xy=b, xytext=a,
                arrowprops=dict(arrowstyle=style, color=color, lw=lw, ls=ls,
                                shrinkA=0, shrinkB=0,
                                connectionstyle=f"arc3,rad={rad}", mutation_scale=11))


def label(ax, x, y, t, s=8.5, c=GR, **k):
    ax.text(x, y, t, ha=k.pop("ha", "center"), va=k.pop("va", "center"),
            fontsize=s, color=c, **k)


def paso(ax, x, y, n, c=BLUE):
    ax.add_patch(Circle((x, y), 9, fc=c, ec="none", zorder=5))
    ax.text(x, y, str(n), ha="center", va="center", fontsize=8,
            color=W, fontweight="bold", zorder=6)


def save(fig, name):
    fig.savefig(OUT + name + ".png", dpi=220)
    plt.close(fig)


# ---------------------------------------------------------------- 1. vida de un trabajo
fig, ax = canvas(4.6)
label(ax, 14, 448, "Nodo de acceso", 10.5, NAVY, fontweight="bold", ha="left")
label(ax, 14, 288, "Controlador  ·  slurmctld", 10.5, NAVY, fontweight="bold", ha="left")
label(ax, 14, 140, "Nodo de cómputo  ·  slurmd", 10.5, TEAL, fontweight="bold", ha="left")
for y0, y1, fc in [(376, 436, "#F7FAFD"), (152, 274, "#F7FAFD"), (6, 128, "#F4FBF9")]:
    ax.add_patch(Rectangle((4, y0), 642, y1 - y0, fc=fc, ec="#D8E0E8", lw=0.8, zorder=0))

box(ax, 18, 386, 96, 40, "sbatch", fc=LA, ec=AMB)
box(ax, 150, 386, 150, 40, "cli_filter · env", fc=LG, ec=GR, ts=9.5)
arrow(ax, (114, 406), (150, 406))
arrow(ax, (300, 406), (352, 406))
label(ax, 326, 418, "RPC", 8)
box(ax, 352, 386, 170, 40, "autenticación (munge)", fc=LG, ec=GR, ts=9.5)

arrow(ax, (437, 386), (437, 234), rad=0)
paso(ax, 437, 320, 1)
label(ax, 500, 320, "el trabajo llega\nal controlador", 8.5)

box(ax, 356, 188, 166, 46, "job_submit (Lua)", "valida, corrige\no rechaza", fc=LP, ec=PUR, ts=10)
arrow(ax, (356, 211), (300, 211))
paso(ax, 328, 211, 2)
box(ax, 150, 188, 150, 46, "cola de pendientes", "estado PENDING", fc=LG, ec=GR, ts=10)
arrow(ax, (150, 211), (104, 211))
paso(ax, 127, 211, 3)
box(ax, 14, 188, 90, 46, "prioridad", "multifactor", fc=LB, ec=BLUE, ts=10)

arrow(ax, (59, 188), (59, 172), ls="--")
label(ax, 300, 164, "cada ciclo del planificador (principal y backfill) reevalúa la cola", 8.5)
arrow(ax, (522, 211), (556, 211))
paso(ax, 539, 211, 4)
box(ax, 556, 188, 86, 46, "recursos\nreservados", fc=LT, ec=TEAL, ts=9.5)

arrow(ax, (599, 188), (599, 110))
paso(ax, 599, 149, 5)
box(ax, 436, 64, 206, 46, "slurmd", "prolog, cgroup del trabajo", fc=LT, ec=TEAL)
arrow(ax, (436, 87), (382, 87))
paso(ax, 409, 87, 6)
box(ax, 230, 64, 152, 46, "slurmstepd", "un proceso por paso", fc=LT, ec=TEAL)
arrow(ax, (230, 87), (176, 87))
paso(ax, 203, 87, 7)
box(ax, 16, 64, 160, 46, "tareas del usuario", "fijadas a sus CPU", fc=LT, ec=TEAL, ts=9.5)
box(ax, 16, 14, 626, 36, "epilog: limpieza del nodo  ·  contabilidad a slurmdbd  ·  estado final del trabajo",
    fc=LG, ec=GR, ts=9.5)
arrow(ax, (96, 64), (96, 50), ls="--")
arrow(ax, (330, 50), (330, 64), ls="--")
save(fig, "g1_flujo")

# ---------------------------------------------------------------- 2. anatomía del nodo
fig, ax = canvas(3.6)
ax.add_patch(FancyBboxPatch((8, 8), 634, 326, boxstyle="round,pad=0,rounding_size=8",
                            fc="#FAFBFC", ec=GR, lw=1.2))
label(ax, 325, 320, "nodo01   ·   2 sockets × 4 núcleos   ·   256 GiB", 10.5, NAVY, fontweight="bold")

# cgroup del trabajo
ax.add_patch(FancyBboxPatch((20, 96), 400, 200, boxstyle="round,pad=0,rounding_size=7",
                            fc="#F2F7FC", ec=BLUE, lw=1.4, ls="--"))
label(ax, 220, 283, "cgroup del trabajo 1234  —  4 núcleos, 16 GiB", 9.5, BLUE, fontweight="bold")

for s in (0, 1):
    ax.add_patch(FancyBboxPatch((32 + s * 196, 112), 180, 158,
                                boxstyle="round,pad=0,rounding_size=6", fc=W, ec=GR, lw=1))
    label(ax, 122 + s * 196, 258, f"socket {s}", 9, GR)
    for c in range(4):
        x = 44 + s * 196 + (c % 2) * 84
        y = 192 - (c // 2) * 62
        mio = (s == 0 and c < 2) or (s == 1 and c < 2)
        box(ax, x, y, 76, 50, f"core {s*4+c}",
            "tarea 0" if (s == 0 and c < 2) else ("tarea 1" if (s == 1 and c < 2) else "libre"),
            fc=LT if mio else LG, ec=TEAL if mio else "#C7CED6", ts=9, ss=8)

box(ax, 20, 40, 400, 44, "pasos del trabajo (slurmstepd)",
    "1234.batch · 1234.0 (srun) · 1234.1 (srun --overlap)", fc=LA, ec=AMB, ts=9.5, ss=8.5)

box(ax, 440, 226, 190, 60, "Memoria", "memory.max = 16 GiB\nal superarla actúa el OOM", fc=LR, ec=RED, ts=10, ss=8.5)
box(ax, 440, 156, 190, 60, "Dispositivos", "solo las GPU concedidas\n(ConstrainDevices=yes)", fc=LP, ec=PUR, ts=10, ss=8.5)
box(ax, 440, 86, 190, 60, "CPU", "cpuset = 0,1,4,5\n(ConstrainCores=yes)", fc=LT, ec=TEAL, ts=10, ss=8.5)
box(ax, 440, 40, 190, 38, "Resto del nodo", "otros trabajos", fc=LG, ec=GR, ts=9.5, ss=8)
save(fig, "g2_nodo")

# ---------------------------------------------------------------- 3. prioridad multifactor
fig, (a1, a2) = plt.subplots(2, 1, figsize=(6.5, 3.7),
                             gridspec_kw={"height_ratios": [1, 1.25], "hspace": 0.55})
fact = ["Antigüedad", "Fairshare", "Tamaño", "Partición", "QOS", "TRES"]
val = [0.42, 0.78, 0.25, 1.00, 0.50, 0.30]
pes = [2000, 10000, 500, 1000, 5000, 1500]
cont = [v * p for v, p in zip(val, pes)]
col = [BLUE, TEAL, AMB, PUR, RED, GR]
a1.barh(fact[::-1], val[::-1], color=[c + "" for c in col[::-1]], height=0.6, alpha=0.85)
a1.set_xlim(0, 1); a1.set_title("Factor normalizado (0 a 1): situación del trabajo",
                                fontsize=10, color=NAVY, loc="left")
for i, v in enumerate(val[::-1]):
    a1.text(v + 0.015, i, f"{v:.2f}", va="center", fontsize=8.5, color="#333")
a2.barh(fact[::-1], cont[::-1], color=col[::-1], height=0.6)
a2.set_title("Contribución = factor × peso  →  prioridad total = 15 150",
             fontsize=10, color=NAVY, loc="left")
a2.set_xlabel("puntos de prioridad", fontsize=9)
for i, (c, p) in enumerate(zip(cont[::-1], pes[::-1])):
    a2.text(c + 90, i, f"{c:.0f}   (peso {p})", va="center", fontsize=8.5, color="#333")
a2.set_xlim(0, 11500)
for a in (a1, a2):
    a.tick_params(length=0, labelsize=9)
    for s in ("top", "right"):
        a.spines[s].set_visible(False)
save(fig, "g3_prioridad")

# ---------------------------------------------------------------- 4. Fair Tree
fig, ax = canvas(3.6)
box(ax, 258, 296, 130, 42, "root", fc=LG, ec=GR)
datos = [("grupoA", "S=0,67  U=0,80", "LF = 0,84", 40, LB, BLUE),
         ("grupoB", "S=0,33  U=0,20", "LF = 1,65", 370, LT, TEAL)]
for n, (nom, su, lf, x, fc, ec) in enumerate(datos):
    box(ax, x, 186, 240, 62, nom, su, fc=fc, ec=ec)
    label(ax, x + 228, 172, lf, 9.5, ec, fontweight="bold", ha="right")
    arrow(ax, (323, 296), (x + 120, 248))
usuarios = [("ana", "LF 0,60", 46, LB, BLUE, "4.º"), ("luis", "LF 1,40", 170, LB, BLUE, "2.º"),
            ("eva", "LF 0,90", 376, LT, TEAL, "3.º"), ("juan", "LF 2,10", 500, LT, TEAL, "1.º")]
for nom, lf, x, fc, ec, r in usuarios:
    box(ax, x, 74, 108, 54, nom, lf, fc=fc, ec=ec, ts=10)
    padre = 160 if x < 300 else 490
    arrow(ax, (padre, 186), (x + 54, 128))
    label(ax, x + 54, 58, f"orden {r}", 9, NAVY, fontweight="bold")
label(ax, 325, 24, "El recorrido ordena primero las cuentas por LF y después los usuarios dentro de cada una:\n"
                   "todo usuario de grupoB va por delante de cualquiera de grupoA", 8.5)
label(ax, 325, 350, "LF = S/U   ·   S: reparto asignado   ·   U: uso efectivo   ·   LF > 1 → consume menos de lo que le toca",
      8.5, NAVY)
save(fig, "g4_fairtree")

# ---------------------------------------------------------------- 5. backfill con ventana
fig, ax = plt.subplots(figsize=(6.5, 2.9))
ax.add_patch(Rectangle((0, 0), 6, 4, fc="#F7FAFD", ec="none"))
ax.add_patch(Rectangle((0, 0), 2, 2, fc=LG, ec=GR, lw=1.3))
ax.text(1, 1, "A  ·  en ejecución", ha="center", va="center", fontsize=10, color=NAVY, fontweight="bold")
ax.add_patch(Rectangle((2, 0), 1.5, 4, fc=LB, ec=BLUE, lw=1.3))
ax.text(2.75, 2, "B  ·  reserva\n(máxima prioridad)", ha="center", va="center",
        fontsize=9.5, color=NAVY, fontweight="bold")
ax.add_patch(Rectangle((0, 2), 2, 1, fc=LA, ec=AMB, lw=1.3))
ax.text(1, 2.5, "C  ·  cabe en el hueco", ha="center", va="center", fontsize=9.5, color=NAVY, fontweight="bold")
ax.add_patch(Rectangle((0, 3), 2, 1, fc="none", ec=RED, lw=1.2, ls="--"))
ax.text(1, 3.5, "D · 3 h: no cabe antes de B", ha="center", va="center",
        fontsize=9.5, color=RED, style="italic")
ax.annotate("", xy=(6, 4.45), xytext=(0, 4.45),
            arrowprops=dict(arrowstyle="<|-|>", color=PUR, lw=1.3, mutation_scale=11))
ax.text(3, 4.62, "bf_window (por defecto 1440 min): hasta dónde mira el planificador",
        ha="center", fontsize=9, color=PUR)
for x in (0, 1, 2, 3, 4, 5, 6):
    ax.plot([x, x], [-0.08, 0], color=GR, lw=0.8)
ax.set_xlim(-0.05, 6.3); ax.set_ylim(-0.35, 4.95)
ax.set_xticks(range(7)); ax.set_xticklabels([f"{h} h" for h in range(7)], fontsize=9)
ax.set_yticks([0.5, 1.5, 2.5, 3.5]); ax.set_yticklabels([f"nodo{i}" for i in range(1, 5)], fontsize=9)
ax.tick_params(length=0)
for s in ("top", "right", "left", "bottom"):
    ax.spines[s].set_visible(False)
ax.set_title("El backfill adelanta C porque acaba antes de la reserva de B; D no cabe y espera",
             fontsize=10, color=NAVY, loc="left")
fig.tight_layout()
save(fig, "g5_backfill_ventana")

# ---------------------------------------------------------------- 6. estados avanzados
fig, ax = canvas(3.1)
box(ax, 258, 252, 130, 44, "PENDING", "en cola", fc=LG, ec=GR)
box(ax, 258, 150, 130, 44, "RUNNING", "en ejecución", fc=LB, ec=BLUE)
arrow(ax, (323, 252), (323, 194))
label(ax, 400, 222, "hay recursos\ny prioridad", 8.5, ha="left")
box(ax, 36, 150, 150, 44, "SUSPENDED", "gang / scontrol", fc=LA, ec=AMB, ts=10)
arrow(ax, (258, 178), (186, 178), style="<|-|>")
label(ax, 222, 196, "suspend\nresume", 8)
box(ax, 460, 150, 160, 44, "PREEMPTED", "desalojado", fc=LR, ec=RED, ts=10)
arrow(ax, (388, 166), (460, 166))
arrow(ax, (540, 194), (388, 262), color=RED, ls="--", rad=-0.25)
label(ax, 520, 258, "PreemptMode=REQUEUE:\nvuelve a la cola", 8.5, RED)
fin = [("COMPLETED", "código 0", LT, TEAL), ("FAILED", "código ≠ 0", LR, RED),
       ("TIMEOUT", "fin de --time", LR, RED), ("OUT_OF_MEMORY", "superó la memoria", LR, RED),
       ("NODE_FAIL", "falló el nodo", LR, RED)]
for i, (n, s, fc, ec) in enumerate(fin):
    x = 10 + i * 128
    box(ax, x, 26, 120, 46, n, s, fc=fc, ec=ec, ts=9, ss=8)
    arrow(ax, (x + 60, 96), (x + 60, 72))
ax.plot([323, 323], [150, 112], color=GR, lw=1.2)
ax.plot([70, 644], [112, 112], color=GR, lw=1.2)
for i in range(5):
    ax.plot([70 + i * 128, 70 + i * 128], [112, 96], color=GR, lw=1.2)
label(ax, 325, 128, "estado final (lo registra la contabilidad)", 8.5)
label(ax, 325, 12, "scancel actúa en PENDING y en RUNNING y deja el trabajo en CANCELLED", 8.5, RED)
save(fig, "g6_estados")

# ---------------------------------------------------------------- 7. topología
fig, ax = canvas(2.95)
box(ax, 245, 232, 160, 40, "switch raíz", fc=LG, ec=GR, ts=10)
for s in range(3):
    x = 30 + s * 215
    box(ax, x, 140, 170, 40, f"hoja {s+1}", fc=LB, ec=BLUE, ts=10)
    arrow(ax, (325, 232), (x + 85, 180))
    for n in range(4):
        nx = x + 4 + n * 42
        ocupado = (s == 0 and n < 3) or (s == 1 and n == 0)
        box(ax, nx, 74, 36, 40, f"n{s*4+n+1}", fc=LT if not ocupado else LA,
            ec=TEAL if not ocupado else AMB, ts=8.5)
        arrow(ax, (x + 85, 140), (nx + 18, 114), lw=0.9)
label(ax, 325, 52, "Un trabajo de 4 nodos con --switches=1 espera a que una sola hoja tenga 4 nodos libres;\n"
                   "sin esa opción podría repartirse entre dos hojas y pagar la latencia del salto superior", 8.5)
label(ax, 325, 16, "--switches=1@30:00 limita esa espera a 30 minutos; pasado ese tiempo, SLURM acepta la mejor opción disponible",
      8.5, NAVY)
label(ax, 325, 196, "en ámbar, nodos ya ocupados por otros trabajos", 8.5, AMB)
save(fig, "g7_topologia")

# ---------------------------------------------------------------- 8. GPU y afinidad
fig, ax = canvas(3.0)
ax.add_patch(FancyBboxPatch((10, 70), 628, 212, boxstyle="round,pad=0,rounding_size=8",
                            fc="#FAFBFC", ec=GR, lw=1.2))
label(ax, 325, 268, "gpu01  ·  2 sockets  ·  4 GPU A100", 10.5, NAVY, fontweight="bold")
for s in (0, 1):
    ax.add_patch(FancyBboxPatch((26 + s * 312, 86), 290, 162,
                                boxstyle="round,pad=0,rounding_size=6", fc=W, ec=GR, lw=1))
    label(ax, 171 + s * 312, 236, f"socket {s}  ·  CPU {s*32}-{s*32+31}", 9, GR)
    for g in range(2):
        gx = 44 + s * 312 + g * 140
        box(ax, gx, 148, 124, 68, f"GPU {s*2+g}", f"tarea {s*2+g}\nCUDA_VISIBLE_DEVICES=0",
            fc=LT, ec=TEAL, ts=10, ss=7.8)
    ax.plot([168 + s * 312, 184 + s * 312], [182, 182], color=PUR, lw=2.4)
    label(ax, 176 + s * 312, 196, "NVLink", 7.5, PUR)
    box(ax, 44 + s * 312, 100, 264, 36, "8 CPU por tarea (--cpus-per-gpu=8)", fc=LB, ec=BLUE, ts=9)
label(ax, 325, 56, "--ntasks=4 --gpus-per-task=1 --cpus-per-gpu=8  →  cada proceso ve «su» GPU como el dispositivo 0", 9, NAVY)
label(ax, 325, 30, "El salto entre sockets (PCIe) es más lento que el NVLink: --gres-flags=enforce-binding\n"
                   "obliga a que las GPU concedidas estén unidas al mismo socket que las CPU", 8.5)
save(fig, "g8_gpu")

# ---------------------------------------------------------------- 9. flujo de trabajo
fig, ax = canvas(2.5)
box(ax, 8, 104, 108, 54, "preparar", "1 trabajo", fc=LA, ec=AMB)
ax.add_patch(FancyBboxPatch((160, 56), 230, 150, boxstyle="round,pad=0,rounding_size=8",
                            fc="none", ec=BLUE, lw=1.1, ls="--"))
label(ax, 275, 194, "barrido  --array=1-18%6", 9.5, BLUE, fontweight="bold")
for k in range(18):
    r, c = divmod(k, 6)
    box(ax, 170 + c * 36, 140 - r * 30, 30, 24, str(k + 1), fc=LB, ec=BLUE, ts=7.5)
label(ax, 275, 46, "6 a la vez", 8.5, BLUE)
box(ax, 432, 104, 108, 54, "agregar", "ordena casos", fc=LT, ec=TEAL)
box(ax, 560, 104, 82, 54, "informe", "siempre", fc=LG, ec=GR, ts=10)
arrow(ax, (116, 131), (160, 131))
arrow(ax, (390, 131), (432, 131))
arrow(ax, (540, 131), (560, 131))
label(ax, 138, 148, "afterok", 8.5, NAVY, fontweight="bold")
label(ax, 411, 148, "afterok", 8.5, NAVY, fontweight="bold")
label(ax, 550, 148, "afterany", 8.5, NAVY, fontweight="bold")
label(ax, 325, 22, "afterok espera a que TODOS los elementos del array terminen con código 0;\n"
                   "afterany se ejecuta pase lo que pase, de modo que siempre queda un informe", 8.5)
save(fig, "g9_flujo_trabajo")

# ---------------------------------------------------------------- 10. componentes y plugins
fig, ax = canvas(3.5)
box(ax, 10, 288, 300, 50, "Órdenes de usuario", "sbatch · srun · salloc · squeue · sacct", fc=LA, ec=AMB, ts=10)
box(ax, 330, 288, 150, 50, "slurmrestd", "API REST + JWT", fc=LG, ec=GR, ts=10)
box(ax, 500, 288, 140, 50, "Portales y\nherramientas propias", fc=LG, ec=GR, ts=9)
arrow(ax, (480, 313), (500, 313), style="<|-|>")

box(ax, 180, 170, 290, 76, "slurmctld", "cola · planificador · prioridad\nasignación de recursos", fc=LB, ec=BLUE, ts=12)
arrow(ax, (160, 288), (280, 246))
arrow(ax, (405, 288), (390, 246))
box(ax, 8, 176, 152, 64, "slurmctld de respaldo", "StateSaveLocation\ncompartido", fc=LG, ec=GR, ts=9.5, ss=8.2, ls="--")
arrow(ax, (160, 208), (180, 208), style="<|-|>", ls="--")
box(ax, 492, 176, 148, 64, "slurmdbd", "contabilidad\ny límites", fc=LP, ec=PUR, ts=10)
arrow(ax, (470, 208), (492, 208), style="<|-|>")

box(ax, 520, 254, 92, 32, "MySQL", fc=W, ec=PUR, ts=9.5)
arrow(ax, (566, 254), (566, 240), style="<|-|>")

for i, n in enumerate(["nodo01", "nodo02", "nodo03", "nodo…"]):
    x = 60 + i * 140
    box(ax, x, 88, 118, 42, "slurmd", n, fc=LT, ec=TEAL, ts=10, ss=8)
    arrow(ax, (325, 170), (x + 59, 130), style="<|-|>", lw=0.9)

ax.add_patch(FancyBboxPatch((10, 8), 630, 62, boxstyle="round,pad=0,rounding_size=6",
                            fc=LG, ec="#C7CED6", lw=1))
label(ax, 325, 58, "complementos (plugins) que deciden el comportamiento", 9, NAVY, fontweight="bold")
label(ax, 325, 38, "select/cons_tres   ·   sched/backfill   ·   priority/multifactor   ·   preempt/partition_prio   ·   task/cgroup",
      8.5, "#333333")
label(ax, 325, 20, "proctrack/cgroup   ·   gres/gpu   ·   topology/tree   ·   acct_gather   ·   job_submit/lua   ·   auth/munge",
      8.5, "#333333")
save(fig, "g10_componentes")

print("figuras generadas")
