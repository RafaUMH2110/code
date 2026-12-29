/* deposito_alumno.c - Control todo/nada del volumen de un depósito con pthreads. Partes 1 y 2.
 * Uso: ./deposito_alumno tiempoej caudal caudalvaci umbral peligro
 *      ./deposito_alumno 20 3 7 10 12        (sin argumentos, los pide por teclado)
 * gcc -Wall -Wextra -std=gnu11 -o deposito_alumno deposito_alumno.c -pthread */
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

/* ---------- variables globales: las "señales" de la planta ---------- */
int volumen = 0;                                    /* L; compartida: la protege m */
int caudal, caudalvaci, umbral, peligro;            /* se escriben antes de crear los threads */
int tiempoej;                                       /* s, duración de la simulación */
atomic_int tiempo = 0;                              /* s, tiempo actual; la escribe solo reloj */
/* TODO 5 (parte 2): declara el mutex m */

/* ---------- threads ---------- */
void *reloj(void *arg)
{
    (void)arg;
    while (tiempo < tiempoej) {
        sleep(1);                                   /* bloquea el thread: no consume CPU */
        tiempo++;
    }
    return NULL;
}

void *llenado(void *arg)                            /* cada 1 s */
{
    (void)arg;
    while (tiempo < tiempoej) {
        /* TODO 1: suma caudal a volumen y escribe un mensaje */
        sleep(1);
    }
    return NULL;
}

void *controldep(void *arg)                         /* cada 2 s */
{
    (void)arg;
    while (tiempo < tiempoej) {
        /* TODO 2: si volumen > umbral, evacúa caudalvaci litros (sin bajar de 0)
         * y escribe un mensaje */
        sleep(2);
    }
    return NULL;
}

void *alarma(void *arg)                             /* cada 1 s */
{
    (void)arg;
    while (tiempo < tiempoej) {
        /* TODO 3: si volumen > peligro, escribe un mensaje de alarma */
        sleep(1);
    }
    return NULL;
}

static int lee(const char *texto, const char *arg)
{
    int x = -1;
    if (arg) x = atoi(arg);
    else { printf("%s: ", texto); fflush(stdout); if (scanf("%d", &x) != 1) x = -1; }
    if (x <= 0) { fprintf(stderr, "%s: valor no válido\n", texto); exit(1); }
    return x;
}

int main(int argc, char *argv[])
{
    if (argc != 1 && argc != 6) {
        fprintf(stderr, "Uso: %s tiempoej caudal caudalvaci umbral peligro\n", argv[0]);
        return 1;
    }
    char **a = argc == 6 ? argv : NULL;
    tiempoej   = lee("Tiempo de ejecución (s)", a ? a[1] : NULL);
    caudal     = lee("Caudal de entrada (L/s)", a ? a[2] : NULL);
    caudalvaci = lee("Litros por evacuación", a ? a[3] : NULL);
    umbral     = lee("Umbral de control (L)", a ? a[4] : NULL);
    peligro    = lee("Nivel de alarma (L)", a ? a[5] : NULL);

    void *(*f[])(void *) = {reloj, llenado, controldep, alarma};
    enum { N = sizeof f / sizeof f[0] };
    pthread_t t[N];
    /* TODO 4: crea un thread para cada función de f, comprobando el valor devuelto
     * (los errores no van en errno: usa strerror), y espéralos con pthread_join */
    (void)f; (void)t; (void)strerror;

    printf("Fin de la simulación: volumen = %d L\n", volumen);
    return 0;
}
