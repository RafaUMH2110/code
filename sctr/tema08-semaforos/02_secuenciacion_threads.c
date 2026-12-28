/*
 * SCTR - Tema POSIX: Semáforos
 * 02_secuenciacion_threads.c : dos threads imprimen alternadamente los impares
 *   (T1) y los pares (T2) del 1 al 20. Un semáforo por thread:
 *   S1 = 1 (T1 empieza), S2 = 0 (T2 bloqueado).
 *
 * Compilar: gcc -Wall -Wextra -o 02_secuenciacion_threads 02_secuenciacion_threads.c -pthread
 */
#include <stdio.h>
#include <pthread.h>
#include <semaphore.h>

static sem_t s1, s2;

static void *impares(void *arg)
{
    (void)arg;
    for (int i = 1; i <= 20; i += 2) {
        sem_wait(&s1);              /* espero mi turno */
        printf("T1: %2d\n", i);
        sem_post(&s2);              /* doy el turno a T2 */
    }
    return NULL;
}

static void *pares(void *arg)
{
    (void)arg;
    for (int i = 2; i <= 20; i += 2) {
        sem_wait(&s2);
        printf("T2: %2d\n", i);
        sem_post(&s1);
    }
    return NULL;
}

int main(void)
{
    pthread_t a, b;
    sem_init(&s1, 0, 1);
    sem_init(&s2, 0, 0);
    pthread_create(&b, NULL, pares, NULL);     /* aunque T2 se cree antes, espera */
    pthread_create(&a, NULL, impares, NULL);
    pthread_join(a, NULL);
    pthread_join(b, NULL);
    sem_destroy(&s1);
    sem_destroy(&s2);
    return 0;
}
