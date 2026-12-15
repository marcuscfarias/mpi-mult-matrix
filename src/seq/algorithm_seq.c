#include "algorithm_seq.h"

/* Kept as the textbook i-j-k triple loop on purpose: it is the baseline the
 * other versions are measured against. */
void matmul(const int *a, const int *b, int *c, int m, int n, int p)
{
    /* Views of the contiguous data as 2D arrays, only to allow X[i][j]. */
    const int (*A)[n] = (const int (*)[n])a;
    const int (*B)[p] = (const int (*)[p])b;
    int (*C)[p] = (int (*)[p])c;

    for (int i = 0; i < m; i++) {
        for (int j = 0; j < p; j++) {
            C[i][j] = 0;
            for (int k = 0; k < n; k++) {
                C[i][j] += A[i][k] * B[k][j];
            }
        }
    }
}
