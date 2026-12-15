#include "matrix.h"

#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAGIC "MATRIX01"
#define MAGIC_BYTES 8

#define MIN_PRINT_WIDTH 4

_Static_assert(sizeof(int) == 4, "the file format stores 32-bit int");

typedef struct {
    char magic[MAGIC_BYTES];
    int32_t rows, cols;
    uint32_t seed;
} Header;

_Static_assert(sizeof(Header) == MATRIX_HEADER_BYTES, "header must have no padding");

static size_t element_count(const Matrix *m)
{
    return (size_t)m->rows * (size_t)m->cols;
}

int matrix_alloc(Matrix *m, int rows, int cols)
{
    *m = (Matrix){0};
    if (rows <= 0 || cols <= 0) {
        fprintf(stderr, "error: invalid matrix size %d x %d\n", rows, cols);
        return -1;
    }
    m->rows = rows;
    m->cols = cols;
    m->data = malloc(element_count(m) * sizeof *m->data);
    if (m->data == NULL) {
        fprintf(stderr, "error: not enough memory for a %d x %d matrix\n", rows, cols);
        return -1;
    }
    return 0;
}

void matrix_free(Matrix *m)
{
    free(m->data);
    *m = (Matrix){0};
}

/* splitmix64. rand() is avoided because its sequence differs between C
 * libraries, and the same seed must give the same matrix on every machine. */
static uint64_t next_random(uint64_t *state)
{
    uint64_t z = (*state += UINT64_C(0x9E3779B97F4A7C15));
    z = (z ^ (z >> 30)) * UINT64_C(0xBF58476D1CE4E5B9);
    z = (z ^ (z >> 27)) * UINT64_C(0x94D049BB133111EB);
    return z ^ (z >> 31);
}

void matrix_fill_random(Matrix *m, uint32_t seed)
{
    const uint64_t range = MATRIX_MAX_VALUE - MATRIX_MIN_VALUE + 1;
    const size_t count = element_count(m);
    uint64_t state = seed;

    m->seed = seed;
    for (size_t i = 0; i < count; i++)
        m->data[i] = (int)(next_random(&state) % range) + MATRIX_MIN_VALUE;
}

/* FNV-1a, taking one 32-bit value at a time instead of one byte. */
uint64_t matrix_checksum(const Matrix *m)
{
    const size_t count = element_count(m);
    uint64_t hash = UINT64_C(0xCBF29CE484222325);

    for (size_t i = 0; i < count; i++)
        hash = (hash ^ (uint32_t)m->data[i]) * UINT64_C(0x100000001B3);
    return hash;
}

static int is_hidden(int index, int count, int max)
{
    return count > max && index >= max - max / 2 && index < count - max / 2;
}

/* Products are much wider than the generated inputs. */
static int print_width(const Matrix *m)
{
    const size_t count = element_count(m);
    int min = 0, max = 0;

    for (size_t i = 0; i < count; i++) {
        if (m->data[i] < min) min = m->data[i];
        if (m->data[i] > max) max = m->data[i];
    }
    int width = MIN_PRINT_WIDTH;
    const int min_width = snprintf(NULL, 0, "%d", min);
    const int max_width = snprintf(NULL, 0, "%d", max);
    if (min_width > width) width = min_width;
    if (max_width > width) width = max_width;
    return width;
}

static void print_row(const Matrix *m, int row, int max, int width)
{
    const int *values = m->data + (size_t)row * (size_t)m->cols;

    for (int j = 0; j < m->cols; j++) {
        if (is_hidden(j, m->cols, max)) {
            printf(" %*s", width, "...");
            j = m->cols - max / 2 - 1;
        } else {
            printf(" %*d", width, values[j]);
        }
    }
    printf("\n");
}

void matrix_print(const Matrix *m, int max)
{
    const int width = print_width(m);

    for (int i = 0; i < m->rows; i++) {
        if (is_hidden(i, m->rows, max)) {
            printf(" %*s\n", width, "...");
            i = m->rows - max / 2 - 1;
        } else {
            print_row(m, i, max, width);
        }
    }
}

int matrix_path(char *path, size_t size, const char *name)
{
    if (name[0] == '\0' || strpbrk(name, "/\\:") != NULL) {
        fprintf(stderr, "error: '%s' must be a plain file name; files live in %s/\n",
                name, MATRIX_DIR);
        return -1;
    }
    int length = snprintf(path, size, "%s/%s", MATRIX_DIR, name);
    if (length < 0 || (size_t)length >= size) {
        fprintf(stderr, "error: file name '%s' is too long\n", name);
        return -1;
    }
    return 0;
}

int matrix_write(const char *path, const Matrix *m)
{
    const size_t count = element_count(m);
    Header header = {.rows = m->rows, .cols = m->cols, .seed = m->seed};
    memcpy(header.magic, MAGIC, MAGIC_BYTES);

    FILE *f = fopen(path, "wb");
    if (f == NULL) {
        fprintf(stderr, "error: cannot create '%s': %s\n", path, strerror(errno));
        return -1;
    }
    int ok = fwrite(&header, sizeof header, 1, f) == 1 &&
             fwrite(m->data, sizeof *m->data, count, f) == count;
    /* Buffered data may only fail to reach the disk here. */
    ok = (fclose(f) == 0) && ok;
    if (!ok) {
        fprintf(stderr, "error: failed while writing '%s'\n", path);
        remove(path);
        return -1;
    }
    return 0;
}

static int read_contents(FILE *f, const char *path, Matrix *m)
{
    Header header;

    if (fread(&header, sizeof header, 1, f) != 1 ||
        memcmp(header.magic, MAGIC, MAGIC_BYTES) != 0) {
        fprintf(stderr, "error: '%s' is not a matrix file\n", path);
        return -1;
    }
    if (matrix_alloc(m, header.rows, header.cols) != 0)
        return -1;
    m->seed = header.seed;

    const size_t count = element_count(m);
    if (fread(m->data, sizeof *m->data, count, f) != count || fgetc(f) != EOF) {
        fprintf(stderr, "error: '%s' does not hold exactly %d x %d values\n",
                path, header.rows, header.cols);
        matrix_free(m);
        return -1;
    }
    return 0;
}

int matrix_read(const char *path, Matrix *m)
{
    *m = (Matrix){0};
    FILE *f = fopen(path, "rb");
    if (f == NULL) {
        fprintf(stderr, "error: cannot open '%s': %s\n", path, strerror(errno));
        return -1;
    }
    int status = read_contents(f, path, m);
    fclose(f);
    return status;
}
