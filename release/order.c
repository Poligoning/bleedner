// order SYMBOLS PROGRAM ARGS... : runs PROGRAM one instruction at a time and prints the names of its own functions in
// the order of their first use. SYMBOLS is the output of `nm -n PROGRAM`. For Linux on x86-64; release/build.sh uses it.
#define _GNU_SOURCE
#include <fcntl.h>
#include <signal.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ptrace.h>
#include <sys/user.h>
#include <sys/wait.h>
#include <unistd.h>

#define MOST 4000000 // steps: enough for the start of any run

struct symbol {
    unsigned long at;
    char *name;
    int seen;
};

int main(int argc, char **argv) {
    if (argc < 3) return 2;
    FILE *f = fopen(argv[1], "r");
    if (!f) return perror(argv[1]), 1;
    struct symbol *s = NULL;
    size_t n = 0, room = 0;
    char line[8192], name[8192], kind;
    unsigned long at;
    while (fgets(line, sizeof line, f)) {
        if (sscanf(line, "%lx %c %8191s", &at, &kind, name) != 3 || !strchr("tTwW", kind)) continue;
        if (n == room && !(s = realloc(s, (room = room * 2 + 4096) * sizeof *s))) return perror("realloc"), 1;
        s[n++] = (struct symbol){at, strdup(name), 0};
    }
    fclose(f);
    if (!n) return fprintf(stderr, "order: no functions in %s\n", argv[1]), 1;
    pid_t child = fork();
    if (child < 0) return perror("fork"), 1;
    if (!child) {
        int null = open("/dev/null", O_WRONLY);
        dup2(null, 1);
        dup2(null, 2);
        ptrace(PTRACE_TRACEME, 0, 0, 0);
        execv(argv[2], argv + 2);
        _exit(127);
    }
    int st;
    if (waitpid(child, &st, 0) < 0 || !WIFSTOPPED(st)) return fprintf(stderr, "order: %s does not start\n", argv[2]), 1;
    ptrace(PTRACE_SETOPTIONS, child, 0, PTRACE_O_EXITKILL);
    // The first mapping is the program's own.
    unsigned long base = 0;
    snprintf(line, sizeof line, "/proc/%d/maps", (int)child);
    if (!(f = fopen(line, "r")) || !fgets(line, sizeof line, f) || sscanf(line, "%lx", &base) != 1) return fprintf(stderr, "order: no map of the program\n"), 1;
    fclose(f);
    unsigned long end = base + s[n - 1].at + 65536;
    long sig = 0, used = 0;
    for (long k = 0; k < MOST; k++) {
        if (ptrace(PTRACE_SINGLESTEP, child, 0, sig) || waitpid(child, &st, 0) < 0 || !WIFSTOPPED(st)) break;
        sig = WSTOPSIG(st) == SIGTRAP ? 0 : WSTOPSIG(st);
        unsigned long ip = ptrace(PTRACE_PEEKUSER, child, offsetof(struct user_regs_struct, rip), 0);
        if (ip < base + s[0].at || ip >= end) continue;
        ip -= base;
        size_t a = 0, b = n;
        while (b - a > 1) {
            size_t m = (a + b) / 2;
            if (s[m].at <= ip) a = m;
            else b = m;
        }
        if (!s[a].seen) {
            s[a].seen = 1;
            used++;
            puts(s[a].name);
        }
    }
    kill(child, SIGKILL);
    return used ? 0 : 1;
}
