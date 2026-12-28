/*
 * SCTR - Tema POSIX: Semáforos
 * 01_seccion_critica_threads.c : semáforo NO nombrado (sem_init, pshared=0)
 *   usado como mutex binario entre threads del mismo proceso.
 *
 * Compilar: gcc -Wall -Wextra -o 01_seccion_critica_threads 01_seccion_critica_threads.c -pthread
 */
#include <stdio.h>
#include <stdlib.h>
#include <pthread.h>
#include <semaphore.h>
#include <sched.h>

#define NTH 4

static sem_t sem;

static void *escribe(void *arg)
{
    char buf[80];
    snprintf(buf, sizeof buf, "Thread %d: mensaje completo sin mezclar\n", *(int *)arg);
    if (sem_wait(&sem) == -1) { perror("sem_wait"); return NULL; }   /* P(S) */
    for (char *c = buf; *c; c++) { fputc(*c, stderr); sched_yield(); }
    if (sem_post(&sem) == -1) perror("sem_post");                    /* V(S) */
    return NULL;
}

int main(void)
{
    pthread_t th[NTH];
    int id[NTH];

    if (sem_init(&sem, 0, 1) == -1) { perror("sem_init"); exit(1); } /* valor inicial 1 */
    for (int i = 0; i < NTH; i++) { id[i] = i; pthread_create(&th[i], NULL, escribe, &id[i]); }
    for (int i = 0; i < NTH; i++) pthread_join(th[i], NULL);
    sem_destroy(&sem);
    return 0;
}
