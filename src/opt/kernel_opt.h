#ifndef KERNEL_OPT_H
#define KERNEL_OPT_H

/*
 * Local product of the optimized version: C = A * B, with A rows x n, B n x p and
 * C rows x p, contiguous and row-major. C must not overlap A or B. Accepts
 * rows == 0, which happens with more processes than rows.
 *
 * Needs a processor with AVX2.
 */
void kernel_opt(const int *restrict a, const int *restrict b, int *restrict c,
                int rows, int n, int p);

#endif /* KERNEL_OPT_H */
