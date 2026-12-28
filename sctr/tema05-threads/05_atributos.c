/*
 * SCTR - Tema POSIX: Threads
 * 05_atributos.c : consulta y modificación de atributos (pila, desconexión,
 *                  alcance, herencia y política de planificación).
 *
 * Compilar: gcc -Wall -Wextra -o 05_atributos 05_atributos.c -pthread
 */
#include <stdio.h>
#include <unistd.h>
#include <pthread.h>
#include <sched.h>

static void *tarea_desconectada(void *arg)
{
    (void)arg;
    printf("[det] Soy un thread desconectado (detached): nadie me espera\n");
    return NULL;
}

static void muestra_atributos(const pthread_attr_t *a)
{
    size_t pila; int det, alc, her, pol;
    struct sched_param sp;
    pthread_attr_getstacksize(a, &pila);
    pthread_attr_getdetachstate(a, &det);
    pthread_attr_getscope(a, &alc);
    pthread_attr_getinheritsched(a, &her);
    pthread_attr_getschedpolicy(a, &pol);
    pthread_attr_getschedparam(a, &sp);
    printf("  pila        : %zu bytes\n", pila);
    printf("  desconexión : %s\n", det == PTHREAD_CREATE_DETACHED ? "DETACHED" : "JOINABLE");
    printf("  alcance     : %s\n", alc == PTHREAD_SCOPE_SYSTEM ? "SYSTEM" : "PROCESS");
    printf("  herencia    : %s\n", her == PTHREAD_INHERIT_SCHED ? "INHERIT" : "EXPLICIT");
    printf("  política    : %s\n", pol == SCHED_FIFO ? "SCHED_FIFO" :
                                   pol == SCHED_RR   ? "SCHED_RR" : "SCHED_OTHER");
    printf("  prioridad   : %d\n", sp.sched_priority);
}

int main(void)
{
    pthread_attr_t attr;
    pthread_t th;

    pthread_attr_init(&attr);
    printf("Atributos por defecto:\n");
    muestra_atributos(&attr);

    pthread_attr_setstacksize(&attr, 256 * 1024);
    pthread_attr_setdetachstate(&attr, PTHREAD_CREATE_DETACHED);
    printf("\nAtributos modificados:\n");
    muestra_atributos(&attr);

    pthread_create(&th, &attr, tarea_desconectada, NULL);
    pthread_attr_destroy(&attr);   /* no afecta a los threads ya creados */

    /* Un thread detached no se puede esperar con join: damos tiempo y salimos
       con pthread_exit para no terminar el proceso antes que él. */
    sleep(1);
    pthread_exit(NULL);
}
