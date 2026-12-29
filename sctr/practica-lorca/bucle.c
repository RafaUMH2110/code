/* bucle.c - Proceso que no termina solo: para practicar ps, top, Ctrl+Z, bg y kill.
 * Uso: ./bucle          consume una CPU entera      ./bucle duerme    casi no consume
 * gcc -Wall -Wextra -o bucle bucle.c */
#include <stdio.h>
#include <string.h>
#include <unistd.h>

int main(int argc, char *argv[])
{
    int duerme = argc > 1 && strcmp(argv[1], "duerme") == 0;
    volatile unsigned long n = 0;

    printf("PID %d. Páralo cuando acabes.\n", (int)getpid());
    for (;;) {
        n++;
        if (duerme) sleep(1);
    }
}
