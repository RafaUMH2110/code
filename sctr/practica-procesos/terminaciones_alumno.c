/* terminaciones_alumno.c - Cuatro hijos que terminan de forma distinta: el padre hace el diagnóstico.
 * gcc -Wall -Wextra -std=gnu11 -o terminaciones_alumno terminaciones_alumno.c */
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

#define N 4

static void hijo(int i)
{
    switch (i) {
    case 0: exit(0);                            /* todo bien */
    case 1: exit(3);                            /* error detectado por el programa */
    case 2: { int *volatile p = NULL; *p = 1; } /* acceso a memoria no válido */
            break;
    case 3: for (;;) pause();                   /* no termina: lo matará el padre */
    }
    exit(99);
}

static void diagnostico(int i, pid_t pid, int estado)
{
    /* TODO 3: distingue la terminación normal (WIFEXITED, WEXITSTATUS) de la provocada
     * por una señal (WIFSIGNALED, WTERMSIG; strsignal da el nombre de la señal) */
    printf("Hijo %d (PID %d): estado 0x%04x\n", i, (int)pid, (unsigned)estado);
}

int main(void)
{
    pid_t pid[N];

    for (int i = 0; i < N; i++) {
        pid[i] = -1;    /* TODO 1: crea el hijo i, que debe llamar a hijo(i) */
        (void)hijo;     /* borra esta línea cuando uses la función */
    }
    sleep(1);
    /* TODO 2: envía SIGKILL al hijo 3. Comprueba antes que pid[3] > 0:
     * kill(-1, ...) envía la señal a TODOS tus procesos y te expulsaría de lorca */

    int estado;
    pid_t p;
    while ((p = wait(&estado)) > 0)
        for (int i = 0; i < N; i++)
            if (pid[i] == p) diagnostico(i, p, estado);
    return 0;
}
