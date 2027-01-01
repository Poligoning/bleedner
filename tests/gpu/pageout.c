// For test_memory.py, as LD_PRELOAD: asks the kernel again and again to page out some of this process's own ordinary
// memory, at most 48 MB a turn, as it does by itself when memory is short. PAGEOUT_LOG gets the time of each turn.
#define _GNU_SOURCE
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

static long long now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000000LL + t.tv_nsec;
}

static void *run(void *log) {
    usleep(900000); // the program starts and copies its scene
    for (;; usleep(500000)) {
        FILE *f = fopen("/proc/self/maps", "r");
        char line[512];
        size_t all = 0;
        long long start = now();
        while (f && fgets(line, sizeof line, f)) {
            unsigned long from, to, inode;
            char how[8], name[256] = "";
            if (sscanf(line, "%lx-%lx %7s %*x %*s %lu %255s", &from, &to, how, &inode, name) < 4) continue;
            if (strncmp(how, "rw-p", 4) || inode || to - from > 32 << 20 || strstr(name, "stack")) continue;
            if (all + (to - from) > 48 << 20) break;
            if (!madvise((void *)from, to - from, MADV_PAGEOUT)) all += to - from;
        }
        if (f) fclose(f);
        fprintf(log, "%lld %lld %zu\n", start, now(), all);
        fflush(log);
    }
}

__attribute__((constructor)) static void begin(void) {
    const char *path = getenv("PAGEOUT_LOG");
    FILE *log = path ? fopen(path, "a") : 0;
    pthread_t t;
    if (log) pthread_create(&t, 0, run, log);
}
