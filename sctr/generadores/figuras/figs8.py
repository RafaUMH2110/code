from figbase import *

# estados mutex
f, ax = fig(6.3, 1.7)
box(ax, 6, 5, 12, 6, "LIBRE", fc=LT, fs=10, bold=True, r=2.5)
box(ax, 38, 5, 14, 6, "OCUPADO\n(propietario T)", fc=MD, tc="white", fs=9, bold=True, r=2.5)
arr(ax, 18, 10, 38, 10, "lock", fs=9, rad=-0.2, off=(0, 3.4))
arr(ax, 38, 6, 18, 6, "unlock (solo el propietario)", fs=8.5, rad=-0.2, off=(0, -3.6))
arr(ax, 49.5, 5, 41, 5, c=RD, rad=-0.9)
ax.text(45, -1.2, "lock de otro thread:\nse bloquea en la cola", fontsize=8.5, color=RD, ha="center", va="center")
save(f, "t8_mutex_estados")

# cond_wait
f, ax = fig(6.3, 1.9)
for i, (t, c) in enumerate([("1. libera\nel mutex", LT2), ("2. se bloquea en\nla condición", "#FBE5D6"), ("3. al despertar,\nreadquiere el mutex", LT2)]):
    box(ax, 2 + i * 21, 6, 17, 8, t, fc=c, fs=8.5)
    if i < 2: arr(ax, 19 + i * 21, 10, 23 + i * 21, 10)
ax.text(32, 17, "pthread_cond_wait(&c, &m)", ha="center", fontsize=9, color=DK, fontweight="bold")
ax.text(31.5, 1, "signal o broadcast de otro thread", ha="center", fontsize=8, color=GN)
arr(ax, 31.5, 2.6, 31.5, 6, c=GN)
save(f, "t8_condwait")

# inversión con y sin herencia
gantt("t8_herencia", [
    ("H sin herencia", [("H", 2, 3, RD), ("", 3, 10.5, "idle"), ("H", 10.5, 12.5, RD)]),
    ("M sin herencia", [("M", 4, 9, OR)]),
    ("L sin herencia", [("L·m", 1, 2, GN), ("L·m", 3, 4, GN), ("L·m", 9, 10.5, GN)]),
    ("H con herencia", [("H", 2, 3, RD), ("", 3, 5.5, "idle"), ("H", 5.5, 7.5, RD)]),
    ("M con herencia", [("M", 7.5, 12.5, OR)]),
    ("L con herencia", [("L·m", 1, 2, GN), ("L (prio H)", 3, 5.5, "#2E7D32")]),
], ticks=[0, 1, 2, 3, 4, 5.5, 7.5, 9, 10.5, 12.5], w=5.4, rowh=0.33, xlabel="L·m: L con el mutex tomado · M se activa en t = 4\ndiscontinuo: H bloqueada en el mutex")

# dos tipos de semáforos
f, ax = fig(6.3, 2.0)
ax.add_patch(FancyBboxPatch((1, 2), 28, 17, boxstyle="round,pad=0,rounding_size=1", fc="#F2F7FC", ec=DK))
ax.text(15, 16.5, "No nombrado: sem_t s;", ha="center", fontsize=9, fontweight="bold", color=DK)
box(ax, 3, 10.5, 7, 4, "T1", fc=LT2, fs=8.5); box(ax, 20, 10.5, 7, 4, "T2", fc=LT2, fs=8.5)
box(ax, 11.5, 3.3, 7, 3.6, "s", fc="#FBE5D6", ec=OR, fs=9)
arr(ax, 8, 10.5, 12.5, 6.9, style="<|-|>"); arr(ax, 22, 10.5, 17.5, 6.9, style="<|-|>")
ax.text(15, 0.5, "sem_init(&s, 0, v) · threads de un proceso", ha="center", fontsize=8, color=GR)
ax.add_patch(FancyBboxPatch((34, 2), 28, 17, boxstyle="round,pad=0,rounding_size=1", fc="#F2F7FC", ec=DK))
ax.text(48, 16.5, "Nombrado: \"/sctr_sc\"", ha="center", fontsize=9, fontweight="bold", color=DK)
box(ax, 35.5, 10.5, 9.5, 4, "proceso A", fc=LT2, fs=8.5); box(ax, 51, 10.5, 9.5, 4, "proceso B", fc=LT2, fs=8)
box(ax, 39.5, 3.3, 17, 3.6, "/dev/shm/sem.sctr_sc", fc="#FBE5D6", ec=OR, fs=8)
arr(ax, 40, 10.5, 43, 6.9, style="<|-|>"); arr(ax, 56, 10.5, 53, 6.9, style="<|-|>")
ax.text(48, 0.5, "sem_open · procesos sin relación", ha="center", fontsize=8, color=GR)
save(f, "t8_tipos_sem")

# ciclo de vida nombrado
f, ax = fig(6.3, 1.4)
for i, (a, b) in enumerate([("sem_open", "crear / abrir"), ("sem_wait\nsem_post", "uso"), ("sem_close", "cada proceso"), ("sem_unlink", "una vez (nombre)")]):
    box(ax, 1 + i * 16, 4, 12, 6, a, fc=MD if i in (0, 3) else LT2, tc="white" if i in (0, 3) else "black", fs=8.5)
    ax.text(7 + i * 16, 1.5, b, ha="center", fontsize=8, color=GR)
    if i < 3: arr(ax, 13 + i * 16, 7, 17 + i * 16, 7)
save(f, "t8_ciclo_sem")

# secuenciación
f, ax = fig(6.3, 2.5)
ax.plot([10, 10], [1, 18], color=DK, lw=1, zorder=0); ax.plot([50, 50], [1, 18], color=GN, lw=1, zorder=0)
box(ax, 3, 18, 14, 3.5, "Padre (impares)", fc=LT, fs=8.5); box(ax, 43, 18, 14, 3.5, "Hijo (pares)", fc="#E2EFDA", ec=GN, fs=8.5)
y = 15
for k in range(3):
    ax.text(9, y, f"wait(S1) · {2 * k + 1}", ha="right", fontsize=8, color=DK)
    arr(ax, 10.5, y - 0.3, 49.5, y - 2.2, None, c=MD, fs=7.5, off=(0, 1.2))
    ax.text(51, y - 2.5, f"wait(S2) · {2 * k + 2}", fontsize=8, color=GN)
    arr(ax, 49.5, y - 3, 10.5, y - 4.8, None, c=GN, fs=7.5, off=(0, -1.4))
    y -= 5
ax.text(30, 23.5, "S1 = 1 (el padre empieza) · S2 = 0 (el hijo espera)", ha="center", fontsize=8.5, color=OR)
ax.text(30, -2, "azul: post(S2) del padre · verde: post(S1) del hijo", ha="center", fontsize=8, color=GR)
save(f, "t8_secuencia")

# timedwait
f, ax = fig(6.3, 1.6)
ax.plot([2, 60], [4, 4], color="black", lw=1); ax.text(61, 4, "t", fontsize=9, va="center")
arr(ax, 6, 12, 6, 4.3, c=MD); ax.text(6, 13, "sem_timedwait", ha="center", fontsize=8, color=MD)
ax.add_patch(Rectangle((6, 4), 24, 3, fc="white", ec=GR, ls="--")); ax.text(18, 5.5, "bloqueado esperando el dato", ha="center", va="center", fontsize=8, color=GR)
ax.plot([30, 30], [2, 11], color=RD, ls="--", lw=1.4); ax.text(30, 12, "plazo absoluto\n(ahora + 150 ms)", ha="center", fontsize=8, color=RD)
ax.add_patch(Rectangle((30.5, 4), 10, 3, fc=OR)); ax.text(35.5, 5.5, "acción segura", ha="center", va="center", fontsize=8, color="white")
arr(ax, 47, 12, 47, 4.3, c=GN); ax.text(47, 13, "llega el dato (tarde)", ha="center", fontsize=8, color=GN)
ax.text(30, 0.3, "ETIMEDOUT", ha="center", fontsize=8, color=RD)
save(f, "t8_timedwait")
print("ok")
