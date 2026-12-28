/*
 * SCTR - Tema 2: Procesos y threads
 * 02_memoria_compartida.c : un proceso hijo modifica una COPIA de las
 *   variables del padre; un thread modifica las MISMAS variables.
 *
 * Compilar: gcc -Wall -Wextra -o 02_memoria_compartida 02_memoria_compartida.c -pthread
 */
#include <stdio.h>
#include <unistd.h>
#include <pthread.h>
#include <sys/wait.h>

static int global = 10;

static void *thread_modifica(void *arg)
{
    (void)arg;
    global = 30;
    printf("[thread] global = %d\n", global);
    return NULL;
}

int main(void)
{
    printf("[main]   global inicial = %d\n", global);

    fflush(stdout);                     /* vaciar antes de fork: si no, el texto pendiente se duplica */
    pid_t p = fork();
    if (p == 0) {                       /* hijo: tiene su propia copia */
        global = 20;
        printf("[hijo]   global = %d  (PID %d)\n", global, (int)getpid());
        fflush(stdout);                 /* _exit no vacía los búferes de stdio */
        _exit(0);
    }
    waitpid(p, NULL, 0);
    printf("[main]   tras el hijo  global = %d  -> no cambia\n", global);

    pthread_t th;
    pthread_create(&th, NULL, thread_modifica, NULL);
    pthread_join(th, NULL);
    printf("[main]   tras el thread global = %d -> sí cambia\n", global);
    return 0;
}
