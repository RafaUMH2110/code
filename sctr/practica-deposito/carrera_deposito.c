/* carrera_deposito.c - Hace visible la condición de carrera sobre `volumen`.
 * Un thread añade 1 L y otro quita 1 L, N veces cada uno: el volumen final debe ser el inicial.
 * Uso: ./carrera_deposito [N]
 * gcc -Wall -Wextra -O2 -o carrera_deposito carrera_deposito.c -pthread */
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>

enum { INICIAL = 1000 };
static volatile int volumen = INICIAL;      /* volatile: obliga a leer y escribir en memoria */
static long n = 1000000;

static void *llenar(void *arg)  { (void)arg; for (long i = 0; i < n; i++) volumen = volumen + 1; return NULL; }
static void *evacuar(void *arg) { (void)arg; for (long i = 0; i < n; i++) volumen = volumen - 1; return NULL; }

int main(int argc, char *argv[])
{
    if (argc > 1) n = atol(argv[1]);
    pthread_t a, b;
    pthread_create(&a, NULL, llenar, NULL);
    pthread_create(&b, NULL, evacuar, NULL);
    pthread_join(a, NULL);
    pthread_join(b, NULL);
    printf("Volumen inicial %d L, final %d L: error de %d L\n", INICIAL, volumen, volumen - INICIAL);
    return 0;
}
