/*
 * SCTR - Ejercicio resuelto 1.2 (Threads)
 * Suma de un vector de N elementos repartida entre NTH threads. Cada thread
 * suma su tramo y devuelve el resultado parcial a través de pthread_join.
 *
 * Compilar: gcc -Wall -Wextra -o ej1_2_suma_paralela ej1_2_suma_paralela.c -pthread
 * Uso: ./ej1_2_suma_paralela [num_threads]
 */
#include <stdio.h>
#include <stdlib.h>
#include <pthread.h>

#define N      1000000
#define MAXTH  16

static int v[N];

typedef struct { int ini, fin; } tramo_t;

static void *suma_tramo(void *arg)
{
    tramo_t *t = arg;
    long long *parcial = malloc(sizeof *parcial);
    if (parcial == NULL) pthread_exit(NULL);
    *parcial = 0;
    for (int i = t->ini; i < t->fin; i++) *parcial += v[i];
    return parcial;
}

int main(int argc, char *argv[])
{
    int nth = (argc > 1) ? atoi(argv[1]) : 4;
    if (nth < 1 || nth > MAXTH) nth = 4;
    pthread_t th[MAXTH];
    tramo_t tr[MAXTH];

    for (int i = 0; i < N; i++) v[i] = i % 10;

    int tam = N / nth;
    for (int k = 0; k < nth; k++) {
        tr[k].ini = k * tam;
        tr[k].fin = (k == nth - 1) ? N : (k + 1) * tam;   /* el último absorbe el resto */
        if (pthread_create(&th[k], NULL, suma_tramo, &tr[k]) != 0) { perror("create"); return 1; }
    }
    long long total = 0;
    for (int k = 0; k < nth; k++) {
        void *r;
        pthread_join(th[k], &r);
        if (r) { total += *(long long *)r; free(r); }
    }
    printf("Threads: %d  Suma total = %lld (esperada %lld)\n", nth, total, (long long)N / 10 * 45);
    return 0;
}
