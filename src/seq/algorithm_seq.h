#ifndef ALGORITHM_SEQ_H
#define ALGORITHM_SEQ_H

/*
 * Sequential reference: computes C = A * B for rectangular matrices stored
 * row-major, following the BLAS (m, n, k) naming:
 *   A is m x k, B is k x n, C is m x n.
 * Baseline for performance (speedup) and correctness (checksum) of the MPI
 * versions.
 */
void matmul(const double *A, const double *B, double *C, int m, int n, int k);

#endif /* ALGORITHM_SEQ_H */
