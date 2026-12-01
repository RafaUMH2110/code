/* Anillo MPI: el rango 0 envía un testigo que da una vuelta completa.
   Compilar: mpicc -O2 -o mpi_anillo mpi_anillo.c */
#include <mpi.h>
#include <stdio.h>
#include <unistd.h>

int main(int argc, char **argv) {
    int rango, tam, testigo = 0;
    char nodo[MPI_MAX_PROCESSOR_NAME];
    int ln;
    MPI_Init(&argc, &argv);
    MPI_Comm_rank(MPI_COMM_WORLD, &rango);
    MPI_Comm_size(MPI_COMM_WORLD, &tam);
    MPI_Get_processor_name(nodo, &ln);
    printf("rango %d de %d en %s\n", rango, tam, nodo);
    fflush(stdout);

    if (rango == 0) {
        testigo = 1;
        MPI_Send(&testigo, 1, MPI_INT, 1 % tam, 0, MPI_COMM_WORLD);
        MPI_Recv(&testigo, 1, MPI_INT, tam - 1, 0, MPI_COMM_WORLD, MPI_STATUS_IGNORE);
        printf("El testigo volvió al rango 0 con valor %d\n", testigo);
    } else {
        MPI_Recv(&testigo, 1, MPI_INT, rango - 1, 0, MPI_COMM_WORLD, MPI_STATUS_IGNORE);
        testigo++;
        MPI_Send(&testigo, 1, MPI_INT, (rango + 1) % tam, 0, MPI_COMM_WORLD);
    }
    MPI_Finalize();
    return 0;
}
