from figbase import *

# multiprogramación
gantt("t4_multiprog", [
    ("Sin multiprog.", [("P1", 0, 1), ("", 1, 2, "idle"), ("P1", 2, 3), ("", 3, 4, "idle"), ("P2", 4, 5), ("", 5, 6, "idle"), ("P2", 6, 7), ("", 7, 8, "idle")]),
    ("Con multiprog.", [("P1", 0, 1), ("P2", 1, 2), ("P1", 2, 3), ("P2", 3, 4)]),
], ticks=list(range(9)), xlabel="t (s)  ·  casillas discontinuas: CPU ociosa esperando E/S")

# colas de planificación
f, ax = fig(6.5, 2.6)
box(ax, 2, 18, 20, 4.5, "Cola de preparados", fc=LT2, fs=9)
box(ax, 30, 18, 9, 4.5, "CPU", fc=MD, tc="white", fs=9, bold=True)
arr(ax, 22, 20.25, 30, 20.25)
arr(ax, 39, 20.25, 50, 20.25, "termina", fs=8.5, off=(0, 1.5))
box(ax, 30, 10, 17, 4, "Cola del dispositivo", fc="white", fs=8.5)
box(ax, 30, 2, 17, 4, "Cola de sucesos", fc="white", fs=8.5)
arr(ax, 34.5, 18, 34.5, 14)
ax.text(35.5, 16, "petición de E/S", fontsize=8.5, color=DK, va="center")
ax.plot([39, 55, 55, 47], [19, 19, 4, 4], color=DK, lw=1.2); arr(ax, 51, 4, 47, 4)
ax.text(56, 11, "espera un\nsuceso o un hijo", fontsize=8.5, color=DK)
ax.plot([30, 25, 25, 12, 12], [12, 12, 12, 12, 17], color=GN, lw=1.2); arr(ax, 12, 16.5, 12, 18, c=GN)
ax.plot([30, 8, 8], [4, 4, 17], color=GN, lw=1.2); arr(ax, 8, 16.5, 8, 18, c=GN)
ax.plot([34, 34, 18, 18], [22.5, 25.5, 25.5, 23.5], color=OR, lw=1.2); arr(ax, 18, 25.2, 18, 22.5, c=OR)
ax.text(26, 26.3, "fin del cuanto (expulsión)", fontsize=8, color=OR, ha="center")
save(f, "t4_colas")

# FCFS
gantt("t4_fcfs", [("Orden P1,P2,P3", [("P1", 0, 24), ("P2", 24, 27), ("P3", 27, 30)]),
                  ("Orden P2,P3,P1", [("P2", 0, 3), ("P3", 3, 6), ("P1", 6, 30)])], ticks=[0, 3, 6, 24, 27, 30])
gantt("t4_sjf", [("SJF", [("P1", 0, 7), ("P3", 7, 8), ("P2", 8, 12), ("P4", 12, 16)]),
                 ("SRTF", [("P1", 0, 2), ("P2", 2, 4), ("P3", 4, 5), ("P2", 5, 7), ("P4", 7, 11), ("P1", 11, 16)])], ticks=[0, 2, 4, 5, 7, 8, 11, 12, 16])
gantt("t4_prio", [("Prioridades", [("P2", 0, 1), ("P5", 1, 6), ("P1", 6, 16), ("P3", 16, 18), ("P4", 18, 19)])])
gantt("t4_rr", [("RR, q = 4", [("P1", 0, 4), ("P2", 4, 7), ("P3", 7, 11), ("P1", 11, 15), ("P3", 15, 19), ("P1", 19, 23), ("P3", 23, 26), ("P1", 26, 30)])])

# colas multinivel realimentadas
f, ax = fig(6.5, 2.2)
for i, (t, c) in enumerate([("Q0: RR, q = 8 ms", LT2), ("Q1: RR, q = 16 ms", LT), ("Q2: FCFS", "white")]):
    y = 15 - i * 6.5
    box(ax, 14, y, 22, 4, t, fc=c, fs=9)
    if i < 2:
        arr(ax, 25, y, 25, y - 2.5, c=OR); ax.text(26.5, y - 1.7, "agota su cuanto: baja", fontsize=8.5, color=OR)
arr(ax, 3, 17, 14, 17, "entra", fs=8.5, off=(0, 1.3))
ax.text(38, 17, "más prioridad,\nráfagas cortas\n(interactivos)", fontsize=8, color=DK, va="center")
ax.text(38, 4, "menos prioridad,\nprocesos largos", fontsize=8, color=GR, va="center")
save(f, "t4_multinivel")

# tarea periódica
f, ax = fig(6.3, 1.6)
ax.plot([2, 60], [4, 4], color="black", lw=1.1); arr(ax, 59, 4, 62, 4); ax.text(63, 4, "t", fontsize=9, va="center")
for k in range(3):
    x = 4 + k * 18
    arr(ax, x, 12, x, 4.3, c=OR)
    ax.add_patch(Rectangle((x + 1, 4), 6, 4, fc=MD, ec=DK)); ax.text(x + 4, 6, "C", ha="center", va="center", color="white")
arr(ax, 4, 13.5, 22, 13.5, style="<|-|>", c=DK); ax.text(13, 14.6, "T = D", ha="center", fontsize=9, color=DK)
ax.text(4, 1, "0", ha="center", fontsize=8); ax.text(22, 1, "T", ha="center", fontsize=8); ax.text(40, 1, "2T", ha="center", fontsize=8)
save(f, "t4_tarea")

# RM ejemplo
gantt("t4_rm", [("τ1 (1,4)", [("τ1", 0, 1), ("τ1", 4, 5), ("τ1", 8, 9)]),
                ("τ2 (2,6)", [("τ2", 1, 3), ("τ2", 6, 8)]),
                ("τ3 (3,12)", [("τ3", 3, 4), ("τ3", 5, 6), ("τ3", 9, 10)])], ticks=list(range(13)),
      marks=[(0, 0, OR), (4, 0, OR), (8, 0, OR), (0, 1, OR), (6, 1, OR), (0, 2, OR)], deadlines=[(12, 2, RD)], xmax=12.2)
# EDF vs RM
gantt("t4_edf", [("RM", [("τ1", 0, 2), ("τ2", 2, 5), ("τ1", 5, 7), ("τ2", 7, 8, RD)]),
                 ("EDF", [("τ1", 0, 2), ("τ2", 2, 6), ("τ1", 6, 8), ("τ2", 8, 10)])], ticks=[0, 2, 5, 6, 7, 8, 10],
      deadlines=[(7, 0, RD)])
print("ok")
