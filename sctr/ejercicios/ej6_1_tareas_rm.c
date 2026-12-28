/*
 * SCTR - Ejercicio 6.1: tres tareas periódicas con prioridades Rate Monotonic
 * en una misma CPU, con SCHED_FIFO. Mide el tiempo de respuesta máximo de cada
 * tarea y lo compara con el análisis teórico del tema 4.
 *
 *   τ1: C = 2 ms, T = 10 ms   (prioridad más alta)
 *   τ2: C = 5 ms, T = 20 ms
 *   τ3: C = 10 ms, T = 50 ms  (prioridad más baja)
 *   Teoría: R1 = 2, R2 = 7, R3 = 19 ms
 *
 * El cómputo se simula consumiendo C ms de tiempo de CPU del thread.
 * Necesita privilegios (root o CAP_SYS_NICE).
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
#include <sched.h>
#include <time.h>
#include <sys/mman.h>

#define NS 1000000000L
#define DURACION_MS 2000

typedef struct {
    const char *nombre;
    long c_ms, t_ms;
    int prio;
    double rmax;           /* tiempo de respuesta máximo medido (ms) */
    int activaciones, perdidos;
} tarea_t;

static struct timespec inicio;      /* instante común de la primera activación */

static void suma_ms(struct timespec *t, long ms)
{
    t->tv_nsec += ms * 1000000L;
    while (t->tv_nsec >= NS) { t->tv_nsec -= NS; t->tv_sec++; }
}
static double dif_ms(const struct timespec *a, const struct timespec *b)
{
    return (b->tv_sec - a->tv_sec) * 1e3 + (b->tv_nsec - a->tv_nsec) / 1e6;
}
static void consume_cpu(long ms)    /* cómputo simulado: ms de CPU de ESTE thread */
{
    struct timespec c0, c;
    clock_gettime(CLOCK_THREAD_CPUTIME_ID, &c0);
    do clock_gettime(CLOCK_THREAD_CPUTIME_ID, &c); while (dif_ms(&c0, &c) < ms);
}

static void *periodica(void *arg)
{
    tarea_t *t = arg;
    struct timespec act = inicio, fin;
    for (long k = 0; k * t->t_ms < DURACION_MS; k++) {
        clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &act, NULL);
        consume_cpu(t->c_ms);
        clock_gettime(CLOCK_MONOTONIC, &fin);
        double r = dif_ms(&act, &fin);          /* respuesta desde la activación */
        if (r > t->rmax) t->rmax = r;
        if (r > t->t_ms) t->perdidos++;
        t->activaciones++;
        suma_ms(&act, t->t_ms);
    }
    return NULL;
}

int main(void)
{
    tarea_t tareas[3] = {
        { "tau1", 2, 10, 30, 0, 0, 0 },          /* RM: menor periodo, más prioridad */
        { "tau2", 5, 20, 20, 0, 0, 0 },
        { "tau3", 10, 50, 10, 0, 0, 0 },
    };
    const double teoria[3] = { 2, 7, 19 };
    pthread_t th[3];

    mlockall(MCL_CURRENT | MCL_FUTURE);
    clock_gettime(CLOCK_MONOTONIC, &inicio);
    suma_ms(&inicio, 100);                       /* todas arrancan a la vez dentro de 100 ms */

    for (int i = 0; i < 3; i++) {
        pthread_attr_t attr;
        pthread_attr_init(&attr);
        pthread_attr_setinheritsched(&attr, PTHREAD_EXPLICIT_SCHED);
        pthread_attr_setschedpolicy(&attr, SCHED_FIFO);
        struct sched_param p = { .sched_priority = tareas[i].prio };
        pthread_attr_setschedparam(&attr, &p);
        cpu_set_t cpus; CPU_ZERO(&cpus); CPU_SET(1, &cpus);   /* las tres en la CPU 1 */
        pthread_attr_setaffinity_np(&attr, sizeof cpus, &cpus);
        int err = pthread_create(&th[i], &attr, periodica, &tareas[i]);
        pthread_attr_destroy(&attr);
        if (err) { fprintf(stderr, "pthread_create: %s (¿falta sudo?)\n", strerror(err)); return EXIT_FAILURE; }
    }
    for (int i = 0; i < 3; i++) pthread_join(th[i], NULL);

    printf("Tarea  C(ms) T(ms) Prio  Activ.  R teórico  R máx medido  Plazos perdidos\n");
    for (int i = 0; i < 3; i++)
        printf("%-5s  %5ld %5ld %4d  %6d  %9.1f  %12.2f  %15d\n", tareas[i].nombre, tareas[i].c_ms,
               tareas[i].t_ms, tareas[i].prio, tareas[i].activaciones, teoria[i], tareas[i].rmax, tareas[i].perdidos);
    return 0;
}
