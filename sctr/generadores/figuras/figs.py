from figbase import *


# ============ TEMA 1 ============
def t1_respuesta():
    f, ax = fig(6.5, 1.9)
    ax.plot([3, 62], [6, 6], color="black", lw=1.2)
    arr(ax, 61, 6, 64, 6)
    ax.text(65, 6, "t", fontsize=10, va="center")
    arr(ax, 8, 15, 8, 6.4, c=MD)
    ax.text(8, 16.5, "estímulo", ha="center", color=MD)
    arr(ax, 34, 6.4, 34, 15, c=GN)
    ax.text(34, 16.5, "respuesta", ha="center", color=GN)
    ax.plot([48, 48], [3, 16], color=OR, ls="--", lw=1.5)
    ax.text(48, 17, "plazo (deadline)", ha="center", color=OR)
    arr(ax, 8, 10, 34, 10, style="<|-|>", c=GN)
    ax.text(21, 11.6, "tiempo de respuesta R", ha="center", color=GN, fontsize=9)
    arr(ax, 8, 2.5, 48, 2.5, style="<|-|>", c=OR)
    ax.text(28, 0.6, "plazo relativo D", ha="center", color=OR, fontsize=9)
    ax.text(52, 11, "R ≤ D", fontsize=10, color=DK, fontweight="bold")
    save(f, "t1_respuesta")


def t1_utilidad():
    f, axs = plt.subplots(1, 3, figsize=(6.5, 2.1))
    titles = ["Estricto (hard)", "Firme (firm)", "No estricto (soft)"]
    for i, ax in enumerate(axs):
        ax.set_xlim(0, 10); ax.set_ylim(-1.4, 1.5)
        ax.spines[["top", "right"]].set_visible(False)
        ax.spines["bottom"].set_position("zero")
        ax.set_xticks([]); ax.set_yticks([])
        ax.plot([5, 5], [-1.4, 1.12], color=OR, ls="--", lw=1.2)
        ax.plot([0, 5], [1, 1], color=DK, lw=2.2)
        if i == 0:
            ax.plot([5, 5], [1, -1.2], color=RD, lw=2.2); ax.plot([5, 10], [-1.2, -1.2], color=RD, lw=2.2)
            ax.text(7.5, -0.9, "−∞ (fallo)", ha="center", color=RD, fontsize=8)
        elif i == 1:
            ax.plot([5, 5], [1, 0], color=DK, lw=2.2); ax.plot([5, 10], [0, 0], color=DK, lw=2.2)
            ax.text(7.5, 0.25, "valor nulo", ha="center", color=DK, fontsize=8)
        else:
            ax.plot([5, 9, 10], [1, 0, 0], color=DK, lw=2.2)
            ax.text(7.8, 0.8, "valor\ndecreciente", ha="center", color=DK, fontsize=8)
        ax.set_title(titles[i], fontsize=10, color=DK)
        ax.text(5, 1.2, "plazo", color=OR, fontsize=8, ha="center")
        ax.text(5, -1.68, "instante de entrega", ha="center", fontsize=8)
        if i == 0: ax.set_ylabel("utilidad", fontsize=8)
    f.tight_layout()
    save(f, "t1_utilidad")


def t1_dosplazos():
    f, ax = fig(6.5, 1.5)
    ax.plot([3, 62], [4, 4], color="black", lw=1.2); arr(ax, 61, 4, 64, 4)
    ax.text(64, 2.3, "t (ms)", fontsize=9)
    arr(ax, 6, 12, 6, 4.3, c=MD); ax.text(6, 13, "evento", ha="center", color=MD, fontsize=9)
    ax.add_patch(Rectangle((6, 4), 12, 4, fc=LT2, ec=MD)); ax.text(12, 6, "óptima", ha="center", va="center", fontsize=8.5)
    ax.add_patch(Rectangle((18, 4), 36, 4, fc="#FBE5D6", ec=OR)); ax.text(36, 6, "degradado, pero sin daño", ha="center", va="center", fontsize=8.5)
    for x, t, c in [(18, "50 ms\nno estricto", MD), (54, "200 ms\nestricto", RD)]:
        ax.plot([x, x], [2, 11], color=c, ls="--", lw=1.4); ax.text(x, 12.2, t, ha="center", color=c, fontsize=8.5)
    ax.text(58, 6, "fallo", color=RD, fontsize=8.5, va="center")
    save(f, "t1_dosplazos")


def t1_lazo():
    f, ax = fig(7.0, 2.7)
    ax.add_patch(FancyBboxPatch((1, 7.5), 39, 19.5, boxstyle="round,pad=0,rounding_size=1", fc="#F2F7FC", ec=MD, ls="--"))
    ax.text(2.5, 24.6, "COMPUTADOR", fontsize=9, color=MD, fontweight="bold")
    ax.text(-2.5, 18, "R*", fontsize=9, ha="center", va="center"); arr(ax, -1, 18, 5.2, 18)
    ax.add_patch(Circle((7, 18), 1.8, fc="white", ec=DK, zorder=3)); ax.text(7, 18, "Σ", ha="center", va="center", zorder=5)
    box(ax, 13, 15.5, 10, 5, "Controlador", fs=9)
    arr(ax, 8.8, 18, 13, 18, "e*", fs=8.5, off=(-0.4, 1.4))
    box(ax, 30, 15.5, 7, 5, "D/A", fc=LT2, fs=9)
    arr(ax, 23, 18, 30, 18, "u*", fs=8.5, off=(-1.6, 1.4))
    box(ax, 46, 15.5, 8.5, 5, "Actuador", fc="white", fs=9)
    arr(ax, 37, 18, 46, 18, "u(t)", fs=8.5, off=(1.2, 1.4))
    box(ax, 58.5, 15.5, 8.5, 5, "Proceso", fc="white", fs=9)
    arr(ax, 54.5, 18, 58.5, 18)
    arr(ax, 67, 18, 73, 18); ax.text(73.6, 18, "Y(t)", fontsize=9, va="center")
    box(ax, 52, 1.5, 9, 4.5, "Sensor", fc="white", fs=9)
    ax.plot([70, 70], [18, 3.75], color=DK, lw=1.3); ax.plot([70], [18], "o", color=DK, ms=3.5); arr(ax, 70, 3.75, 61, 3.75)
    box(ax, 30, 9, 7, 4.5, "A/D", fc=LT2, fs=9)
    ax.plot([52, 43, 43], [3.75, 3.75, 11.2], color=DK, lw=1.3); arr(ax, 43, 11.2, 37, 11.2)
    ax.text(47.5, 5.2, "Ys(t)", fontsize=8.5, ha="center", va="center", color=DK)
    ax.plot([30, 7], [10.3, 10.3], color=DK, lw=1.3); arr(ax, 7, 10.3, 7, 16.2)
    ax.text(17, 11.7, "Ys*", fontsize=8.5, ha="center", va="center", color=DK); ax.text(8.2, 14.4, "−", fontsize=11, va="center")
    box(ax, 22, 22.2, 15, 3.6, "Reloj TR (periodo T)", fc="white", ec=OR, fs=8.5, tc=OR)
    arr(ax, 33.5, 22.2, 33.5, 20.5, c=OR)
    ax.plot([26.5, 26.5], [22.2, 12.3], color=OR, lw=1.3, ls="--"); arr(ax, 26.5, 12.3, 30, 12.3, c=OR)
    save(f, "t1_lazo")


def t1_periodo():
    f, ax = fig(6.5, 1.9)
    ax.plot([2, 63], [5, 5], color="black", lw=1.2); arr(ax, 62, 5, 65, 5)
    for k, x in enumerate([5, 33, 61]):
        ax.plot([x, x], [3, 16], color=OR, ls="--", lw=1.2)
        ax.text(x, 17, ["kT", "(k+1)T", "(k+2)T"][k], ha="center", color=OR, fontsize=9)
    for x0 in [5, 33]:
        ax.add_patch(Rectangle((x0, 5), 1.5, 5, fc=GR, ec=GR))
        ax.add_patch(Rectangle((x0 + 1.5, 5), 9, 5, fc=MD, ec=DK)); ax.text(x0 + 6, 7.5, "A/D + C", ha="center", va="center", color="white", fontsize=8)
        ax.add_patch(Rectangle((x0 + 10.5, 5), 3.5, 5, fc=DK, ec=DK)); ax.text(x0 + 12.25, 7.5, "D/A", ha="center", va="center", color="white", fontsize=7.5)
        if x0 == 5:
            ax.add_patch(Rectangle((x0 + 15, 5), 11, 3, fc=LT, ec=MD)); ax.text(x0 + 20.5, 6.5, "supervisión", ha="center", va="center", fontsize=8)
    ax.annotate("latencia", (5.75, 10), (8.5, 12.6), fontsize=8.5, color=GR, va="center", arrowprops=dict(arrowstyle="-", color=GR, shrinkB=0))
    arr(ax, 5, 1.8, 33, 1.8, style="<|-|>", c=OR); ax.text(19, 0.2, "periodo T = plazo", ha="center", color=OR, fontsize=8.5)
    save(f, "t1_periodo")


def t1_estructura():
    f, ax = fig(6.5, 3.2)
    ax.add_patch(FancyBboxPatch((17, 4), 30, 26, boxstyle="round,pad=0,rounding_size=1", fc="#F2F7FC", ec=DK, lw=1.5))
    ax.text(32, 28, "Computador de tiempo real", ha="center", fontweight="bold", color=DK)
    box(ax, 20, 19, 11, 6, "Control\ndigital", fc=MD, tc="white", fs=9, bold=True)
    box(ax, 33, 19, 11, 6, "Registro\nde datos", fs=9)
    box(ax, 20, 11, 11, 6, "Supervisión", fs=9)
    box(ax, 33, 11, 11, 6, "Interfaz de\noperador", fs=9)
    box(ax, 22, 5, 20, 4, "Reloj de tiempo real", fc="white", ec=OR, tc=OR, fs=8.5)
    box(ax, 1, 18, 11, 7, "Interfaz\nA/D, D/A", fc=LT2, fs=9)
    box(ax, 1, 6, 11, 7, "Sistema\ncontrolado", fc="white", fs=9)
    arr(ax, 6.5, 13, 6.5, 18, style="<|-|>"); arr(ax, 12, 21.5, 20, 21.5, style="<|-|>")
    box(ax, 52, 21, 12, 5, "Base de datos", fc="white", fs=9)
    box(ax, 52, 13.5, 12, 5, "Supervisión\nremota", fc="white", fs=9)
    box(ax, 52, 6, 12, 5, "Consola y\npantallas", fc="white", fs=9)
    arr(ax, 44, 22, 52, 23.5, style="<|-|>"); arr(ax, 47, 16, 52, 16, style="<|-|>"); arr(ax, 44, 13, 52, 8.5, style="<|-|>")
    ax.text(32, 1.3, "Azul oscuro: tarea estricta · resto: firmes o no estrictas", ha="center", fontsize=8.5, color=GR)
    save(f, "t1_estructura")


def t1_eventos_tiempo():
    f, axs = plt.subplots(2, 1, figsize=(6.5, 2.3), sharex=True)
    for ax in axs:
        ax.set_xlim(0, 100); ax.set_ylim(0, 3); ax.set_yticks([]); ax.spines[["top", "right", "left"]].set_visible(False)
    ax = axs[0]; ax.set_title("Por tiempo (time-driven): tareas lanzadas por el reloj, periodo fijo", fontsize=9, loc="left", color=DK)
    for x in range(0, 100, 20):
        ax.axvline(x, color=OR, ls=":", lw=1); ax.add_patch(Rectangle((x + 1, 0.5), 6, 1.6, fc=MD))
    ax = axs[1]; ax.set_title("Por eventos (event-driven): tareas lanzadas por interrupciones; en ráfaga el peor caso crece", fontsize=9, loc="left", color=DK)
    for x in [8, 15, 18, 21, 55, 88]:
        ax.annotate("", (x, 2.2), (x, 3.2), arrowprops=dict(arrowstyle="-|>", color=RD))
    t = 8
    for x in [8, 15, 18, 21, 55, 88]:
        s = max(x, t); ax.add_patch(Rectangle((s + 0.5, 0.5), 5, 1.6, fc=GN, ec="white")); t = s + 5.5
    ax.set_xticks([]); ax.set_xlabel("t", fontsize=9)
    f.tight_layout()
    save(f, "t1_eventos_tiempo")


def t1_so_respuesta():
    f, ax = fig(6.5, 1.8)
    ax.plot([3, 62], [5, 5], color="black", lw=1.2); arr(ax, 61, 5, 64, 5)
    arr(ax, 6, 14, 6, 5.3, c=RD); ax.text(6, 15.2, "interrupción", ha="center", color=RD, fontsize=9)
    ax.add_patch(Rectangle((6, 5), 22, 4, fc=LT2, ec=MD)); ax.text(17, 7, "determinismo (reconocer)", ha="center", va="center", fontsize=8.5)
    ax.add_patch(Rectangle((28, 5), 22, 4, fc=MD, ec=DK)); ax.text(39, 7, "sensibilidad (servir)", ha="center", va="center", color="white", fontsize=8.5)
    arr(ax, 50, 5, 50, 14, c=GN); ax.text(50, 15.2, "respuesta", ha="center", color=GN, fontsize=9)
    arr(ax, 6, 2, 50, 2, style="<|-|>", c=DK); ax.text(28, 0.2, "tiempo de respuesta a sucesos externos", ha="center", fontsize=8.5, color=DK)
    save(f, "t1_so_respuesta")


# ============ TEMA 2 ============
def t2_capas():
    f, ax = fig(6.0, 2.8)
    box(ax, 2, 21, 44, 5, "Programas de usuario (procesos)", fc="white", fs=9.5)
    box(ax, 2, 14.5, 44, 5, "Interfaz de llamadas al sistema", fc=LT2, fs=9.5)
    box(ax, 2, 8, 44, 5, "Núcleo (kernel): procesos, memoria, E/S, tiempo", fc=MD, tc="white", fs=9.5)
    box(ax, 2, 1.5, 44, 5, "Hardware (CPU, memoria, dispositivos)", fc="#D9D9D9", fs=9.5)
    ax.plot([0, 60], [20.2, 20.2], color=OR, ls="--", lw=1)
    ax.text(48, 23, "Modo usuario", fontsize=9, color=DK)
    ax.text(48, 11.5, "Modo\nprivilegiado", fontsize=9, color=DK)
    save(f, "t2_capas")


def t2_paralelismo():
    f, axs = plt.subplots(1, 2, figsize=(6.5, 1.6))
    ax = axs[0]; ax.set_title("Paralelismo (2 CPU)", fontsize=9.5, color=DK)
    ax.barh([1], [10], left=0, color=MD); ax.barh([0], [10], left=0, color=GN)
    ax.text(5, 1, "Tarea A", ha="center", va="center", color="white", fontsize=9); ax.text(5, 0, "Tarea B", ha="center", va="center", color="white", fontsize=9)
    ax.set_yticks([0, 1], ["CPU 1", "CPU 0"])
    ax = axs[1]; ax.set_title("Pseudoparalelismo (1 CPU)", fontsize=9.5, color=DK)
    for i in range(6):
        ax.barh([0.5], [10 / 6], left=i * 10 / 6, color=MD if i % 2 == 0 else GN, edgecolor="white")
        ax.text(i * 10 / 6 + 10 / 12, 0.5, "AB"[i % 2], ha="center", va="center", color="white", fontsize=9)
    ax.set_yticks([0.5], ["CPU 0"]); ax.set_ylim(-0.3, 1.3)
    for a in axs:
        a.set_xticks([]); a.set_xlabel("t", fontsize=9); a.spines[["top", "right"]].set_visible(False)
    f.tight_layout(); save(f, "t2_paralelismo")


def t2_memoria():
    f, ax = fig(4.6, 3.2)
    cols = [("Pila", LT2), ("", "white"), ("Heap (malloc)", LT2), ("Datos globales", LT), ("Código", MD)]
    y = 27.2
    for t, c in cols:
        h = 9.2 if t == "" else 4.5
        y -= h
        ax.add_patch(Rectangle((6, y), 18, h, fc=c, ec=DK))
        ax.text(15, y + h / 2, t, ha="center", va="center", fontsize=9, color="white" if c == MD else "black")
    arr(ax, 15, 22.7, 15, 19.2, c=GR); arr(ax, 15, 13.5, 15, 17, c=GR)
    ax.text(25, 26, "dir. altas", fontsize=8, color=GR); ax.text(25, 1.5, "dir. bajas", fontsize=8, color=GR)
    box(ax, 30, 9, 15, 9, "PCB\nPID, estado\nPC, registros\nprioridad", fc="white", ec=OR, fs=8.5)
    ax.text(15, 28.7, "Imagen de memoria", ha="center", fontweight="bold", color=DK, fontsize=9)
    ax.text(37.5, 19.5, "En el núcleo", ha="center", color=OR, fontsize=8.5)
    save(f, "t2_memoria")


def t2_estados():
    f, ax = fig(7.0, 2.7)
    P = {"Nuevo": (0, 18, 9), "Preparado": (17, 18, 12), "En ejecución": (39, 18, 13), "Terminado": (59, 18, 11), "Suspendido": (27.5, 2, 13)}
    for k, (x, y, w) in P.items():
        fc, tc = {"En ejecución": (MD, "white"), "Terminado": ("#D9D9D9", "black")}.get(k, (LT, "black"))
        box(ax, x, y, w, 5, k, fc=fc, tc=tc, fs=9, r=2.4)
    arr(ax, 9, 20.5, 17, 20.5, "admitido", fs=8.5, off=(0, 1.5))
    arr(ax, 28, 22.6, 40, 22.6, "elegido", fs=8.5, rad=-0.3, off=(0, 3.1))
    arr(ax, 40, 18.4, 28, 18.4, "expulsión", fs=8.5, rad=-0.3, off=(0, -3.1))
    arr(ax, 52, 20.5, 59, 20.5, "fin", fs=8.5, off=(0, 1.5))
    arr(ax, 46.5, 18, 37, 7); ax.text(44, 11.5, "espera E/S\no evento", fontsize=8.5, color=DK, va="center")
    arr(ax, 31, 7, 21.5, 18); ax.text(24, 11.5, "fin E/S\no evento", fontsize=8.5, color=DK, va="center", ha="right")
    save(f, "t2_estados")


def t2_contexto():
    f, ax = fig(6.5, 1.5)
    x = 2
    for i, p in enumerate(["P1", "P2", "P3", "P1"]):
        ax.add_patch(Rectangle((x, 5), 12, 5, fc=[MD, GN, DK, MD][i], ec="white", lw=1)); ax.text(x + 6, 7.5, p, ha="center", va="center", color="white")
        x += 12
        if i < 3:
            ax.add_patch(Rectangle((x, 5), 2.5, 5, fc=OR, ec="white")); ax.text(x + 1.25, 11.5, "t", ha="center", color=OR, fontsize=9)
            x += 2.5
    ax.plot([2, x + 2], [5, 5], color="black", lw=1)
    ax.text(x + 3, 7, "t = cambio de contexto\n(guardar PCB, cargar el\nsiguiente, actualizar colas)", fontsize=8, va="center", color=OR)
    save(f, "t2_contexto")


def t2_arbol():
    f, ax = fig(6.0, 2.4)
    N = {"init / systemd": (24, 19), "shell": (6, 11), "servicio": (24, 11), "shell ": (42.5, 11), "gcc": (2, 3), "control": (12, 3), "Z": (36, 3), "H": (49, 3)}
    for k, (x, y) in N.items():
        w = 14 if k.startswith("init") else 11 if k in ("Z", "H") else 9
        fc = {"Z": "#D9D9D9", "H": "#FBE5D6"}.get(k, LT)
        lbl = {"Z": "hijo zombie", "H": "hijo huérfano"}.get(k, k.strip())
        box(ax, x if k not in ("Z", "H") else x - 1, y, w, 4, lbl, fc=fc, fs=8.5)
    def c(a, b): ax.plot([a[0], b[0]], [a[1], b[1]], color=DK, lw=1.1)
    c((31, 19), (10.5, 15)); c((31, 19), (28.5, 15)); c((31, 19), (47, 15))
    c((10.5, 11), (6.5, 7)); c((10.5, 11), (16.5, 7)); c((47, 11), (40.5, 7)); c((47, 11), (53.5, 7))
    save(f, "t2_arbol")


def t2_threads():
    f, ax = fig(6.5, 2.8)
    def proc(x0, nth, labels, title):
        sp = 8 if nth > 1 else 6.5
        w = max(sp * nth + 2, 17)
        ax.add_patch(FancyBboxPatch((x0, 2), w, 22, boxstyle="round,pad=0,rounding_size=1", fc="#F2F7FC", ec=DK))
        ax.text(x0 + w / 2, 25.3, title, ha="center", fontsize=9, fontweight="bold", color=DK)
        box(ax, x0 + 1, 17.5, w - 2, 5, "Código · Datos\nFicheros" if nth == 1 else "Código · Datos · Ficheros\n(compartidos)", fc=LT2, fs=8.5)
        for i in range(nth):
            xx = x0 + (w - sp * nth) / 2 + i * sp
            box(ax, xx + 0.5, 11, sp - 1, 4, "Pila", fc="white", fs=8)
            box(ax, xx + 0.5, 6.5, sp - 1, 4, "Regs.", fc="white", fs=8)
            ax.plot([xx + sp / 2] * 2, [2.5, 6], color=MD, lw=1.5)
            ax.text(xx + sp / 2, 0.3, labels[i], ha="center", fontsize=7.5, color=MD)
    proc(2, 1, ["thread"], "Proceso monohilo")
    proc(24, 3, ["sensor 1", "sensor 2", "trayect."], "Proceso multihilo (robot móvil)")
    save(f, "t2_threads")


def t2_modelos():
    f, ax = fig(6.5, 2.6)
    def model(x0, nu, nk, links, title):
        ax.text(x0 + 8, 24.5, title, ha="center", fontsize=9.5, fontweight="bold", color=DK)
        ax.plot([x0 - 1, x0 + 17], [13, 13], color=GR, ls="--", lw=0.8)
        ux = [x0 + 1 + i * (14 / max(nu - 1, 1)) for i in range(nu)] if nu > 1 else [x0 + 8]
        kx = [x0 + 1 + i * (14 / max(nk - 1, 1)) for i in range(nk)] if nk > 1 else [x0 + 8]
        for a, b in links:
            ax.plot([ux[a], kx[b]], [18.5, 7.5], color=DK, lw=1, zorder=0)
        for x in ux: ax.add_patch(Circle((x, 19), 1.4, fc=LT2, ec=DK))
        for x in kx: ax.add_patch(Rectangle((x - 1.4, 5.6), 2.8, 2.8, fc=MD, ec=DK))
    model(3, 4, 1, [(i, 0) for i in range(4)], "Usuario (N:1)")
    model(25, 4, 4, [(i, i) for i in range(4)], "Núcleo (1:1)")
    model(47, 4, 2, [(0, 0), (1, 0), (2, 1), (3, 1)], "Híbrido (M:N)")
    ax.text(1, 14.3, "usuario", fontsize=8, color=GR, ha="right", va="center"); ax.text(1, 11.7, "núcleo", fontsize=8, color=GR, ha="right", va="center")
    ax.text(35, 1.5, "círculos: threads de usuario · cuadrados: entidades planificables del núcleo", ha="center", fontsize=8, color=GR)
    save(f, "t2_modelos")


# ============ TEMA 3 ============
def t3_llamada():
    f, ax = fig(6.3, 2.0)
    box(ax, 1, 12, 15, 6, "Proceso\npid = fork();", fc="white", fs=8.5)
    box(ax, 22, 12, 15, 6, "Biblioteca de C\n(envoltorio)", fc=LT2, fs=8.5)
    box(ax, 47, 12, 16, 6, "Núcleo\n(modo privilegiado)", fc=MD, tc="white", fs=8.5)
    arr(ax, 16, 16.4, 22, 16.4); arr(ax, 37, 16.4, 47, 16.4); ax.text(39.3, 17.8, "trap", fontsize=8.5, color=DK, ha="center")
    arr(ax, 47, 13.5, 37, 13.5, c=GN); arr(ax, 22, 13.5, 16, 13.5, c=GN)
    ax.text(27, 9.5, "resultado ≥ 0, o −1 y errno", ha="center", fontsize=8.5, color=GN)
    ax.plot([42, 42], [6.5, 20], color=OR, ls="--", lw=1)
    ax.text(42, 4.3, "frontera usuario / núcleo", ha="center", fontsize=8, color=OR)
    save(f, "t3_llamada")


def t3_fork():
    f, ax = fig(6.3, 2.2)
    box(ax, 2, 9, 14, 5, "Proceso original\npid = fork()", fc=LT, fs=8.5)
    box(ax, 30, 15, 21, 5, "Padre: pid = PID del hijo", fc=LT2, fs=8.5)
    box(ax, 30, 3, 21, 5, "Hijo: pid = 0", fc=MD, tc="white", fs=8.5)
    arr(ax, 16, 12.5, 30, 17.5); arr(ax, 16, 10.5, 30, 5.5)
    ax.text(53, 11, "Si falla: −1\n(no se crea hijo)", fontsize=8.5, color=RD)
    ax.text(23, 21.5, "mismo código, copia de datos (copy-on-write),\nmisma posición de ejecución", ha="center", fontsize=8, color=GR)
    save(f, "t3_fork")


def t3_bucle():
    f, ax = fig(6.5, 2.6)
    ax.text(13, 25, "Abanico: el hijo sale del bucle", ha="center", fontsize=9, fontweight="bold", color=DK)
    ax.add_patch(Circle((13, 18), 2, fc=MD, ec=DK)); ax.text(13, 18, "P", ha="center", va="center", color="white")
    for i, x in enumerate([5, 13, 21]):
        ax.plot([13, x], [16, 9.5], color=DK); ax.add_patch(Circle((x, 8), 2, fc=LT2, ec=DK, zorder=3)); ax.text(x, 8, f"H{i}", ha="center", va="center", fontsize=8, zorder=4)
    ax.text(13, 2, "n = 3 → 3 hijos", ha="center", fontsize=9)
    ax.text(47, 25, "Árbol: todos siguen el bucle", ha="center", fontsize=9, fontweight="bold", color=DK)
    pos = {"P": (47, 20), "A": (36, 13.5), "B": (47, 13.5), "C": (58, 13.5), "D": (32, 7.5), "E": (40, 7.5), "F": (51, 7.5), "G": (32, 7.5)}
    pos["G"] = (36, 2.5)
    edges = [("P", "A", "i=0"), ("P", "B", "i=1"), ("P", "C", "i=2"), ("A", "D", ""), ("A", "E", ""), ("B", "F", ""), ("D", "G", "")]
    for a, b, l in edges:
        ax.plot([pos[a][0], pos[b][0]], [pos[a][1], pos[b][1]], color=DK, lw=1, zorder=1)
    for k, (x, y) in pos.items():
        ax.add_patch(Circle((x, y), 1.8, fc=MD if k == "P" else LT2, ec=DK, zorder=3)); ax.text(x, y, k, ha="center", va="center", fontsize=8, color="white" if k == "P" else "black", zorder=4)
    ax.text(54, 1.5, "n = 3 → 2³ = 8 procesos", ha="center", fontsize=9)
    save(f, "t3_bucle")


def t3_zombie():
    f, axs = plt.subplots(2, 1, figsize=(6.5, 2.4), sharex=True)
    for ax in axs:
        ax.set_xlim(0, 100); ax.set_ylim(0, 3); ax.set_yticks([0.8, 2.1], ["hijo", "padre"]); ax.set_xticks([])
        ax.spines[["top", "right"]].set_visible(False)
    ax = axs[0]; ax.set_title("Zombie: el hijo termina y el padre aún no ha hecho wait", fontsize=9, loc="left", color=DK)
    ax.barh(2.1, 90, left=2, height=0.6, color=LT2); ax.barh(0.8, 28, left=10, height=0.6, color=MD)
    ax.barh(0.8, 40, left=38, height=0.6, color="#D9D9D9", edgecolor=GR); ax.text(58, 0.8, "ZOMBIE (Z / <defunct>)", ha="center", va="center", fontsize=8)
    ax.text(38, 1.28, "exit", fontsize=8.5, ha="center", color=DK); ax.plot([78, 78], [0, 2.75], color=GN, ls="--"); ax.text(79, 1.45, "wait del padre", fontsize=8.5, color=GN, va="center")
    ax = axs[1]; ax.set_title("Huérfano: el padre termina antes que el hijo", fontsize=9, loc="left", color=DK)
    ax.barh(2.1, 38, left=2, height=0.6, color=LT2); ax.barh(0.8, 30, left=10, height=0.6, color=MD)
    ax.barh(0.8, 45, left=40, height=0.6, color="#FBE5D6", edgecolor=OR); ax.text(62, 0.8, "PPID = 1 (adoptado por init)", ha="center", va="center", fontsize=8)
    ax.plot([40, 40], [0, 2.75], color=OR, ls="--"); ax.text(41, 2.1, "exit del padre", fontsize=8.5, va="center", color=OR)
    ax.set_xlabel("t", fontsize=9)
    f.tight_layout(); save(f, "t3_zombie")


def t3_shell():
    f, ax = fig(6.5, 2.6)
    ax.plot([8, 8], [2, 22], color=DK, lw=1, zorder=0); ax.plot([40, 40], [2, 15], color=MD, lw=1, zorder=0)
    box(ax, 2, 22, 12, 3.5, "Padre (shell)", fc=LT, fs=8.5); box(ax, 34, 15, 12, 3.5, "Hijo", fc=LT2, fs=8.5)
    arr(ax, 8, 19, 34, 17, "fork()", fs=8.5, off=(0, 1.5))
    box(ax, 30, 9, 20, 4, "execvp(\"ls\", argv)\nnueva imagen: ls", fc=MD, tc="white", fs=8)
    box(ax, 9, 9, 16, 4, "waitpid(p, &estado, 0)\n(bloqueado)", fc="white", ec=GR, fs=8)
    box(ax, 34, 2.5, 12, 3.5, "exit(código)", fc=LT2, fs=8)
    arr(ax, 34, 4.2, 8, 4.2, "SIGCHLD + estado", fs=8, off=(0, 1.3), c=GN)
    ax.text(52, 4, "WIFEXITED /\nWEXITSTATUS", fontsize=8, color=GN)
    save(f, "t3_shell")


def t3_senales():
    f, ax = fig(6.5, 2.6)
    ax.plot([10, 10], [2, 22], color=DK, lw=1); ax.plot([48, 48], [2, 22], color=MD, lw=1)
    box(ax, 4, 22, 12, 3.5, "Padre", fc=LT, fs=9); box(ax, 42, 22, 12, 3.5, "Hijo", fc=LT2, fs=9)
    ax.text(50, 19.5, "instala los manejadores (sigaction)", fontsize=8, color=MD)
    for i, y in enumerate([17, 14, 11]):
        arr(ax, 10, y, 48, y - 0.8, "kill(hijo, SIGUSR1)" if i == 0 else None, fs=8, off=(0, 1.3))
        ax.text(50, y - 1, f"manejador: avisos = {i + 1}", fontsize=8, color=GR)
    arr(ax, 10, 7, 48, 6.2, "kill(hijo, SIGTERM)", fs=8, off=(0, 1.3), c=RD)
    ax.text(50, 5.5, "terminar = 1 → sale del bucle", fontsize=8, color=RD)
    arr(ax, 48, 3, 10, 2.5, "exit(0) → waitpid", fs=8, off=(0, 1.3), c=GN)
    save(f, "t3_senales")


for fn in [t1_respuesta, t1_utilidad, t1_dosplazos, t1_lazo, t1_periodo, t1_estructura, t1_eventos_tiempo, t1_so_respuesta,
           t2_capas, t2_paralelismo, t2_memoria, t2_estados, t2_contexto, t2_arbol, t2_threads, t2_modelos,
           t3_llamada, t3_fork, t3_bucle, t3_zombie, t3_shell, t3_senales]:
    fn()
print("ok")
