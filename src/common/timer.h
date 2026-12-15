#ifndef TIMER_H
#define TIMER_H

/* Include before any system header: -std=c11 hides clock_gettime() otherwise. */
#ifndef _POSIX_C_SOURCE
#define _POSIX_C_SOURCE 199309L
#endif

/*
 * Seconds from an arbitrary starting point; only differences are meaningful.
 * The clock is monotonic: adjustments to the date do not affect a long run.
 */
#ifdef _WIN32
/* clock_gettime() would make the program depend on winpthread's DLL here. */
#include <windows.h>

static inline double timer_now(void)
{
    LARGE_INTEGER ticks, per_second;

    QueryPerformanceCounter(&ticks);
    QueryPerformanceFrequency(&per_second);
    return (double)ticks.QuadPart / (double)per_second.QuadPart;
}
#else
#include <time.h>

static inline double timer_now(void)
{
    struct timespec now;

    clock_gettime(CLOCK_MONOTONIC, &now);
    return (double)now.tv_sec + (double)now.tv_nsec * 1e-9;
}
#endif

#endif /* TIMER_H */
