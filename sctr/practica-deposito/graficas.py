#!/usr/bin/env python3
"""Dibuja el volumen y la válvula de uno o varios CSV de deposito_rt.
Uso: python3 graficas.py salida.png fichero.csv [fichero.csv ...]
     UMBRAL=10 BAJO=6 PELIGRO=14 TMAX=40 python3 graficas.py base.png datos/base.csv"""
import csv
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

DK, MD, LT, OR, RD, GR = "#1F4E79", "#2E75B6", "#BDD7EE", "#C55A11", "#C00000", "#7F7F7F"
plt.rcParams.update({"font.family": ["Liberation Sans", "DejaVu Sans"], "font.size": 9})


def lee(nombre):
    with open(nombre) as f:
        filas = list(csv.DictReader(f))
    return {k: [float(q[k]) for q in filas] for k in filas[0]}


def dibuja(salida, ficheros, titulos=None):
    lim = {k: float(os.environ.get(k, d)) for k, d in (("UMBRAL", 10), ("BAJO", 6), ("PELIGRO", 14), ("TMAX", 40))}
    n = len(ficheros)
    fig, ejes = plt.subplots(n, 1, figsize=(6.6, 0.5 + 2.0 * n), sharex=True, squeeze=False)
    for i, nombre in enumerate(ficheros):
        d, ax = lee(nombre), ejes[i][0]
        alto = max(max(d["volumen"]), lim["PELIGRO"]) * 1.12
        ax.fill_between(d["t"], [alto * v for v in d["valvula"]], step="post", color=LT, alpha=0.6, lw=0,
                        label="válvula abierta")
        ax.plot(d["t"], d["volumen"], color=DK, lw=1.6, label="volumen")
        for k, c, t in (("UMBRAL", OR, "umbral"), ("BAJO", GR, "umbral bajo"), ("PELIGRO", RD, "peligro")):
            ax.axhline(lim[k], color=c, lw=1, ls="--", label=t)
        ax.set_ylabel("volumen (L)")
        ax.set_ylim(0, alto)
        ax.set_xlim(0, min(lim["TMAX"], d["t"][-1]))
        ax.set_title(titulos[i] if titulos else os.path.basename(nombre), fontsize=9, color=DK, loc="left")
        ax.spines[["top", "right"]].set_visible(False)
    ejes[-1][0].set_xlabel("tiempo (s)")
    h, l = ejes[0][0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper center", ncol=5, fontsize=8, frameon=False)
    fig.tight_layout(rect=(0, 0, 1, 1 - 0.25 / fig.get_figheight()))
    fig.savefig(salida, dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    dibuja(sys.argv[1], sys.argv[2:])
