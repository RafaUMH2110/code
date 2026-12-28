/*
 * SCTR - Tema 10. Funciones POSIX (V): relojes POSIX
 * 04_temporizador_senal.c: temporizador POSIX periódico (timer_create) que
 * notifica con una señal de tiempo real cada 100 ms. El programa espera la
 * señal de forma síncrona con sigwaitinfo (sin manejador) y mide el instante
 * de cada expiración. Se muestra también timer_getoverrun.
 */
#include <stdio.h>
#include <stdlib.h>
#include <signal.h>
#include <time.h>

int main(void)
{
    sigset_t set;
    sigemptyset(&set);
    sigaddset(&set, SIGRTMIN);
    sigprocmask(SIG_BLOCK, &set, NULL);         /* bloquear: se recoge con sigwaitinfo */

    struct sigevent ev = { 0 };
    ev.sigev_notify = SIGEV_SIGNAL;
    ev.sigev_signo  = SIGRTMIN;
    timer_t tm;
    if (timer_create(CLOCK_MONOTONIC, &ev, &tm) == -1) { perror("timer_create"); return EXIT_FAILURE; }

    struct itimerspec its = {
        .it_value    = { 0, 100000000 },        /* primera expiración: 100 ms */
        .it_interval = { 0, 100000000 },        /* periodo: 100 ms            */
    };
    struct timespec t0, t;
    clock_gettime(CLOCK_MONOTONIC, &t0);
    timer_settime(tm, 0, &its, NULL);           /* 0 = tiempo relativo */

    for (int k = 1; k <= 10; k++) {
        siginfo_t info;
        sigwaitinfo(&set, &info);
        clock_gettime(CLOCK_MONOTONIC, &t);
        double ms = (t.tv_sec - t0.tv_sec) * 1e3 + (t.tv_nsec - t0.tv_nsec) / 1e6;
        printf("expiración %2d en t = %7.2f ms (ideal %4d ms)  overrun = %d\n", k, ms, k * 100, timer_getoverrun(tm));
    }
    timer_delete(tm);
    return 0;
}
