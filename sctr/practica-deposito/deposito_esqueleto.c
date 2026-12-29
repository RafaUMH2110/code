/* deposito_esqueleto.c - Control todo/nada de un depósito con pthreads. Partes 1 y 2.
 * Estructura del programa: sustituye cada comentario TODO por tu código.
 * Uso previsto: ./deposito_esqueleto tiempoej caudal caudalvaci umbral peligro
 * gcc -Wall -Wextra -std=gnu11 -o deposito_esqueleto deposito_esqueleto.c -pthread */

/* ---------- 1. Ficheros de cabecera ---------- */
#include <pthread.h>        /* threads y mutex */
#include <stdatomic.h>      /* atomic_int */
#include <stdio.h>          /* printf, fprintf, scanf */
#include <stdlib.h>         /* atoi, exit */
#include <string.h>         /* strerror */
#include <unistd.h>         /* sleep */

/* ---------- 2. Variables globales: las señales de la planta ---------- */
int volumen = 0;            /* L; la modifican llenado y controldep */
/* TODO: caudal, caudalvaci, umbral, peligro y tiempoej (enteros) */
atomic_int tiempo = 0;      /* s; la escribe solo reloj */
/* TODO (parte 2): mutex que protege volumen */

/* ---------- 3. Prototipos de las funciones de los threads ---------- */
void *reloj(void *arg);
void *llenado(void *arg);
void *controldep(void *arg);
void *alarma(void *arg);

/* ---------- 4. Programa principal ---------- */
int main(int argc, char *argv[])
{
    (void)argc; (void)argv;     /* borra esta línea cuando los uses */

    /* TODO: variables locales: un pthread_t por cada thread */

    /* TODO: leer los cinco parámetros (argv o teclado) y comprobar que son > 0 */

    /* TODO: crear los cuatro threads con pthread_create, comprobando el error */

    /* TODO: esperar a los cuatro threads con pthread_join */

    /* TODO: escribir el volumen final */
    return 0;
}

/* ---------- 5. Funciones de los threads ---------- */

/* Cuenta el tiempo de simulación. Periodo: 1 s */
void *reloj(void *arg)
{
    (void)arg;
    /* TODO: mientras tiempo < tiempoej: dormir 1 s e incrementar tiempo */
    return NULL;
}

/* Llena el depósito. Periodo: 1 s */
void *llenado(void *arg)
{
    (void)arg;
    /* TODO: mientras tiempo < tiempoej:
     *         (parte 2) tomar el mutex
     *         sumar caudal a volumen y copiar el resultado en una variable local
     *         (parte 2) soltar el mutex
     *         escribir el mensaje con la copia
     *         dormir 1 s */
    return NULL;
}

/* Control todo/nada. Periodo: 2 s */
void *controldep(void *arg)
{
    (void)arg;
    /* TODO: mientras tiempo < tiempoej:
     *         (parte 2) tomar el mutex
     *         si volumen > umbral: restar caudalvaci, sin bajar de 0
     *         (parte 2) soltar el mutex
     *         si se ha evacuado, escribir el mensaje
     *         dormir 2 s */
    return NULL;
}

/* Vigila el nivel de peligro. Periodo: 1 s */
void *alarma(void *arg)
{
    (void)arg;
    /* TODO: mientras tiempo < tiempoej:
     *         leer volumen (parte 2: con el mutex tomado)
     *         si supera peligro, escribir el aviso
     *         dormir 1 s */
    return NULL;
}
