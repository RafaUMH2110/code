/*
 * SCTR - Tema 8. Mutex
 * 07_semaforo_monitor.c: las operaciones P y V construidas con un mutex y una
 *   variable condicional (semáforo contador escrito como monitor).
 *   K = 3 permisos, 8 threads: nunca hay más de 3 dentro.
 *
 * Compilar: gcc -Wall -Wextra -o 07_semaforo_monitor 07_semaforo_monitor.c -pthread
 */
#include <stdio.h>
#include <unistd.h>
#include <pthread.h>

typedef struct {
    pthread_mutex_t m;                        /* hace atómicas P y V */
    pthread_cond_t  hay;                      /* cola de espera      */
    int valor;                                /* permisos: >= 0      */
} sem_mon_t;

static sem_mon_t s = { PTHREAD_MUTEX_INITIALIZER, PTHREAD_COND_INITIALIZER, 3 };

static void P(sem_mon_t *s)
{
    pthread_mutex_lock(&s->m);
    while (s->valor == 0)                     /* sin permisos: esperar */
        pthread_cond_wait(&s->hay, &s->m);
    s->valor--;
    pthread_mutex_unlock(&s->m);
}
static void V(sem_mon_t *s)
{
    pthread_mutex_lock(&s->m);
    s->valor++;
    pthread_cond_signal(&s->hay);             /* un permiso, un thread */
    pthread_mutex_unlock(&s->m);
}

static pthread_mutex_t mc = PTHREAD_MUTEX_INITIALIZER;
static int dentro = 0, maximo = 0;

static void *tarea(void *a)
{
    for (int k = 0; k < 20; k++) {
        P(&s);
        pthread_mutex_lock(&mc);
        if (++dentro > maximo) maximo = dentro;
        pthread_mutex_unlock(&mc);
        usleep(1000);                         /* usa uno de los 3 recursos */
        pthread_mutex_lock(&mc); dentro--; pthread_mutex_unlock(&mc);
        V(&s);
    }
    return a;
}

int main(void)
{
    pthread_t th[8];
    for (int i = 0; i < 8; i++) pthread_create(&th[i], NULL, tarea, NULL);
    for (int i = 0; i < 8; i++) pthread_join(th[i], NULL);
    printf("máximo de threads dentro: %d (K = 3), valor final: %d\n", maximo, s.valor);
    return 0;
}
