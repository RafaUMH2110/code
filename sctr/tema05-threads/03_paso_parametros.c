/*
 * SCTR - Tema POSIX: Threads
 * 03_paso_parametros.c : paso de una estructura distinta a cada thread.
 *   Muestra el error típico de pasar &i (variable compartida del bucle)
 *   y la forma correcta: un elemento de un vector por thread.
 *
 * Compilar: gcc -Wall -Wextra -o 03_paso_parametros 03_paso_parametros.c -pthread
 */
#include <stdio.h>
#include <pthread.h>

#define NTH 4

typedef struct {
    int id;        /* identificador lógico del thread */
    int dato1;
    int dato2;
    int resultado; /* el thread escribe aquí su salida */
} datos_t;

static void *multiplica(void *arg)
{
    datos_t *p = (datos_t *)arg;
    p->resultado = p->dato1 * p->dato2;
    printf("[T%d] %d x %d = %d\n", p->id, p->dato1, p->dato2, p->resultado);
    return NULL;
}

int main(void)
{
    pthread_t th[NTH];
    datos_t   param[NTH];      /* UNA estructura por thread */

    for (int i = 0; i < NTH; i++) {
        param[i].id = i;
        param[i].dato1 = i + 1;
        param[i].dato2 = 10;
        /* MAL: pthread_create(&th[i], NULL, f, &i);  -> todos verían la misma i */
        pthread_create(&th[i], NULL, multiplica, &param[i]);
    }
    int suma = 0;
    for (int i = 0; i < NTH; i++) {
        pthread_join(th[i], NULL);
        suma += param[i].resultado;   /* seguro: el thread ya ha terminado */
    }
    printf("[main] Suma de resultados = %d\n", suma);
    return 0;
}
