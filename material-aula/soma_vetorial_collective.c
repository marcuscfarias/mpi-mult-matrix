#include <stdio.h>
#include <mpi.h>

#define N 16

int main(int argc, char *argv[]) {
    int rank, size;
    int A[N], B[N], C[N];

    MPI_Init(&argc, &argv);

    MPI_Comm_rank(MPI_COMM_WORLD, &rank);
    MPI_Comm_size(MPI_COMM_WORLD, &size);

    if (N % size != 0) {
        if (rank == 0)
            printf("N deve ser divisivel pelo numero de processos.\n");
        MPI_Finalize();
        return 1;
    }

    int chunk = N / size;

    int local_A[chunk];
    int local_B[chunk];
    int local_C[chunk];

    if (rank == 0) {

        // Inicializa os vetores
        for (int i = 0; i < N; i++) {
            A[i] = i;
            B[i] = i * 2;
        }
    }

    // Distribui o vetor A entre os processos
    MPI_Scatter(A, chunk, MPI_INT,
                local_A, chunk, MPI_INT,
                0, MPI_COMM_WORLD);

    // Distribui o vetor B entre os processos
    MPI_Scatter(B, chunk, MPI_INT,
                local_B, chunk, MPI_INT,
                0, MPI_COMM_WORLD);

    // Todos os processos executam a soma local
    for (int i = 0; i < chunk; i++) {
        local_C[i] = local_A[i] + local_B[i];
    }

    // Reune os resultados no processo 0
    MPI_Gather(local_C, chunk, MPI_INT,
               C, chunk, MPI_INT,
               0, MPI_COMM_WORLD);

    if (rank == 0) {

        // Imprime o vetor resultante
        for (int i = 0; i < N; i++) {
            printf("C[%d] = %d\n", i, C[i]);
        }
    }

    MPI_Finalize();
    return 0;
}