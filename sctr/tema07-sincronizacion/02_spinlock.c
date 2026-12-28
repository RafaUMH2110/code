/*
 * SCTR - Tema 7. Sincronización y comunicación de procesos
 * 02_spinlock.c: solución hardware con la instrucción atómica test-and-set
 * (atomic_flag de C11) y comparación con un incremento atómico.
 *
 * 4 threads incrementan un contador 1 000 000 de veces cada uno:
 *   - sin protección          -> se pierden incrementos
 *   - cerrojo de espera activa (test-and-set)
 *   - atomic_fetch_add        -> la operación entera es atómica
 */
#include <stdio.h>
#include <stdlib.h>
#include <pthread.h>
#include <stdatomic.h>
#include <time.h>

#define NTH 4
#define N   1000000

static atomic_flag cerrojo = ATOMIC_FLAG_INIT;
static volatile long c_sin = 0;   /* volatile: evita que -O2 sume N de golpe */
static long c_spin = 0;
static atomic_long c_atom = 0;

static void lock(void)   { while (atomic_flag_test_and_set(&cerrojo)) ; }  /* TAS */
static void unlock(void) { atomic_flag_clear(&cerrojo); }

static void *sin_proteccion(void *a) { (void)a; for (int k = 0; k < N; k++) c_sin++; return NULL; }
static void *con_spin(void *a)       { (void)a; for (int k = 0; k < N; k++) { lock(); c_spin++; unlock(); } return NULL; }
static void *con_atomico(void *a)    { (void)a; for (int k = 0; k < N; k++) atomic_fetch_add(&c_atom, 1); return NULL; }

static double prueba(void *(*f)(void *))
{
    pthread_t t[NTH];
    struct timespec a, b;
    clock_gettime(CLOCK_MONOTONIC, &a);
    for (int i = 0; i < NTH; i++) pthread_create(&t[i], NULL, f, NULL);
    for (int i = 0; i < NTH; i++) pthread_join(t[i], NULL);
    clock_gettime(CLOCK_MONOTONIC, &b);
    return (b.tv_sec - a.tv_sec) * 1e3 + (b.tv_nsec - a.tv_nsec) / 1e6;
}

int main(void)
{
    double t1 = prueba(sin_proteccion), t2 = prueba(con_spin), t3 = prueba(con_atomico);
    printf("Esperado: %d\n", NTH * N);
    printf("Sin protección : %8ld  (%6.1f ms)\n", c_sin, t1);
    printf("Test-and-set   : %8ld  (%6.1f ms)\n", c_spin, t2);
    printf("atomic_fetch_add: %7ld  (%6.1f ms)\n", (long)atomic_load(&c_atom), t3);
    return 0;
}
