/* programa2.c - wait: el padre espera a que el hijo termine de contar.
 * gcc -Wall -Wextra -o programa2 programa2.c */
#include <stdio.h>
#include <stdlib.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>

int main(void)
{
    pid_t childpid, childdead;

    if ((childpid = fork()) == -1) {
        perror("fork no pudo crear el hijo");
        exit(1);
    }
    if (childpid == 0) {
        printf("Soy el hijo y voy a contar hasta 1000000000\n");
        for (volatile int i = 0; i < 1000000000; i++) { }
        printf("Soy el hijo y he terminado de contar\n");
    } else {
        printf("Soy el padre y voy a esperar a mi hijo\n");
        if ((childdead = wait(NULL)) == -1)
            perror("No he podido esperar al hijo");
        else
            printf("Mi hijo con PID %d ha muerto\n", (int)childdead);
    }
    exit(0);
}
