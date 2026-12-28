/*
 * SCTR - Ejercicio 7.1: los cinco filósofos sin interbloqueo.
 * Cada tenedor es un semáforo binario. Para romper la espera circular cada
 * filósofo toma primero el tenedor de MENOR número (orden global).
 *
 *   ./ej7_1_filosofos           con orden global: termina siempre
 *   ./ej7_1_filosofos ingenuo   izquierdo y luego derecho: puede interbloquearse
 *                               (se detecta con sem_timedwait y se informa)
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
#include <semaphore.h>
#include <time.h>
#include <unistd.h>
#include <errno.h>

#define NF 5
#define COMIDAS 200

static sem_t tenedor[NF];
static int ingenuo = 0;
static volatile int bloqueo = 0;     /* solo indicador de fin para la demo */
static int comidas[NF];

static int toma(int t)
{
    struct timespec lim;
    clock_gettime(CLOCK_REALTIME, &lim);
    lim.tv_sec += 2;                                   /* 2 s sin tenedor: interbloqueo */
    while (sem_timedwait(&tenedor[t], &lim) == -1)
        if (errno != EINTR) return -1;
    return 0;
}

static void *filosofo(void *arg)
{
    int i = *(int *)arg, izq = i, der = (i + 1) % NF;
    int primero = izq, segundo = der;
    if (!ingenuo && der < izq) { primero = der; segundo = izq; }   /* orden global */
    for (int k = 0; k < COMIDAS && !bloqueo; k++) {
        if (toma(primero) == -1) { bloqueo = 1; break; }
        usleep(100);                                   /* favorece el interbloqueo */
        if (toma(segundo) == -1) { bloqueo = 1; sem_post(&tenedor[primero]); break; }
        comidas[i]++;                                  /* come */
        sem_post(&tenedor[segundo]);
        sem_post(&tenedor[primero]);
    }
    return NULL;
}

int main(int argc, char *argv[])
{
    ingenuo = argc > 1 && strcmp(argv[1], "ingenuo") == 0;
    pthread_t th[NF];
    int id[NF];
    for (int i = 0; i < NF; i++) sem_init(&tenedor[i], 0, 1);
    for (int i = 0; i < NF; i++) { id[i] = i; pthread_create(&th[i], NULL, filosofo, &id[i]); }
    for (int i = 0; i < NF; i++) pthread_join(th[i], NULL);
    printf("Versión %s: %s\n", ingenuo ? "ingenua" : "con orden global",
           bloqueo ? "INTERBLOQUEO detectado (nadie consiguió su segundo tenedor en 2 s)" : "todos comieron");
    for (int i = 0; i < NF; i++) printf("  filósofo %d: %d comidas\n", i, comidas[i]);
    for (int i = 0; i < NF; i++) sem_destroy(&tenedor[i]);
    return 0;
}
