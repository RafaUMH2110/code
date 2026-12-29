/* nivel.c - Control todo/nada de un depósito, sin concurrencia. CONTIENE UN ERROR.
 * Cada segundo entran `caudal` litros; cada 2 s, si volumen > umbral, se evacúan
 * `caudalvaci` litros.
 * Uso: ./nivel caudal caudalvaci umbral [segundos]
 *      ./nivel 3 7 10      parece correcto        ./nivel 3 14 10     falla
 * gcc -Wall -Wextra -g -o nivel nivel.c */
#include <stdio.h>
#include <stdlib.h>

static unsigned int volumen = 0;

static void llenar(unsigned int litros)  { volumen = volumen + litros; }
static void evacuar(unsigned int litros) { volumen = volumen - litros; }

int main(int argc, char *argv[])
{
    if (argc < 4) {
        fprintf(stderr, "Uso: %s caudal caudalvaci umbral [segundos]\n", argv[0]);
        return 1;
    }
    unsigned int caudal = atoi(argv[1]), caudalvaci = atoi(argv[2]), umbral = atoi(argv[3]);
    int segundos = argc > 4 ? atoi(argv[4]) : 12;

    for (int t = 1; t <= segundos; t++) {
        llenar(caudal);
        if (t % 2 == 0 && volumen > umbral)
            evacuar(caudalvaci);
        printf("t = %2d s   volumen = %u L\n", t, volumen);
    }
    return 0;
}
