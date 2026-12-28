/*
 * SCTR - Tema 9. Relojes en tiempo real
 * 03_cristian.c: simulación de la estimación del desfase entre dos relojes
 *   con cuatro marcas de tiempo (algoritmo de Cristian / NTP).
 *   El reloj del cliente va 40 ms adelantado; la red tarda un tiempo aleatorio
 *   distinto en cada sentido.
 *
 * Compilar: gcc -Wall -Wextra -o 03_cristian 03_cristian.c -lm
 */
#include <stdio.h>
#include <stdlib.h>
#include <math.h>

int main(void)
{
    const double desfase = 40.0;                 /* cliente - servidor (ms) */
    double mejor_rtt = 1e9, mejor_est = 0;
    srand(7);
    for (int k = 0; k < 8; k++) {
        double t = 1000.0 * k;                   /* tiempo real */
        double ida = 1 + rand() % 90 / 10.0, vuelta = 1 + rand() % 90 / 10.0, proc = 0.5;
        double t1 = t + desfase;                 /* cliente envía    */
        double t2 = t + ida;                     /* servidor recibe  */
        double t3 = t2 + proc;                   /* servidor contesta */
        double t4 = t3 + vuelta + desfase;       /* cliente recibe   */
        double rtt = (t4 - t1) - (t3 - t2);
        double est = ((t1 - t2) + (t4 - t3)) / 2;
        printf("ronda %d: ida+vuelta = %5.1f ms  desfase estimado = %5.2f ms  error = %5.2f (cota %.2f)\n",
               k, rtt, est, est - desfase, rtt / 2);
        if (rtt < mejor_rtt) { mejor_rtt = rtt; mejor_est = est; }
    }
    printf("mejor ronda (menor ida+vuelta): desfase = %.2f ms, error = %.2f ms\n", mejor_est, fabs(mejor_est - desfase));
    return 0;
}
