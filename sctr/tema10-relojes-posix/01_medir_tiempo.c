/*
 * SCTR - Tema 10. Funciones POSIX (V): relojes POSIX
 * 01_medir_tiempo.c: medir el tiempo transcurrido y el tiempo de CPU de un
 * fragmento de código. Versión corregida del ejemplo de clase:
 *   - se usa CLOCK_MONOTONIC (CLOCK_REALTIME puede saltar si se ajusta la hora)
 *   - la resta de timespec se hace con acarreo, en un único entero de ns
 *   - se mide también el tiempo de CPU (CLOCK_PROCESS_CPUTIME_ID) para ver
 *     la diferencia con el tiempo real cuando el programa duerme
 * Compilar con -lm.
 */
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include <time.h>
#include <unistd.h>

static double dif_s(const struct timespec *a, const struct timespec *b)
{
    long long ns = (b->tv_sec - a->tv_sec) * 1000000000LL + (b->tv_nsec - a->tv_nsec);
    return ns / 1e9;
}

int main(void)
{
    struct timespec r0, r1, c0, c1;
    volatile double s = 0;

    clock_gettime(CLOCK_MONOTONIC, &r0);
    clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &c0);
    for (int i = 0; i < 1000000; i++) s += sin((double)i);
    clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &c1);
    clock_gettime(CLOCK_MONOTONIC, &r1);
    printf("Bucle de 10^6 senos:  tiempo real %.6f s   tiempo de CPU %.6f s\n", dif_s(&r0, &r1), dif_s(&c0, &c1));

    clock_gettime(CLOCK_MONOTONIC, &r0);
    clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &c0);
    usleep(200000);                                     /* dormir no consume CPU */
    clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &c1);
    clock_gettime(CLOCK_MONOTONIC, &r1);
    printf("usleep(200 ms):       tiempo real %.6f s   tiempo de CPU %.6f s\n", dif_s(&r0, &r1), dif_s(&c0, &c1));
    return 0;
}
