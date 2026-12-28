/*
 * SCTR - Tema 9. Relojes de tiempo real
 * 02_parametros_temporales.c: mide en una tarea periódica los parámetros
 * temporales del tema: latencia de activación J, tiempo de cómputo C y
 * tiempo de respuesta R, y comprueba el plazo D.
 *
 *   J = inicio real - instante de activación        (reloj CLOCK_MONOTONIC)
 *   C = tiempo de CPU consumido por la tarea          (CLOCK_THREAD_CPUTIME_ID)
 *   R = fin - instante de activación                  (R >= J + C)
 *
 * Uso: ./02_parametros_temporales [T_ms] [D_ms] [ciclos]   (por defecto 10, 5, 300)
 */
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <time.h>

#define NS 1000000000L

static double ms(const struct timespec *a, const struct timespec *b)
{
    return (b->tv_sec - a->tv_sec) * 1e3 + (b->tv_nsec - a->tv_nsec) / 1e6;
}

int main(int argc, char *argv[])
{
    long T = argc > 1 ? atol(argv[1]) : 10, D = argc > 2 ? atol(argv[2]) : 5;
    int n = argc > 3 ? atoi(argv[3]) : 300;
    double Jmin = 1e9, Jmax = 0, Cmax = 0, Rmax = 0, Csum = 0;
    int incumple = 0;
    volatile double y = 0;

    struct timespec act, ini, fin, c0, c1;
    clock_gettime(CLOCK_MONOTONIC, &act);
    for (int k = 0; k < n; k++) {
        act.tv_nsec += T * 1000000L;
        if (act.tv_nsec >= NS) { act.tv_nsec -= NS; act.tv_sec++; }
        clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &act, NULL);
        clock_gettime(CLOCK_MONOTONIC, &ini);
        clock_gettime(CLOCK_THREAD_CPUTIME_ID, &c0);
        for (int i = 0; i < 200000 + (k % 7) * 50000; i++) y += sin(i * 1e-3);   /* cómputo variable */
        clock_gettime(CLOCK_THREAD_CPUTIME_ID, &c1);
        clock_gettime(CLOCK_MONOTONIC, &fin);
        double J = ms(&act, &ini), C = ms(&c0, &c1), R = ms(&act, &fin);
        if (J < Jmin) Jmin = J;
        if (J > Jmax) Jmax = J;
        if (C > Cmax) Cmax = C;
        if (R > Rmax) Rmax = R;
        Csum += C;
        if (R > D) incumple++;
    }
    printf("Tarea periódica: T = %ld ms, D = %ld ms, %d activaciones\n", T, D, n);
    printf("  Latencia de activación J: mín %.3f ms, máx %.3f ms\n", Jmin, Jmax);
    printf("  Tiempo de cómputo C:      medio %.3f ms, máx %.3f ms\n", Csum / n, Cmax);
    printf("  Tiempo de respuesta R:    máx %.3f ms  (plazo D = %ld ms)\n", Rmax, D);
    printf("  Activaciones con R > D:   %d\n", incumple);
    return 0;
}
