// A library with the calls of Intel Open Image Denoise that Bleedner makes, for test_denoiser.py. STANDIN says what goes wrong:
// device, commit, filter, run (errors), nan, old (version 1), or nothing: the picture comes back half as bright.
// With STANDIN_DUMP=FILE what it was given is written there: width and height, then the colour, the albedo and the normals.
// cc -O2 -shared -fPIC -o libstandin.so oidn.c
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct { float *p; size_t n; } Buffer;
typedef struct { Buffer *color, *albedo, *normal, *output; size_t w, h; } Filter;
static int code;
static const char *text = "";
static int device;

static int is(const char *what) { const char *s = getenv("STANDIN"); return s && !strcmp(s, what); }
static void fail(int c, const char *t) { if (!code) code = c, text = t; }
#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API __attribute__((visibility("default")))
#endif

API void *oidnNewDevice(int kind) {
    if (is("device") || kind != 1) { fail(5, "unsupported hardware"); return 0; }
    return &device;
}
API int oidnGetDeviceError(void *d, const char **t) { int c = code; (void)d; if (t) *t = text; code = 0, text = ""; return c; }
API void oidnCommitDevice(void *d) { (void)d; if (is("commit")) fail(1, "no threads"); }
API void oidnReleaseDevice(void *d) { (void)d; }
API void oidnSetDeviceInt(void *d, const char *n, int v) { (void)d; if (getenv("STANDIN_TOLD")) fprintf(stderr, "standin: %s %d\n", n, v); }
API void oidnSetDeviceBool(void *d, const char *n, _Bool v) { (void)d, (void)n, (void)v; }
API int oidnGetDeviceInt(void *d, const char *n) { (void)d; return !strcmp(n, "versionMajor") ? (is("old") ? 1 : 2) : 9; }
API void *oidnNewBuffer(void *d, size_t n) { Buffer *b = malloc(sizeof *b); (void)d; b->p = calloc(1, n), b->n = n; return b; }
API void oidnReleaseBuffer(Buffer *b) { free(b->p); free(b); }
API void oidnWriteBuffer(Buffer *b, size_t at, size_t n, const void *p) { if (at + n > b->n) fail(2, "out of bounds"); else memcpy((char *)b->p + at, p, n); }
API void oidnReadBuffer(Buffer *b, size_t at, size_t n, void *p) { if (at + n > b->n) fail(2, "out of bounds"); else memcpy(p, (char *)b->p + at, n); }
API void *oidnNewFilter(void *d, const char *kind) { (void)d; if (strcmp(kind, "RT")) fail(2, "unknown filter"); return calloc(1, sizeof(Filter)); }
API void oidnReleaseFilter(Filter *f) { free(f); }
API void oidnSetFilterImage(Filter *f, const char *n, Buffer *b, int format, size_t w, size_t h, size_t at, size_t px, size_t row) {
    (void)px, (void)row;
    if (format != 3 || at || b->n < w * h * 12) fail(2, "a bad image");
    *(!strcmp(n, "color") ? &f->color : !strcmp(n, "albedo") ? &f->albedo : !strcmp(n, "normal") ? &f->normal : &f->output) = b;
    f->w = w, f->h = h;
}
API void oidnSetFilterBool(Filter *f, const char *n, _Bool v) { (void)f, (void)n, (void)v; }
API void oidnSetFilterInt(Filter *f, const char *n, int v) { (void)f; if (getenv("STANDIN_TOLD")) fprintf(stderr, "standin: %s %d\n", n, v); }
API void oidnCommitFilter(Filter *f) { (void)f; if (is("filter")) fail(4, "out of memory"); }
API void oidnExecuteFilter(Filter *f) {
    const char *to = getenv("STANDIN_DUMP");
    if (!f->color) return;
    if (is("run")) { fail(1, "it broke"); return; }
    if (to) {
        FILE *o = fopen(to, "wb");
        unsigned s[2] = {f->w, f->h};
        fwrite(s, 4, 2, o);
        fwrite(f->color->p, 12, f->w * f->h, o), fwrite(f->albedo->p, 12, f->w * f->h, o), fwrite(f->normal->p, 12, f->w * f->h, o);
        fclose(o);
    }
    for (size_t i = 0; i < f->w * f->h * 3; i++) f->output->p[i] = f->color->p[i] * 0.5f;
    if (is("nan")) f->output->p[f->w * f->h * 3 / 2] = NAN;
}
