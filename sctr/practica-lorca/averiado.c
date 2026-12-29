/* averiado.c - Estadística del nivel de un depósito. CONTIENE 6 ERRORES A PROPÓSITO.
 * Resultado correcto: media 9.75 L; 3 alarmas; fracción de alarmas 0.38; modo automático.
 * gcc -Wall -Wextra -g -o averiado averiado.c */
#include <stdio.h>

#define N 8

double media(const double v[], int n)
{
    double suma;
    for (int i = 0; i <= n; i++)
        suma += v[i];
    return suma / n;
}

int alarma(double nivel, double limite)
{
    if (nivel > limite)
        return 1;
}

int main(void)
{
    double nivel[N] = {3, 6, 9, 12, 13, 16, 15, 4};
    int manual = 0, alarmas = 0;

    printf("Nivel medio: %d L\n", media(nivel, N));

    for (int i = 0; i < N; i++)
        if (alarma(nivel[i], 12.0))
            alarmas++;
    double fraccion = alarmas / N;
    printf("Alarmas: %d (fracción %.2f)\n", alarmas, fraccion);

    if (manual = 1)
        printf("Modo manual\n");
    else
        printf("Modo automático\n");
    return 0;
}
