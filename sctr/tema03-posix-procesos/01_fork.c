/*
 * SCTR - Tema 3: Funciones POSIX (I): procesos
 * 01_fork.c : creación de un proceso hijo con fork; padre e hijo distinguen
 *   su papel por el valor devuelto.
 *
 * Compilar: gcc -Wall -Wextra -o 01_fork 01_fork.c
 */
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/types.h>
#include <sys/wait.h>

int main(void)
{
    pid_t pid = fork();
    switch (pid) {
    case -1:
        perror("No se ha podido crear el hijo");
        exit(EXIT_FAILURE);
    case 0:
        printf("Soy el hijo:  PID %d, PPID %d\n", (int)getpid(), (int)getppid());
        exit(EXIT_SUCCESS);
    default:
        printf("Soy el padre: PID %d, PID de mi hijo %d\n", (int)getpid(), (int)pid);
        wait(NULL);                 /* evita que el hijo quede zombie */
    }
    return 0;
}
