/*
 * SCTR - Tema POSIX: Semáforos
 * 06_sem_timedwait.c : espera con plazo (timeout). Un thread de control espera
 *   un dato del sensor como máximo 150 ms; si no llega, aplica una acción
 *   segura (fallo de plazo) en lugar de bloquearse indefinidamente.
 *
 * Compilar: gcc -Wall -Wextra -o 06_sem_timedwait 06_sem_timedwait.c -pthread
 */
#include <stdio.h>
#include <errno.h>
#include <time.h>
#include <unistd.h>
#include <pthread.h>
#include <semaphore.h>

static sem_t dato_listo;

static void *sensor(void *arg)
{
    (void)arg;
    int retardos_ms[] = { 50, 100, 300, 80 };   /* el tercero llega tarde */
    for (int i = 0; i < 4; i++) {
        usleep(retardos_ms[i] * 1000);
        sem_post(&dato_listo);
    }
    return NULL;
}

int main(void)
{
    pthread_t th;
    struct timespec plazo;
    sem_init(&dato_listo, 0, 0);
    pthread_create(&th, NULL, sensor, NULL);

    for (int k = 0; k < 5; k++) {
        clock_gettime(CLOCK_REALTIME, &plazo);      /* sem_timedwait usa CLOCK_REALTIME */
        plazo.tv_nsec += 150 * 1000000L;
        if (plazo.tv_nsec >= 1000000000L) { plazo.tv_sec++; plazo.tv_nsec -= 1000000000L; }

        int r;
        while ((r = sem_timedwait(&dato_listo, &plazo)) == -1 && errno == EINTR) ;
        if (r == 0)
            printf("ciclo %d: dato recibido -> calculo acción de control\n", k);
        else if (errno == ETIMEDOUT)
            printf("ciclo %d: TIMEOUT -> acción segura (mantener última salida)\n", k);
    }
    pthread_join(th, NULL);
    sem_destroy(&dato_listo);
    return 0;
}
