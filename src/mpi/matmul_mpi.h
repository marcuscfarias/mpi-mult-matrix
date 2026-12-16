#ifndef MATMUL_MPI_H
#define MATMUL_MPI_H

#include <mpi.h>

#define ROOT 0

/* Seconds this process spent in each phase, waiting included. */
typedef struct {
    double distribute_s, compute_s, gather_s;
} PhaseTimes;

/*
 * The only thing that changes between the MPI versions: each program links
 * main_mpi.c with one implementation of this function, so that input, timing
 * and checksum are the same for all of them.
 *
 * Computes C = A * B (A is m x n, B is n x p, C is m x p; contiguous,
 * row-major). The dimensions are valid on every process, but a, b and c only on
 * ROOT: distributing the inputs and gathering C are part of the work, and of the
 * official time. Collective over comm; failures abort the program.
 */
void matmul_mpi(const int *a, const int *b, int *c, int m, int n, int p,
                MPI_Comm comm, PhaseTimes *times);

#endif /* MATMUL_MPI_H */
