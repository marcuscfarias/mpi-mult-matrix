#ifndef MATRIX_H
#define MATRIX_H

#include <stddef.h>
#include <stdint.h>

/* Relative to the working directory: programs run from the project root. */
#define MATRIX_DIR "data"

#define MATRIX_MIN_VALUE (-50)
#define MATRIX_MAX_VALUE 50

/*
 * File layout (little-endian, no padding):
 *   char[8] "MATRIX01" | int32 rows | int32 cols | uint32 seed
 *   rows * cols int32 values, row-major
 */
#define MATRIX_HEADER_BYTES 20

typedef struct {
    int rows, cols;
    uint32_t seed;
    int *data; /* row-major, as matmul() expects */
} Matrix;

/* Functions returning int give 0 on success, or -1 after reporting to stderr. */

int matrix_alloc(Matrix *m, int rows, int cols);
void matrix_free(Matrix *m);

/* Uniform values in [MATRIX_MIN_VALUE, MATRIX_MAX_VALUE]. */
void matrix_fill_random(Matrix *m, uint32_t seed);

/* Depends on the position of each value, so misplaced blocks are detected too.
 * Compares results between versions without writing them to disk. */
uint64_t matrix_checksum(const Matrix *m);

/* Prints to stdout, with aligned columns. With more than max rows or columns,
 * only the first and last ones are shown. */
void matrix_print(const Matrix *m, int max);

/* Builds "MATRIX_DIR/name"; rejects names that carry a directory. */
int matrix_path(char *path, size_t size, const char *name);

/* Overwrites an existing file; leaves no partial file behind on failure. */
int matrix_write(const char *path, const Matrix *m);

/* Allocates m->data; on failure m needs no matrix_free(). */
int matrix_read(const char *path, Matrix *m);

#endif /* MATRIX_H */
