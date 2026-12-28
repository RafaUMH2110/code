from figbase import *

# proceso con tres threads
f, ax = fig(6.3, 2.6)
ax.add_patch(FancyBboxPatch((2, 2), 56, 22, boxstyle="round,pad=0,rounding_size=1", fc="#F2F7FC", ec=DK))
ax.text(30, 25.2, "Proceso", ha="center", fontweight="bold", color=DK)
box(ax, 4, 17.5, 52, 4.5, "Código · Datos globales · Heap · Ficheros abiertos (compartido)", fc=LT2, fs=8.5)
for i, t in enumerate(["Adquisición", "Control", "Comunicación"]):
    x = 5 + i * 17.5
    ax.text(x + 7, 14.8, t, ha="center", fontsize=9, color=MD, fontweight="bold")
    for j, c in enumerate(["Pila", "Registros", "TID, prioridad"]):
        box(ax, x, 10.5 - j * 3.6, 14, 3, c, fc="white", fs=8)
ax.text(30, 0.3, "privado de cada thread", ha="center", fontsize=8, color=GR)
save(f, "t5_proceso")

# ciclo de vida
f, ax = fig(6.5, 2.8)
P = {"Creado": (1, 20, 9), "Preparado": (15, 20, 11), "En ejecución": (33, 20, 12.5), "Terminado\n(espera join)": (51, 19.5, 13), "Bloqueado": (24, 3, 11), "Liberado": (51, 3, 13)}
for k, (x, y, w) in P.items():
    box(ax, x, y, w, 5 if "\n" not in k else 6, k, fc=MD if k == "En ejecución" else ("#D9D9D9" if k.startswith("Terminado") else LT), tc="white" if k == "En ejecución" else "black", fs=8.5, r=2.2)
arr(ax, 10, 22.5, 15, 22.5)
arr(ax, 26, 24, 33, 24, "planificador", fs=8, rad=-0.3, off=(0, 3))
arr(ax, 33, 21, 26, 21, "expulsión", fs=8, rad=-0.3, off=(0, -2.8))
arr(ax, 45.5, 22.5, 51, 22.5); ax.text(48.2, 26, "return o\npthread_exit", fontsize=8, color=DK, ha="center")
arr(ax, 37, 20, 33, 8, "join, lock,\nsleep…", fs=8, off=(5, 0))
arr(ax, 27, 8, 21, 20, "evento", fs=8, off=(-3.5, 0))
arr(ax, 57.5, 19.5, 57.5, 8, "join o\ndetached", fs=8, off=(4.5, 0))
save(f, "t5_ciclo")

# paso de parámetros
f, ax = fig(6.5, 2.4)
ax.text(14, 22, "Incorrecto: &i", ha="center", fontsize=9.5, fontweight="bold", color=RD)
box(ax, 9, 9, 10, 5, "i (main)", fc="#FBE5D6", ec=RD, fs=9)
for j in range(3):
    box(ax, 1 + j * 9.5, 1, 8, 3.5, f"T{j}", fc="white", fs=8.5)
    arr(ax, 5 + j * 9.5, 4.5, 14, 9, c=RD)
ax.text(14, 17, "todos leen la misma variable,\nque sigue cambiando", ha="center", fontsize=8, color=RD)
ax.text(47, 22, "Correcto: param[i]", ha="center", fontsize=9.5, fontweight="bold", color=GN)
for j in range(3):
    box(ax, 34 + j * 9.5, 9, 8, 5, f"param[{j}]", fc=LT2, fs=8)
    box(ax, 34 + j * 9.5, 1, 8, 3.5, f"T{j}", fc="white", fs=8.5)
    arr(ax, 38 + j * 9.5, 4.5, 38 + j * 9.5, 9, c=GN)
ax.text(47, 17, "una estructura por thread,\nviva mientras el thread la use", ha="center", fontsize=8, color=GN)
save(f, "t5_param")

# cancelación diferida
f, ax = fig(6.5, 1.9)
ax.plot([2, 62], [5, 5], color="black", lw=1); ax.text(62.8, 5, "t", fontsize=9, va="center")
for x in [4, 12, 20]:
    ax.add_patch(Rectangle((x, 5), 6, 4, fc=MD, ec="white")); ax.plot([x + 6.6] * 2, [4.3, 9.7], color=GN, lw=2)
arr(ax, 23, 16, 23, 9.6, c=RD); ax.text(23, 17, "pthread_cancel(th)", ha="center", fontsize=8.5, color=RD)
ax.add_patch(Rectangle((27.2, 5), 4, 4, fc=OR, ec="white")); ax.text(29.2, 10.5, "limpieza", ha="center", fontsize=8, color=OR)
ax.text(34, 7, "el thread termina: pthread_join\ndevuelve PTHREAD_CANCELED", fontsize=8, color=DK, va="center")
ax.text(3, 1.8, "azul: cálculo · verde: pthread_testcancel() (punto de cancelación)", fontsize=8, color=GN)
save(f, "t5_cancel")

# relativo vs absoluto
f, axs = plt.subplots(2, 1, figsize=(6.5, 2.2), sharex=True)
for ax, rel in zip(axs, [True, False]):
    ax.set_xlim(0, 53); ax.set_ylim(0, 2); ax.set_yticks([]); ax.spines[["top", "right", "left"]].set_visible(False)
    for k in range(6):
        ax.axvline(k * 10, color=OR, ls=":", lw=1)
        x = k * (10 + 2.2) if rel else k * 10
        if x < 53:
            ax.add_patch(Rectangle((x + 0.3, 0.4), 2.2, 1.1, fc=MD if rel else GN))
    ax.set_title(("Relativo, sleep(T): el periodo real es T + C + latencia y el error se acumula" if rel else
                  "Absoluto, clock_nanosleep(TIMER_ABSTIME): activaciones en kT"), fontsize=8.5, loc="left", color=DK)
axs[1].set_xticks([0, 10, 20, 30, 40, 50], ["0", "T", "2T", "3T", "4T", "5T"])
f.tight_layout(); save(f, "t5_deriva")
print("ok")
