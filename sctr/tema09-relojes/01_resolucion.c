/*
 * SCTR - Tema 9. Relojes de tiempo real
 * 01_resolucion.c: resolución declarada (clock_getres) y granularidad observada
 * de los relojes del sistema. La granularidad se estima como el menor salto
 * no nulo entre dos lecturas consecutivas.
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <time.h>

static long long ns(const struct timespec *t) { return t->tv_sec * 1000000000LL + t->tv_nsec; }

int main(void)
{
    struct { clockid_t id; const char *nombre; } r[] = {
        { CLOCK_REALTIME,           "CLOCK_REALTIME" },
        { CLOCK_MONOTONIC,          "CLOCK_MONOTONIC" },
        { CLOCK_MONOTONIC_RAW,      "CLOCK_MONOTONIC_RAW (Linux)" },
        { CLOCK_BOOTTIME,           "CLOCK_BOOTTIME (Linux)" },
        { CLOCK_PROCESS_CPUTIME_ID, "CLOCK_PROCESS_CPUTIME_ID" },
        { CLOCK_THREAD_CPUTIME_ID,  "CLOCK_THREAD_CPUTIME_ID" },
        { CLOCK_REALTIME_COARSE,    "CLOCK_REALTIME_COARSE (Linux)" },
    };
    printf("%-30s %14s %16s %14s\n", "Reloj", "Resolución", "Granularidad", "Coste lectura");
    for (unsigned i = 0; i < sizeof r / sizeof r[0]; i++) {
        struct timespec res, a, b, t0, t1;
        clock_getres(r[i].id, &res);
        long long gmin = -1;
        clock_gettime(CLOCK_MONOTONIC, &t0);
        const int N = 200000;
        for (int k = 0; k < N; k++) {
            clock_gettime(r[i].id, &a);
            clock_gettime(r[i].id, &b);
            long long d = ns(&b) - ns(&a);
            if (d > 0 && (gmin < 0 || d < gmin)) gmin = d;
        }
        clock_gettime(CLOCK_MONOTONIC, &t1);
        char g[32];
        if (gmin > 0) snprintf(g, sizeof g, "%lld ns", gmin);
        else          snprintf(g, sizeof g, "sin cambio");   /* dos lecturas seguidas iguales */
        printf("%-30s %11lld ns %16s %11.1f ns\n", r[i].nombre, ns(&res), g,
               (double)(ns(&t1) - ns(&t0)) / (2.0 * N));
    }
    struct timespec ahora;
    clock_gettime(CLOCK_REALTIME, &ahora);
    printf("\nCLOCK_REALTIME = %lld s desde la época (1/1/1970 0:00 UTC); time_t ocupa %zu bytes\n",
           (long long)ahora.tv_sec, sizeof(time_t));
    return 0;
}
