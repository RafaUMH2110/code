/*
 * SCTR - Tema 3: Funciones POSIX (I): procesos
 * 03_wait_estado.c : el padre crea 3 hijos que terminan de formas distintas y
 *   analiza cómo terminó cada uno con waitpid y las macros WIF*.
 *
 * Compilar: gcc -Wall -Wextra -o 03_wait_estado 03_wait_estado.c
 */
#include <stdio.h>
#include <stdlib.h>
#include <signal.h>
#include <unistd.h>
#include <sys/wait.h>

int main(void)
{
    pid_t hijos[3];
    for (int i = 0; i < 3; i++) {
        hijos[i] = fork();
        if (hijos[i] == -1) { perror("fork"); exit(1); }
        if (hijos[i] == 0) {
            if (i == 0) exit(7);                 /* termina con código 7  */
            if (i == 1) { sleep(1); exit(0); }   /* termina bien, más tarde */
            pause();                             /* espera hasta recibir una señal */
            exit(0);
        }
    }
    sleep(1);
    kill(hijos[2], SIGTERM);                     /* el padre termina al tercero */

    for (int i = 0; i < 3; i++) {
        int estado;
        pid_t p = waitpid(hijos[i], &estado, 0);
        if (WIFEXITED(estado))
            printf("hijo %d (PID %d): exit con código %d\n", i, (int)p, WEXITSTATUS(estado));
        else if (WIFSIGNALED(estado))
            printf("hijo %d (PID %d): terminado por la señal %d\n", i, (int)p, WTERMSIG(estado));
    }
    return 0;
}
