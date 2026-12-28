/*
 * SCTR - Tema 6. Funciones POSIX (III): planificación en Unix
 * 05_tarea_rt.c: esqueleto completo de una tarea periódica de tiempo real.
 *
 *   1. mlockall: sin fallos de página durante el control
 *   2. thread con SCHED_FIFO, prioridad explícita y afinidad a una CPU
 *   3. activación absoluta con clock_nanosleep(TIMER_ABSTIME)
 *   4. medida de la latencia de activación y detección de plazos perdidos
 *
 * Uso: ./05_tarea_rt [periodo_us] [ciclos] [prioridad] [cpu]
 *      por defecto 1000 us, 5000 ciclos, prioridad 80, CPU 1
 * Compárese con tema01-introduccion/01_latencia_periodica (sin estas medidas).
 * Necesita privilegios (root o CAP_SYS_NICE + CAP_IPC_LOCK).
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

typedef struct { long periodo_ns; int ciclos; double min, max, suma; int perdidos; } tarea_t;

static void suma_ns(struct timespec *t, long ns)
{
    t->tv_nsec += ns;
    while (t->tv_nsec >= NS) { t->tv_nsec -= NS; t->tv_sec++; }
}

static void *periodica(void *arg)
{
    tarea_t *tr = arg;
    struct timespec sig, ahora;
    tr->min = 1e9; tr->max = 0; tr->suma = 0; tr->perdidos = 0;
    clock_gettime(CLOCK_MONOTONIC, &sig);
    for (int k = 0; k < tr->ciclos; k++) {
        suma_ns(&sig, tr->periodo_ns);
        clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &sig, NULL);
        clock_gettime(CLOCK_MONOTONIC, &ahora);
        double lat = ((ahora.tv_sec - sig.tv_sec) * NS + (ahora.tv_nsec - sig.tv_nsec)) / 1e3;
        if (lat < tr->min) tr->min = lat;
        if (lat > tr->max) tr->max = lat;
        tr->suma += lat;
        if (lat * 1e3 > tr->periodo_ns) tr->perdidos++;   /* llegó tras la siguiente activación */
        /* ... aquí: leer sensores, calcular la acción de control, escribir actuadores ... */
    }
    return NULL;
}

int main(int argc, char *argv[])
{
    tarea_t tr = { .periodo_ns = (argc > 1 ? atol(argv[1]) : 1000) * 1000L,
                   .ciclos = argc > 2 ? atoi(argv[2]) : 5000 };
    int prio = argc > 3 ? atoi(argv[3]) : 80, cpu = argc > 4 ? atoi(argv[4]) : 1;

    if (mlockall(MCL_CURRENT | MCL_FUTURE) == -1) perror("mlockall (se continúa)");

    pthread_attr_t attr;
    pthread_attr_init(&attr);
    pthread_attr_setinheritsched(&attr, PTHREAD_EXPLICIT_SCHED);
    pthread_attr_setschedpolicy(&attr, SCHED_FIFO);
    struct sched_param p = { .sched_priority = prio };
    pthread_attr_setschedparam(&attr, &p);
    cpu_set_t cpus; CPU_ZERO(&cpus); CPU_SET(cpu, &cpus);
    pthread_attr_setaffinity_np(&attr, sizeof cpus, &cpus);

    pthread_t th;
    int err = pthread_create(&th, &attr, periodica, &tr);
    if (err) { fprintf(stderr, "pthread_create: %s (¿falta sudo?)\n", strerror(err)); return EXIT_FAILURE; }
    pthread_join(th, NULL);
    pthread_attr_destroy(&attr);

    printf("SCHED_FIFO prio %d, CPU %d, T = %ld us, %d ciclos\n", prio, cpu, tr.periodo_ns / 1000, tr.ciclos);
    printf("Latencia de activación: mín %.1f us, media %.1f us, MÁX %.1f us\n",
           tr.min, tr.suma / tr.ciclos, tr.max);
    printf("Activaciones con retraso mayor que el periodo: %d\n", tr.perdidos);
    return 0;
}
