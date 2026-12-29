/* programa3.c - exec: el hijo ejecuta la orden que se pasa como argumento.
 * Uso: ./programa3 orden [argumentos]      por ejemplo: ./programa3 ls -l /
 * gcc -Wall -Wextra -o programa3 programa3.c */
#include <stdio.h>
#include <stdlib.h>
#include <sys/types.h>
#include <unistd.h>

int main(int argc, char *argv[])
{
    if (argc < 2) {
        fprintf(stderr, "Uso: %s orden [argumentos]\n", argv[0]);
        exit(1);
    }

    pid_t childpid = fork();
    if (childpid == -1) {
        perror("Error al crear el hijo");
        exit(1);
    }
    if (childpid == 0) {
        printf("Soy el hijo y voy a ejecutar la orden %s\n", argv[1]);
        fflush(stdout);                 /* execvp descarta lo que quede en el buffer */
        execvp(argv[1], &argv[1]);
        perror("Error al ejecutar la orden");   /* solo se llega aquí si exec falla */
        _exit(127);
    }
    printf("Soy el padre y termino\n");
    exit(0);
}
