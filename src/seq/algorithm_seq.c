#include "algorithm_seq.h"

#include <stddef.h>

/* Kept as the textbook i-j-k triple loop on purpose: it is the baseline the
 * other versions are measured against. */
void matmul(const int *A, const int *B, int *C, int m, int n, int k)
{
    /* size_t because offsets can exceed INT_MAX in large matrices. */
    const size_t rows = m, cols = n, inner = k;

    for (size_t i = 0; i < rows; i++) {
        for (size_t j = 0; j < cols; j++) {
            C[i * cols + j] = 0;
            for (size_t p = 0; p < inner; p++)
                C[i * cols + j] += A[i * inner + p] * B[p * cols + j];
        }
    }
}
