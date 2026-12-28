/*
 * SCTR - Tema 3: Funciones POSIX (I): procesos
 * 06_kill_sigaction.c : el padre envía señales a un hijo. El hijo instala con
 *   sigaction un manejador para SIGUSR1 (cuenta avisos) y otro para SIGTERM
 *   (termina de forma ordenada).
 *
 * Compilar: gcc -Wall -Wextra -o 06_kill_sigaction 06_kill_sigaction.c
 */
#include <stdio.h>
#include <stdlib.h>
#include <signal.h>
#include <unistd.h>
#include <sys/wait.h>

static volatile sig_atomic_t avisos = 0;
static volatile sig_atomic_t terminar = 0;

static void manejador(int sig)
{
    if (sig == SIGUSR1) avisos++;          /* en un manejador: solo operaciones seguras */
    else if (sig == SIGTERM) terminar = 1;
}

int main(void)
{
    pid_t p = fork();
    if (p == -1) { perror("fork"); exit(1); }

    if (p == 0) {
        struct sigaction sa = { 0 };
        sa.sa_handler = manejador;
        sigemptyset(&sa.sa_mask);
        sigaction(SIGUSR1, &sa, NULL);
        sigaction(SIGTERM, &sa, NULL);
        while (!terminar) pause();          /* duerme hasta la siguiente señal */
        printf("hijo: SIGTERM recibida tras %d avisos SIGUSR1; cierro de forma ordenada\n", (int)avisos);
        exit(0);
    }
    sleep(1);                                /* da tiempo al hijo a instalar los manejadores */
    for (int i = 0; i < 3; i++) { kill(p, SIGUSR1); usleep(100000); }
    kill(p, SIGTERM);
    int estado;
    waitpid(p, &estado, 0);
    printf("padre: hijo terminado con código %d\n", WEXITSTATUS(estado));
    return 0;
}
