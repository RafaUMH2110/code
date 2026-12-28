/*
 * SCTR - Tema POSIX: Semáforos
 * 03_seccion_critica_procesos.c : semáforo NOMBRADO compartido por N procesos
 *   (padre + N-1 hijos). Cada proceso escribe una línea carácter a carácter.
 *   Ejecutar con argumento "sin" para ver el resultado sin sincronización.
 *
 * Compilar: gcc -Wall -Wextra -o 03_seccion_critica_procesos 03_seccion_critica_procesos.c -pthread
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <sched.h>
#include <semaphore.h>
#include <sys/wait.h>

#define NUM_PROCESOS 5
#define NOMBRE_SEM   "/sctr_sc"

int main(int argc, char *argv[])
{
    char buffer[200];
    int i, n = NUM_PROCESOS;
    int usar_sem = !(argc > 1 && strcmp(argv[1], "sin") == 0);
    pid_t hijo;
    sem_t *sem;

    sem_unlink(NOMBRE_SEM);                         /* por si quedó de una ejecución previa */
    sem = sem_open(NOMBRE_SEM, O_CREAT | O_EXCL, 0644, 1);
    if (sem == SEM_FAILED) { perror("sem_open"); exit(1); }   /* ¡SEM_FAILED, no -1! */

    for (i = 1; i < n; i++) {
        hijo = fork();
        if (hijo == -1) { perror("fork"); exit(1); }
        if (hijo == 0) break;                       /* el hijo sale del bucle */
    }
    /* i identifica al proceso; el padre tiene i == n */
    snprintf(buffer, sizeof buffer, "i:%d  PID:%d  PPID:%d\n", i, (int)getpid(), (int)getppid());

    if (usar_sem && sem_wait(sem) == -1) { perror("sem_wait"); exit(1); }   /* entrada */
    for (char *c = buffer; *c; c++) { fputc(*c, stderr); sched_yield(); }  /* SC */
    if (usar_sem && sem_post(sem) == -1) { perror("sem_post"); exit(1); }   /* salida */

    sem_close(sem);                                 /* cada proceso cierra su referencia */
    if (i == n) {
        for (int k = 1; k < n; k++) wait(NULL);
        sem_unlink(NOMBRE_SEM);                     /* el padre elimina el nombre */
        printf("Padre: hijos terminados, semáforo eliminado\n");
    }
    return 0;
}
