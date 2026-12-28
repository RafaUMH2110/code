/*
 * SCTR - Tema 3. Funciones POSIX (I): procesos
 * 08_supervisor.c: proceso supervisor que relanza a un proceso de control
 *   cuando termina de forma anormal, con un máximo de reintentos.
 *
 * Compilar: gcc -Wall -Wextra -o 08_supervisor 08_supervisor.c
 */
#include <stdio.h>
#include <stdlib.h>
#include <signal.h>
#include <unistd.h>
#include <sys/wait.h>

#define MAX_REINTENTOS 3

static void control(int intento)              /* simula el proceso de control */
{
    usleep(200000);
    if (intento == 0) raise(SIGSEGV);         /* 1.er arranque: fallo grave  */
    if (intento == 1) _exit(3);               /* 2.º arranque: error interno */
    _exit(EXIT_SUCCESS);                      /* 3.º: termina bien           */
}

int main(void)
{
    for (int intento = 0; intento <= MAX_REINTENTOS; intento++) {
        pid_t p = fork();
        if (p == -1) { perror("fork"); exit(EXIT_FAILURE); }
        if (p == 0) control(intento);

        int e;
        waitpid(p, &e, 0);
        if (WIFEXITED(e) && WEXITSTATUS(e) == 0) {
            printf("intento %d: el control termina correctamente\n", intento);
            return EXIT_SUCCESS;
        }
        if (WIFSIGNALED(e)) printf("intento %d: terminado por la señal %d -> relanzar\n", intento, WTERMSIG(e));
        else                printf("intento %d: código de error %d -> relanzar\n", intento, WEXITSTATUS(e));
        /* aquí se llevaría la planta a un estado seguro antes de relanzar */
    }
    printf("demasiados fallos: parada segura\n");
    return EXIT_FAILURE;
}
