/*
 * SCTR - Tema POSIX: Threads
 * 06_tarea_periodica.c : thread periódico (lazo de control) con activaciones
 *   absolutas mediante clock_nanosleep(TIMER_ABSTIME). Evita la deriva
 *   acumulada que provocaría sleep()/usleep() relativos.
 *   Opcionalmente intenta SCHED_FIFO (requiere privilegios; si falla, sigue
 *   con la política por defecto).
 *
 * Compilar: gcc -Wall -Wextra -o 06_tarea_periodica 06_tarea_periodica.c -pthread
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <pthread.h>
#include <sched.h>

#define PERIODO_NS  100000000L   /* 100 ms */
#define N_CICLOS    10

static void suma_ns(struct timespec *t, long ns)
{
    t->tv_nsec += ns;
    while (t->tv_nsec >= 1000000000L) { t->tv_nsec -= 1000000000L; t->tv_sec++; }
}

static double ms_entre(const struct timespec *a, const struct timespec *b)
{
    return (b->tv_sec - a->tv_sec) * 1e3 + (b->tv_nsec - a->tv_nsec) / 1e6;
}

static void *lazo_control(void *arg)
{
    (void)arg;
    struct timespec siguiente, ahora, inicio;
    clock_gettime(CLOCK_MONOTONIC, &inicio);
    siguiente = inicio;

    for (int k = 0; k < N_CICLOS; k++) {
        suma_ns(&siguiente, PERIODO_NS);
        clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &siguiente, NULL);
        clock_gettime(CLOCK_MONOTONIC, &ahora);
        /* Aquí iría: leer sensor -> calcular u(k) -> escribir actuador */
        printf("ciclo %2d  t = %8.3f ms  retraso de activación = %6.3f ms\n",
               k, ms_entre(&inicio, &ahora), ms_entre(&siguiente, &ahora));
    }
    return NULL;
}

int main(void)
{
    pthread_t th;
    pthread_attr_t attr;
    struct sched_param sp = { .sched_priority = 50 };
    int err;

    pthread_attr_init(&attr);
    pthread_attr_setinheritsched(&attr, PTHREAD_EXPLICIT_SCHED);
    pthread_attr_setschedpolicy(&attr, SCHED_FIFO);
    pthread_attr_setschedparam(&attr, &sp);

    err = pthread_create(&th, &attr, lazo_control, NULL);
    if (err != 0) {
        fprintf(stderr, "Sin SCHED_FIFO (%s): uso la política por defecto\n", strerror(err));
        err = pthread_create(&th, NULL, lazo_control, NULL);
        if (err != 0) { fprintf(stderr, "pthread_create: %s\n", strerror(err)); return 1; }
    }
    pthread_attr_destroy(&attr);
    pthread_join(th, NULL);
    return 0;
}
