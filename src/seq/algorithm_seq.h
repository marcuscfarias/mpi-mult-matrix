#ifndef ALGORITHM_SEQ_H
#define ALGORITHM_SEQ_H

/*
 * Sequential reference: computes C = A * B for rectangular matrices stored
 * contiguously, row-major:
 *   A is m x n, B is n x p, C is m x p.
 * Baseline for performance (speedup) and correctness (checksum) of the MPI
 * versions.
 *
 * Inputs are in [-50, 50], so |C[i][j]| <= 2500 * n and int cannot overflow
 * for n up to 858993.
 */
void matmul(const int *a, const int *b, int *c, int m, int n, int p);

#endif /* ALGORITHM_SEQ_H */
