/*
 * SCTR - Tema 6. Funciones POSIX (III): planificación en Unix
 * 01_politicas.c: consulta de políticas, rangos de prioridad y cuanto de Round Robin.
 * No necesita privilegios.
 */
#include <stdio.h>
#include <stdlib.h>
#include <sched.h>
#include <time.h>
#include <unistd.h>

static const char *nombre(int pol)
{
    switch (pol) {
    case SCHED_FIFO:  return "SCHED_FIFO";
    case SCHED_RR:    return "SCHED_RR";
    case SCHED_OTHER: return "SCHED_OTHER";
    default:          return "otra";
    }
}

int main(void)
{
    int pol[] = { SCHED_FIFO, SCHED_RR, SCHED_OTHER };
    printf("Política      Prio. mín  Prio. máx\n");
    for (int i = 0; i < 3; i++)
        printf("%-12s  %9d  %9d\n", nombre(pol[i]),
               sched_get_priority_min(pol[i]), sched_get_priority_max(pol[i]));

    int actual = sched_getscheduler(0);            /* 0 = el proceso que llama */
    struct sched_param p;
    sched_getparam(0, &p);
    printf("\nEste proceso: %s, prioridad %d\n", nombre(actual), p.sched_priority);

    struct timespec q;
    if (sched_rr_get_interval(0, &q) == 0)          /* se muestran segundos Y nanosegundos */
        printf("Cuanto para este proceso: %.3f ms%s\n", q.tv_sec * 1e3 + q.tv_nsec / 1e6,
               actual == SCHED_RR ? "" : "  (solo tiene sentido con SCHED_RR; ver 03_fifo_vs_rr)");
    else
        perror("sched_rr_get_interval");
    return 0;
}
