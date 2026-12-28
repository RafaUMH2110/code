/*
 * SCTR - Tema POSIX: Mutex
 * 05_prod_cons_mutex_cond.c : productor-consumidor con buffer circular
 *   acotado, mutex + variables condicionales (sin espera activa).
 *
 * Compilar: gcc -Wall -Wextra -o 05_prod_cons_mutex_cond 05_prod_cons_mutex_cond.c -pthread
 */
#include <stdio.h>
#include <unistd.h>
#include <pthread.h>

#define BUFSIZE 8
#define N_ITEMS 20

static int buffer[BUFSIZE];
static int entrada = 0, salida = 0, contador = 0;

static pthread_mutex_t candado  = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t  no_lleno = PTHREAD_COND_INITIALIZER;
static pthread_cond_t  no_vacio = PTHREAD_COND_INITIALIZER;

static void put_item(int item)
{
    pthread_mutex_lock(&candado);
    while (contador == BUFSIZE)                  /* while, no if: despertares espurios */
        pthread_cond_wait(&no_lleno, &candado);  /* libera el mutex mientras espera */
    buffer[entrada] = item;
    entrada = (entrada + 1) % BUFSIZE;
    contador++;
    pthread_cond_signal(&no_vacio);
    pthread_mutex_unlock(&candado);
}

static int get_item(void)
{
    pthread_mutex_lock(&candado);
    while (contador == 0)
        pthread_cond_wait(&no_vacio, &candado);
    int item = buffer[salida];
    salida = (salida + 1) % BUFSIZE;
    contador--;
    pthread_cond_signal(&no_lleno);
    pthread_mutex_unlock(&candado);
    return item;
}

static void *productor(void *arg)
{
    (void)arg;
    for (int i = 1; i <= N_ITEMS; i++) {
        put_item(i);
        printf("Productor  -> %2d\n", i);
    }
    return NULL;
}

static void *consumidor(void *arg)
{
    (void)arg;
    long suma = 0;
    for (int i = 1; i <= N_ITEMS; i++) {
        int x = get_item();
        suma += x;
        printf("Consumidor <- %2d\n", x);
        usleep(20000);                           /* consumidor más lento */
    }
    printf("Suma consumida = %ld (esperada %d)\n", suma, N_ITEMS * (N_ITEMS + 1) / 2);
    return NULL;
}

int main(void)
{
    pthread_t p, c;
    pthread_create(&p, NULL, productor, NULL);
    pthread_create(&c, NULL, consumidor, NULL);
    pthread_join(p, NULL);
    pthread_join(c, NULL);
    return 0;
}
