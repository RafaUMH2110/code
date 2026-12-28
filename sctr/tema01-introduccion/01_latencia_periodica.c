/*
 * SCTR - Tema 1: Introducción a los SCTR
 * 01_latencia_periodica.c : mide la latencia de activación de una tarea
 *   periódica (diferencia entre el instante previsto y el real) y muestra
 *   mínimo, media y máximo. El máximo es lo que importa en tiempo real:
 *   determina si se cumple el plazo en el PEOR caso.
 *
 * Uso: ./01_latencia_periodica [periodo_us] [ciclos]
 * Compilar: gcc -Wall -Wextra -o 01_latencia_periodica 01_latencia_periodica.c
 */
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

static long long ns(const struct timespec *t) { return t->tv_sec * 1000000000LL + t->tv_nsec; }

int main(int argc, char *argv[])
{
    long periodo_us = (argc > 1) ? atol(argv[1]) : 1000;   /* 1 ms */
    int ciclos      = (argc > 2) ? atoi(argv[2]) : 2000;
    if (periodo_us <= 0 || ciclos <= 0) { fprintf(stderr, "argumentos no válidos\n"); return 1; }

    struct timespec siguiente, ahora;
    long long min = -1, max = 0, suma = 0;
    int histo[6] = { 0 };            /* <10, <50, <100, <500, <1000, >=1000 us */

    clock_gettime(CLOCK_MONOTONIC, &siguiente);
    for (int k = 0; k < ciclos; k++) {
        siguiente.tv_nsec += periodo_us * 1000;
        while (siguiente.tv_nsec >= 1000000000L) { siguiente.tv_nsec -= 1000000000L; siguiente.tv_sec++; }
        clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &siguiente, NULL);
        clock_gettime(CLOCK_MONOTONIC, &ahora);
        long long lat = ns(&ahora) - ns(&siguiente);          /* latencia en ns */
        if (min < 0 || lat < min) min = lat;
        if (lat > max) max = lat;
        suma += lat;
        long us = lat / 1000;
        histo[us < 10 ? 0 : us < 50 ? 1 : us < 100 ? 2 : us < 500 ? 3 : us < 1000 ? 4 : 5]++;
    }
    printf("Periodo %ld us, %d ciclos\n", periodo_us, ciclos);
    printf("Latencia de activación: mín %.1f us  media %.1f us  MÁX %.1f us\n",
           min / 1e3, suma / 1e3 / ciclos, max / 1e3);
    const char *et[6] = { "<10 us", "10-50 us", "50-100 us", "100-500 us", "0,5-1 ms", ">=1 ms" };
    for (int i = 0; i < 6; i++) printf("  %-10s %6d\n", et[i], histo[i]);
    return 0;
}
