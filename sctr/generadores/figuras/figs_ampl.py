# Figuras de la ampliación de los apuntes (temas 1 a 10)
from figbase import *
import numpy as np, math
PK = "#FBE5D6"; GL = "#E2EFDA"
es = lambda v: ("%g" % v).replace(".", ",")

# ---------------------------------------------------------------- T1
gantt("t1_ciclico", [
    ("A", [("A", t, t + 5, MD) for t in (0, 20, 40, 60)]),
    ("B", [("B", t, t + 8, GN) for t in (5, 45)]),
    ("C", [("C", 25, 31, OR)]),
], ticks=[0, 13, 20, 31, 40, 53, 60, 65, 80], xmax=80, xlabel="t (ms) · línea discontinua: inicio de cada ciclo secundario (20 ms)",
    deadlines=[(x, r, GR) for x in (20, 40, 60, 80) for r in range(3)], w=5.6)

def lazo(L, n=6000, T=100):
    up = np.zeros(n + 2000); y = 0; I = 0; ys = []
    for i in range(n):
        if i % T == 0:
            e = 1 - y; I += 0.4 * e; up[i + L:] = 4 * e + I
        y += 0.001 * (-y + up[i]); ys.append(y)
    return ys
f, ax = plt.subplots(figsize=(5.4, 2.5)); t = np.arange(6000) / 1000
for L, c, n in [(0, DK, "sin retardo"), (100, MD, "retardo T"), (200, GN, "retardo 2T"), (300, OR, "retardo 3T")]:
    ax.plot(t, lazo(L), color=c, lw=1.6, label=n)
ax.axhline(1, color=GR, lw=0.8, ls="--"); ax.set_xlabel("t (s)"); ax.set_ylabel("y"); ax.set_ylim(0, 2.5); ax.set_xlim(0, 6)
ax.set_yticks([0, 0.5, 1, 1.5, 2], ["0", "0,5", "1", "1,5", "2"])
ax.legend(fontsize=8, ncol=4, loc="upper center", frameon=False); ax.spines[["top", "right"]].set_visible(False)
f.tight_layout(); save(f, "t1_retardo")

f, ax = fig(6.3, 2.0, k=1.15)
for i in range(3):
    box(ax, 8, 14 - i * 6, 14, 4.2, f"Canal {i + 1}", fc=LT2, fs=9); arr(ax, 2, 10, 8, 16.1 - i * 6); arr(ax, 22, 16.1 - i * 6, 32, 11.4 - i * 1.4)
box(ax, 32, 7, 12, 6, "Votador\n2 de 3", fc=MD, tc="white", fs=9, bold=True); arr(ax, 44, 10, 52, 10)
ax.text(1.2, 10, "entrada", fontsize=8.5, color=GR, ha="right", va="center"); ax.text(52.8, 10, "salida", fontsize=8.5, color=GR, va="center")
save(f, "t1_tmr")

# ---------------------------------------------------------------- T2
f, ax = fig(6.3, 2.9, k=1.15)
for x, t in [(10, "Proceso P1"), (32, "Núcleo"), (54, "Proceso P2")]: ax.text(x, 27.5, t, ha="center", fontsize=9.5, fontweight="bold", color=DK)
def v(x, y1, y2, c, w=4): ax.add_patch(Rectangle((x - w / 2, y2), w, y1 - y2, fc=c, ec="none"))
v(10, 26, 21, MD); v(54, 15, 9, GN); v(10, 3, 0, MD)
for y, t in [(18.2, "guardar contexto de P1 en su PCB\nelegir P2 · cargar contexto de P2"), (4.2, "guardar contexto de P2 en su PCB\nelegir P1 · cargar contexto de P1")]:
    box(ax, 17, y - 2.6, 30, 5.2, t, fc=PK, ec=OR, fs=8)
arr(ax, 12, 21, 17, 19.6, c=OR); arr(ax, 47, 16.6, 52, 15, c=OR); arr(ax, 52, 9, 47, 6, c=OR); arr(ax, 17, 3.6, 12, 3, c=OR)
ax.text(32, 22, "interrupción o llamada al sistema", ha="center", fontsize=7.5, color=GR); ax.text(32, 8.6, "interrupción o llamada al sistema", ha="center", fontsize=7.5, color=GR)
ax.plot([10, 10], [21, 3], color=GR, ls=":", lw=1.2); ax.text(8.6, 12, "P1\nparado", ha="right", va="center", fontsize=8, color=GR)
save(f, "t2_conmutacion")

f, ax = fig(6.3, 2.6, k=1.15)
for x, n, c in [(3, "Proceso A", LT2), (49, "Proceso B", GL)]:
    ax.text(x + 6, 23.5, n, ha="center", fontsize=9, fontweight="bold", color=DK)
    for i, s in enumerate(["código", "datos", "heap", "pila"]): box(ax, x, 17.5 - i * 5, 12, 4.4, s, fc=c, fs=8.5, r=0.2)
ax.text(32, 23.5, "Memoria física", ha="center", fontsize=9, fontweight="bold", color=DK)
marcos = [("código (compartido)", "#FFF2CC"), ("datos A", LT2), ("datos B", GL), ("heap B", GL), ("pila A", LT2), ("heap A", LT2), ("pila B", GL)]
for i, (s, c) in enumerate(marcos): box(ax, 25, 19.2 - i * 3, 14, 2.7, s, fc=c, fs=7.5, r=0.1)
yy = lambda i: 20.5 - i * 3
for i, j in [(0, 0), (1, 1), (2, 5), (3, 4)]: arr(ax, 15, 19.7 - i * 5, 25, yy(j), c=MD, lw=1)
for i, j in [(0, 0), (1, 2), (2, 3), (3, 6)]: arr(ax, 49, 19.7 - i * 5, 39, yy(j), c=GN, lw=1)
save(f, "t2_paginas")

# ---------------------------------------------------------------- T3
f, ax = fig(6.3, 2.1, k=1.25)
box(ax, 0, 9, 13.5, 5.5, "Generada\nkill, Ctrl+C…", fc=LT2, fs=8.5); box(ax, 21, 9, 13, 5.5, "Pendiente", fc=PK, ec=OR, fs=9); box(ax, 46, 9, 15, 5.5, "Entregada", fc=MD, tc="white", fs=9)
arr(ax, 13.5, 11.7, 21, 11.7); arr(ax, 34, 11.7, 46, 11.7, "si no está\nbloqueada", fs=8, off=(-0.3, 2.6))
arr(ax, 25, 14.5, 30, 14.5, c=OR, rad=-1.4); ax.text(27.5, 19.6, "bloqueada en la máscara:\nespera aquí", ha="center", fontsize=8, color=OR)
ax.text(53.5, 5.3, "acción por defecto,\nignorar o manejador", ha="center", va="center", fontsize=8, color=GR)
ax.text(26, 5.3, "una sola por tipo (las normales)\nen cola (las de tiempo real)", ha="center", va="center", fontsize=8, color=GR)
save(f, "t3_mascara")

f, ax = fig(6.3, 2.2, k=1.25)
box(ax, 0, 8, 15, 6, "Supervisor\nfork + waitpid", fc=MD, tc="white", fs=8.5, bold=True); box(ax, 23, 8, 13, 6, "Proceso\nde control", fc=LT2, fs=9)
box(ax, 44.5, 14.5, 17, 5.4, "Fin normal\nWEXITSTATUS = 0", fc=GL, ec=GN, fs=8); box(ax, 44.5, 2.1, 17, 5.4, "Fallo: señal o\ncódigo ≠ 0", fc=PK, ec=RD, fs=8)
arr(ax, 15, 11, 23, 11, "fork", fs=8.5, off=(-0.3, 1.5)); arr(ax, 36, 12, 44.5, 17, c=GN); arr(ax, 36, 10, 44.5, 5.4, c=RD)
ax.plot([44.5, 7.5], [3.4, 3.4], color=RD, lw=1.3); arr(ax, 7.5, 3.4, 7.5, 8, c=RD); ax.text(25, 1.4, "relanzar (con un límite de reintentos)", color=RD, fontsize=8, ha="center", va="center")
save(f, "t3_supervisor")

# ---------------------------------------------------------------- T4
f, ax = plt.subplots(figsize=(4.7, 2.7)); C = [1, 2]; T = [4, 6]
def W(t): return 3 + sum(math.ceil(t / Ti) * c for c, Ti in zip(C, T))
xs = np.linspace(0.001, 13, 2600); ax.plot(xs, [W(x) for x in xs], color=MD, lw=1.8, label="demanda W(t) = C3 + interferencia de τ1 y τ2")
ax.plot([0, 13], [0, 13], color=GR, ls="--", lw=1.2, label="tiempo disponible t")
r = 3; pts = [3]
while W(r) != r: ax.plot([r, r], [r, W(r)], color=OR, lw=1); ax.plot([r, W(r)], [W(r), W(r)], color=OR, lw=1); r = W(r); pts.append(r)
ax.plot([10], [10], "o", color=RD); ax.annotate("R3 = 10", (10, 10), (10.5, 7.3), fontsize=9, color=RD, arrowprops=dict(arrowstyle="-|>", color=RD))
ax.set_xticks([0, 3, 4, 6, 7, 8, 9, 10, 12]); ax.set_yticks([0, 3, 6, 7, 9, 10, 13]); ax.tick_params(labelsize=8); ax.set_xlabel("t", fontsize=9); ax.set_xlim(0, 13); ax.set_ylim(0, 14)
ax.legend(fontsize=7.5, loc="upper left", frameon=False); ax.spines[["top", "right"]].set_visible(False); f.tight_layout(); save(f, "t4_demanda")

# servidor (1, 4) de prioridad alta y tarea periódica P (5, 8); petición de 2 unidades en t = 1
gantt("t4_servidor", [
    ("Segundo plano", [("P", 0, 5, MD), ("ap.", 5, 7, OR), ("P", 8, 13, MD)]),
    ("Sondeo", [("P", 0, 4, MD), ("ap.", 4, 5, OR), ("P", 5, 6, MD), ("ap.", 8, 9, OR), ("P", 9, 13, MD)]),
    ("Diferible", [("P", 0, 1, MD), ("ap.", 1, 2, OR), ("P", 2, 4, MD), ("ap.", 4, 5, OR), ("P", 5, 7, MD), ("P", 8, 13, MD)]),
], ticks=[0, 1, 2, 4, 5, 6, 7, 8, 9, 13], xmax=13, xlabel="petición aperiódica (ap.) de 2 unidades en t = 1 (flecha roja)\nP: tarea periódica (5, 8) · servidor (1, 4)", w=5.4,
    marks=[(1, 0, RD), (1, 1, RD), (1, 2, RD)])

# ---------------------------------------------------------------- T5
gantt("t5_barrera", [
    ("T1", [("inicializa", 0, 1, MD), ("espera", 1, 3, "idle"), ("lazo", 3, 5, GN)]),
    ("T2", [("inicializa", 0, 2, MD), ("espera", 2, 3, "idle"), ("lazo", 3, 5, GN)]),
    ("T3", [("inicializa", 0, 3, MD), ("lazo", 3, 5, GN)]),
], ticks=[0, 1, 2, 3], xlabel="cientos de ms · en t = 3 llega el último y la barrera deja pasar a todos\ndiscontinuo: thread bloqueado en la barrera", w=5.4, deadlines=[(3, r, RD) for r in range(3)])

f, ax = fig(6.3, 2.0, k=1.2)
box(ax, 0, 7, 13, 5, "Productor\nde trabajos", fc=LT2, fs=8.5)
for i in range(5): ax.add_patch(Rectangle((20 + i * 4, 7.5), 4, 4, fc=MD if i > 1 else "white", ec=DK))
ax.text(30, 13.2, "cola de trabajos (buffer circular)", ha="center", fontsize=8.5, color=DK)
arr(ax, 13, 9.5, 20, 9.5)
for i in range(3): box(ax, 49.5, 14 - i * 6, 12, 4.2, f"Thread {i + 1}", fc=GL, ec=GN, fs=8.5); arr(ax, 40, 9.5, 49.5, 16.1 - i * 6, c=GN)
ax.text(28, 3.5, "mutex + variables condicionales (tema 8)", ha="center", fontsize=8, color=GR)
save(f, "t5_pool")

# ---------------------------------------------------------------- T6
f, ax = fig(5.0, 2.5, k=1.2)
for i, (p, l) in enumerate([("99", []), ("80", ["control"]), ("50", ["A", "B", "C"]), ("10", ["registro"]), ("1", [])]):
    y = 19 - i * 4.4; box(ax, 5, y, 7, 3.4, p, fc=DK if l else "white", tc="white" if l else GR, fs=8.5, r=0.2)
    for j, s in enumerate(l): box(ax, 17 + j * 11, y, 9, 3.4, s, fc=PK if (i, j) == (1, 0) else LT2, fs=8, r=0.4); arr(ax, 12 if j == 0 else 15 + j * 11, y + 1.7, 17 + j * 11, y + 1.7, lw=1)
ax.text(8.5, 23.6, "prioridad", ha="center", fontsize=8.5, color=DK); ax.text(17, 20.7, "ejecuta el primero de la\ncola no vacía más alta", fontsize=8, color=OR, va="center")
ax.text(28, 4.6, "FIFO: A sigue hasta\nbloquearse · RR: al agotar\nel cuanto pasa tras C", fontsize=8, color=GR, va="center")
save(f, "t6_colas")

# ---------------------------------------------------------------- T7 / T8
def rombo(ax, x, y, w, h, t):
    ax.add_patch(plt.Polygon([(x - w / 2, y), (x, y + h / 2), (x + w / 2, y), (x, y - h / 2)], fc="#FFF2CC", ec=OR)); ax.text(x, y, t, ha="center", va="center", fontsize=8.5)
f, ax = fig(6.3, 2.9, k=1.15)
for x0, tit, op, cond, si, no in [(16, "P(S)", "S = S − 1", "¿S < 0?", "encolar y\nsuspender", "sigue: entra"), (48, "V(S)", "S = S + 1", "¿S ≤ 0?", "sacar uno de la\ncola y activarlo", "sigue")]:
    ax.add_patch(FancyBboxPatch((x0 - 15, 6.2), 30, 18.6, boxstyle="round,pad=0,rounding_size=1", fc="#F7FAFD", ec=GR, ls="--"))
    ax.text(x0, 26, tit, ha="center", fontsize=11, fontweight="bold", color=DK)
    box(ax, x0 - 6, 19.8, 12, 3.8, op, fc=LT2, fs=9); arr(ax, x0, 19.8, x0, 17.6); rombo(ax, x0, 14.2, 13, 6.6, cond)
    arr(ax, x0, 10.9, x0, 5.2); ax.text(x0 + 0.8, 8.4, "no", fontsize=8.5, color=GN)
    box(ax, x0 - 14.2, 7, 12.6, 4.4, si, fc=PK, ec=RD, fs=8); ax.plot([x0 - 6.5, x0 - 10], [14.2, 14.2], color=RD, lw=1.3); arr(ax, x0 - 10, 14.2, x0 - 10, 11.4, c=RD); ax.text(x0 - 9, 15.2, "sí", fontsize=8.5, color=RD)
    ax.text(x0, 3.4, no, ha="center", fontsize=8.5, color=GN)
ax.text(32, 0.8, "todo lo que hay dentro del recuadro discontinuo es indivisible (atómico)", ha="center", fontsize=8, color=GR)
save(f, "t7_pv")

f, ax = plt.subplots(figsize=(5.5, 2.7)); ax.spines[["top", "right", "left"]].set_visible(False)
filas = [("T1", [(0, 1, "", MD), (1, 5, "sección crítica", OR), (5, 6, "", MD)]), ("T2", [(0, 2, "", MD), (2, 5, "bloqueado", "idle"), (5, 8, "sección crítica", OR), (8, 9, "", MD)]), ("T3", [(0, 3.5, "", MD), (3.5, 8, "bloqueado", "idle"), (8, 11, "sección crítica", OR), (11, 12, "", MD)])]
for i, (n, s) in enumerate(filas):
    y = 3 - i
    for a, b, tx, c in s:
        ax.barh(y, b - a, left=a, height=0.55, color="white" if c == "idle" else c, edgecolor=GR if c == "idle" else "white", ls="--" if c == "idle" else "-")
        if tx: ax.text((a + b) / 2, y, tx, ha="center", va="center", fontsize=8, color=GR if c == "idle" else "white")
S = [(0, 1, 1), (1, 2, 0), (2, 3.5, -1), (3.5, 5, -2), (5, 8, -1), (8, 11, 0), (11, 12, 1)]
for a, b, val in S: ax.text((a + b) / 2, 0, str(val).replace("-", "−"), ha="center", va="center", fontsize=9.5, fontweight="bold", color=DK); ax.plot([a, a], [-0.35, 3.4], color=LT2, lw=1, zorder=0)
for x, tx in [(1, "P"), (2, "P"), (3.5, "P"), (5, "V"), (8, "V"), (11, "V")]: ax.text(x, 3.55, tx, ha="center", fontsize=9, fontweight="bold", color=RD if tx == "P" else GN)
ax.set_yticks([3, 2, 1, 0], ["T1", "T2", "T3", "valor de S"], fontsize=9); ax.tick_params(axis="y", length=0); ax.set_xticks([]); ax.set_xlabel("P y V: instante en que se ejecuta cada operación · S inicial = 1", fontsize=8.5); ax.set_xlim(0, 12); ax.set_ylim(-0.5, 3.9)
f.tight_layout(); save(f, "t7_traza")

f, ax = plt.subplots(figsize=(3.4, 3.0)); ax.set_aspect("equal"); ax.axis("off")
ax.add_patch(Circle((0, 0), 1.25, fc="#F2F7FC", ec=DK))
for k in range(5):
    a = math.radians(90 - 72 * k); ax.add_patch(Circle((1.75 * math.cos(a), 1.75 * math.sin(a)), 0.33, fc=LT2, ec=DK)); ax.text(1.75 * math.cos(a), 1.75 * math.sin(a), f"F{k}", ha="center", va="center", fontsize=9)
    b = math.radians(90 - 72 * k + 36); ax.plot([0.65 * math.cos(b), 1.12 * math.cos(b)], [0.65 * math.sin(b), 1.12 * math.sin(b)], color=OR, lw=3); ax.text(0.42 * math.cos(b), 0.42 * math.sin(b), f"t{k}", ha="center", va="center", fontsize=8, color=OR)
ax.set_xlim(-2.2, 2.2); ax.set_ylim(-1.95, 2.15); save(f, "t7_filosofos")

gantt("t7_techo", [
    ("H", [("H", 3, 4, RD), ("R", 4, 5, "#8B0000"), ("H", 5, 6, RD)]),
    ("M", [("M", 6, 9, OR)]),
    ("L", [("L", 0, 1, GN), ("R (prio. H)", 1, 3, "#2E7D32"), ("L", 9, 10, GN)]),
], ticks=[0, 1, 2, 3, 4, 5, 6, 9, 10], w=5.4, xlabel="H se activa en t = 2 y M en t = 2,5 · R: sección crítica", marks=[(2, 0, RD), (2.5, 1, OR)])

f, ax = fig(5.6, 3.0, k=1.2)
for x0, tit, a, b, c in [(0, "sem_wait\npthread_mutex_lock", "¿hay permiso?\ninstrucción atómica (CAS)", "sí: entra sin\nir al núcleo", "no: futex(WAIT)\ny se suspende"),
                         (30, "sem_post\npthread_mutex_unlock", "devuelve el permiso\ninstrucción atómica", "nadie espera:\nfin", "esperan:\nfutex(WAKE)")]:
    box(ax, x0 + 2, 23, 22, 5.6, tit, fc=DK, tc="white", fs=8.5, bold=True); arr(ax, x0 + 13, 23, x0 + 13, 20.4)
    box(ax, x0 + 2, 14.8, 22, 5.6, a, fc=LT2, fs=8.5)
    box(ax, x0, 5.6, 12, 5.6, b, fc=GL, ec=GN, fs=8); box(ax, x0 + 13, 5.6, 14, 5.6, c, fc=PK, ec=RD, fs=8)
    arr(ax, x0 + 9, 14.8, x0 + 6, 11.2, c=GN); arr(ax, x0 + 17, 14.8, x0 + 20, 11.2, c=RD)
ax.text(28.5, 2.4, "verde: camino rápido, en espacio de usuario\nrojo: camino lento, con llamada al sistema", ha="center", va="center", fontsize=8, color=GR)
save(f, "t8_futex")

f, ax = fig(6.3, 2.7)
ax.add_patch(FancyBboxPatch((18, 2), 28, 20, boxstyle="round,pad=0,rounding_size=1", fc="#F2F7FC", ec=DK))
ax.text(32, 23.5, "Monitor", ha="center", fontsize=9.5, fontweight="bold", color=DK)
box(ax, 21, 14.5, 22, 5, "datos compartidos\n(buffer, contador…)", fc=PK, ec=OR, fs=8); box(ax, 21, 8.8, 22, 4, "put_item()   get_item()", fc=LT2, fs=8.5)
box(ax, 21, 3.6, 10, 3.6, "no_lleno", fc=GL, ec=GN, fs=8); box(ax, 33, 3.6, 10, 3.6, "no_vacio", fc=GL, ec=GN, fs=8)
for i in range(3): ax.add_patch(Circle((4 + i * 4, 11), 1.6, fc=LT2, ec=DK))
arr(ax, 14, 11, 20.8, 11); ax.text(8, 14, "cola de entrada\n(mutex)", ha="center", fontsize=8, color=GR)
for i in range(2): ax.add_patch(Circle((52 + i * 4, 5.4), 1.6, fc=GL, ec=GN))
arr(ax, 43, 5.4, 50.2, 5.4, c=GN, style="<|-|>"); ax.text(54, 9, "cola de la\ncondición", ha="center", fontsize=8, color=GR)
save(f, "t8_monitor")

# ---------------------------------------------------------------- T9
f, ax = fig(6.3, 2.2, k=1.2)
ax.plot([5, 60], [17, 17], color=DK, lw=1.4); ax.plot([5, 60], [4, 4], color=GN, lw=1.4)
ax.text(4, 17, "cliente", ha="right", va="center", fontsize=8.5, color=DK); ax.text(4, 4, "servidor", ha="right", va="center", fontsize=8.5, color=GN)
arr(ax, 12, 17, 24, 4.2, "petición", fs=8.5, off=(-5.5, 0)); arr(ax, 34, 4, 52, 16.8, "respuesta", fs=8.5, off=(7, 0))
for x, y, s, d in [(12, 17, "t1", 1.6), (52, 17, "t4", 1.6), (24, 4, "t2", -2.6), (34, 4, "t3", -2.6)]: ax.plot([x], [y], "o", color=OR, ms=5); ax.text(x, y + d, s, ha="center", va="center", fontsize=9.5, fontweight="bold", color=OR)
ax.add_patch(Rectangle((24, 3.4), 10, 1.2, fc=GN)); ax.text(29, 6.4, "proceso", ha="center", fontsize=8.5, color=GR)
save(f, "t9_cristian")

f, ax = plt.subplots(figsize=(5.1, 2.2)); tt = np.linspace(0, 100, 2001); ax.plot(tt, 0.05 * (tt % 20), color=MD, lw=1.6, label="con sincronización cada 20 s"); ax.plot(tt, 0.05 * tt, color=OR, lw=1.4, ls="--", label="sin sincronizar")
ax.axhline(1, color=RD, lw=1, ls=":"); ax.text(100.5, 1, "error máx.\n1 ms", fontsize=8, color=RD, va="center"); ax.set_ylim(0, 2.6); ax.set_xlim(0, 100); ax.set_yticks([0, 1, 2]); ax.set_xlabel("tiempo (s)", fontsize=8.5); ax.set_ylabel("error (ms)", fontsize=8.5)
ax.tick_params(labelsize=8); ax.legend(fontsize=8, frameon=False, loc="upper left"); ax.spines[["top", "right"]].set_visible(False); f.tight_layout(); save(f, "t9_resincro")

# ---------------------------------------------------------------- T10
f, ax = fig(6.3, 2.1, k=1.2)
ax.plot([3, 61], [6, 6], color="black", lw=1); X = lambda t: 5 + t * 0.11
for k in range(4): arr(ax, X(100 * k), 14, X(100 * k), 6.3, c=MD); ax.text(X(100 * k), 15.2, f"rearme {k}", ha="center", va="center", fontsize=8, color=MD)
ax.add_patch(Rectangle((X(300), 6), X(450) - X(300), 2.6, fc="white", ec=GR, ls="--")); ax.text((X(300) + X(450)) / 2, 7.2, "lazo colgado", ha="center", va="center", fontsize=7.8, color=GR)
ax.plot([X(450)] * 2, [5, 13.2], color=RD, ls="--", lw=1.4); ax.text(X(450), 15.6, "vence el plazo (150 ms):\nacción segura", fontsize=8, color=RD, va="center", ha="center")
for t in (0, 100, 200, 300, 450): ax.text(X(t), 3, str(t), ha="center", fontsize=8)
ax.text(61.6, 6, "t (ms)", fontsize=8, va="center")
save(f, "t10_watchdog")

gantt("t10_overrun", [
    ("expiraciones", [("", x, x + 4, MD) for x in range(100, 700, 100)]),
    ("tarea", [("1", 100, 130, GN), ("2", 200, 230, GN), ("3 (250 ms)", 300, 550, OR), ("4", 550, 580, GN), ("5", 600, 630, GN)]),
], ticks=[0, 100, 200, 300, 400, 500, 550, 600, 700], xmax=700, xlabel="t (ms) · la expiración de 400 queda pendiente y la de 500 se pierde:\noverrun = 1 en la activación 4", w=5.6)
print("ok")
