/*
 * SCTR - Tema 5. Funciones POSIX (II): threads
 * 08_barrera.c: arranque simultáneo de varios threads con una barrera.
 *   Cada thread tarda distinto en inicializarse, pero todos empiezan el
 *   lazo a la vez.
 *
 * Compilar: gcc -Wall -Wextra -o 08_barrera 08_barrera.c -pthread
 */
#include <stdio.h>
#include <time.h>
#include <unistd.h>
#include <pthread.h>

#define N 3
static pthread_barrier_t barrera;
static struct timespec t0;

static double ms(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (t.tv_sec - t0.tv_sec) * 1e3 + (t.tv_nsec - t0.tv_nsec) / 1e6;
}

static void *tarea(void *arg)
{
    int id = *(int *)arg;
    usleep(100000 * id);                      /* inicialización: 100, 200, 300 ms */
    double listo = ms();
    int r = pthread_barrier_wait(&barrera);   /* espera a que lleguen los N */
    double arranque = ms();
    printf("thread %d: listo en %.1f ms, arranca en %.1f ms%s\n", id, listo, arranque,
           r == PTHREAD_BARRIER_SERIAL_THREAD ? "  (thread serie)" : "");
    return NULL;
}

int main(void)
{
    pthread_t th[N];
    int id[N];
    clock_gettime(CLOCK_MONOTONIC, &t0);
    pthread_barrier_init(&barrera, NULL, N);
    for (int i = 0; i < N; i++) { id[i] = i + 1; pthread_create(&th[i], NULL, tarea, &id[i]); }
    for (int i = 0; i < N; i++) pthread_join(th[i], NULL);
    pthread_barrier_destroy(&barrera);
    return 0;
}
