/* tuberia_alumno.c - Control todo/nada de un depósito con dos procesos y dos tuberías.
 * La planta envía el volumen al control y recibe la orden de la válvula.
 * gcc -Wall -Wextra -std=gnu11 -o tuberia_alumno tuberia_alumno.c */
#include <stdio.h>
#include <stdlib.h>
#include <sys/wait.h>
#include <unistd.h>

enum { CAUDAL = 3, CAUDALVACI = 7, UMBRAL = 10, CICLOS = 12 };

static void control(int lee, int escribe)
{
    /* TODO 2: mientras lleguen volúmenes por `lee`, responde por `escribe` con un int:
     * 1 si hay que abrir la válvula y 0 si no. Termina cuando read devuelva 0. */
    (void)lee; (void)escribe;
    printf("Control: la planta ha cerrado la tubería, termino\n");
}

int main(void)
{
    int medida[2], orden[2];                    /* [0] para leer, [1] para escribir */
    if (pipe(medida) == -1 || pipe(orden) == -1) { perror("pipe"); exit(1); }

    pid_t pid = fork();
    if (pid == -1) { perror("fork"); exit(1); }
    if (pid == 0) {
        /* TODO 1: cierra los dos extremos que no usa el hijo */
        control(medida[0], orden[1]);
        exit(0);
    }
    /* TODO 1: cierra los dos extremos que no usa el padre */
    /* TODO 3: durante CICLOS ciclos suma CAUDAL al volumen, envíalo, lee la orden y,
     * si hay que abrir, resta CAUDALVACI (sin bajar de 0). Al acabar cierra medida[1]. */
    close(medida[1]);
    wait(NULL);
    return 0;
}
