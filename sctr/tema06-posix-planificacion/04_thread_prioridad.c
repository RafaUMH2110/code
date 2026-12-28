/*
 * SCTR - Tema 6. Funciones POSIX (III): planificación en Unix
 * 04_thread_prioridad.c: crear un thread con SCHED_FIFO y prioridad dada,
 * consultarla desde el propio thread y cambiarla en ejecución.
 * Versión corregida del ejemplo de clase: los atributos se fijan ANTES de
 * pthread_create y se indica PTHREAD_EXPLICIT_SCHED.
 *
 * También muestra el error típico: sin PTHREAD_EXPLICIT_SCHED la política del
 * atributo se ignora y el thread hereda la del creador.
 * Necesita privilegios (root o CAP_SYS_NICE).
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
#include <sched.h>
#include <unistd.h>

#define PRIO_ALTA 10

static pthread_barrier_t barrera;

static void muestra(const char *quien)
{
    int pol;
    struct sched_param p;
    pthread_getschedparam(pthread_self(), &pol, &p);
    printf("%-28s política %s, prioridad %d\n", quien,
           pol == SCHED_FIFO ? "SCHED_FIFO" : pol == SCHED_RR ? "SCHED_RR" : "SCHED_OTHER",
           p.sched_priority);
}

static void *func(void *arg)
{
    muestra((const char *)arg);
    if (strcmp(arg, "thread con EXPLICIT_SCHED:") == 0) {
        pthread_barrier_wait(&barrera);     /* main cambia nuestra prioridad */
        pthread_barrier_wait(&barrera);
        muestra("tras pthread_setschedparam:");
    }
    return NULL;
}

static int crea(pthread_t *t, int explicito, char *texto)
{
    pthread_attr_t attr;
    struct sched_param param;
    int err;

    if ((err = pthread_attr_init(&attr)) != 0) return err;
    if (explicito)
        pthread_attr_setinheritsched(&attr, PTHREAD_EXPLICIT_SCHED);
    pthread_attr_setschedpolicy(&attr, SCHED_FIFO);
    pthread_attr_getschedparam(&attr, &param);
    param.sched_priority = PRIO_ALTA;
    pthread_attr_setschedparam(&attr, &param);
    err = pthread_create(t, &attr, func, texto);   /* los atributos se usan AQUÍ */
    pthread_attr_destroy(&attr);                   /* cambiarlos después no afecta */
    return err;
}

int main(void)
{
    pthread_t t1, t2;
    int err;
    muestra("main:");

    if ((err = crea(&t1, 0, "thread sin EXPLICIT_SCHED:")) != 0) {
        fprintf(stderr, "pthread_create: %s\n", strerror(err)); return EXIT_FAILURE;
    }
    pthread_join(t1, NULL);

    pthread_barrier_init(&barrera, NULL, 2);
    if ((err = crea(&t2, 1, "thread con EXPLICIT_SCHED:")) != 0) {
        fprintf(stderr, "pthread_create: %s (¿falta sudo?)\n", strerror(err)); return EXIT_FAILURE;
    }
    pthread_barrier_wait(&barrera);
    struct sched_param p = { .sched_priority = 20 };
    if ((err = pthread_setschedparam(t2, SCHED_RR, &p)) != 0)   /* cambio dinámico */
        fprintf(stderr, "pthread_setschedparam: %s\n", strerror(err));
    pthread_barrier_wait(&barrera);
    pthread_join(t2, NULL);
    pthread_barrier_destroy(&barrera);
    return 0;
}
