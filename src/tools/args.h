#ifndef ARGS_H
#define ARGS_H

#include <errno.h>
#include <stdio.h>
#include <stdlib.h>

/* Parses a whole decimal argument within [min, max]; returns 0, or -1 after
 * reporting to stderr. */
static inline int parse_integer(const char *label, const char *text,
                                long long min, long long max, long long *value)
{
    char *end;

    errno = 0;
    *value = strtoll(text, &end, 10);
    if (end == text || *end != '\0' || errno == ERANGE || *value < min || *value > max) {
        fprintf(stderr, "error: %s must be an integer from %lld to %lld, got '%s'\n",
                label, min, max, text);
        return -1;
    }
    return 0;
}

#endif /* ARGS_H */
