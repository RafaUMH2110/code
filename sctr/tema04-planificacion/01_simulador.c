/*
 * SCTR - Tema 4. Planificación de procesos
 * 01_simulador.c: simulador de FCFS, SJF, SRTF, prioridades y Round Robin.
 *
 * Lee los procesos de un fichero de texto (una línea por proceso):
 *     nombre  llegada  rafaga  prioridad      (prioridad: menor número = más prioritario)
 * o usa los del ejemplo de clase si no se indica fichero.
 *
 * Uso:  ./01_simulador fcfs|sjf|srtf|prio|rr [quantum] [fichero]
 * Ej.:  ./01_simulador rr 4
 *
 * Imprime el diagrama de Gantt y los tiempos de espera y de retorno.
 * Unidades de tiempo enteras (ms en los ejemplos).
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAXP 16
#define MAXT 1000

typedef struct {
    char nombre[8];
    int llegada, rafaga, prio;
    int resta, fin;
} proc_t;

static proc_t p[MAXP];
static int np;

static void ejemplo(void)
{
    /* ejemplo de SJF/SRTF de las transparencias */
    const proc_t e[] = {
        { "P1", 0, 7, 3, 0, 0 }, { "P2", 2, 4, 1, 0, 0 },
        { "P3", 4, 1, 4, 0, 0 }, { "P4", 5, 4, 2, 0, 0 },
    };
    np = 4;
    memcpy(p, e, sizeof e);
}

static int leer(const char *fich)
{
    FILE *f = fopen(fich, "r");
    if (f == NULL) { perror(fich); return -1; }
    np = 0;
    while (np < MAXP && fscanf(f, "%7s %d %d %d", p[np].nombre, &p[np].llegada,
                               &p[np].rafaga, &p[np].prio) == 4)
        np++;
    fclose(f);
    return np > 0 ? 0 : -1;
}

/* Elige el proceso que debe ejecutar en el instante t entre los listos.
 * actual: proceso en ejecución (-1 si ninguno). Devuelve -1 si no hay listos. */
static int elegir(const char *alg, int t, int actual)
{
    int expulsivo = strcmp(alg, "srtf") == 0;
    if (actual >= 0 && p[actual].resta > 0 && !expulsivo)
        return actual;                         /* no expulsivo: sigue el actual */
    int mejor = -1;
    for (int i = 0; i < np; i++) {
        if (p[i].llegada > t || p[i].resta == 0) continue;
        if (mejor < 0) { mejor = i; continue; }
        int clave_i, clave_m;
        if (strcmp(alg, "sjf") == 0 || expulsivo) { clave_i = p[i].resta; clave_m = p[mejor].resta; }
        else if (strcmp(alg, "prio") == 0)          { clave_i = p[i].prio;  clave_m = p[mejor].prio; }
        else                                        { clave_i = p[i].llegada; clave_m = p[mejor].llegada; }
        if (clave_i < clave_m) mejor = i;          /* empate: el de menor índice */
    }
    return mejor;
}

int main(int argc, char *argv[])
{
    if (argc < 2) {
        fprintf(stderr, "Uso: %s fcfs|sjf|srtf|prio|rr [quantum] [fichero]\n", argv[0]);
        return EXIT_FAILURE;
    }
    const char *alg = argv[1];
    int q = 4, arg = 2;
    if (strcmp(alg, "rr") == 0 && argc > 2) q = atoi(argv[arg++]);
    if (argc > arg) { if (leer(argv[arg]) != 0) return EXIT_FAILURE; }
    else ejemplo();
    for (int i = 0; i < np; i++) p[i].resta = p[i].rafaga;

    int gantt[MAXT], t = 0, terminados = 0, actual = -1, usado = 0;
    int cola[MAXP * 4], ini = 0, finq = 0;         /* cola FIFO para RR */
    int encolado[MAXP] = { 0 };
    int rr = strcmp(alg, "rr") == 0;

    while (terminados < np && t < MAXT) {
        if (rr) {
            for (int i = 0; i < np; i++)            /* llegadas en t */
                if (p[i].llegada <= t && !encolado[i] && i != actual) { cola[finq++] = i; encolado[i] = 1; }
            if (actual >= 0 && (p[actual].resta == 0 || usado == q)) {
                if (p[actual].resta > 0) cola[finq++] = actual;   /* al final de la cola */
                actual = -1;
            }
            if (actual < 0 && ini < finq) { actual = cola[ini++]; usado = 0; }
        } else {
            actual = elegir(alg, t, actual);
        }
        gantt[t] = actual;
        if (actual >= 0) {
            p[actual].resta--; usado++;
            if (p[actual].resta == 0) { p[actual].fin = t + 1; terminados++; }
        }
        t++;
    }

    printf("Algoritmo %s\n\nGantt: ", alg);
    if (rr) printf("(q = %d) ", q);
    for (int k = 0; k < t; k++)
        if (k == 0 || gantt[k] != gantt[k - 1])
            printf("| %d %s ", k, gantt[k] >= 0 ? p[gantt[k]].nombre : "--");
    printf("| %d\n\n", t);

    double se = 0, sr = 0;
    printf("Proceso  Llegada  Ráfaga  Fin  Retorno  Espera\n");
    for (int i = 0; i < np; i++) {
        int ret = p[i].fin - p[i].llegada, esp = ret - p[i].rafaga;
        se += esp; sr += ret;
        printf("%-7s  %7d  %6d  %3d  %7d  %6d\n", p[i].nombre, p[i].llegada, p[i].rafaga, p[i].fin, ret, esp);
    }
    printf("\nEspera media = %.2f   Retorno medio = %.2f\n", se / np, sr / np);
    return 0;
}
