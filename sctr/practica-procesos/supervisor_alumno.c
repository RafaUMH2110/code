/* supervisor_alumno.c - Supervisor de una planta con tres procesos: sensor, control y alarma.
 * Relanza el que falle (hasta MAX_FALLOS veces) y los para en orden al acabar.
 * Uso: ./supervisor_alumno [segundos]       (12 por defecto; Ctrl+C para antes)
 * gcc -Wall -Wextra -std=gnu11 -o supervisor_alumno supervisor_alumno.c */
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define MAX_FALLOS 3

static time_t t0;
#define LOG(...) do { printf("[%2ld s] ", (long)(time(NULL) - t0)); \
                      printf(__VA_ARGS__); fflush(stdout); } while (0)

/* ---------- subsistemas: cada uno es un proceso ---------- */
static void sensor(void)  { for (;;) sleep(1); }
static void alarma(void)  { for (;;) sleep(1); }
static void control(void) { sleep(3); abort(); }    /* fallo simulado a los 3 s */

static struct { const char *nombre; void (*f)(void); pid_t pid; int fallos; } sub[] = {
    {"sensor", sensor, 0, 0}, {"control", control, 0, 0}, {"alarma", alarma, 0, 0},
};
#define N (int)(sizeof sub / sizeof sub[0])

static sigset_t senales;                /* SIGCHLD, SIGINT, SIGTERM y SIGALRM */

static void lanzar(int i)
{
    /* TODO 1: crea el proceso del subsistema i y guarda su PID en sub[i].pid.
     * El hijo debe ignorar SIGINT, desbloquear `senales` (la máscara se hereda)
     * y llamar a sub[i].f(). El padre anota el lanzamiento con LOG. */
    LOG("%s sin lanzar\n", sub[i].nombre);
}

/* Recoge a todos los hijos terminados. Devuelve 0 si hay que parar la planta. */
static int recoger(void)
{
    /* TODO 2: con waitpid(-1, &estado, WNOHANG) en un bucle, recoge a los hijos muertos,
     * escribe la causa, cuenta el fallo y relanza el subsistema.
     * Si ya ha fallado MAX_FALLOS veces, devuelve 0. */
    return 1;
}

static void parar(void)
{
    /* TODO 3: envía SIGTERM a cada subsistema vivo, en orden inverso al de arranque,
     * y espera a que termine. Nunca llames a kill con un PID <= 0. */
}

int main(int argc, char *argv[])
{
    t0 = time(NULL);
    sigemptyset(&senales);
    sigaddset(&senales, SIGCHLD); sigaddset(&senales, SIGINT);
    sigaddset(&senales, SIGTERM); sigaddset(&senales, SIGALRM);
    sigprocmask(SIG_BLOCK, &senales, NULL);     /* se atienden con sigwaitinfo, una a una */

    for (int i = 0; i < N; i++) lanzar(i);
    alarm(argc > 1 ? atoi(argv[1]) : 12);

    for (;;) {
        int s = sigwaitinfo(&senales, NULL);    /* espera sin consumir CPU */
        if (s == -1) continue;
        if (s != SIGCHLD) { LOG("orden de parada (%s)\n", strsignal(s)); break; }
        if (!recoger()) break;
    }
    parar();
    return 0;
}
