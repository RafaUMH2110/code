/* Suma de un vector con OpenMP. Compilar: gcc -fopenmp -O2 -o openmp openmp.c */
#include <omp.h>
#include <stdio.h>
#include <stdlib.h>

int main(void) {
    const long n = 200000000L;
    double suma = 0.0;
    double t0 = omp_get_wtime();
#pragma omp parallel reduction(+ : suma)
    {
#pragma omp master
        printf("Hilos OpenMP: %d\n", omp_get_num_threads());
#pragma omp for
        for (long i = 1; i <= n; i++) suma += 1.0 / ((double)i * i);
    }
    printf("Suma = %.10f  (pi^2/6 = 1.6449340668)  t = %.2f s\n", suma, omp_get_wtime() - t0);
    return 0;
}
