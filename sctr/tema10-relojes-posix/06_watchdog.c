/*
 * SCTR - Tema 10. Funciones POSIX (V): relojes
 * 06_watchdog.c: perro guardián por software. El lazo de control rearma un
 *   temporizador de un solo disparo en cada ciclo; si se cuelga, el
 *   temporizador vence y se pasa a la acción segura.
 *
 * Compilar: gcc -Wall -Wextra -o 06_watchdog 06_watchdog.c -pthread -lrt
 */
#include <stdio.h>
#include <stdlib.h>
#include <signal.h>
#include <time.h>
#include <unistd.h>
#include <stdatomic.h>

static struct timespec t0;
static atomic_int disparado = 0;

static double ms(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (t.tv_sec - t0.tv_sec) * 1e3 + (t.tv_nsec - t0.tv_nsec) / 1e6;
}
static void accion_segura(union sigval v)
{
    (void)v;
    atomic_store(&disparado, 1);
    printf("t = %5.0f ms  WATCHDOG: actuador a posición segura\n", ms());
}
static void rearmar(timer_t w, long plazo_ms)      /* «dar de comer al perro» */
{
    struct itimerspec its = { .it_value = { plazo_ms / 1000, plazo_ms % 1000 * 1000000L } };
    timer_settime(w, 0, &its, NULL);               /* it_interval = 0: un disparo */
}

int main(void)
{
    timer_t w;
    struct sigevent ev = { 0 };
    ev.sigev_notify = SIGEV_THREAD;
    ev.sigev_notify_function = accion_segura;
    if (timer_create(CLOCK_MONOTONIC, &ev, &w) == -1) { perror("timer_create"); exit(1); }

    clock_gettime(CLOCK_MONOTONIC, &t0);
    struct timespec sig = t0;
    for (int k = 0; k < 6 && !atomic_load(&disparado); k++) {
        rearmar(w, 150);                           /* plazo: 1,5 periodos */
        printf("t = %5.0f ms  ciclo %d\n", ms(), k);
        if (k == 3) usleep(400000);                /* el lazo se cuelga */
        sig.tv_nsec += 100000000L;                 /* T = 100 ms */
        if (sig.tv_nsec >= 1000000000L) { sig.tv_nsec -= 1000000000L; sig.tv_sec++; }
        clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &sig, NULL);
    }
    timer_delete(w);
    return 0;
}
