/*
 * SCTR - Tema 10. Funciones POSIX (V): relojes POSIX
 * 02_retardos.c: tarea periódica de 10 ms con retardo RELATIVO (nanosleep)
 * frente a retardo ABSOLUTO (clock_nanosleep con TIMER_ABSTIME).
 * Cada ciclo hace 2 ms de cómputo. Tras N ciclos se compara el instante real
 * con el ideal t0 + N*T: con retardo relativo el error se acumula (deriva).
 */
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

#define NS 1000000000L
#define T_MS 10
#define N 200

static long long ns(const struct timespec *t) { return t->tv_sec * (long long)NS + t->tv_nsec; }

static void computo_2ms(void)
{
    struct timespec a, b;
    clock_gettime(CLOCK_MONOTONIC, &a);
    do clock_gettime(CLOCK_MONOTONIC, &b); while (ns(&b) - ns(&a) < 2000000);
}

int main(void)
{
    struct timespec t0, t, sig;
    struct timespec periodo = { 0, T_MS * 1000000L };

    clock_gettime(CLOCK_MONOTONIC, &t0);                 /* retardo relativo */
    for (int k = 0; k < N; k++) { computo_2ms(); nanosleep(&periodo, NULL); }
    clock_gettime(CLOCK_MONOTONIC, &t);
    double err_rel = (ns(&t) - ns(&t0) - (long long)N * T_MS * 1000000) / 1e6;

    clock_gettime(CLOCK_MONOTONIC, &t0);                 /* retardo absoluto */
    sig = t0;
    for (int k = 0; k < N; k++) {
        computo_2ms();
        sig.tv_nsec += T_MS * 1000000L;
        if (sig.tv_nsec >= NS) { sig.tv_nsec -= NS; sig.tv_sec++; }
        clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &sig, NULL);
    }
    clock_gettime(CLOCK_MONOTONIC, &t);
    double err_abs = (ns(&t) - ns(&t0) - (long long)N * T_MS * 1000000) / 1e6;

    printf("%d ciclos de T = %d ms (duración ideal %d ms), 2 ms de cómputo por ciclo\n", N, T_MS, N * T_MS);
    printf("  Retardo relativo (nanosleep):              desfase final %8.2f ms\n", err_rel);
    printf("  Retardo absoluto (clock_nanosleep ABSTIME): desfase final %8.2f ms\n", err_abs);
    return 0;
}
