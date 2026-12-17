#include "timer.h" /* first: see the note in it */

#include "kernel_hybrid.h"
#include "matmul_mpi.h"

#include <stdio.h>
#include <stdlib.h>

/*
 * Hybrid version: MPI divides the rows among processes, and OpenMP divides the rows
 * of each process among its threads (kernel_hybrid.c). Each thread runs the AVX2
 * kernel of the optimized version.
 *
 * The gain is in the communication. Every process needs a whole copy of B, so one
 * process with 20 threads receives it once, where 20 processes would receive it 20
 * times. The computation uses the same cores and the same kernel.
 *
 * The communication is a copy of the one of the optimized version: with the same
 * number of cores, what differs is how they are split into processes and threads.
 * All MPI calls are outside the parallel region, made by the thread that started
 * MPI, so MPI_THREAD_FUNNELED is enough.
 */

/* Rows of each process: counts[r] rows, starting at row starts[r]. */
typedef struct {
    int *counts, *starts;
} RowSplit;

static void *alloc_or_abort(size_t count, size_t size, MPI_Comm comm)
{
    /* At least 1: malloc(0) may return NULL, and a process may have no rows. */
    void *data = malloc(count > 0 ? count * size : 1);

    if (data == NULL) {
        fprintf(stderr, "error: not enough memory for %zu values\n", count);
        MPI_Abort(comm, EXIT_FAILURE);
    }
    return data;
}

static RowSplit split_rows(int rows, int processes, MPI_Comm comm)
{
    RowSplit split = {
        .counts = alloc_or_abort((size_t)processes, sizeof(int), comm),
        .starts = alloc_or_abort((size_t)processes, sizeof(int), comm),
    };
    const int base = rows / processes, extra = rows % processes;

    for (int r = 0, start = 0; r < processes; r++) {
        split.counts[r] = base + (r < extra);
        split.starts[r] = start;
        start += split.counts[r];
    }
    return split;
}

/* Counting in rows instead of values keeps the MPI counts far from INT_MAX. */
static MPI_Datatype row_type(int cols)
{
    MPI_Datatype type;

    MPI_Type_contiguous(cols, MPI_INT, &type);
    MPI_Type_commit(&type);
    return type;
}

void matmul_mpi(const int *a, const int *b, int *c, int m, int n, int p,
                MPI_Comm comm, PhaseTimes *times)
{
    int rank, processes;

    MPI_Comm_rank(comm, &rank);
    MPI_Comm_size(comm, &processes);

    const double start = timer_now();
    const RowSplit split = split_rows(m, processes, comm);
    const int rows = split.counts[rank];
    MPI_Datatype a_row = row_type(n), bc_row = row_type(p);
    int *received_a = NULL, *received_b = NULL, *computed_c = NULL;

    if (rank == ROOT) {
        MPI_Scatterv(a, split.counts, split.starts, a_row,
                     MPI_IN_PLACE, rows, a_row, ROOT, comm);
        /* ROOT only sends from this buffer; MPI_Bcast has no const version. */
        MPI_Bcast((int *)b, n, bc_row, ROOT, comm);
    } else {
        received_a = alloc_or_abort((size_t)rows * (size_t)n, sizeof(int), comm);
        received_b = alloc_or_abort((size_t)n * (size_t)p, sizeof(int), comm);
        computed_c = alloc_or_abort((size_t)rows * (size_t)p, sizeof(int), comm);
        MPI_Scatterv(NULL, NULL, NULL, a_row, received_a, rows, a_row, ROOT, comm);
        MPI_Bcast(received_b, n, bc_row, ROOT, comm);
    }
    const double distributed = timer_now();

    /* The rows of ROOT are the first ones: A and C can be used from the start. */
    if (rank == ROOT)
        kernel_hybrid(a, b, c, rows, n, p);
    else
        kernel_hybrid(received_a, received_b, computed_c, rows, n, p);
    const double computed = timer_now();

    if (rank == ROOT)
        MPI_Gatherv(MPI_IN_PLACE, rows, bc_row,
                    c, split.counts, split.starts, bc_row, ROOT, comm);
    else
        MPI_Gatherv(computed_c, rows, bc_row, NULL, NULL, NULL, bc_row, ROOT, comm);
    const double gathered = timer_now();

    *times = (PhaseTimes){.distribute_s = distributed - start,
                          .compute_s = computed - distributed,
                          .gather_s = gathered - computed};

    MPI_Type_free(&a_row);
    MPI_Type_free(&bc_row);
    free(received_a);
    free(received_b);
    free(computed_c);
    free(split.counts);
    free(split.starts);
}
