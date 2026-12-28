/*
 * SCTR - Ejercicio resuelto 3.2 (Semáforos)
 * Un sistema dispone de K = 3 canales de conversión A/D idénticos que
 * comparten 6 tareas. Un semáforo contador inicializado a K limita el número
 * de tareas que usan un canal simultáneamente; un mutex protege la tabla que
 * indica qué canal concreto está libre.
 *
 * Compilar: gcc -Wall -Wextra -o ej3_2_recurso_multiple ej3_2_recurso_multiple.c -pthread
 */
#include <stdio.h>
#include <unistd.h>
#include <pthread.h>
#include <semaphore.h>

#define K    3
#define NTAR 6

static sem_t libres;                        /* cuántos canales quedan libres */
static pthread_mutex_t m = PTHREAD_MUTEX_INITIALIZER;
static int ocupado[K];                      /* qué canal concreto está ocupado */
static int en_uso = 0, max_en_uso = 0;

static int reservar_canal(void)
{
    sem_wait(&libres);                      /* garantiza que hay al menos uno libre */
    pthread_mutex_lock(&m);
    int c = 0;
    while (ocupado[c]) c++;
    ocupado[c] = 1;
    if (++en_uso > max_en_uso) max_en_uso = en_uso;
    pthread_mutex_unlock(&m);
    return c;
}

static void liberar_canal(int c)
{
    pthread_mutex_lock(&m);
    ocupado[c] = 0;
    en_uso--;
    pthread_mutex_unlock(&m);
    sem_post(&libres);
}

static void *tarea(void *arg)
{
    int id = *(int *)arg;
    for (int r = 0; r < 2; r++) {
        int c = reservar_canal();
        printf("Tarea %d usa el canal %d\n", id, c);
        usleep(100000 + 20000 * id);        /* conversión */
        liberar_canal(c);
    }
    return NULL;
}

int main(void)
{
    pthread_t th[NTAR];
    int id[NTAR];
    sem_init(&libres, 0, K);
    for (int i = 0; i < NTAR; i++) { id[i] = i; pthread_create(&th[i], NULL, tarea, &id[i]); }
    for (int i = 0; i < NTAR; i++) pthread_join(th[i], NULL);
    printf("Máximo de canales usados a la vez: %d (límite %d)\n", max_en_uso, K);
    sem_destroy(&libres);
    return 0;
}
