/*
 * SCTR - Tema 4. Planificación de procesos
 * 02_analisis_rm.c: análisis de planificabilidad de tareas periódicas con
 * prioridades fijas Rate Monotonic (RM) y con EDF.
 *
 *   - Utilización U = suma(Ci/Ti)
 *   - Cota de Liu y Layland para RM: U <= n(2^(1/n) - 1)  (condición suficiente)
 *   - Análisis de tiempo de respuesta (exacto para D = T):
 *         R = Ci + suma_{j más prioritaria} ceil(R/Tj)*Cj
 *   - EDF: planificable si y solo si U <= 1 (con D = T)
 *
 * Uso: ./02_analisis_rm C1 T1 C2 T2 ...      (sin argumentos usa el ejemplo de clase)
 * Compilar con -lm.
 */
#include <stdio.h>
#include <stdlib.h>
#include <math.h>

#define MAXN 16

int main(int argc, char *argv[])
{
    int n, C[MAXN], T[MAXN];
    if (argc > 2 && (argc - 1) % 2 == 0 && (argc - 1) / 2 <= MAXN) {
        n = (argc - 1) / 2;
        for (int i = 0; i < n; i++) { C[i] = atoi(argv[1 + 2 * i]); T[i] = atoi(argv[2 + 2 * i]); }
    } else {
        int c0[] = { 1, 2, 3 }, t0[] = { 4, 6, 12 };   /* ejemplo de las transparencias */
        n = 3;
        for (int i = 0; i < n; i++) { C[i] = c0[i]; T[i] = t0[i]; }
    }

    /* RM: ordenar por periodo creciente (menor periodo = mayor prioridad) */
    for (int i = 0; i < n; i++)
        for (int j = i + 1; j < n; j++)
            if (T[j] < T[i]) { int a = T[i]; T[i] = T[j]; T[j] = a; a = C[i]; C[i] = C[j]; C[j] = a; }

    double U = 0;
    for (int i = 0; i < n; i++) U += (double)C[i] / T[i];
    double cota = n * (pow(2.0, 1.0 / n) - 1.0);

    printf("Tareas (ordenadas por prioridad RM):\n");
    for (int i = 0; i < n; i++)
        printf("  t%d: C = %d  T = D = %d  U = %.3f\n", i + 1, C[i], T[i], (double)C[i] / T[i]);
    printf("\nU total = %.3f   Cota de Liu-Layland (n = %d) = %.3f\n", U, n, cota);
    if (U <= cota)      printf("RM: U <= cota, planificable (condición suficiente)\n");
    else if (U <= 1.0)  printf("RM: U > cota, test no concluyente: hace falta el análisis de tiempo de respuesta\n");
    else                printf("RM: U > 1, no planificable con ningún algoritmo\n");

    printf("\nAnálisis de tiempo de respuesta (RM):\n");
    int ok = 1;
    for (int i = 0; i < n; i++) {
        int R = C[i], prev = -1, it = 0;
        printf("  t%d: R0 = %d", i + 1, R);
        while (R != prev && R <= T[i]) {
            prev = R;
            R = C[i];
            for (int j = 0; j < i; j++) R += (int)ceil((double)prev / T[j]) * C[j];
            printf(" -> %d", R);
            it++;
        }
        int cumple = R <= T[i];
        ok &= cumple;
        printf("   R = %d %s D = %d  %s\n", R, cumple ? "<=" : ">", T[i], cumple ? "cumple" : "INCUMPLE");
    }
    printf("RM: %s\n", ok ? "PLANIFICABLE" : "NO PLANIFICABLE");
    printf("EDF: %s (U %s 1)\n", U <= 1.0 ? "PLANIFICABLE" : "NO PLANIFICABLE", U <= 1.0 ? "<=" : ">");
    return 0;
}
