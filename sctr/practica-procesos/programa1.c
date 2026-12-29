/* programa1.c - fork: un proceso crea un hijo y cada uno se identifica.
 * gcc -Wall -Wextra -o programa1 programa1.c */
#include <stdio.h>
#include <stdlib.h>
#include <sys/types.h>
#include <unistd.h>

int main(void)
{
    pid_t pid = fork();

    switch (pid) {
    case -1:
        perror("No se ha podido crear el hijo");
        exit(1);
    case 0:
        printf("Soy el hijo, mi PID es %d y mi PPID es %d\n",
               (int)getpid(), (int)getppid());
        break;
    default:
        printf("Soy el padre, mi PID es %d y el PID de mi hijo es %d\n",
               (int)getpid(), (int)pid);
    }
    exit(0);
}
