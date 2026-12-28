/*
 * SCTR - Tema POSIX: Threads
 * 02_join_retorno.c : un thread devuelve un resultado y otro lo recoge con
 *                     pthread_join (dependencia entre threads).
 *
 * Compilar: gcc -Wall -Wextra -o 02_join_retorno 02_join_retorno.c -pthread
 */
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <pthread.h>

static pthread_t th_calc, th_espera;

/* Calcula la suma 1..N y devuelve el resultado en memoria dinámica */
static void *calcula(void *arg)
{
    long n = *(long *)arg;
    long *res = malloc(sizeof *res);
    if (res == NULL) pthread_exit(NULL);
    *res = 0;
    for (long i = 1; i <= n; i++) *res += i;
    sleep(1);                              /* simula trabajo */
    printf("[calc] Suma calculada\n");
    pthread_exit(res);                     /* NUNCA devolver dir. de variable local */
}

/* Espera a que termine th_calc y usa su resultado */
static void *espera(void *arg)
{
    (void)arg;
    void *ret;
    printf("[espera] Espero al thread de cálculo...\n");
    int err = pthread_join(th_calc, &ret);
    if (err != 0 || ret == NULL) {
        printf("[espera] Error al esperar\n");
        return NULL;
    }
    printf("[espera] Resultado recibido: %ld\n", *(long *)ret);
    free(ret);
    return NULL;
}

int main(void)
{
    static long n = 100;                   /* static: vive mientras dure el programa */
    pthread_create(&th_calc, NULL, calcula, &n);
    pthread_create(&th_espera, NULL, espera, NULL);
    pthread_join(th_espera, NULL);         /* th_calc ya lo ha esperado th_espera */
    printf("[main] Fin\n");
    return 0;
}
