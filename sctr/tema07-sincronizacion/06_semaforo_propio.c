/*
 * SCTR - Tema 7. Sincronización y comunicación de procesos
 * 06_semaforo_propio.c: P y V tal como las define Dijkstra, con contador que
 *   puede ser negativo y cola FIFO. La atomicidad se consigue con un cerrojo
 *   test-and-set muy corto; la suspensión, con la llamada futex de Linux.
 *
 * Compilar: gcc -Wall -Wextra -o 06_semaforo_propio 06_semaforo_propio.c -pthread
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdatomic.h>
#include <pthread.h>
#include <unistd.h>
#include <linux/futex.h>
#include <sys/syscall.h>

typedef struct nodo { atomic_int despierto; struct nodo *sig; } nodo_t;
typedef struct {
    atomic_flag cerrojo;                      /* protege los campos siguientes */
    int contador;                             /* < 0: threads en la cola       */
    nodo_t *primero, *ultimo;
} semaforo_t;

static void suspender(nodo_t *yo)
{
    while (!atomic_load(&yo->despierto))      /* duerme mientras valga 0 */
        syscall(SYS_futex, &yo->despierto, FUTEX_WAIT_PRIVATE, 0, NULL, NULL, 0);
}
static void activar(nodo_t *p)
{
    atomic_int *dir = &p->despierto;
    atomic_store(dir, 1);
    syscall(SYS_futex, dir, FUTEX_WAKE_PRIVATE, 1, NULL, NULL, 0);
}
static void entra(semaforo_t *s) { while (atomic_flag_test_and_set(&s->cerrojo)) ; }
static void sale(semaforo_t *s)  { atomic_flag_clear(&s->cerrojo); }

static void P(semaforo_t *s)
{
    nodo_t yo = { 0, NULL };
    entra(s);
    s->contador--;
    if (s->contador < 0) {                    /* no hay permiso: a la cola */
        if (s->ultimo) s->ultimo->sig = &yo; else s->primero = &yo;
        s->ultimo = &yo;
        sale(s);                              /* soltar ANTES de dormir */
        suspender(&yo);
    } else
        sale(s);
}
static void V(semaforo_t *s)
{
    nodo_t *p = NULL;
    entra(s);
    s->contador++;
    if (s->contador <= 0) {                   /* había alguien esperando */
        p = s->primero;
        s->primero = p->sig;
        if (!s->primero) s->ultimo = NULL;
    }
    sale(s);
    if (p) activar(p);                        /* le cede el permiso */
}

static semaforo_t mutex = { ATOMIC_FLAG_INIT, 1, NULL, NULL };
static long contador = 0;
static int minimo = 1;

static void *incrementa(void *a)
{
    for (int i = 0; i < 200000; i++) {
        P(&mutex);
        contador++;
        if (mutex.contador < minimo) minimo = mutex.contador;
        V(&mutex);
    }
    return a;
}

int main(void)
{
    pthread_t th[4];
    for (int i = 0; i < 4; i++) pthread_create(&th[i], NULL, incrementa, NULL);
    for (int i = 0; i < 4; i++) pthread_join(th[i], NULL);
    printf("contador = %ld (esperado 800000)\n", contador);
    printf("valor mínimo de S = %d (hasta %d threads en cola), valor final = %d\n", minimo, -minimo, mutex.contador);
    return 0;
}
