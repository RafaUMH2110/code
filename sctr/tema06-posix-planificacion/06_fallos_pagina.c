/*
 * SCTR - Tema 6. Funciones POSIX (III): planificación
 * 06_fallos_pagina.c: coste de los fallos de página y efecto de preparar la
 *   memoria antes de entrar en el lazo de tiempo real.
 *   Uso: ./06_fallos_pagina         primer acceso dentro del lazo
 *        ./06_fallos_pagina rt      mlockall antes de reservar
 *
 * Compilar: gcc -Wall -Wextra -o 06_fallos_pagina 06_fallos_pagina.c
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <sys/mman.h>
#include <sys/resource.h>

#define TAM (16 * 1024 * 1024)                /* 16 MiB = 4096 páginas de 4 KiB */

static long fallos(void)
{
    struct rusage r;
    getrusage(RUSAGE_SELF, &r);
    return r.ru_minflt + r.ru_majflt;
}

int main(int argc, char *argv[])
{
    int rt = argc > 1 && strcmp(argv[1], "rt") == 0;
    if (rt && mlockall(MCL_CURRENT | MCL_FUTURE) == -1) { perror("mlockall"); return 1; }

    volatile char *buf = malloc(TAM);         /* con MCL_FUTURE ya queda en RAM */
    if (!buf) { perror("malloc"); return 1; }

    long f0 = fallos();                       /* empieza la parte crítica */
    struct timespec a, b;
    clock_gettime(CLOCK_MONOTONIC, &a);
    for (long i = 0; i < TAM; i += 4096) buf[i] = 1;
    clock_gettime(CLOCK_MONOTONIC, &b);
    long f1 = fallos();
    printf("%s: %ld fallos de página, %.3f ms\n", rt ? "con mlockall" : "sin preparar",
           f1 - f0, (b.tv_sec - a.tv_sec) * 1e3 + (b.tv_nsec - a.tv_nsec) / 1e6);
    free((void *)buf);
    return 0;
}
