/*
 * SCTR - Tema POSIX: Mutex
 * 02_contador_mutex.c : el mismo contador protegido con un mutex.
 *
 * Compilar: gcc -Wall -Wextra -o 02_contador_mutex 02_contador_mutex.c -pthread
 */
#include <stdio.h>
#include <pthread.h>

#define N_INC 1000000

static long contador = 0;
static pthread_mutex_t candado = PTHREAD_MUTEX_INITIALIZER;  /* inicialización estática */

static void *incrementa(void *arg)
{
    (void)arg;
    for (long i = 0; i < N_INC; i++) {
        pthread_mutex_lock(&candado);     /* sección de entrada  (P) */
        contador++;                       /* sección crítica          */
        pthread_mutex_unlock(&candado);   /* sección de salida   (V) */
    }
    return NULL;
}

int main(void)
{
    pthread_t a, b;
    pthread_create(&a, NULL, incrementa, NULL);
    pthread_create(&b, NULL, incrementa, NULL);
    pthread_join(a, NULL);
    pthread_join(b, NULL);
    printf("Esperado: %d   Obtenido: %ld\n", 2 * N_INC, contador);
    pthread_mutex_destroy(&candado);
    return 0;
}
