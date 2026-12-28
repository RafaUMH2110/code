/*
 * SCTR - Tema 1. Introducción
 * 02_ejecutivo_ciclico.c: ejecutivo cíclico con tres tareas periódicas,
 *   sin threads ni prioridades. Ciclo secundario 20 ms, ciclo principal 80 ms.
 *     A: T = 20 ms, C = 5 ms    B: T = 40 ms, C = 8 ms    C: T = 80 ms, C = 6 ms
 *   Uso: ./02_ejecutivo_ciclico [ciclos_principales]   (por defecto, 3)
 *
 * Compilar: gcc -Wall -Wextra -o 02_ejecutivo_ciclico 02_ejecutivo_ciclico.c
 */
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

#define TS_NS 20000000L                       /* ciclo secundario: 20 ms */
#define NMARCOS 4                             /* 80 / 20 marcos          */

static double ms(const struct timespec *t) { return t->tv_sec * 1e3 + t->tv_nsec / 1e6; }

static void consume(double c_ms)              /* ocupa la CPU c_ms */
{
    struct timespec a, b;
    clock_gettime(CLOCK_MONOTONIC, &a);
    do clock_gettime(CLOCK_MONOTONIC, &b); while (ms(&b) - ms(&a) < c_ms);
}

static void tarea_a(void) { consume(5); }
static void tarea_b(void) { consume(8); }
static void tarea_c(void) { consume(6); }

/* plan calculado a mano: qué tareas ejecuta cada marco */
static void (*const plan[NMARCOS][4])(void) = {
    { tarea_a, tarea_b, NULL },               /* marco 0: 13 ms */
    { tarea_a, tarea_c, NULL },               /* marco 1: 11 ms */
    { tarea_a, tarea_b, NULL },               /* marco 2: 13 ms */
    { tarea_a, NULL },                        /* marco 3:  5 ms */
};

int main(int argc, char *argv[])
{
    int ciclos = argc > 1 ? atoi(argv[1]) : 3;
    double peor[NMARCOS] = { 0 };
    int desbordes = 0;
    struct timespec sig, fin;
    clock_gettime(CLOCK_MONOTONIC, &sig);
    for (int k = 0; k < ciclos * NMARCOS; k++) {
        int m = k % NMARCOS;
        for (int i = 0; plan[m][i]; i++) plan[m][i]();       /* tareas del marco */
        clock_gettime(CLOCK_MONOTONIC, &fin);
        double usado = ms(&fin) - ms(&sig);
        if (usado > peor[m]) peor[m] = usado;
        if (usado > TS_NS / 1e6) desbordes++;                /* marco desbordado */
        sig.tv_nsec += TS_NS;
        if (sig.tv_nsec >= 1000000000L) { sig.tv_nsec -= 1000000000L; sig.tv_sec++; }
        clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &sig, NULL);
    }
    for (int m = 0; m < NMARCOS; m++)
        printf("marco %d: ocupación máxima %5.1f ms de 20 ms\n", m, peor[m]);
    printf("marcos desbordados: %d de %d\n", desbordes, ciclos * NMARCOS);
    return 0;
}
