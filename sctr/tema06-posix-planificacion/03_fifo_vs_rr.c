/*
 * SCTR - Tema 6. Funciones POSIX (III): planificación en Unix
 * 03_fifo_vs_rr.c: dos threads de la MISMA prioridad compiten por la CPU 0.
 *
 *   ./03_fifo_vs_rr fifo   con SCHED_FIFO el primero ejecuta hasta terminar
 *   ./03_fifo_vs_rr rr     con SCHED_RR se alternan cada cuanto (unos 100 ms en Linux)
 *
 * Cada thread consume 300 ms de CPU y anota cuándo pasa a ejecutar.
 * Necesita privilegios (root o CAP_SYS_NICE).
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
#include <sched.h>
#include <time.h>
#include <stdatomic.h>

#define CPU_MS 300
#define MAXEV  64

static struct timespec t0;
static atomic_int ultimo = -1;              /* último thread que ejecutó */
static struct { int id; double ms; } ev[MAXEV];
static atomic_int nev = 0;

static double ms_desde(const struct timespec *a, const struct timespec *b)
{
    return (b->tv_sec - a->tv_sec) * 1e3 + (b->tv_nsec - a->tv_nsec) / 1e6;
}

static void *trabajador(void *arg)
{
    int id = *(int *)arg;
    struct timespec c0, c, ahora;
    clock_gettime(CLOCK_THREAD_CPUTIME_ID, &c0);
    do {
        if (atomic_exchange(&ultimo, id) != id) {        /* acabamos de entrar en la CPU */
            clock_gettime(CLOCK_MONOTONIC, &ahora);
            int k = atomic_fetch_add(&nev, 1);
            if (k < MAXEV) { ev[k].id = id; ev[k].ms = ms_desde(&t0, &ahora); }
        }
        clock_gettime(CLOCK_THREAD_CPUTIME_ID, &c);
    } while (ms_desde(&c0, &c) < CPU_MS);
    return NULL;
}

int main(int argc, char *argv[])
{
    int rr = argc > 1 && strcmp(argv[1], "rr") == 0;
    int pol = rr ? SCHED_RR : SCHED_FIFO;

    pthread_attr_t attr;
    pthread_attr_init(&attr);
    pthread_attr_setinheritsched(&attr, PTHREAD_EXPLICIT_SCHED);   /* imprescindible */
    pthread_attr_setschedpolicy(&attr, pol);
    struct sched_param p = { .sched_priority = 10 };
    pthread_attr_setschedparam(&attr, &p);
    cpu_set_t cpus; CPU_ZERO(&cpus); CPU_SET(0, &cpus);
    pthread_attr_setaffinity_np(&attr, sizeof cpus, &cpus);       /* extensión GNU */

    pthread_t th[2];
    int id[2] = { 0, 1 };
    clock_gettime(CLOCK_MONOTONIC, &t0);
    for (int i = 0; i < 2; i++) {
        int err = pthread_create(&th[i], &attr, trabajador, &id[i]);
        if (err) { fprintf(stderr, "pthread_create: %s (¿falta sudo?)\n", strerror(err)); return EXIT_FAILURE; }
    }
    for (int i = 0; i < 2; i++) pthread_join(th[i], NULL);
    pthread_attr_destroy(&attr);

    printf("Política %s, 2 threads de prioridad 10 en la CPU 0, %d ms de CPU cada uno\n",
           rr ? "SCHED_RR" : "SCHED_FIFO", CPU_MS);
    int n = atomic_load(&nev) < MAXEV ? atomic_load(&nev) : MAXEV;
    for (int k = 0; k < n; k++)
        printf("  t = %7.1f ms  entra el thread %c\n", ev[k].ms, 'A' + ev[k].id);
    return 0;
}
