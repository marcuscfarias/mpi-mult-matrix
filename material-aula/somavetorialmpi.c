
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

        // Envia os dados aos demais processos
        for (int p = 1; p < size; p++) {
            MPI_Send(&A[p * chunk], chunk, MPI_INT,
                     p, 0, MPI_COMM_WORLD);

            MPI_Send(&B[p * chunk], chunk, MPI_INT,
                     p, 1, MPI_COMM_WORLD);
        }

        // Processo 0 copia sua propria parte
        for (int i = 0; i < chunk; i++) {
            local_A[i] = A[i];
            local_B[i] = B[i];
        }

    } else {

        // Recebe os dados do processo 0
        MPI_Recv(local_A, chunk, MPI_INT,
                 0, 0, MPI_COMM_WORLD, MPI_STATUS_IGNORE);

        MPI_Recv(local_B, chunk, MPI_INT,
                 0, 1, MPI_COMM_WORLD, MPI_STATUS_IGNORE);
    }

    // Todos os processos executam a soma local
    for (int i = 0; i < chunk; i++) {
        local_C[i] = local_A[i] + local_B[i];
    }

    if (rank == 0) {

        // Copia o resultado do processo 0
        for (int i = 0; i < chunk; i++) {
            C[i] = local_C[i];
        }

        // Recebe os resultados dos demais processos
        for (int p = 1; p < size; p++) {
            MPI_Recv(&C[p * chunk], chunk, MPI_INT,
                     p, 2, MPI_COMM_WORLD, MPI_STATUS_IGNORE);
        }

        // Imprime o vetor resultante
        for (int i = 0; i < N; i++) {
            printf("C[%d] = %d\n", i, C[i]);
        }

    } else {

        // Envia o resultado ao processo 0
        MPI_Send(local_C, chunk, MPI_INT,
                 0, 2, MPI_COMM_WORLD);
    }

    MPI_Finalize();
    return 0;
}
