from figbase import *

# clases de prioridad
f, ax = fig(6.3, 2.6)
rows = [("SCHED_DEADLINE (Linux)", "EDF: runtime, deadline, period", "#7030A0"), ("SCHED_FIFO   1 … 99", "Prioridades fijas, sin cuanto", DK),
        ("SCHED_RR   1 … 99", "Prioridades fijas con cuanto", MD), ("SCHED_OTHER   0", "Tiempo compartido (nice), por defecto", "#9DC3E6")]
for i, (a, b, c) in enumerate(rows):
    y = 19 - i * 5.3 - (1.2 if i == 3 else 0)
    box(ax, 8, y, 25, 4.3, a, fc=c, tc="white" if i < 3 else "black", fs=8, bold=True)
    ax.text(35, y + 2.15, b, va="center", fontsize=8.5, color=DK)
arr(ax, 4, 2, 4, 23, c=OR); ax.text(2.6, 12.5, "más prioridad", rotation=90, va="center", fontsize=8.5, color=OR)
ax.plot([7, 64], [7.4, 7.4], color=GR, ls="--", lw=0.8)
save(f, "t6_clases")

gantt("t6_fifo_rr", [("FIFO", [("A", 0, 300), ("B", 300, 600)]),
                     ("RR (q = 100 ms)", [("A", 0, 100), ("B", 100, 200), ("A", 200, 300), ("B", 300, 400), ("A", 400, 500), ("B", 500, 600)])],
      ticks=[0, 100, 200, 300, 400, 500, 600], xlabel="t (ms) · dos threads de prioridad 10 en la CPU 0, 300 ms de CPU cada uno")

gantt("t6_proceso_fifo", [("Sin sleep", [("padre: 1 3 5 7 9", 0, 5, MD), ("hijo: 0 2 4 6 8", 5, 10, GN)]),
                          ("Con sleep(1)", [("1", 0, 1, MD), ("0", 1, 2, GN), ("3", 2, 3, MD), ("2", 3, 4, GN), ("5", 4, 5, MD), ("4", 5, 6, GN), ("7", 6, 7, MD), ("6", 7, 8, GN), ("9", 8, 9, MD), ("8", 9, 10, GN)])],
      ticks=[], xlabel="azul: padre (impares) · verde: hijo (pares) · ambos SCHED_FIFO, prioridad 17, CPU 0")

# SCHED_DEADLINE
f, ax = fig(6.3, 1.8)
ax.plot([2, 60], [5, 5], color="black", lw=1); ax.text(61, 5, "t", fontsize=9, va="center")
for k in range(2):
    x0 = 4 + k * 26
    arr(ax, x0, 13, x0, 5.3, c=OR)
    ax.add_patch(Rectangle((x0 + 2.8 + k * 6, 5), 6.4, 4, fc=MD, ec=DK)); ax.text(x0 + 6 + k * 6, 7, "runtime", ha="center", va="center", fontsize=7.5, color="white")
    ax.plot([x0 + 20] * 2, [3.5, 11], color=RD, ls="--", lw=1.3)
arr(ax, 4, 15.5, 30, 15.5, style="<|-|>", c=OR); ax.text(17, 16.5, "period = 10 ms", ha="center", fontsize=8, color=OR)
arr(ax, 4, 1.5, 24, 1.5, style="<|-|>", c=RD); ax.text(14, -0.3, "deadline (relativo)", ha="center", fontsize=8, color=RD)
ax.text(36, 14, "runtime ≤ deadline ≤ period\nel núcleo reserva runtime en cada periodo (CBS)", fontsize=8, color=DK)
save(f, "t6_deadline")

# esqueleto tarea RT
f, ax = fig(6.3, 1.6)
for i, (t, c) in enumerate([("1. mlockall:\nmemoria\nen RAM", LT), ("2. thread\nSCHED_FIFO,\nprioridad 80", LT2), ("3. afinidad:\nCPU\naislada", LT), ("4. bucle\nperiódico\nTIMER_ABSTIME", MD)]):
    box(ax, 1 + i * 16.5, 4, 13.2, 7, t, fc=c, tc="white" if c == MD else "black", fs=8)
    if i < 3: arr(ax, 14.2 + i * 16.5, 7.5, 17.5 + i * 16.5, 7.5)
save(f, "t6_esqueleto")
print("ok")
