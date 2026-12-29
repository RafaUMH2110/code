/* cronometro_alumno.c - Ejecuta una orden y mide su tiempo real y de CPU, como la orden time.
 * Uso: ./cronometro_alumno orden [argumentos]
 * gcc -Wall -Wextra -std=gnu11 -o cronometro_alumno cronometro_alumno.c */
#include <stdio.h>
#include <stdlib.h>
#include <sys/resource.h>
#include <sys/time.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static double ahora(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec * 1e-9;
}

static double seg(struct timeval t) { return t.tv_sec + t.tv_usec * 1e-6; }

int main(int argc, char *argv[])
{
    if (argc < 2) { fprintf(stderr, "Uso: %s orden [argumentos]\n", argv[0]); return 1; }

    double t0 = ahora();
    int estado = 0;
    struct rusage uso = {0};
    /* TODO: crea un hijo que ejecute argv[1] con sus argumentos (execvp). Si exec falla,
     * el hijo debe avisar y terminar con _exit(127).
     * El padre espera con wait4(pid, &estado, 0, &uso), que además rellena `uso`. */
    double real = ahora() - t0;

    fprintf(stderr, "\nreal    %.3f s\nusuario %.3f s\nsistema %.3f s\n",
            real, seg(uso.ru_utime), seg(uso.ru_stime));
    if (WIFEXITED(estado)) fprintf(stderr, "código de salida %d\n", WEXITSTATUS(estado));
    else if (WIFSIGNALED(estado)) fprintf(stderr, "terminada por la señal %d\n", WTERMSIG(estado));
    return WIFEXITED(estado) ? WEXITSTATUS(estado) : 128 + WTERMSIG(estado);
}
