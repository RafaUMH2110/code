/*
 * SCTR - Tema 3. Funciones POSIX (I): procesos
 * 07_sigchld.c: recogida asíncrona de hijos con SIGCHLD. El padre sigue
 *   trabajando y ningún hijo queda zombie.
 *
 * Compilar: gcc -Wall -Wextra -o 07_sigchld 07_sigchld.c
 */
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#include <signal.h>
#include <time.h>
#include <unistd.h>
#include <sys/wait.h>

#define NH 4

static volatile sig_atomic_t recogidos = 0;

static void al_morir_hijo(int sig)
{
    (void)sig;
    int guardado = errno;                     /* waitpid puede cambiarlo */
    while (waitpid(-1, NULL, WNOHANG) > 0)    /* varios hijos, una señal */
        recogidos++;
    errno = guardado;
}

int main(void)
{
    struct sigaction sa = { 0 };
    sa.sa_handler = al_morir_hijo;
    sigemptyset(&sa.sa_mask);
    sa.sa_flags = SA_RESTART | SA_NOCLDSTOP;
    if (sigaction(SIGCHLD, &sa, NULL) == -1) { perror("sigaction"); exit(1); }

    for (int i = 0; i < NH; i++) {
        pid_t p = fork();
        if (p == -1) { perror("fork"); exit(1); }
        if (p == 0) { usleep(100000 * (i / 2 + 1)); _exit(0); }   /* mueren de dos en dos */
    }
    int ciclos = 0;
    while (recogidos < NH) {                  /* el padre no se bloquea en wait */
        struct timespec t = { 0, 10000000 };
        nanosleep(&t, NULL);                  /* trabajo periódico */
        ciclos++;
    }
    printf("recogidos %d hijos mientras el padre hacía %d ciclos de trabajo\n", (int)recogidos, ciclos);
    if (waitpid(-1, NULL, WNOHANG) == -1 && errno == ECHILD) printf("no queda ningún hijo ni zombie\n");
    return 0;
}
