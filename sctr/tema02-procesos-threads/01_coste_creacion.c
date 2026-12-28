/*
 * SCTR - Tema 2: Procesos y threads
 * 01_coste_creacion.c : compara el coste medio de crear y esperar un proceso
 *   (fork + waitpid) frente a un thread (pthread_create + pthread_join).
 *
 * Compilar: gcc -Wall -Wextra -O2 -o 01_coste_creacion 01_coste_creacion.c -pthread
 */
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>
#include <pthread.h>
#include <sys/wait.h>

#define N 2000

static double ahora_us(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1e6 + t.tv_nsec / 1e3;
}

static void *nada(void *arg) { return arg; }

int main(void)
{
    double t0 = ahora_us();
    for (int i = 0; i < N; i++) {
        pid_t p = fork();
        if (p == -1) { perror("fork"); exit(1); }
        if (p == 0) _exit(0);                 /* el hijo termina inmediatamente */
        waitpid(p, NULL, 0);
    }
    double t_proc = (ahora_us() - t0) / N;

    t0 = ahora_us();
    for (int i = 0; i < N; i++) {
        pthread_t th;
        if (pthread_create(&th, NULL, nada, NULL) != 0) { fprintf(stderr, "create\n"); exit(1); }
        pthread_join(th, NULL);
    }
    double t_thr = (ahora_us() - t0) / N;

    printf("Proceso (fork + waitpid)        : %8.1f us\n", t_proc);
    printf("Thread  (pthread_create + join) : %8.1f us\n", t_thr);
    printf("Relación proceso / thread       : %8.1f\n", t_proc / t_thr);
    return 0;
}
