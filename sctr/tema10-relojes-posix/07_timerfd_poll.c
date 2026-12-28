/*
 * SCTR - Tema 10. Funciones POSIX (V): relojes
 * 07_timerfd_poll.c: un solo thread atiende dos periodos y una tubería de
 *   alarmas con timerfd y poll (específico de Linux).
 *
 * Compilar: gcc -Wall -Wextra -o 07_timerfd_poll 07_timerfd_poll.c
 */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <poll.h>
#include <time.h>
#include <unistd.h>
#include <sys/wait.h>
#include <sys/timerfd.h>

static int temporizador(long periodo_ms)
{
    int fd = timerfd_create(CLOCK_MONOTONIC, 0);
    struct timespec p = { periodo_ms / 1000, periodo_ms % 1000 * 1000000L };
    struct itimerspec its = { .it_value = p, .it_interval = p };
    if (fd == -1 || timerfd_settime(fd, 0, &its, NULL) == -1) { perror("timerfd"); exit(1); }
    return fd;
}

int main(void)
{
    int alarma[2];
    if (pipe(alarma) == -1) { perror("pipe"); exit(1); }
    if (fork() == 0) {                             /* emisor de la alarma */
        usleep(330000);
        if (write(alarma[1], "!", 1) != 1) _exit(1);
        _exit(0);
    }
    struct pollfd f[3] = { { temporizador(100), POLLIN, 0 },      /* control  */
                           { temporizador(250), POLLIN, 0 },      /* registro */
                           { alarma[0],         POLLIN, 0 } };    /* alarma   */
    int n_control = 0, n_registro = 0, n_alarma = 0;
    while (n_control < 10) {
        if (poll(f, 3, -1) == -1) { perror("poll"); exit(1); }
        uint64_t n;
        char c;
        if (f[2].revents & POLLIN && read(f[2].fd, &c, 1) == 1) {   /* lo urgente, primero */
            n_alarma++;
            printf("alarma tras %d ciclos de control\n", n_control);
        }
        if (f[0].revents & POLLIN && read(f[0].fd, &n, sizeof n) == sizeof n) n_control += n;
        if (f[1].revents & POLLIN && read(f[1].fd, &n, sizeof n) == sizeof n) n_registro += n;
    }
    printf("control: %d, registro: %d, alarmas: %d\n", n_control, n_registro, n_alarma);
    wait(NULL);
    return 0;
}
