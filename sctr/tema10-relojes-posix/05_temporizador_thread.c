/*
 * SCTR - Tema 10. Funciones POSIX (V): relojes POSIX
 * 05_temporizador_thread.c: temporizador que, al expirar, ejecuta una función
 * en un thread (SIGEV_THREAD), sin señales. Primera expiración en un instante
 * ABSOLUTO (TIMER_ABSTIME) y después periódica cada 250 ms; se detiene tras 6.
 */
#include <stdio.h>
#include <stdlib.h>
#include <signal.h>
#include <time.h>
#include <unistd.h>
#include <stdatomic.h>

static atomic_int cuenta = 0;
static struct timespec t0;

static void al_expirar(union sigval sv)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    double ms = (t.tv_sec - t0.tv_sec) * 1e3 + (t.tv_nsec - t0.tv_nsec) / 1e6;
    int n = atomic_fetch_add(&cuenta, 1) + 1;
    printf("[%s] expiración %d en t = %.2f ms\n", (char *)sv.sival_ptr, n, ms);
}

int main(void)
{
    struct sigevent ev = { 0 };
    ev.sigev_notify = SIGEV_THREAD;
    ev.sigev_notify_function = al_expirar;
    ev.sigev_value.sival_ptr = "control";
    timer_t tm;
    if (timer_create(CLOCK_MONOTONIC, &ev, &tm) == -1) { perror("timer_create"); return EXIT_FAILURE; }

    clock_gettime(CLOCK_MONOTONIC, &t0);
    struct itimerspec its = { .it_interval = { 0, 250000000 } };
    its.it_value = t0;
    its.it_value.tv_sec += 1;                    /* primera: t0 + 1 s, absoluta */
    timer_settime(tm, TIMER_ABSTIME, &its, NULL);

    while (atomic_load(&cuenta) < 6) usleep(10000);
    struct itimerspec parar = { 0 };             /* it_value = 0 desarma */
    timer_settime(tm, 0, &parar, NULL);
    timer_delete(tm);
    printf("temporizador desarmado y eliminado\n");
    return 0;
}
