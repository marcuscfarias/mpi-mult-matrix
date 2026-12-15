#include "args.h"
#include "matrix.h"

#include <limits.h>

#define DEFAULT_MAX 8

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
    matrix_print(&m, (int)max);
    matrix_free(&m);
    return EXIT_SUCCESS;
}
