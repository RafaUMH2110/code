/*
 * SCTR - Tema 7. Sincronización y comunicación de procesos
 * 07_lectores_escritores.c: varios lectores a la vez o un único escritor,
 *   resuelto con semáforos (prioridad a los lectores).
 *
 * Compilar: gcc -Wall -Wextra -o 07_lectores_escritores 07_lectores_escritores.c -pthread
 */
#include <stdio.h>
#include <unistd.h>
#include <pthread.h>
#include <semaphore.h>

static sem_t mutex;                           /* protege nlect; inicial 1  */
static sem_t escribir;                        /* acceso a los datos; inicial 1 */
static int nlect = 0, max_lect = 0, incoherentes = 0;
static int a = 0, b = 0;                      /* dato: siempre a == b */

static void *lector(void *x)
{
    for (int k = 0; k < 200; k++) {
        sem_wait(&mutex);
        if (++nlect == 1) sem_wait(&escribir);     /* el primero cierra a escritores */
        if (nlect > max_lect) max_lect = nlect;
        sem_post(&mutex);

        int ca = a; usleep(50); int cb = b;        /* lectura (varios a la vez) */
        int mal = ca != cb;

        sem_wait(&mutex);
        incoherentes += mal;
        if (--nlect == 0) sem_post(&escribir);     /* el último abre a escritores */
        sem_post(&mutex);
        usleep(200);
    }
    return x;
}
static void *escritor(void *x)
{
    for (int k = 0; k < 100; k++) {
        sem_wait(&escribir);                       /* solo, sin lectores */
        a++; usleep(50); b++;
        sem_post(&escribir);
        usleep(100);
    }
    return x;
}

int main(void)
{
    pthread_t l[4], e[2];
    sem_init(&mutex, 0, 1);
    sem_init(&escribir, 0, 1);
    for (int i = 0; i < 4; i++) pthread_create(&l[i], NULL, lector, NULL);
    for (int i = 0; i < 2; i++) pthread_create(&e[i], NULL, escritor, NULL);
    for (int i = 0; i < 4; i++) pthread_join(l[i], NULL);
    for (int i = 0; i < 2; i++) pthread_join(e[i], NULL);
    printf("a = %d, b = %d, lecturas incoherentes = %d, máximo de lectores simultáneos = %d\n",
           a, b, incoherentes, max_lect);
    sem_destroy(&mutex); sem_destroy(&escribir);
    return 0;
}
