/*
 * SCTR - Ejercicio resuelto 2.1 (Mutex)
 * Transferencias entre cuentas protegidas cada una con su propio mutex.
 * Para evitar el interbloqueo se adquieren SIEMPRE los mutex en el mismo
 * orden (por índice de cuenta), rompiendo la condición de espera circular.
 *
 * Compilar: gcc -Wall -Wextra -o ej2_1_transferencias ej2_1_transferencias.c -pthread
 */
#include <stdio.h>
#include <stdlib.h>
#include <pthread.h>

#define NCUENTAS 4
#define NTH      4
#define NOPS     100000

typedef struct {
    long saldo;
    pthread_mutex_t m;
} cuenta_t;

static cuenta_t c[NCUENTAS];

static void transferir(int origen, int destino, long cantidad)
{
    if (origen == destino) return;
    int primero = origen < destino ? origen : destino;   /* orden global */
    int segundo = origen < destino ? destino : origen;
    pthread_mutex_lock(&c[primero].m);
    pthread_mutex_lock(&c[segundo].m);
    c[origen].saldo  -= cantidad;
    c[destino].saldo += cantidad;
    pthread_mutex_unlock(&c[segundo].m);
    pthread_mutex_unlock(&c[primero].m);
}

static void *cajero(void *arg)
{
    unsigned semilla = (unsigned)(long)arg;
    for (int i = 0; i < NOPS; i++)
        transferir(rand_r(&semilla) % NCUENTAS, rand_r(&semilla) % NCUENTAS,
                   rand_r(&semilla) % 50);
    return NULL;
}

int main(void)
{
    pthread_t th[NTH];
    for (int i = 0; i < NCUENTAS; i++) { c[i].saldo = 1000; pthread_mutex_init(&c[i].m, NULL); }
    for (long k = 0; k < NTH; k++) pthread_create(&th[k], NULL, cajero, (void *)(k + 1));
    for (int k = 0; k < NTH; k++) pthread_join(th[k], NULL);

    long total = 0;
    for (int i = 0; i < NCUENTAS; i++) { total += c[i].saldo; pthread_mutex_destroy(&c[i].m); }
    printf("Saldo total = %ld (debe ser %d): %s\n", total, NCUENTAS * 1000,
           total == NCUENTAS * 1000 ? "CORRECTO" : "ERROR");
    return 0;
}
