/* arboles.c - Tres formas de llamar a fork. Predice cuántos procesos hay antes de ejecutarlo.
 * Uso: ./arboles a|b|c &     y, antes de 8 s:  pstree -p $!
 * gcc -Wall -Wextra -o arboles arboles.c */
#include <stdio.h>
#include <sys/wait.h>
#include <unistd.h>

int main(int argc, char *argv[])
{
    char caso = argc > 1 ? argv[1][0] : 'a';

    if (caso == 'a')
        for (int i = 0; i < 3; i++) fork();
    else if (caso == 'b')
        for (int i = 0; i < 3; i++) { if (fork() == 0) break; }
    else
        for (int i = 0; i < 3; i++) { if (fork() != 0) break; }

    printf("PID %d, PPID %d\n", (int)getpid(), (int)getppid());
    fflush(stdout);
    sleep(8);
    while (wait(NULL) > 0) { }          /* cada proceso recoge a sus hijos */
    return 0;
}
