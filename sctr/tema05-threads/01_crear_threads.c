/*
 * SCTR - Tema POSIX: Threads
 * 01_crear_threads.c : creación básica de dos threads y espera con pthread_join.
 *
 * Compilar: gcc -Wall -Wextra -o 01_crear_threads 01_crear_threads.c -pthread
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <pthread.h>

static void *func1(void *arg)
{
    (void)arg;
    printf("[T1] Soy el thread 1 y empiezo func1\n");
    sleep(2);
    printf("[T1] He terminado func1\n");
    return NULL;                 /* equivale a pthread_exit(NULL) */
}

static void *func2(void *arg)
{
    (void)arg;
    printf("[T2] Soy el thread 2 y empiezo func2\n");
    sleep(1);
    printf("[T2] He terminado func2\n");
    pthread_exit(NULL);
}

int main(void)
{
    pthread_t th1, th2;
    pthread_attr_t attr;
    int err;

    pthread_attr_init(&attr);    /* atributos por defecto (joinable) */

    printf("[main] Lanzo los dos threads\n");
    if ((err = pthread_create(&th1, &attr, func1, NULL)) != 0) {
        fprintf(stderr, "pthread_create T1: %s\n", strerror(err));
        exit(EXIT_FAILURE);
    }
    if ((err = pthread_create(&th2, &attr, func2, NULL)) != 0) {
        fprintf(stderr, "pthread_create T2: %s\n", strerror(err));
        exit(EXIT_FAILURE);
    }
    pthread_attr_destroy(&attr);

    /* main espera a que ambos terminen antes de salir */
    pthread_join(th1, NULL);
    pthread_join(th2, NULL);
    printf("[main] Los dos threads han terminado. Fin.\n");
    return 0;
}
