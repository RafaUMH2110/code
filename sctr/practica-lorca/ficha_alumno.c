/* ficha_alumno.c - Ficha del sistema: datos de la máquina que interesan en tiempo real.
 * gcc -Wall -Wextra -std=gnu11 -o ficha_alumno ficha_alumno.c */
#include <stdio.h>
#include <sys/resource.h>
#include <sys/utsname.h>
#include <time.h>
#include <unistd.h>

int main(void)
{
    struct utsname u;
    if (uname(&u) == -1) { perror("uname"); return 1; }
    printf("Sistema:              %s %s (%s)\n", u.sysname, u.release, u.machine);
    /* TODO: imprime también
     *  1. el nombre de la máquina                       (campo nodename de u)
     *  2. el número de núcleos disponibles              (sysconf, _SC_NPROCESSORS_ONLN)
     *  3. la memoria física en GiB y el tamaño de página (_SC_PHYS_PAGES, _SC_PAGESIZE)
     *  4. la resolución de CLOCK_MONOTONIC en ns         (clock_getres)
     *  5. la prioridad de tiempo real máxima permitida   (getrlimit, RLIMIT_RTPRIO) */
    return 0;
}
