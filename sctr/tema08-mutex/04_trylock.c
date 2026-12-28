/*
 * SCTR - Tema POSIX: Mutex
 * 04_trylock.c : pthread_mutex_trylock. Un thread de baja importancia
 *   (registro/log) intenta tomar el recurso y, si está ocupado, NO se bloquea:
 *   hace otra cosa y lo reintenta más tarde.
 *
 * Compilar: gcc -Wall -Wextra -o 04_trylock 04_trylock.c -pthread
 */
#include <stdio.h>
#include <errno.h>
#include <unistd.h>
#include <pthread.h>

static pthread_mutex_t m = PTHREAD_MUTEX_INITIALIZER;
static int dato = 0;

static void *propietario(void *arg)
{
    (void)arg;
    for (int i = 0; i < 3; i++) {
        pthread_mutex_lock(&m);
        dato++;
        printf("[prop] Tengo el mutex (dato=%d) durante 300 ms\n", dato);
        usleep(300000);
        pthread_mutex_unlock(&m);
        usleep(100000);
    }
    return NULL;
}

static void *registrador(void *arg)
{
    (void)arg;
    int ok = 0, fallos = 0;
    while (ok < 3) {
        int r = pthread_mutex_trylock(&m);
        if (r == 0) {
            printf("[log ] Leo dato=%d\n", dato);
            pthread_mutex_unlock(&m);
            ok++;
            usleep(250000);
        } else if (r == EBUSY) {
            fallos++;                     /* ocupado: no me bloqueo */
            usleep(50000);
        }
    }
    printf("[log ] Intentos fallidos (EBUSY): %d\n", fallos);
    return NULL;
}

int main(void)
{
    pthread_t a, b;
    pthread_create(&a, NULL, propietario, NULL);
    usleep(10000);
    pthread_create(&b, NULL, registrador, NULL);
    pthread_join(a, NULL);
    pthread_join(b, NULL);
    return 0;
}
