#include "kernel_ia.h"

#include <stddef.h>
#include <string.h>

/* A block of B takes 32 * 1024 * 4 bytes = 128 KB, half of the L2 cache of a
 * Haswell core, and is reused by every row of A. The piece of C and the rows of
 * B in use take 4 KB each and stay in L1. */
#define K_BLOCK 32
#define J_BLOCK 1024

/* Rows of B combined in each pass: C is loaded and stored once for all of them. */
#define K_UNROLL 4

/* Columns per step. At -O2, gcc 12 only vectorizes loops whose length is a known
 * multiple of the vector size, and only sees it when the index starts at 0. */
#define J_STEP 16

static int min(int x, int y)
{
    return x < y ? x : y;
}

/* c[j] += sum of a[k] * B[k][j], for the columns and rows of one block of B. */
static void update_row(const int *restrict a, const int *restrict b,
                       int *restrict c, int k_count, int j_count, size_t stride)
{
    int k = 0;

    for (; k + K_UNROLL <= k_count; k += K_UNROLL) {
        const int a0 = a[k], a1 = a[k + 1], a2 = a[k + 2], a3 = a[k + 3];
        const int *restrict b0 = b + (size_t)k * stride;
        const int *restrict b1 = b0 + stride;
        const int *restrict b2 = b1 + stride;
        const int *restrict b3 = b2 + stride;

        int j = 0;

        for (; j + J_STEP <= j_count; j += J_STEP)
            for (int v = 0; v < J_STEP; v++)
                c[j + v] += a0 * b0[j + v] + a1 * b1[j + v] +
                            a2 * b2[j + v] + a3 * b3[j + v];
        for (; j < j_count; j++)
            c[j] += a0 * b0[j] + a1 * b1[j] + a2 * b2[j] + a3 * b3[j];
    }
    for (; k < k_count; k++) {
        const int a0 = a[k];
        const int *restrict b0 = b + (size_t)k * stride;

        for (int j = 0; j < j_count; j++)
            c[j] += a0 * b0[j];
    }
}

void kernel_ia(const int *restrict a, const int *restrict b, int *restrict c,
               int rows, int n, int p)
{
    memset(c, 0, (size_t)rows * (size_t)p * sizeof *c);

    for (int jj = 0; jj < p; jj += J_BLOCK) {
        const int j_count = min(J_BLOCK, p - jj);

        for (int kk = 0; kk < n; kk += K_BLOCK) {
            const int k_count = min(K_BLOCK, n - kk);
            const int *block = b + (size_t)kk * (size_t)p + jj;

            for (int i = 0; i < rows; i++)
                update_row(a + (size_t)i * (size_t)n + kk, block,
                           c + (size_t)i * (size_t)p + jj, k_count, j_count,
                           (size_t)p);
        }
    }
}
