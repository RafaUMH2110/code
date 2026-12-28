/*
 * SCTR - Tema POSIX: Threads
 * 04_cancelacion.c : cancelación diferida de un thread con rutina de limpieza.
 *
 * Compilar: gcc -Wall -Wextra -o 04_cancelacion 04_cancelacion.c -pthread
 */
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <pthread.h>

static void limpieza(void *arg)
{
    printf("[T1] Rutina de limpieza: libero el recurso\n");
    free(arg);
}

static void *trabajador(void *arg)
{
    (void)arg;
    int *recurso = malloc(100 * sizeof *recurso);
    if (recurso == NULL) return NULL;

    pthread_setcancelstate(PTHREAD_CANCEL_ENABLE, NULL);
    pthread_setcanceltype(PTHREAD_CANCEL_DEFERRED, NULL);  /* valor por defecto */
    pthread_cleanup_push(limpieza, recurso);

    for (int ciclo = 0; ; ciclo++) {
        printf("[T1] Ciclo %d\n", ciclo);
        for (volatile long k = 0; k < 20000000; k++) ;   /* cálculo sin puntos de cancelación */
        pthread_testcancel();                            /* punto de cancelación explícito */
        usleep(200000);                                  /* también es punto de cancelación */
    }

    pthread_cleanup_pop(1);   /* nunca se alcanza, pero debe ir emparejado con push */
    return NULL;
}

int main(void)
{
    pthread_t th;
    void *estado;

    pthread_create(&th, NULL, trabajador, NULL);
    sleep(1);
    printf("[main] Solicito la cancelación de T1\n");
    if (pthread_cancel(th) != 0)
        perror("pthread_cancel");
    pthread_join(th, &estado);
    if (estado == PTHREAD_CANCELED)
        printf("[main] T1 terminó por cancelación\n");
    return 0;
}
