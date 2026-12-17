#include "kernel_hybrid.h"
#include "kernel_opt.h"

#include <omp.h>
#include <stddef.h>

#ifndef _OPENMP
#error "this kernel needs OpenMP: compile with -fopenmp"
#endif

/* First row of a thread; the one of the next thread is where its rows end. Any two
 * threads differ by at most one row. long long: the product may not fit in an int. */
static int first_row(int rows, int threads, int thread)
{
    return (int)((long long)rows * thread / threads);
}

/* Each thread calls the sequential kernel once, on its own block of rows. B is only
 * read, so all of them share one copy, and no two threads write the same row of C:
 * nothing needs to be synchronized until the end of the parallel region.
 *
 * The split is static because every row costs the same. */
void kernel_hybrid(const int *restrict a, const int *restrict b, int *restrict c,
                   int rows, int n, int p)
{
    #pragma omp parallel
    {
        const int threads = omp_get_num_threads(), thread = omp_get_thread_num();
        const int first = first_row(rows, threads, thread);
        const int count = first_row(rows, threads, thread + 1) - first;

        kernel_opt(a + (size_t)first * (size_t)n, b,
                   c + (size_t)first * (size_t)p, count, n, p);
    }
}
