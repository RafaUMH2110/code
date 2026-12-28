/*
 * ej10_1_tarea_periodica.c: ejercicio resuelto 10.1 (SCTR, tema 10).
 * Tarea periódica de periodo T ms con activación absoluta (clock_nanosleep
 * con TIMER_ABSTIME). En cada activación mide la latencia J respecto al
 * instante teórico y el tiempo de respuesta R, y cuenta los plazos perdidos
 * (R > D). Al final muestra J y R mínimos, medios y máximos.
 *
 * Uso: ./ej10_1_tarea_periodica [T_ms D_ms n]   (por defecto 5 5 400)
 * Con prioridad de tiempo real (tema 6): sudo chrt -f 80 ./ej10_1_tarea_periodica
 */
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

#define NS 1000000000L

static void suma_ns(struct timespec *t, long ns)
{
    t->tv_nsec += ns;
    while (t->tv_nsec >= NS) { t->tv_nsec -= NS; t->tv_sec++; }
}

static double dif_us(const struct timespec *a, const struct timespec *b)
{   /* b - a en microsegundos */
    return (b->tv_sec - a->tv_sec) * 1e6 + (b->tv_nsec - a->tv_nsec) / 1e3;
}

static void computo(void)          /* unos cientos de microsegundos de cálculo */
{
    volatile double x = 0;
    for (int i = 0; i < 100000; i++) x += i * 0.5;
}

int main(int argc, char *argv[])
{
    long T = argc > 1 ? atol(argv[1]) : 5;
    long D = argc > 2 ? atol(argv[2]) : T;
    int  n = argc > 3 ? atoi(argv[3]) : 400;

    struct timespec sig, ini, fin;
    double jmin = 1e9, jmax = 0, jsum = 0, rmin = 1e9, rmax = 0, rsum = 0;
    int perdidos = 0;

    clock_gettime(CLOCK_MONOTONIC, &sig);
    suma_ns(&sig, 10 * 1000000L);                 /* empezar dentro de 10 ms */
    for (int k = 0; k < n; k++) {
        int r;
        while ((r = clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &sig, NULL)) == EINTR)
            ;                                     /* misma hora absoluta */
        if (r != 0) { fprintf(stderr, "clock_nanosleep: error %d\n", r); return EXIT_FAILURE; }

        clock_gettime(CLOCK_MONOTONIC, &ini);
        computo();
        clock_gettime(CLOCK_MONOTONIC, &fin);

        double J = dif_us(&sig, &ini), R = dif_us(&sig, &fin);
        if (J < jmin) jmin = J;
        if (J > jmax) jmax = J;
        if (R < rmin) rmin = R;
        if (R > rmax) rmax = R;
        jsum += J; rsum += R;
        if (R > D * 1000.0) perdidos++;

        suma_ns(&sig, T * 1000000L);              /* siguiente activación */
    }
    printf("T = %ld ms, D = %ld ms, %d activaciones\n", T, D, n);
    printf("  J (us): min %8.1f  media %8.1f  max %8.1f\n", jmin, jsum / n, jmax);
    printf("  R (us): min %8.1f  media %8.1f  max %8.1f\n", rmin, rsum / n, rmax);
    printf("  plazos perdidos: %d\n", perdidos);
    return EXIT_SUCCESS;
}
