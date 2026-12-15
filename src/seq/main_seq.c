#include "algorithm_seq.h"
#include "matrix.h"

#include <inttypes.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define PRINT_FLAG "--print"

static int read_input(const char *name, Matrix *m)
{
    char path[FILENAME_MAX];

    if (matrix_path(path, sizeof path, name) != 0)
        return -1;
    return matrix_read(path, m);
}

/* Allocates C; on failure C needs no matrix_free(). */
static int multiply(const Matrix *A, const Matrix *B, Matrix *C)
{
    if (A->cols != B->rows) {
        fprintf(stderr, "error: cannot multiply %d x %d by %d x %d\n",
                A->rows, A->cols, B->rows, B->cols);
        return -1;
    }
    if (matrix_alloc(C, A->rows, B->cols) != 0)
        return -1;

    matmul(A->data, B->data, C->data, A->rows, B->cols, A->cols);
    return 0;
}

int main(int argc, char *argv[])
{
    const int print = argc == 4 && strcmp(argv[3], PRINT_FLAG) == 0;

    if (argc != 3 && !print) {
        fprintf(stderr, "usage: matmul_seq <A> <B> [" PRINT_FLAG "]\n");
        return EXIT_FAILURE;
    }

    Matrix A = {0}, B = {0}, C = {0};
    int status = EXIT_FAILURE;

    if (read_input(argv[1], &A) == 0 &&
        read_input(argv[2], &B) == 0 &&
        multiply(&A, &B, &C) == 0) {
        printf("m=%d n=%d k=%d checksum=%016" PRIx64 "\n",
               A.rows, B.cols, A.cols, matrix_checksum(&C));
        if (print)
            matrix_print(&C, INT_MAX);
        status = EXIT_SUCCESS;
    }

    matrix_free(&A);
    matrix_free(&B);
    matrix_free(&C);
    return status;
}
