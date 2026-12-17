#include "kernel_opt.h"

#include <immintrin.h>
#include <stddef.h>
#include <string.h>

#ifndef __AVX2__
#error "this kernel needs AVX2: compile with -march=haswell or -mavx2"
#endif

/* The blocks and the unrolling are those of the AI version, so that a difference
 * in time comes from the vector instructions. A block of B takes 128 KB, half of
 * the L2 cache of a Haswell core, and is reused by every row of A. */
#define K_BLOCK 32
#define J_BLOCK 1024

/* Rows of B combined in each pass: C is loaded and stored once for all of them. */
#define K_UNROLL 4

/* Values in a 256-bit register. */
#define VECTOR_INTS 8

static int min(int x, int y)
{
    return x < y ? x : y;
}

/* Unaligned: the rows start anywhere, since p may not be a multiple of 8. */
static inline __m256i load(const int *values)
{
    return _mm256_loadu_si256((const __m256i *)values);
}

static inline void store(int *values, __m256i vector)
{
    _mm256_storeu_si256((__m256i *)values, vector);
}

/* c[j] += sum of a[k] * B[k][j], for the columns and rows of one block of B. */
static void update_row_avx2(const int *restrict a, const int *restrict b,
                            int *restrict c, int k_count, int j_count, size_t stride)
{
    int k = 0;

    for (; k + K_UNROLL <= k_count; k += K_UNROLL) {
        const int a0 = a[k], a1 = a[k + 1], a2 = a[k + 2], a3 = a[k + 3];
        const __m256i va0 = _mm256_set1_epi32(a0), va1 = _mm256_set1_epi32(a1);
        const __m256i va2 = _mm256_set1_epi32(a2), va3 = _mm256_set1_epi32(a3);
        const int *restrict b0 = b + (size_t)k * stride;
        const int *restrict b1 = b0 + stride;
        const int *restrict b2 = b1 + stride;
        const int *restrict b3 = b2 + stride;

        int j = 0;

        for (; j + VECTOR_INTS <= j_count; j += VECTOR_INTS) {
            const __m256i p0 = _mm256_mullo_epi32(va0, load(b0 + j));
            const __m256i p1 = _mm256_mullo_epi32(va1, load(b1 + j));
            const __m256i p2 = _mm256_mullo_epi32(va2, load(b2 + j));
            const __m256i p3 = _mm256_mullo_epi32(va3, load(b3 + j));
            const __m256i sum = _mm256_add_epi32(_mm256_add_epi32(p0, p1),
                                                 _mm256_add_epi32(p2, p3));

            store(c + j, _mm256_add_epi32(load(c + j), sum));
        }
        for (; j < j_count; j++)
            c[j] += a0 * b0[j] + a1 * b1[j] + a2 * b2[j] + a3 * b3[j];
    }
    /* At most 3 rows of B, at the end of the matrix: left to the compiler. */
    for (; k < k_count; k++) {
        const int a0 = a[k];
        const int *restrict b0 = b + (size_t)k * stride;

        for (int j = 0; j < j_count; j++)
            c[j] += a0 * b0[j];
    }
}

void kernel_opt(const int *restrict a, const int *restrict b, int *restrict c,
                int rows, int n, int p)
{
    memset(c, 0, (size_t)rows * (size_t)p * sizeof *c);

    for (int jj = 0; jj < p; jj += J_BLOCK) {
        const int j_count = min(J_BLOCK, p - jj);

        for (int kk = 0; kk < n; kk += K_BLOCK) {
            const int k_count = min(K_BLOCK, n - kk);
            const int *block = b + (size_t)kk * (size_t)p + jj;

            for (int i = 0; i < rows; i++)
                update_row_avx2(a + (size_t)i * (size_t)n + kk, block,
                                c + (size_t)i * (size_t)p + jj, k_count, j_count,
                                (size_t)p);
        }
    }
}
