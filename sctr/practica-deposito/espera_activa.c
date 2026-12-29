/* espera_activa.c - Por qué no sirve contar vueltas de un bucle ni avisar con una variable
 * normal. Un thread espera a que `fin` valga 1; main la cambia al cabo de 1 s.
 * Compílalo dos veces y compara:
 *   gcc -Wall -Wextra -O0 -o espera_O0 espera_activa.c -pthread
 *   gcc -Wall -Wextra -O2 -o espera_O2 espera_activa.c -pthread      (Ctrl+C para salir) */
#include <pthread.h>
#include <stdio.h>
#include <unistd.h>

int fin = 0;

static void *espera(void *arg)
{
    (void)arg;
    unsigned long vueltas = 0;
    while (fin == 0)
        vueltas++;
    printf("Thread: he visto fin = 1 tras %lu vueltas\n", vueltas);
    return NULL;
}

int main(void)
{
    pthread_t t;
    pthread_create(&t, NULL, espera, NULL);
    sleep(1);
    fin = 1;
    printf("main: fin = 1, espero al thread\n");
    pthread_join(t, NULL);
    return 0;
}
