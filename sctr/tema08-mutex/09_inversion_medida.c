/*
 * SCTR - Tema 8. Mutex
 * 09_inversion_medida.c: mide la inversión de prioridad con y sin herencia.
 *   Tres threads SCHED_FIFO en la misma CPU: H (30), M (20) y L (10).
 *   L toma el mutex en t = 0 (sección crítica de 40 ms), H lo pide en t = 10 ms
 *   y M ocupa la CPU 100 ms desde t = 20 ms sin usar el mutex.
 *
 * Compilar: gcc -Wall -Wextra -o 09_inversion_medida 09_inversion_medida.c -pthread
 * Ejecutar: sudo ./09_inversion_medida
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sched.h>
#include <time.h>
#include <pthread.h>

static pthread_mutex_t m;
static struct timespec t0;
static double espera_h;

static double ms(clockid_t c)
{
    struct timespec t;
    clock_gettime(c, &t);
    return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}
static void cpu(double c)                     /* consume c ms de CPU propia */
{
    double fin = ms(CLOCK_THREAD_CPUTIME_ID) + c;
    while (ms(CLOCK_THREAD_CPUTIME_ID) < fin) ;
}
static void hasta(long t_ms)                  /* duerme hasta t0 + t_ms */
{
    struct timespec s = t0;
    s.tv_nsec += t_ms * 1000000L;
    while (s.tv_nsec >= 1000000000L) { s.tv_nsec -= 1000000000L; s.tv_sec++; }
    clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &s, NULL);
}

static void *tarea_l(void *a) { hasta(0); pthread_mutex_lock(&m); cpu(40); pthread_mutex_unlock(&m); return a; }
static void *tarea_m(void *a) { hasta(20); cpu(100); return a; }
static void *tarea_h(void *a)
{
    hasta(10);
    double x = ms(CLOCK_MONOTONIC);
    pthread_mutex_lock(&m);
    espera_h = ms(CLOCK_MONOTONIC) - x;
    pthread_mutex_unlock(&m);
    return a;
}

static void prueba(int protocolo, const char *nombre)
{
    void *(*f[3])(void *) = { tarea_h, tarea_m, tarea_l };
    pthread_t th[3];
    pthread_mutexattr_t ma;
    pthread_mutexattr_init(&ma);
    pthread_mutexattr_setprotocol(&ma, protocolo);
    pthread_mutex_init(&m, &ma);
    pthread_mutexattr_destroy(&ma);

    clock_gettime(CLOCK_MONOTONIC, &t0);
    t0.tv_sec++;                              /* arranque común dentro de 1 s */
    for (int i = 0; i < 3; i++) {
        pthread_attr_t at;
        struct sched_param sp = { .sched_priority = 30 - 10 * i };
        cpu_set_t c;
        CPU_ZERO(&c); CPU_SET(0, &c);
        pthread_attr_init(&at);
        pthread_attr_setinheritsched(&at, PTHREAD_EXPLICIT_SCHED);
        pthread_attr_setschedpolicy(&at, SCHED_FIFO);
        pthread_attr_setschedparam(&at, &sp);
        pthread_attr_setaffinity_np(&at, sizeof c, &c);
        int e = pthread_create(&th[i], &at, f[i], NULL);
        if (e) { fprintf(stderr, "pthread_create: %s (¿falta sudo?)\n", strerror(e)); exit(1); }
        pthread_attr_destroy(&at);
    }
    for (int i = 0; i < 3; i++) pthread_join(th[i], NULL);
    pthread_mutex_destroy(&m);
    printf("%-20s H espera el mutex %6.1f ms\n", nombre, espera_h);
}

int main(void)
{
    prueba(PTHREAD_PRIO_NONE,    "sin protocolo:");
    prueba(PTHREAD_PRIO_INHERIT, "PRIO_INHERIT:");
    return 0;
}
