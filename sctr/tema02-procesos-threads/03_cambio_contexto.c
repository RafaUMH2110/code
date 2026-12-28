/*
 * SCTR - Tema 2. Procesos y threads
 * 03_cambio_contexto.c: estima el coste de un cambio de contexto pasando un
 *   byte de ida y vuelta por dos tuberías, entre dos procesos y entre dos
 *   threads, con los dos participantes en la misma CPU.
 *
 * Compilar: gcc -Wall -Wextra -o 03_cambio_contexto 03_cambio_contexto.c -pthread
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <sched.h>
#include <time.h>
#include <pthread.h>
#include <sys/wait.h>

#define N 100000

static int ida[2], vuelta[2];

static void eco(void)                         /* devuelve cada byte recibido */
{
    char c;
    for (int i = 0; i < N; i++)
        if (read(ida[0], &c, 1) != 1 || write(vuelta[1], &c, 1) != 1) exit(1);
}
static void *eco_thread(void *a) { eco(); return a; }

static double pregunta(void)                  /* µs por ida y vuelta */
{
    struct timespec a, b;
    char c = 'x';
    clock_gettime(CLOCK_MONOTONIC, &a);
    for (int i = 0; i < N; i++)
        if (write(ida[1], &c, 1) != 1 || read(vuelta[0], &c, 1) != 1) exit(1);
    clock_gettime(CLOCK_MONOTONIC, &b);
    return ((b.tv_sec - a.tv_sec) * 1e6 + (b.tv_nsec - a.tv_nsec) / 1e3) / N;
}

int main(void)
{
    cpu_set_t cpu;                            /* todo en la CPU 0 */
    CPU_ZERO(&cpu); CPU_SET(0, &cpu);
    sched_setaffinity(0, sizeof cpu, &cpu);
    if (pipe(ida) == -1 || pipe(vuelta) == -1) { perror("pipe"); return 1; }

    pid_t p = fork();
    if (p == -1) { perror("fork"); return 1; }
    if (p == 0) { eco(); _exit(0); }
    double t_proc = pregunta();
    waitpid(p, NULL, 0);

    pthread_t th;
    pthread_create(&th, NULL, eco_thread, NULL);
    double t_thr = pregunta();
    pthread_join(th, NULL);

    /* cada ida y vuelta incluye 2 cambios de contexto y 4 llamadas al sistema */
    printf("procesos: %.2f us por ida y vuelta, <= %.2f us por cambio\n", t_proc, t_proc / 2);
    printf("threads : %.2f us por ida y vuelta, <= %.2f us por cambio\n", t_thr, t_thr / 2);
    return 0;
}
