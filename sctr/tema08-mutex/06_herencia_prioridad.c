/*
 * SCTR - Tema POSIX: Mutex
 * 06_herencia_prioridad.c : atributos de mutex para tiempo real.
 *   - PTHREAD_PRIO_INHERIT : herencia de prioridad (evita la inversión de
 *     prioridad no acotada).
 *   - PTHREAD_MUTEX_ERRORCHECK : detecta errores (doble lock, unlock ajeno).
 *
 * Compilar: gcc -Wall -Wextra -o 06_herencia_prioridad 06_herencia_prioridad.c -pthread
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <string.h>
#include <pthread.h>

int main(void)
{
    pthread_mutexattr_t ma;
    pthread_mutex_t m;
    int proto, tipo, r;

    pthread_mutexattr_init(&ma);
    r = pthread_mutexattr_setprotocol(&ma, PTHREAD_PRIO_INHERIT);
    if (r != 0) printf("setprotocol: %s\n", strerror(r));
    pthread_mutexattr_settype(&ma, PTHREAD_MUTEX_ERRORCHECK);

    pthread_mutexattr_getprotocol(&ma, &proto);
    pthread_mutexattr_gettype(&ma, &tipo);
    printf("Protocolo: %s\n", proto == PTHREAD_PRIO_INHERIT ? "PRIO_INHERIT" :
                              proto == PTHREAD_PRIO_PROTECT ? "PRIO_PROTECT" : "PRIO_NONE");
    printf("Tipo     : %s\n", tipo == PTHREAD_MUTEX_ERRORCHECK ? "ERRORCHECK" : "otro");

    pthread_mutex_init(&m, &ma);
    pthread_mutexattr_destroy(&ma);

    pthread_mutex_lock(&m);
    r = pthread_mutex_lock(&m);          /* segundo lock del mismo thread */
    printf("Segundo lock del mismo thread -> %s (%s)\n",
           r == 0 ? "OK" : "error detectado", strerror(r));
    pthread_mutex_unlock(&m);
    r = pthread_mutex_unlock(&m);        /* unlock de un mutex no poseído */
    printf("Unlock de mutex libre        -> %s (%s)\n",
           r == 0 ? "OK" : "error detectado", strerror(r));

    pthread_mutex_destroy(&m);
    return 0;
}
