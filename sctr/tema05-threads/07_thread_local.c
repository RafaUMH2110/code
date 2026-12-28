/*
 * SCTR - Tema 5. Funciones POSIX (II): threads
 * 07_thread_local.c: datos por thread (_Thread_local) e inicialización
 *   única con pthread_once.
 *
 * Compilar: gcc -Wall -Wextra -o 07_thread_local 07_thread_local.c -pthread
 */
#include <stdio.h>
#include <pthread.h>

static pthread_once_t una_vez = PTHREAD_ONCE_INIT;
static _Thread_local int activaciones = 0;    /* una copia por thread */

static void abrir_tarjeta(void) { printf("tarjeta de E/S inicializada\n"); }

static void *tarea(void *arg)
{
    int id = *(int *)arg;
    pthread_once(&una_vez, abrir_tarjeta);    /* solo la ejecuta el primero */
    for (int k = 0; k < 1000 * id; k++) activaciones++;
    printf("thread %d: activaciones = %d\n", id, activaciones);
    return NULL;
}

int main(void)
{
    pthread_t th[3];
    int id[3] = { 1, 2, 3 };
    for (int i = 0; i < 3; i++) pthread_create(&th[i], NULL, tarea, &id[i]);
    for (int i = 0; i < 3; i++) pthread_join(th[i], NULL);
    printf("main: activaciones = %d (su propia copia)\n", activaciones);
    return 0;
}
