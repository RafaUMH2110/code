/*
 * SCTR - Tema 8. Semáforos
 * 08_v_de_mas.c: una V de más rompe la exclusión mutua de un semáforo y nadie
 *   avisa; un mutex ERRORCHECK rechaza el unlock equivalente.
 *
 * Compilar: gcc -Wall -Wextra -o 08_v_de_mas 08_v_de_mas.c -pthread
 */
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <stdatomic.h>
#include <pthread.h>
#include <semaphore.h>

static sem_t s;
static atomic_int dentro, maximo;

static void *tarea(void *a)
{
    sem_wait(&s);
    int d = atomic_fetch_add(&dentro, 1) + 1;
    if (d > atomic_load(&maximo)) atomic_store(&maximo, d);
    usleep(50000);
    atomic_fetch_sub(&dentro, 1);
    sem_post(&s);
    return a;
}

int main(void)
{
    pthread_t th[4];
    int v;
    sem_init(&s, 0, 1);
    sem_post(&s);                             /* ERROR: V sin su P */
    sem_getvalue(&s, &v);
    for (int i = 0; i < 4; i++) pthread_create(&th[i], NULL, tarea, NULL);
    for (int i = 0; i < 4; i++) pthread_join(th[i], NULL);
    printf("semáforo: valor inicial tras la V de más = %d, threads dentro a la vez = %d\n", v, (int)maximo);

    pthread_mutexattr_t at;
    pthread_mutex_t m;
    pthread_mutexattr_init(&at);
    pthread_mutexattr_settype(&at, PTHREAD_MUTEX_ERRORCHECK);
    pthread_mutex_init(&m, &at);
    int e = pthread_mutex_unlock(&m);         /* unlock sin lock */
    printf("mutex: unlock sin lock devuelve %d (%s)\n", e, strerror(e));
    pthread_mutex_destroy(&m);
    pthread_mutexattr_destroy(&at);
    sem_destroy(&s);
    return 0;
}
