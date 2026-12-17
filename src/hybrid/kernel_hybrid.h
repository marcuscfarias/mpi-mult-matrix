#ifndef KERNEL_HYBRID_H
#define KERNEL_HYBRID_H

/*
 * Local product of the hybrid version: the one of kernel_opt(), with the rows of A
 * and C divided among the OpenMP threads of this process. The contract is the same:
 * C = A * B, with A rows x n, B n x p and C rows x p, contiguous and row-major. C
 * must not overlap A or B. Accepts rows == 0 and fewer rows than threads.
 *
 * The number of threads comes from OMP_NUM_THREADS. Makes no MPI call.
 */
void kernel_hybrid(const int *restrict a, const int *restrict b, int *restrict c,
                   int rows, int n, int p);

#endif /* KERNEL_HYBRID_H */
