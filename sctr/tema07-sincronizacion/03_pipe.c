/*
 * SCTR - Tema 7. Sincronización y comunicación de procesos
 * 03_pipe.c: paso de mensajes entre padre e hijo con una tubería (pipe).
 * El padre envía 5 medidas; el hijo las recibe y calcula su media.
 * La tubería sincroniza sola: read se bloquea si no hay datos y devuelve 0
 * cuando todos los extremos de escritura están cerrados (fin de datos).
 */
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/wait.h>

int main(void)
{
    int fd[2];                               /* fd[0] lectura, fd[1] escritura */
    if (pipe(fd) == -1) { perror("pipe"); return EXIT_FAILURE; }

    pid_t pid = fork();
    if (pid == -1) { perror("fork"); return EXIT_FAILURE; }

    if (pid == 0) {                          /* hijo: consumidor */
        close(fd[1]);                        /* imprescindible: si no, read nunca devuelve 0 */
        double x, suma = 0;
        int n = 0;
        while (read(fd[0], &x, sizeof x) == sizeof x) {
            printf("hijo: recibo %.2f\n", x);
            suma += x; n++;
        }
        printf("hijo: fin de datos, media = %.2f\n", n ? suma / n : 0.0);
        close(fd[0]);
        fflush(stdout);                      /* _exit no vacía los búferes de stdio */
        _exit(0);
    }
    close(fd[0]);                            /* padre: productor */
    for (int i = 1; i <= 5; i++) {
        double x = 20.0 + i * 0.5;
        if (write(fd[1], &x, sizeof x) != sizeof x) perror("write");
        usleep(100000);
    }
    close(fd[1]);                            /* señala el fin al lector */
    waitpid(pid, NULL, 0);
    return 0;
}
