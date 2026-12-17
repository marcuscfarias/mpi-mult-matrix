#include "timer.h" /* first: see the note in it */

#include "matmul_mpi.h"
#include "matrix.h"

#include <inttypes.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _OPENMP
#include <omp.h>
#endif

#define PRINT_FLAG "--print"

typedef struct {
    double distribute_max, compute_max, compute_min, gather_max;
} PhaseSummary;

/*
 * Only the hybrid version is compiled with OpenMP, and so only it asks for thread
 * support: the programs of the other versions stay as they were measured.
 *
 * FUNNELED: there are threads, but only the one that enters MPI here makes MPI calls.
 */
static void enter_mpi(int *argc, char ***argv)
{
#ifdef _OPENMP
    int provided;

    MPI_Init_thread(argc, argv, MPI_THREAD_FUNNELED, &provided);
    if (provided < MPI_THREAD_FUNNELED) {
        fprintf(stderr, "error: this MPI does not support MPI_THREAD_FUNNELED\n");
        MPI_Abort(MPI_COMM_WORLD, EXIT_FAILURE);
    }
#else
    MPI_Init(argc, argv);
#endif
}

static int read_input(const char *name, Matrix *m)
{
    char path[FILENAME_MAX];

    if (matrix_path(path, sizeof path, name) != 0)
        return -1;
    return matrix_read(path, m);
}

static int read_inputs(const char *a_name, const char *b_name, Matrix *A, Matrix *B)
{
    if (read_input(a_name, A) != 0 || read_input(b_name, B) != 0)
        return -1;
    if (A->cols != B->rows) {
        fprintf(stderr, "error: cannot multiply %d x %d by %d x %d\n",
                A->rows, A->cols, B->rows, B->cols);
        return -1;
    }
    return 0;
}

static PhaseSummary summarize_phases(const PhaseTimes *mine)
{
    /* The minimum is taken as the maximum of the negative. */
    const double local[] = {mine->distribute_s, mine->compute_s,
                            -mine->compute_s, mine->gather_s};
    double max[4] = {0};

    MPI_Reduce(local, max, 4, MPI_DOUBLE, MPI_MAX, ROOT, MPI_COMM_WORLD);
    return (PhaseSummary){.distribute_max = max[0], .compute_max = max[1],
                          .compute_min = -max[2], .gather_max = max[3]};
}

/*
 * Runs on every process; only ROOT holds the matrices and prints.
 *
 *   1. prepare -> 2. read -> 3. share sizes -> 4. start clock -> 5. multiply
 *   -> 6. check result -> 7. collect phase times -> 8. clean up
 */
static int run(const char *a_name, const char *b_name, int print, int rank)
{
    /* 1. PREPARE
     * Every process runs this same code with its own variables. The matrices start
     * empty, and stay empty on every process except ROOT. */
    Matrix A = {0}, B = {0}, C = {0};
    int dims[3] = {0}; /* m, n, p; all zero tells the others that reading failed */
    int status = EXIT_FAILURE;

    /* 2. READ THE INPUTS (only ROOT)
     * ROOT loads A and B from disk and notes their sizes. The others skip the if,
     * and their dims stay at zero. */
    const double start = timer_now();
    if (rank == ROOT && read_inputs(a_name, b_name, &A, &B) == 0) {
        dims[0] = A.rows;
        dims[1] = A.cols;
        dims[2] = B.cols;
    }

    /* 3. SHARE THE SIZES (ROOT -> everyone)
     * The others do not know the sizes yet, so ROOT sends them. If reading failed,
     * they receive zeros and every process leaves together, instead of waiting
     * forever for data that will not come. */
    MPI_Bcast(dims, 3, MPI_INT, ROOT, MPI_COMM_WORLD);
    if (dims[0] == 0)
        goto cleanup;

    /* 4. LINE UP AND START THE CLOCK
     * The official time of every version: from A and B in memory to C ready. The
     * barrier keeps the start of the other processes out of it. */
    PhaseTimes times = {0};
    MPI_Barrier(MPI_COMM_WORLD);
    const double inputs_ready = timer_now();

    /* 5. MULTIPLY (everyone) - the part being measured
     * ROOT reserves space for C, and then all processes call matmul_mpi(), which
     * distributes A and B, computes, and gathers C on ROOT. This call is the only
     * thing that changes between the AI version and the optimized one. */
    if (rank == ROOT && matrix_alloc(&C, dims[0], dims[2]) != 0)
        MPI_Abort(MPI_COMM_WORLD, EXIT_FAILURE);

    matmul_mpi(A.data, B.data, C.data, dims[0], dims[1], dims[2], MPI_COMM_WORLD, &times);
    
    const double product_ready = timer_now();

    /* 6. CHECK AND REPORT (only ROOT)
     * The clock has already stopped. The checksum summarizes C in one number, which
     * must be equal to the one of the sequential version. */
    if (rank == ROOT) {
        const uint64_t checksum = matrix_checksum(&C);
        const double end = timer_now();

        printf("m=%d n=%d p=%d checksum=%016" PRIx64
               " read_s=%.6f multiply_s=%.6f total_s=%.6f",
               dims[0], dims[1], dims[2], checksum,
               inputs_ready - start, product_ready - inputs_ready, end - start);
    }

    /* 7. COLLECT THE PHASE TIMES (everyone -> ROOT)
     * Each process measured its own phases. All of them must take part in this
     * call, so it stays outside the if; only ROOT receives the result and prints. */
    const PhaseSummary phases = summarize_phases(&times);
    if (rank == ROOT) {
        printf(" distribute_s=%.6f compute_s=%.6f compute_min_s=%.6f gather_s=%.6f\n",
               phases.distribute_max, phases.compute_max, phases.compute_min,
               phases.gather_max);
#ifdef _OPENMP
        /* What the process really uses, for the scripts to compare with the request. */
        printf("threads=%d\n", omp_get_max_threads());
#endif
        if (print)
            matrix_print(&C, INT_MAX);
    }
    status = EXIT_SUCCESS;

    /* 8. CLEAN UP (everyone)
     * Reached at the end and also from the failure in block 3. Freeing a matrix
     * that stayed empty is safe. */
cleanup:
    matrix_free(&A);
    matrix_free(&B);
    matrix_free(&C);
    return status;
}

/*
 * mpirun starts N copies of this program, and each one runs main() from the start.
 *
 *   1. enter MPI -> 2. read the arguments -> 3. run or show usage -> 4. leave MPI
 */
int main(int argc, char *argv[])
{
    /* 1. ENTER MPI
     * Connects the copies to each other. The rank is the number of this one, from 0
     * to N-1: it is what makes equal programs play different roles. */
    int rank;

    enter_mpi(&argc, &argv);
    MPI_Comm_rank(MPI_COMM_WORLD, &rank);

    /* 2. READ THE ARGUMENTS
     * Every copy receives the same command line: two file names and, optionally,
     * --print. The status is a failure until the work proves otherwise. */
    const int print = argc == 4 && strcmp(argv[3], PRINT_FLAG) == 0;
    int status = EXIT_FAILURE;

    /* 3. RUN, OR SHOW THE USAGE
     * With valid arguments, all the copies enter run(). Otherwise only ROOT prints
     * the message, so that it does not appear N times. */
    if (argc == 3 || print)
        status = run(argv[1], argv[2], print, rank);
    else if (rank == ROOT)
        fprintf(stderr, "usage: mpirun -np <processes> %s <A> <B> [" PRINT_FLAG "]\n",
                argv[0]);

    /* 4. LEAVE MPI
     * Every copy must reach this point; no MPI call is allowed after it. */
    MPI_Finalize();
    return status;
}
