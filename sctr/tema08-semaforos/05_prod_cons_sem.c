/*
 * SCTR - Tema POSIX: Semáforos
 * 05_prod_cons_sem.c : productor-consumidor clásico con semáforos contadores.
 *   huecos = BUFSIZE (espacios libres), items = 0 (elementos disponibles),
 *   mutex  = 1 (exclusión mutua en el acceso al buffer).
 *
 * Compilar: gcc -Wall -Wextra -o 05_prod_cons_sem 05_prod_cons_sem.c -pthread
 */
#include <stdio.h>
#include <unistd.h>
#include <pthread.h>
#include <semaphore.h>

#define BUFSIZE  5
#define N_ITEMS 15
#define NPROD    2

static int buffer[BUFSIZE];
static int entrada = 0, salida = 0;
static sem_t huecos, items, mutex;

static void *productor(void *arg)
{
    int id = *(int *)arg;
    for (int i = 0; i < N_ITEMS; i++) {
        int dato = id * 100 + i;
        sem_wait(&huecos);                  /* ¿hay hueco? si no, me bloqueo */
        sem_wait(&mutex);
        buffer[entrada] = dato;
        entrada = (entrada + 1) % BUFSIZE;
        sem_post(&mutex);
        sem_post(&items);                   /* un elemento más disponible */
        printf("P%d -> %3d\n", id, dato);
    }
    return NULL;
}

static void *consumidor(void *arg)
{
    (void)arg;
    int sval;
    for (int i = 0; i < NPROD * N_ITEMS; i++) {
        sem_wait(&items);
        sem_wait(&mutex);
        int dato = buffer[salida];
        salida = (salida + 1) % BUFSIZE;
        sem_post(&mutex);
        sem_post(&huecos);
        sem_getvalue(&items, &sval);
        printf("        C <- %3d   (quedan %d)\n", dato, sval);
        usleep(10000);
    }
    return NULL;
}

int main(void)
{
    pthread_t p[NPROD], c;
    int id[NPROD];
    sem_init(&huecos, 0, BUFSIZE);
    sem_init(&items, 0, 0);
    sem_init(&mutex, 0, 1);
    for (int k = 0; k < NPROD; k++) { id[k] = k + 1; pthread_create(&p[k], NULL, productor, &id[k]); }
    pthread_create(&c, NULL, consumidor, NULL);
    for (int k = 0; k < NPROD; k++) pthread_join(p[k], NULL);
    pthread_join(c, NULL);
    sem_destroy(&huecos); sem_destroy(&items); sem_destroy(&mutex);
    return 0;
}
