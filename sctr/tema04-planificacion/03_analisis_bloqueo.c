/*
 * SCTR - Tema 4. Planificación de procesos
 * 03_analisis_bloqueo.c: tiempo de respuesta con plazos D <= T (prioridades
 *   Deadline Monotonic) y tiempo de bloqueo B por recursos compartidos.
 *   Uso: ./03_analisis_bloqueo C1 T1 D1 B1  C2 T2 D2 B2 ...
 *
 * Compilar: gcc -Wall -Wextra -o 03_analisis_bloqueo 03_analisis_bloqueo.c -lm
 */
#include <stdio.h>
#include <stdlib.h>
#include <math.h>

typedef struct { int id; double C, T, D, B; } tarea_t;

static int por_plazo(const void *a, const void *b)
{
    double x = ((const tarea_t *)a)->D, y = ((const tarea_t *)b)->D;
    return (x > y) - (x < y);
}

int main(int argc, char *argv[])
{
    if (argc < 5 || (argc - 1) % 4) { fprintf(stderr, "uso: %s C T D B [C T D B ...]\n", argv[0]); return 1; }
    int n = (argc - 1) / 4, todas = 1;
    tarea_t t[n];
    double U = 0;
    for (int i = 0; i < n; i++) {
        t[i] = (tarea_t){ i + 1, atof(argv[4*i+1]), atof(argv[4*i+2]), atof(argv[4*i+3]), atof(argv[4*i+4]) };
        U += t[i].C / t[i].T;
    }
    qsort(t, n, sizeof t[0], por_plazo);              /* Deadline Monotonic */
    printf("U = %.3f\n", U);
    for (int i = 0; i < n; i++) {
        double R = t[i].C + t[i].B, ant = 0;
        while (R != ant && R <= t[i].D) {             /* R = C + B + sum techo(R/Tj) Cj */
            ant = R;
            R = t[i].C + t[i].B;
            for (int j = 0; j < i; j++) R += ceil(ant / t[j].T) * t[j].C;
        }
        int ok = R <= t[i].D;
        todas &= ok;
        printf("tarea %d (prio %d.ª): R = %g  D = %g  %s\n", t[i].id, i + 1, R, t[i].D, ok ? "cumple" : "NO cumple");
    }
    printf("%s\n", todas ? "planificable" : "no planificable");
    return !todas;
}
