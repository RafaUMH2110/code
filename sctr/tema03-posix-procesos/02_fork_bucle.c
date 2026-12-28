/*
 * SCTR - Tema 3: Funciones POSIX (I): procesos
 * 02_fork_bucle.c : dos formas de crear procesos en un bucle.
 *   "abanico": solo el padre crea hijos (N hijos).
 *   "arbol"  : todos siguen creando (2^N procesos en total).
 * Uso: ./02_fork_bucle abanico|arbol [N]
 *
 * Compilar: gcc -Wall -Wextra -o 02_fork_bucle 02_fork_bucle.c
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/wait.h>

int main(int argc, char *argv[])
{
    int arbol = (argc > 1 && strcmp(argv[1], "arbol") == 0);
    int n = (argc > 2) ? atoi(argv[2]) : 3;
    if (n < 1 || n > 5) n = 3;

    for (int i = 0; i < n; i++) {
        pid_t p = fork();
        if (p == -1) { perror("fork"); exit(1); }
        if (p == 0 && !arbol) {             /* abanico: el hijo no sigue el bucle */
            printf("hijo %d  PID %d  PPID %d\n", i, (int)getpid(), (int)getppid());
            exit(0);
        }
    }
    while (wait(NULL) > 0) ;                /* cada proceso espera a sus hijos */
    if (arbol) printf("proceso PID %d  PPID %d\n", (int)getpid(), (int)getppid());
    return 0;
}
