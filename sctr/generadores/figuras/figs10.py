from figbase import *
import numpy as np

# REALTIME vs MONOTONIC
f, ax = plt.subplots(figsize=(5.2, 2.3))
t = np.linspace(0, 10, 300)
rt = np.where(t < 4, t, np.where(t < 7, t - 2.2, t - 2.2 + 3.0))
ax.plot(t, t + 0.3, color=GN, lw=2, label="CLOCK_MONOTONIC: nunca retrocede")
ax.plot(t, rt + 1.6, color=OR, lw=2, label="CLOCK_REALTIME: salta con date / NTP")
ax.annotate("ajuste hacia atrás", (4, 3.6), (1.2, 7.5), fontsize=8, color=OR, arrowprops=dict(arrowstyle="-|>", color=OR))
ax.annotate("ajuste hacia delante", (7.05, 8.0), (7.6, 4.0), fontsize=8, color=OR, arrowprops=dict(arrowstyle="-|>", color=OR))
ax.set_xlabel("tiempo real", fontsize=9); ax.set_ylabel("valor del reloj", fontsize=9)
ax.set_xticks([]); ax.set_yticks([]); ax.spines[["top", "right"]].set_visible(False)
ax.legend(fontsize=7.5, frameon=False, loc="upper left")
f.tight_layout(); save(f, "t10_relojes")

# deriva medida
f, ax = plt.subplots(figsize=(5.6, 2.3))
k = np.arange(0, 201)
ax.plot(k, k * 431.7 / 200, color=OR, lw=2, label="retardo relativo (nanosleep)")
ax.plot(k, np.full_like(k, 0.09, dtype=float), color=GN, lw=2, label="retardo absoluto (TIMER_ABSTIME)")
ax.text(200, 431.7, " 431,7 ms", fontsize=8, color=OR, va="center"); ax.text(200, 18, " 0,09 ms", fontsize=8, color=GN, va="center")
ax.set_xlabel("periodo k (T = 10 ms, C = 2 ms)", fontsize=8.5); ax.set_ylabel("desfase acumulado (ms)", fontsize=8.5)
ax.tick_params(labelsize=8); ax.spines[["top", "right"]].set_visible(False); ax.set_xlim(0, 225)
ax.grid(axis="y", color="#E0E0E0", lw=0.6); ax.legend(fontsize=7.5, frameon=False, loc="upper left")
f.tight_layout(); save(f, "t10_deriva")

# timeout por ciclos
f, ax = fig(6.3, 1.7)
ax.plot([2, 62], [5, 5], color="black", lw=1)
res = [True, False, True, True, False, False]
for i, ok in enumerate(res):
    x = 3 + i * 10
    ax.plot([x, x], [4, 13], color=GR, lw=0.8, ls=":")
    ax.add_patch(Rectangle((x, 5), 5, 3, fc="white", ec=MD, ls="--"))
    ax.plot([x + 5, x + 5], [4, 9], color=RD, lw=1.2)
    if ok:
        arr(ax, x + 3, 12, x + 3, 8.2, c=GN); ax.text(x + 3, 13, "dato", ha="center", fontsize=7.5, color=GN)
    else:
        ax.add_patch(Rectangle((x + 5, 5), 3, 3, fc=OR)); ax.text(x + 6.5, 2.5, "ETIMEDOUT", ha="center", fontsize=7.5, color=OR)
    ax.text(x + 2.5, 0.5, f"ciclo {i + 1}", ha="center", fontsize=7.5, color=DK)
ax.text(32, 16, "espera de hasta 50 ms (línea roja: límite absoluto) · naranja: usar el último valor", ha="center", fontsize=8, color=DK)
save(f, "t10_timeout")

# ciclo de vida temporizador
f, ax = fig(6.3, 1.6)
items = [("timer_create", "reloj + sigevent"), ("timer_settime", "itimerspec, 0 o\nTIMER_ABSTIME"), ("expiraciones", "señal, thread\no nada"), ("timer_delete", "destruir")]
for i, (a, b) in enumerate(items):
    box(ax, 1 + i * 16, 7, 12.5, 5, a, fc=MD if i in (0, 3) else LT2, tc="white" if i in (0, 3) else "black", fs=8.5)
    ax.text(7.25 + i * 16, 3.3, b, ha="center", fontsize=8, color=GR, va="center")
    if i < 3: arr(ax, 13.5 + i * 16, 9.5, 17 + i * 16, 9.5)
arr(ax, 39.25, 15.4, 39.25, 12, c=OR)
ax.text(39.25, 16.4, "timer_getoverrun: expiraciones perdidas", fontsize=8, color=OR, ha="center")
save(f, "t10_timer")

# temporizador con señal
f, ax = fig(6.3, 1.8)
ax.plot([2, 62], [5, 5], color="black", lw=1); ax.text(62.8, 5, "t", fontsize=9, va="center")
for k in range(5):
    x = 6 + k * 11
    arr(ax, x, 13, x, 5.3, c=RD)
    ax.add_patch(Rectangle((x + 1, 5), 5, 3.5, fc=MD)); ax.text(x + 3.5, 6.75, "tarea", ha="center", va="center", fontsize=8, color="white")
ax.text(6, 13.6, "SIGRTMIN", ha="center", fontsize=8, color=RD)
arr(ax, 6, 16.2, 17, 16.2, style="<|-|>", c=DK); ax.text(11.5, 17, "100 ms", ha="center", fontsize=8, color=DK)
ax.text(32, 1.2, "la tarea espera con sigwaitinfo (señal bloqueada, sin manejador)", ha="center", fontsize=8, color=GR)
save(f, "t10_senal")
print("ok")
