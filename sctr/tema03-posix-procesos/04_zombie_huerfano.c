/*
 * SCTR - Tema 3: Funciones POSIX (I): procesos
 * 04_zombie_huerfano.c
 *   ./04_zombie_huerfano zombie   : el hijo termina y el padre tarda en hacer
 *        wait; durante 5 s el hijo aparece como <defunct> (estado Z) en ps.
 *   ./04_zombie_huerfano huerfano : el padre termina antes que el hijo; el hijo
 *        es adoptado (su PPID cambia a init/systemd o a un "subreaper").
 *
 * Compilar: gcc -Wall -Wextra -o 04_zombie_huerfano 04_zombie_huerfano.c
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/wait.h>

int main(int argc, char *argv[])
{
    int zombie = !(argc > 1 && strcmp(argv[1], "huerfano") == 0);
    pid_t p = fork();
    if (p == -1) { perror("fork"); exit(1); }

    if (zombie) {
        if (p == 0) { printf("hijo %d: termino ya\n", (int)getpid()); exit(0); }
        printf("padre: el hijo %d es zombie durante 5 s. Prueba: ps -o pid,stat,cmd -p %d\n",
               (int)p, (int)p);
        sleep(5);
        wait(NULL);
        printf("padre: wait hecho, el zombie ha desaparecido\n");
    } else {
        if (p == 0) {
            printf("hijo: mi padre es %d\n", (int)getppid());
            sleep(2);
            printf("hijo: ahora mi padre es %d (he sido adoptado)\n", (int)getppid());
            exit(0);
        }
        sleep(1);
        printf("padre %d: termino sin esperar al hijo\n", (int)getpid());
    }
    return 0;
}
