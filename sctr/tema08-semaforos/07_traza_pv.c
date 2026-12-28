/*
 * SCTR - Tema 8. Semáforos
 * 07_traza_pv.c: traza del valor de un semáforo con exclusión mutua.
 *   Tres threads piden entrar casi a la vez; se ve quién pasa, quién se
 *   bloquea y a quién despierta cada V.
 *
 * Compilar: gcc -Wall -Wextra -o 07_traza_pv 07_traza_pv.c -pthread
 */
#include <stdio.h>
#include <unistd.h>
#include <pthread.h>
#include <semaphore.h>

static sem_t S;
static int valor(void) { int v; sem_getvalue(&S, &v); return v; }

static void *tarea(void *arg)
{
    int id = *(int *)arg;
    usleep(20000 * id);                       /* llegan en t = 20, 40 y 60 ms */
    printf("T%d: P(S) con S = %d -> %s\n", id, valor(), valor() > 0 ? "entra" : "se bloquea");
    sem_wait(&S);
    printf("T%d:   dentro, S = %d\n", id, valor());
    usleep(100000);                           /* sección crítica */
    printf("T%d: V(S)\n", id);
    sem_post(&S);
    return NULL;
}

int main(void)
{
    pthread_t th[3];
    int id[3] = { 1, 2, 3 };
    setvbuf(stdout, NULL, _IOLBF, 0);
    sem_init(&S, 0, 1);
    for (int i = 0; i < 3; i++) pthread_create(&th[i], NULL, tarea, &id[i]);
    for (int i = 0; i < 3; i++) pthread_join(th[i], NULL);
    printf("final: S = %d\n", valor());
    sem_destroy(&S);
    return 0;
}
