#ifndef KERNEL_IA_H
#define KERNEL_IA_H

/*
 * Local product of the AI version: C = A * B, with A rows x n, B n x p and
 * C rows x p, contiguous and row-major. C must not overlap A or B. Accepts
 * rows == 0, which happens with more processes than rows.
 */
void kernel_ia(const int *restrict a, const int *restrict b, int *restrict c,
               int rows, int n, int p);

#endif /* KERNEL_IA_H */
