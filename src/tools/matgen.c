#include "args.h"
#include "matrix.h"

#include <limits.h>

/* FNV-1a. Deriving the default seed from the name keeps runs reproducible while
 * giving A and B different contents: with a fixed default, square A and B would
 * be identical and a swapped A * B would go unnoticed. */
static uint32_t seed_from_name(const char *name)
{
    uint32_t hash = 2166136261u;
    for (; *name != '\0'; name++)
        hash = (hash ^ (unsigned char)*name) * 16777619u;
    return hash;
}

int main(int argc, char *argv[])
{
    if (argc < 4 || argc > 5) {
        fprintf(stderr, "usage: matgen <rows> <cols> <name> [seed]\n");
        return EXIT_FAILURE;
    }

    const char *name = argv[3];
    char path[FILENAME_MAX];
    long long rows, cols, seed = seed_from_name(name);

    if (parse_integer("rows", argv[1], 1, INT_MAX, &rows) != 0 ||
        parse_integer("cols", argv[2], 1, INT_MAX, &cols) != 0 ||
        matrix_path(path, sizeof path, name) != 0 ||
        (argc == 5 && parse_integer("seed", argv[4], 0, UINT32_MAX, &seed) != 0))
        return EXIT_FAILURE;

    Matrix m;
    if (matrix_alloc(&m, (int)rows, (int)cols) != 0)
        return EXIT_FAILURE;
    matrix_fill_random(&m, (uint32_t)seed);

    int status = matrix_write(path, &m);
    if (status == 0)
        printf("%s: %d x %d, seed %lu\n", path, m.rows, m.cols, (unsigned long)m.seed);
    matrix_free(&m);
    return status == 0 ? EXIT_SUCCESS : EXIT_FAILURE;
}
