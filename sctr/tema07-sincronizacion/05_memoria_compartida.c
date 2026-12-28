/*
 * SCTR - Tema 7. Sincronización y comunicación de procesos
 * 05_memoria_compartida.c: memoria compartida POSIX (shm_open + mmap) entre dos
 * procesos, con un semáforo no nombrado dentro de la propia memoria para la
 * exclusión mutua. Cada proceso suma 1 000 000 de veces a un contador común.
 *
 *   ./05_memoria_compartida       con semáforo: resultado correcto
 *   ./05_memoria_compartida sin   sin semáforo: condición de carrera
 *
 * Linux: el objeto aparece en /dev/shm mientras existe.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <semaphore.h>
#include <sys/mman.h>
#include <unistd.h>
#include <sys/wait.h>

#define NOMBRE "/sctr_shm"
#define N 1000000

typedef struct { sem_t mutex; volatile long contador; } zona_t;

int main(int argc, char *argv[])
{
    int proteger = !(argc > 1 && strcmp(argv[1], "sin") == 0);

    int fd = shm_open(NOMBRE, O_CREAT | O_RDWR, 0600);
    if (fd == -1) { perror("shm_open"); return EXIT_FAILURE; }
    if (ftruncate(fd, sizeof(zona_t)) == -1) { perror("ftruncate"); return EXIT_FAILURE; }
    zona_t *z = mmap(NULL, sizeof *z, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (z == MAP_FAILED) { perror("mmap"); return EXIT_FAILURE; }
    close(fd);                                   /* la proyección sigue válida */

    z->contador = 0;
    sem_init(&z->mutex, 1, 1);                   /* pshared = 1: entre procesos */

    pid_t pid = fork();
    for (int k = 0; k < N; k++) {                /* padre e hijo ejecutan esto */
        if (proteger) sem_wait(&z->mutex);
        z->contador++;
        if (proteger) sem_post(&z->mutex);
    }
    if (pid == 0) { munmap(z, sizeof *z); _exit(0); }

    waitpid(pid, NULL, 0);
    printf("%s: contador = %ld (esperado %d)\n", proteger ? "con semáforo" : "sin semáforo",
           z->contador, 2 * N);
    sem_destroy(&z->mutex);
    munmap(z, sizeof *z);
    shm_unlink(NOMBRE);
    return 0;
}
