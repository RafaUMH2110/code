/*
 * SCTR - Tema 1. Introducción
 * 03_retardo_control.c: efecto del retardo y del jitter sobre un lazo de control.
 *   Planta G(s) = 1/(s + 1), regulador PI con Kp = 4 y Ti = 1 s, T = 100 ms.
 *   La acción calculada en kT se aplica con un retardo L (constante o aleatorio).
 *   Es una simulación: no necesita privilegios ni tiempo real.
 *
 * Compilar: gcc -Wall -Wextra -o 03_retardo_control 03_retardo_control.c -lm
 */
#include <stdio.h>
#include <stdlib.h>
#include <math.h>

#define T  0.1                                /* periodo de muestreo (s) */
#define DT 0.001                              /* paso de integración (s) */
#define NP 100                                /* pasos por periodo       */
#define TSIM 10.0

/* retardo en pasos: fijo, o aleatorio entre 0 y T si es negativo */
static void simula(const char *nombre, int retardo)
{
    static double u_prog[20000];              /* acción aplicada en cada paso */
    int n = (int)(TSIM / DT);
    double y = 0, integral = 0, ymax = 0, t_est = 0;
    for (int i = 0; i < 20000; i++) u_prog[i] = 0;
    for (int i = 0; i < n; i++) {
        if (i % NP == 0) {                    /* instante de muestreo */
            double e = 1.0 - y;
            integral += 4.0 * T / 1.0 * e;
            double u = 4.0 * e + integral;
            int L = retardo >= 0 ? retardo : rand() % NP;
            for (int j = i + L; j < n; j++) u_prog[j] = u;    /* se mantiene (ZOH) */
        }
        y += DT * (-y + u_prog[i]);           /* planta (Euler) */
        if (y > ymax) ymax = y;
        if (fabs(y - 1.0) > 0.02) t_est = (i + 1) * DT;
    }
    printf("%-22s Mp = %5.1f %%   ", nombre, ymax > 1 ? (ymax - 1) * 100 : 0.0);
    if (t_est > TSIM - 0.5) printf("no se establece\n");
    else printf("t_est(2%%) = %.2f s\n", t_est);
}

int main(void)
{
    simula("sin retardo", 0);
    simula("retardo T/2", NP / 2);
    simula("retardo T", NP);
    simula("retardo 2T", 2 * NP);
    simula("retardo 3T", 3 * NP);
    simula("retardo 4T", 4 * NP);
    simula("aleatorio entre 0 y T", -1);
    return 0;
}
