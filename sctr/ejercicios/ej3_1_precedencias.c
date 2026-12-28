/*
 * SCTR - Ejercicio resuelto 3.1 (Semáforos)
 * Grafo de precedencia:  A ──► C ◄── B ,  C ──► D
 *   C solo puede empezar cuando A y B han terminado; D cuando termina C.
 * Solución: semáforo sAB (inicial 0) al que A y B hacen post; C hace dos wait.
 *           semáforo sC (inicial 0): C hace post, D hace wait.
 *
 * Compilar: gcc -Wall -Wextra -o ej3_1_precedencias ej3_1_precedencias.c -pthread
 */
#include <stdio.h>
#include <unistd.h>
#include <pthread.h>
#include <semaphore.h>

static sem_t sAB, sC;

static void *A(void *x) { (void)x; usleep(300000); printf("A termina\n"); sem_post(&sAB); return NULL; }
static void *B(void *x) { (void)x; usleep(100000); printf("B termina\n"); sem_post(&sAB); return NULL; }
static void *C(void *x)
{
    (void)x;
    sem_wait(&sAB); sem_wait(&sAB);          /* espera a A y a B (en cualquier orden) */
    printf("C se ejecuta (A y B ya han terminado)\n");
    sem_post(&sC);
    return NULL;
}
static void *D(void *x) { (void)x; sem_wait(&sC); printf("D se ejecuta (después de C)\n"); return NULL; }

int main(void)
{
    pthread_t t[4];
    void *(*f[4])(void *) = { D, C, B, A };  /* se crean en orden "inverso" a propósito */
    sem_init(&sAB, 0, 0);
    sem_init(&sC, 0, 0);
    for (int i = 0; i < 4; i++) pthread_create(&t[i], NULL, f[i], NULL);
    for (int i = 0; i < 4; i++) pthread_join(t[i], NULL);
    sem_destroy(&sAB); sem_destroy(&sC);
    return 0;
}
