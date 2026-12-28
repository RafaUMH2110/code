/*
 * SCTR - Tema 3: Funciones POSIX (I): procesos
 * 05_fork_exec.c : mini intérprete de órdenes. Lee una orden por línea, crea
 *   un hijo que la ejecuta con execvp y espera su terminación. "salir" termina.
 *
 * Compilar: gcc -Wall -Wextra -o 05_fork_exec 05_fork_exec.c
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/wait.h>

#define MAXARG 16

int main(void)
{
    char linea[256];
    for (;;) {
        printf("sctr> ");
        fflush(stdout);
        if (fgets(linea, sizeof linea, stdin) == NULL) break;
        char *argv[MAXARG];
        int argc = 0;
        for (char *tok = strtok(linea, " \t\n"); tok && argc < MAXARG - 1; tok = strtok(NULL, " \t\n"))
            argv[argc++] = tok;
        argv[argc] = NULL;
        if (argc == 0) continue;
        if (strcmp(argv[0], "salir") == 0) break;

        pid_t p = fork();
        if (p == -1) { perror("fork"); continue; }
        if (p == 0) {
            execvp(argv[0], argv);          /* solo vuelve si hay error */
            perror("execvp");
            _exit(127);
        }
        int estado;
        waitpid(p, &estado, 0);
        if (WIFEXITED(estado) && WEXITSTATUS(estado) != 0)
            printf("[código de salida %d]\n", WEXITSTATUS(estado));
    }
    return 0;
}
