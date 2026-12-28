/*
 * SCTR - Tema POSIX: Mutex
 * 01_carrera_sin_mutex.c : condición de carrera. Dos threads incrementan un
 *   contador compartido sin protección: el resultado final es incorrecto
 *   (y distinto en cada ejecución).
 *
 * Compilar: gcc -Wall -Wextra -o 01_carrera_sin_mutex 01_carrera_sin_mutex.c -pthread
 */
#include <stdio.h>
#include <pthread.h>

#define N_INC 1000000

static volatile long contador = 0;   /* volatile NO evita la carrera */

static void *incrementa(void *arg)
{
    (void)arg;
    for (long i = 0; i < N_INC; i++)
        contador++;                  /* leer - sumar - escribir: no es atómico */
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
    return 0;
}
