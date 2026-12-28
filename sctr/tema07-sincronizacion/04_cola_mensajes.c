/*
 * SCTR - Tema 7. Sincronización y comunicación de procesos
 * 04_cola_mensajes.c: cola de mensajes POSIX (mq_open) entre dos procesos.
 * El emisor envía alarmas con distinta prioridad; la cola entrega primero
 * las de mayor prioridad, algo que una tubería no puede hacer.
 *
 * El emisor escribe los mensajes antes de que el receptor empiece a leer,
 * para que se vea la reordenación por prioridad.
 * Linux: la cola aparece en /dev/mqueue mientras existe.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <mqueue.h>
#include <unistd.h>
#include <sys/wait.h>

#define NOMBRE "/sctr_alarmas"
#define TAM    64

int main(void)
{
    struct mq_attr at = { .mq_maxmsg = 8, .mq_msgsize = TAM };
    mq_unlink(NOMBRE);                                   /* por si quedó de otra ejecución */
    mqd_t q = mq_open(NOMBRE, O_CREAT | O_EXCL | O_RDWR, 0600, &at);
    if (q == (mqd_t)-1) { perror("mq_open"); return EXIT_FAILURE; }

    pid_t pid = fork();
    if (pid == 0) {                                      /* hijo: emisor */
        struct { const char *txt; unsigned prio; } m[] = {
            { "temperatura alta", 5 }, { "registro diario", 1 },
            { "PARADA DE EMERGENCIA", 30 }, { "presión baja", 10 },
        };
        for (int i = 0; i < 4; i++) {
            if (mq_send(q, m[i].txt, strlen(m[i].txt) + 1, m[i].prio) == -1) perror("mq_send");
            printf("emisor:   envío  [%2u] %s\n", m[i].prio, m[i].txt);
        }
        mq_close(q);
        fflush(stdout);                      /* _exit no vacía los búferes de stdio */
        _exit(0);
    }
    waitpid(pid, NULL, 0);                               /* deja que lleguen todos */

    char buf[TAM];
    unsigned prio;
    for (int i = 0; i < 4; i++) {
        if (mq_receive(q, buf, TAM, &prio) == -1) { perror("mq_receive"); break; }
        printf("receptor: recibo [%2u] %s\n", prio, buf);
    }
    mq_close(q);
    mq_unlink(NOMBRE);                                   /* borra la cola del sistema */
    return 0;
}
