/*
 * SCTR - Ejercicio resuelto 1.4 (Threads)
 * Dos tareas periódicas independientes (T1 = 100 ms, T2 = 250 ms) creadas con
 * la MISMA función, parametrizada mediante una estructura. Se ejecutan durante
 * 1 s y cada una informa de su número de activaciones.
 *
 * Compilar: gcc -Wall -Wextra -o ej1_4_dos_periodicas ej1_4_dos_periodicas.c -pthread
 */
#include <stdio.h>
#include <time.h>
#include <pthread.h>

typedef struct {
    const char *nombre;
    long periodo_ms;
    long duracion_ms;
    int activaciones;    /* salida */
} tarea_t;

static void suma_ms(struct timespec *t, long ms)
{
    t->tv_nsec += ms * 1000000L;
    while (t->tv_nsec >= 1000000000L) { t->tv_nsec -= 1000000000L; t->tv_sec++; }
}

static void *periodica(void *arg)
{
    tarea_t *p = arg;
    struct timespec sig;
    clock_gettime(CLOCK_MONOTONIC, &sig);
    for (long t = p->periodo_ms; t <= p->duracion_ms; t += p->periodo_ms) {
        suma_ms(&sig, p->periodo_ms);
        clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &sig, NULL);
        p->activaciones++;
        printf("%s activada en t = %4ld ms\n", p->nombre, t);
    }
    return NULL;
}

int main(void)
{
    tarea_t t1 = { "T1", 100, 1000, 0 }, t2 = { "  T2", 250, 1000, 0 };
    pthread_t h1, h2;
    pthread_create(&h1, NULL, periodica, &t1);
    pthread_create(&h2, NULL, periodica, &t2);
    pthread_join(h1, NULL);
    pthread_join(h2, NULL);
    printf("Activaciones: T1 = %d (esperadas 10), T2 = %d (esperadas 4)\n",
           t1.activaciones, t2.activaciones);
    return 0;
}
