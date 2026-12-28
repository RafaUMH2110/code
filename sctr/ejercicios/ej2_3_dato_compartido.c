/*
 * SCTR - Ejercicio resuelto 2.3 (Mutex)
 * Un thread de adquisición (periodo 50 ms) actualiza una estructura con
 * varias magnitudes; un thread de control (periodo 100 ms) la lee. El mutex
 * garantiza que el control nunca lee una muestra "a medias" (consistencia).
 * Las variables a y b se escriben siempre con a + b = 100: si alguna vez la
 * suma leída no es 100, la lectura habría sido inconsistente.
 *
 * Compilar: gcc -Wall -Wextra -o ej2_3_dato_compartido ej2_3_dato_compartido.c -pthread
 */
#include <stdio.h>
#include <time.h>
#include <pthread.h>

typedef struct {
    double a, b;          /* p.ej. dos medidas que deben ser coherentes */
    unsigned long n;      /* número de muestra */
} muestra_t;

static muestra_t compartida = { 50.0, 50.0, 0 };
static pthread_mutex_t m = PTHREAD_MUTEX_INITIALIZER;
static volatile int fin = 0;

static void espera_hasta(struct timespec *t, long ms)
{
    t->tv_nsec += ms * 1000000L;
    while (t->tv_nsec >= 1000000000L) { t->tv_nsec -= 1000000000L; t->tv_sec++; }
    clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, t, NULL);
}

static void *adquisicion(void *arg)
{
    (void)arg;
    struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t);
    for (unsigned long k = 1; !fin; k++) {
        double nuevo = (double)(k % 100);
        pthread_mutex_lock(&m);
        compartida.a = nuevo;
        for (volatile int r = 0; r < 100000; r++) ;   /* ventana de vulnerabilidad */
        compartida.b = 100.0 - nuevo;
        compartida.n = k;
        pthread_mutex_unlock(&m);
        espera_hasta(&t, 50);
    }
    return NULL;
}

static void *control(void *arg)
{
    (void)arg;
    struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t);
    int incoherentes = 0;
    for (int k = 0; k < 20; k++) {
        muestra_t copia;
        pthread_mutex_lock(&m);
        copia = compartida;               /* copia local: sección crítica mínima */
        pthread_mutex_unlock(&m);
        if (copia.a + copia.b != 100.0) incoherentes++;
        printf("control: muestra %3lu  a=%5.1f b=%5.1f\n", copia.n, copia.a, copia.b);
        espera_hasta(&t, 100);
    }
    fin = 1;
    printf("Lecturas incoherentes: %d\n", incoherentes);
    return NULL;
}

int main(void)
{
    pthread_t ta, tc;
    pthread_create(&ta, NULL, adquisicion, NULL);
    pthread_create(&tc, NULL, control, NULL);
    pthread_join(tc, NULL);
    pthread_join(ta, NULL);
    return 0;
}
