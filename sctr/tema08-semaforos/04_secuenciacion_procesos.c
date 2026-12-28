/*
 * SCTR - Tema POSIX: Semáforos
 * 04_secuenciacion_procesos.c : padre (impares) e hijo (pares) imprimen del 1
 *   al 20 de forma correlativa con dos semáforos nombrados.
 *
 * Compilar: gcc -Wall -Wextra -o 04_secuenciacion_procesos 04_secuenciacion_procesos.c -pthread
 */
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <fcntl.h>
#include <semaphore.h>
#include <sys/wait.h>

int main(void)
{
    sem_t *sem_1, *sem_2;
    pid_t hijo;

    sem_unlink("/sctr_sem_1");
    sem_unlink("/sctr_sem_2");
    sem_1 = sem_open("/sctr_sem_1", O_CREAT, 0644, 1);   /* padre: desbloqueado */
    sem_2 = sem_open("/sctr_sem_2", O_CREAT, 0644, 0);   /* hijo : bloqueado    */
    if (sem_1 == SEM_FAILED || sem_2 == SEM_FAILED) { perror("sem_open"); exit(1); }

    hijo = fork();
    switch (hijo) {
    case -1:
        perror("fork");
        exit(1);
    case 0:                                   /* hijo: pares */
        for (int i = 2; i <= 20; i += 2) {
            sem_wait(sem_2);
            printf("hijo  valor: %2d\n", i); fflush(stdout);
            sem_post(sem_1);
        }
        sem_close(sem_1); sem_close(sem_2);
        exit(0);
    default:                                  /* padre: impares */
        for (int i = 1; i <= 20; i += 2) {
            sem_wait(sem_1);
            printf("padre valor: %2d\n", i); fflush(stdout);
            sem_post(sem_2);
        }
        wait(NULL);
        sem_close(sem_1); sem_close(sem_2);
        sem_unlink("/sctr_sem_1");            /* sem_unlink recibe el NOMBRE */
        sem_unlink("/sctr_sem_2");
        printf("Padre: semáforos eliminados\n");
    }
    return 0;
}
