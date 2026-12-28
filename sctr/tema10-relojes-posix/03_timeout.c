/*
 * SCTR - Tema 10. Funciones POSIX (V): relojes POSIX
 * 03_timeout.c: límite temporal (time-out) en la espera de un dato.
 * El control espera la muestra del sensor con pthread_cond_timedwait y un
 * plazo de 50 ms. La variable de condición se configura con CLOCK_MONOTONIC
 * (pthread_condattr_setclock) para que un cambio de hora no altere el plazo.
 * El sensor entrega muestras con retardos de 20, 40, 80, 30 y 120 ms.
 */
#include <stdio.h>
#include <stdlib.h>
#include <pthread.h>
#include <time.h>
#include <errno.h>
#include <unistd.h>

static pthread_mutex_t m = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t  hay_dato;
static int dato_listo = 0, valor = 0;

static void *sensor(void *arg)
{
    (void)arg;
    int retardo_ms[] = { 20, 40, 80, 30, 120 };
    for (int i = 0; i < 5; i++) {
        usleep(retardo_ms[i] * 1000);
        pthread_mutex_lock(&m);
        valor = i; dato_listo = 1;
        pthread_cond_signal(&hay_dato);
        pthread_mutex_unlock(&m);
    }
    return NULL;
}

int main(void)
{
    pthread_condattr_t ca;
    pthread_condattr_init(&ca);
    pthread_condattr_setclock(&ca, CLOCK_MONOTONIC);     /* plazo en tiempo monótono */
    pthread_cond_init(&hay_dato, &ca);
    pthread_condattr_destroy(&ca);

    pthread_t th;
    pthread_create(&th, NULL, sensor, NULL);
    for (int ciclo = 0; ciclo < 7; ciclo++) {
        struct timespec lim;
        clock_gettime(CLOCK_MONOTONIC, &lim);
        lim.tv_nsec += 50 * 1000000L;                     /* plazo: ahora + 50 ms (absoluto) */
        if (lim.tv_nsec >= 1000000000L) { lim.tv_nsec -= 1000000000L; lim.tv_sec++; }

        pthread_mutex_lock(&m);
        int r = 0;
        while (!dato_listo && r != ETIMEDOUT)
            r = pthread_cond_timedwait(&hay_dato, &m, &lim);
        if (dato_listo) { printf("ciclo %d: muestra %d recibida a tiempo\n", ciclo, valor); dato_listo = 0; }
        else            printf("ciclo %d: TIME-OUT (50 ms sin dato): se usa la última muestra\n", ciclo);
        pthread_mutex_unlock(&m);
    }
    pthread_join(th, NULL);
    pthread_cond_destroy(&hay_dato);
    return 0;
}
