/*
 * SCTR - Tema 7. Sincronización y comunicación de procesos
 * 01_peterson.c: solución software de Peterson para la sección crítica de dos threads.
 *
 *   ./01_peterson          variables atómicas (C11, orden secuencial): resultado correcto
 *   ./01_peterson ingenuo  "turno" con variables normales: el compilador y la CPU
 *                          reordenan los accesos y se pierden incrementos
 *
 * Moraleja: en los procesadores actuales las soluciones software necesitan
 * operaciones atómicas o barreras de memoria. En la práctica se usan mutex.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
#include <stdatomic.h>

#define N 2000000

static atomic_int quiere[2], turno;        /* versión correcta */
static volatile int quiere_v[2], turno_v;  /* versión ingenua (volatile NO basta) */
static long contador = 0;
static int ingenuo = 0;

static void entrar(int i)
{
    int j = 1 - i;
    if (ingenuo) {
        quiere_v[i] = 1; turno_v = j;
        while (quiere_v[j] && turno_v == j) ;          /* espera activa */
    } else {
        atomic_store(&quiere[i], 1); atomic_store(&turno, j);
        while (atomic_load(&quiere[j]) && atomic_load(&turno) == j) ;
    }
}
static void salir(int i)
{
    if (ingenuo) quiere_v[i] = 0; else atomic_store(&quiere[i], 0);
}

static void *hilo(void *arg)
{
    int i = *(int *)arg;
    for (int k = 0; k < N; k++) {
        entrar(i);
        contador++;                 /* sección crítica */
        salir(i);
    }
    return NULL;
}

int main(int argc, char *argv[])
{
    ingenuo = argc > 1 && strcmp(argv[1], "ingenuo") == 0;
    pthread_t t[2];
    int id[2] = { 0, 1 };
    for (int i = 0; i < 2; i++) pthread_create(&t[i], NULL, hilo, &id[i]);
    for (int i = 0; i < 2; i++) pthread_join(t[i], NULL);
    printf("Peterson %s: contador = %ld (esperado %d) %s\n", ingenuo ? "ingenuo" : "con atómicos",
           contador, 2 * N, contador == 2 * N ? "CORRECTO" : "INCORRECTO");
    return 0;
}
