/*
 * SCTR - Tema 6. Funciones POSIX (III): planificación en Unix
 * 02_proceso_fifo.c: proceso con SCHED_FIFO y prioridad 17 que crea un hijo.
 * Versión corregida del ejemplo clásico de clase.
 *
 * Padre e hijo se fijan a la CPU 0 para que compitan por el mismo procesador.
 *   ./02_proceso_fifo         sin sleep: con FIFO y la misma prioridad, el que
 *                             tiene la CPU no la suelta hasta que termina
 *   ./02_proceso_fifo sleep   con sleep(1): al bloquearse cede la CPU y se alternan
 *
 * Necesita privilegios (root o CAP_SYS_NICE):  sudo ./02_proceso_fifo
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sched.h>
#include <unistd.h>
#include <sys/types.h>
#include <sys/wait.h>

static void trabajo(const char *quien, int ini, int dormir)
{
    for (int i = ini; i < 10; i += 2) {
        printf("%s %d\n", quien, i);
        fflush(stdout);
        if (dormir) sleep(1);
        else for (volatile long k = 0; k < 30000000; k++) ;   /* cómputo sin bloquearse */
    }
}

int main(int argc, char *argv[])
{
    int dormir = argc > 1 && strcmp(argv[1], "sleep") == 0;

    cpu_set_t cpus;                     /* todo en la CPU 0 */
    CPU_ZERO(&cpus);
    CPU_SET(0, &cpus);
    if (sched_setaffinity(0, sizeof cpus, &cpus) == -1) perror("sched_setaffinity");

    struct sched_param param = { .sched_priority = 17 };
    if (sched_setscheduler(0, SCHED_FIFO, &param) == -1) {
        perror("sched_setscheduler (¿falta sudo?)");
        return EXIT_FAILURE;
    }

    pid_t pid = fork();                 /* el hijo hereda política, prioridad y afinidad */
    switch (pid) {
    case -1:
        perror("fork");
        return EXIT_FAILURE;
    case 0:
        printf("Hijo:  PID %d, política %d (1 = FIFO)\n", (int)getpid(), sched_getscheduler(0));
        trabajo("  hijo ", 0, dormir);
        return EXIT_SUCCESS;
    default:
        printf("Padre: PID %d, hijo %d\n", (int)getpid(), (int)pid);
        trabajo("padre  ", 1, dormir);
        waitpid(pid, NULL, 0);
    }
    return EXIT_SUCCESS;
}
