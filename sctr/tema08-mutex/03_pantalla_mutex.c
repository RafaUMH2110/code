/*
 * SCTR - Tema POSIX: Mutex
 * 03_pantalla_mutex.c : la pantalla como recurso compartido. Cada thread
 *   escribe su mensaje carácter a carácter cediendo la CPU (sched_yield).
 *   Ejecutar "./03_pantalla_mutex" (con mutex) y "./03_pantalla_mutex sin"
 *   (sin mutex) para comparar.
 *
 * Compilar: gcc -Wall -Wextra -o 03_pantalla_mutex 03_pantalla_mutex.c -pthread
 */
#include <stdio.h>
#include <string.h>
#include <pthread.h>
#include <sched.h>

#define NTH 3

static pthread_mutex_t exmut;
static int usar_mutex = 1;

static void *escribe(void *arg)
{
    char buffer[100];
    snprintf(buffer, sizeof buffer, "Soy el thread %d y escribo un mensaje en pantalla",
             *(int *)arg);
    if (usar_mutex) pthread_mutex_lock(&exmut);          /* P(S) */
    for (char *c = buffer; *c != '\0'; c++) {
        fputc(*c, stdout);
        fflush(stdout);
        sched_yield();                                   /* forzamos la expulsión */
    }
    fputc('\n', stdout);
    if (usar_mutex) pthread_mutex_unlock(&exmut);        /* V(S) */
    return NULL;
}

int main(int argc, char *argv[])
{
    pthread_t th[NTH];
    int id[NTH];

    if (argc > 1 && strcmp(argv[1], "sin") == 0) usar_mutex = 0;
    if (pthread_mutex_init(&exmut, NULL) != 0) { perror("mutex_init"); return 1; }

    for (int i = 0; i < NTH; i++) {
        id[i] = i + 1;
        pthread_create(&th[i], NULL, escribe, &id[i]);
    }
    for (int i = 0; i < NTH; i++) pthread_join(th[i], NULL);

    pthread_mutex_destroy(&exmut);   /* solo cuando nadie lo usa */
    return 0;
}
