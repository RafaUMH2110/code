/*
 * SCTR - Tema 8. Mutex
 * 08_rwlock.c: cerrojo de lectores-escritores para una tabla de parámetros
 *   que se lee mucho y se modifica poco. Compara con un mutex.
 *
 * Compilar: gcc -Wall -Wextra -o 08_rwlock 08_rwlock.c -pthread
 */
#include <stdio.h>
#include <time.h>
#include <unistd.h>
#include <pthread.h>

#define NL 4
#define VUELTAS 100

static pthread_rwlock_t rw = PTHREAD_RWLOCK_INITIALIZER;
static pthread_mutex_t  mx = PTHREAD_MUTEX_INITIALIZER;
static int usar_rw;

static void *lector(void *a)
{
    for (int k = 0; k < VUELTAS; k++) {
        if (usar_rw) pthread_rwlock_rdlock(&rw); else pthread_mutex_lock(&mx);
        usleep(1000);                         /* lectura lenta de la tabla */
        if (usar_rw) pthread_rwlock_unlock(&rw); else pthread_mutex_unlock(&mx);
    }
    return a;
}

static double prueba(int con_rw)
{
    pthread_t th[NL];
    struct timespec a, b;
    usar_rw = con_rw;
    clock_gettime(CLOCK_MONOTONIC, &a);
    for (int i = 0; i < NL; i++) pthread_create(&th[i], NULL, lector, NULL);
    for (int i = 0; i < NL; i++) pthread_join(th[i], NULL);
    clock_gettime(CLOCK_MONOTONIC, &b);
    return (b.tv_sec - a.tv_sec) * 1e3 + (b.tv_nsec - a.tv_nsec) / 1e6;
}

int main(void)
{
    printf("%d lectores con mutex : %.0f ms\n", NL, prueba(0));
    printf("%d lectores con rwlock: %.0f ms\n", NL, prueba(1));
    return 0;
}
