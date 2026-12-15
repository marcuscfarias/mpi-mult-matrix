#include "args.h"
#include "matrix.h"

#include <limits.h>

#define DEFAULT_MAX 8

/* With more than max entries, only the first and last ones are shown. */
static int is_hidden(int index, int count, int max)
{
    return count > max && index >= max - max / 2 && index < count - max / 2;
}

static void print_row(const Matrix *m, int row, int max)
{
    const int *values = m->data + (size_t)row * (size_t)m->cols;

    for (int j = 0; j < m->cols; j++) {
        if (is_hidden(j, m->cols, max)) {
            printf("  ...");
            j = m->cols - max / 2 - 1;
        } else {
            printf(" %4d", values[j]);
        }
    }
    printf("\n");
}

static void print_matrix(const Matrix *m, int max)
{
    for (int i = 0; i < m->rows; i++) {
        if (is_hidden(i, m->rows, max)) {
            printf("  ...\n");
            i = m->rows - max / 2 - 1;
        } else {
            print_row(m, i, max);
        }
    }
}

int main(int argc, char *argv[])
{
    if (argc < 2 || argc > 3) {
        fprintf(stderr, "usage: matview <name> [max rows/cols shown, default %d]\n",
                DEFAULT_MAX);
        return EXIT_FAILURE;
    }

    char path[FILENAME_MAX];
    long long max = DEFAULT_MAX;
    Matrix m;

    if (matrix_path(path, sizeof path, argv[1]) != 0 ||
        (argc == 3 && parse_integer("max", argv[2], 1, INT_MAX, &max) != 0) ||
        matrix_read(path, &m) != 0)
        return EXIT_FAILURE;

    printf("%s: %d x %d, seed %lu\n", path, m.rows, m.cols, (unsigned long)m.seed);
    print_matrix(&m, (int)max);
    matrix_free(&m);
    return EXIT_SUCCESS;
}
