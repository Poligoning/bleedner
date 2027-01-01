// A driver library without a card: the calls of CUDA and of HIP that Bleedner makes, carried out by running the same
// kernels as ordinary C++ on the CPU (set.cpp). README.md lists the switches.
#ifdef _WIN32
#include "on_windows.h"
#else
#include <dlfcn.h>
#include <link.h>
#include <sys/mman.h>
#include <unistd.h>
#define release_memory free
static ssize_t own_path(char *to, size_t room) { return readlink("/proc/self/exe", to, room); }
#endif
#include <fcntl.h>
#include <signal.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include <algorithm>
#include <atomic>
#include <map>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#ifdef _WIN32
#define SHOWN __declspec(dllexport)
#else
#define SHOWN __attribute__((visibility("default")))
#endif
#define API extern "C" SHOWN int
typedef uint64_t Ptr;

struct Kernel {
    const char *name;
    size_t job;  // bytes
    void (*group)(const void *job, unsigned x, unsigned y);
};
extern "C" const Kernel standin_kernels[], standin_fur[], standin_air[];
// The same with BLEEDNER_RAYS, for AMD code that walks trees with 4 children, and their count of walks given up.
// The plain set for --better, if these kernels have it.
extern "C" __attribute__((weak)) const Kernel standin_better[], standin_better_rays[];
// The path tracer in pieces for scenes without strands, if they have it. For NVIDIA's cards only.
extern "C" __attribute__((weak)) const Kernel standin_split[];
extern "C" const Kernel standin_kernels_rays[], standin_fur_rays[], standin_air_rays[];
extern "C" __attribute__((weak, visibility("default"))) unsigned bleedner_stopped;
static const char *const STOPPED = "bleedner_stopped";
extern "C" __attribute__((weak)) const Kernel standin_draw[];  // draw.cpp, if these kernels have it
static const size_t JOB = 512;  // the largest

// ---- What it is told.
static const char *word(const char *name, const char *otherwise) {
    const char *s = getenv(name);
    return s && *s ? s : otherwise;
}
static size_t number(const char *name, size_t otherwise) {
    const char *s = getenv(name);
    return s && *s ? strtoull(s, nullptr, 10) : otherwise;
}
[[noreturn]] static void misused(const std::string &what) {
    fprintf(stderr, "stand-in: %s\n", what.c_str());
    _exit(99);
}

enum Call { INIT, COUNT, NAME, MEMORY, ATTRIBUTE, VERSION, KIND, SELECT, LOAD, FUNCTION, GLOBAL, HOST, ALLOC, FREE, UPLOAD, DOWNLOAD, LAUNCH, WAIT, QUERY, EXIT, CALLS };
static const char *const CALL[] = {"init", "count", "name", "memory", "attribute", "version", "kind", "select", "load", "function", "global", "host",
                                   "alloc", "free", "upload", "download", "launch", "wait", "query", "exit"};
struct Fault {
    int call;       // CALLS for "lost", CALLS + 1 for "stopped", CALLS + 2 for "counts", CALLS + 3 for "ways"
    size_t at;      // the call it is for, from 1; 0 for every one
    bool on;        // and all later ones
    int code;       // or
    bool hang;
    size_t ms;      // a pause before the call, which then works
};
static std::vector<Fault> faults;
static std::atomic<size_t> calls[CALLS];
static std::atomic<int> lost;  // the error of a card that is gone
static std::atomic<bool> stuck;  // a launch that never ends
static int told_log = -1;
static size_t told_memory;
static bool told_guard;

static void note(const char *form, ...) {
    if (told_log < 0) return;
    char line[600];
    int n = snprintf(line, sizeof line, "%d ", (int)getpid());
    va_list more;
    va_start(more, form);
    n += vsnprintf(line + n, sizeof line - n - 1, form, more);
    va_end(more);
    n = std::min(n, (int)sizeof line - 2);
    line[n++] = '\n';
    if (write(told_log, line, n) < 0) return;  // one write, so that lines of several processes do not mix
}

// CALL[@N[+]]=CODE, =hang or =slowMS, lost@N=CODE and stopped@N[+]=COUNT, counts@N[+]=COUNT, ways@N[+]=COUNT, with commas between.
static void read_faults(const char *text) {
    std::string all = text;
    for (size_t from = 0; from < all.size();) {
        size_t to = std::min(all.find(',', from), all.size());
        std::string one = all.substr(from, to - from);
        from = to + 1;
        size_t is = one.find('='), at = one.find('@');
        if (is == one.npos) misused("BLEEDNER_STANDIN_FAULT has no '=' in " + one);
        std::string name = one.substr(0, std::min(is, at)), what = one.substr(is + 1);
        Fault f = {};
        while (f.call < CALLS && name != CALL[f.call]) ++f.call;
        if (name == "stopped") f.call = CALLS + 1;
        if (name == "counts") f.call = CALLS + 2;
        if (name == "ways") f.call = CALLS + 3;
        if (f.call == CALLS && name != "lost") misused("BLEEDNER_STANDIN_FAULT knows no call " + name);
        if (at < is) f.at = strtoull(one.c_str() + at + 1, nullptr, 10), f.on = one[is - 1] == '+';
        if (at < is && !f.at) misused("BLEEDNER_STANDIN_FAULT counts from 1: " + one);
        if (what == "hang") f.hang = true;
        else if (what.rfind("slow", 0) == 0) f.ms = strtoull(what.c_str() + 4, nullptr, 10);
        else f.code = (int)strtoul(what.c_str(), nullptr, 10);
        if (!f.hang && !f.ms && !f.code) misused("BLEEDNER_STANDIN_FAULT has no error, hang or slowMS in " + one);
        if (f.call == CALLS && (!f.at || !f.code)) misused("BLEEDNER_STANDIN_FAULT wants lost@N=CODE");
        if (f.call > CALLS && (!f.at || !f.code)) misused("BLEEDNER_STANDIN_FAULT wants " + name + "@N=COUNT");
        faults.push_back(f);
    }
}

// Counts a call and gives the error it is to have.
// `goes_on`: a copy that the card does while the program goes on, so that it hangs as a launch does.
static int enter(Call call, bool goes_on = false) {
    size_t n = ++calls[call];
    for (const Fault &f : faults) {
        if (f.call != call || !(f.at == 0 || n == f.at || (f.on && n > f.at))) continue;
        if (f.hang) {
            note("%s %zu hangs", CALL[call], n);
            if (call != LAUNCH && !goes_on) for (;;) pause();
            stuck = true;
            return 0;
        }
        if (f.ms) {
            timespec t = {(time_t)(f.ms / 1000), (long)(f.ms % 1000) * 1000000};
            nanosleep(&t, nullptr);
            continue;
        }
        note("%s %zu fails %d", CALL[call], n, f.code);
        return f.code;
    }
    // What asks about the machine still works without the card.
    if (call >= SELECT && call != EXIT && lost) {
        note("%s %zu fails %d, the card is lost", CALL[call], n, (int)lost);
        return lost;
    }
    // These wait for what the card still does.
    if (stuck && (call == FREE || call == UPLOAD || call == DOWNLOAD || call == WAIT)) {
        note("%s %zu waits for a launch that never ends", CALL[call], n);
        for (;;) pause();
    }
    return 0;
}

// Takes functions out of this library's own list, so that dlsym does not find them: an older driver.
#ifdef _WIN32
static void forget(const std::string &names) {
    for (size_t from = 0; from < names.size();) {
        size_t to = std::min(names.find(',', from), names.size());
        std::string name = names.substr(from, to - from);
        from = to + 1;
        if (!forget_one(name.c_str())) misused("BLEEDNER_STANDIN_WITHOUT: there is no " + name);
    }
}
#else
static void forget(const std::string &names) {
    Dl_info me;
    link_map *map;
    if (!dladdr1((void *)forget, &me, (void **)&map, RTLD_DL_LINKMAP)) misused("cannot find itself");
    ElfW(Sym) *symbols = nullptr;
    const char *texts = nullptr;
    for (ElfW(Dyn) *d = map->l_ld; d->d_tag != DT_NULL; ++d) {
        if (d->d_tag == DT_SYMTAB) symbols = (ElfW(Sym) *)d->d_un.d_ptr;
        if (d->d_tag == DT_STRTAB) texts = (const char *)d->d_un.d_ptr;
    }
    for (size_t from = 0; from < names.size();) {
        size_t to = std::min(names.find(',', from), names.size());
        std::string name = names.substr(from, to - from);
        from = to + 1;
        void *at = nullptr;
        Dl_info found;
        ElfW(Sym) *symbol = nullptr;
        if (void *f = dlsym(map, name.c_str())) dladdr1(f, &found, (void **)&symbol, RTLD_DL_SYMENT);
        // Both makers' names may stand for one place: look for the name from there.
        if (!symbol || !symbols) misused("BLEEDNER_STANDIN_WITHOUT: there is no " + name);
        at = (void *)((uintptr_t)symbol & ~(uintptr_t)4095);
        if (name != texts + symbol->st_name) misused("BLEEDNER_STANDIN_WITHOUT: " + name + " is also " + (texts + symbol->st_name));
        if (mprotect(at, 8192, PROT_READ | PROT_WRITE)) misused("cannot change its list of functions");
        symbol->st_value = 0;
        symbol->st_shndx = SHN_UNDEF;
        mprotect(at, 8192, PROT_READ);
    }
}
#endif

// ---- Memory.
struct Block {
    size_t size;
    void *map;  // with guard: the whole mapping
    size_t mapped;
};
static std::map<Ptr, Block> blocks;
static std::mutex held;
static size_t used, most;
static thread_local const char *running;

// With guard, every block ends where a page begins that nobody may touch.
static void touched(Ptr p) {
    char s[400];
    int n = snprintf(s, sizeof s, "stand-in: %s touched %#llx, which is in no block", running, (unsigned long long)p);
    // No lock: the program ends here anyway.
    auto after = blocks.upper_bound(p);
    if (after != blocks.begin()) {
        auto b = std::prev(after);
        n += snprintf(s + n, sizeof s - n, "; %llu bytes into one of %zu", (unsigned long long)(p - b->first), b->second.size);
    }
    s[n++] = '\n';
    if (write(2, s, n) < 0) _exit(98);
    note("fault in %s", running);
    _exit(98);
}

// A fault that is not a kernel's is one of the program itself.
#ifdef _WIN32
static LONG CALLBACK caught(EXCEPTION_POINTERS *e) {
    if (e->ExceptionRecord->ExceptionCode == EXCEPTION_ACCESS_VIOLATION && running) touched((Ptr)e->ExceptionRecord->ExceptionInformation[1]);
    return EXCEPTION_CONTINUE_SEARCH;
}
static void guard() { AddVectoredExceptionHandler(1, caught); }
#else
static void caught(int, siginfo_t *info, void *) {
    if (running) touched((Ptr)info->si_addr);
    signal(SIGSEGV, SIG_DFL);
}
static void guard() {
    struct sigaction a = {};
    a.sa_sigaction = caught;
    a.sa_flags = SA_SIGINFO;
    sigaction(SIGSEGV, &a, nullptr);
    sigaction(SIGBUS, &a, nullptr);
}
#endif

static void start() {
    told_memory = number("BLEEDNER_STANDIN_MB", 8192) << 20;
    told_guard = number("BLEEDNER_STANDIN_GUARD", 0);
    if (const char *path = getenv("BLEEDNER_STANDIN_LOG")) told_log = open(path, O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0644);
    read_faults(word("BLEEDNER_STANDIN_FAULT", ""));
    forget(word("BLEEDNER_STANDIN_WITHOUT", ""));
    if (told_guard) guard();
}

// A copy must lie within one block, as on a card.
static bool inside(Ptr p, size_t n) {
    if (&bleedner_stopped && p == (Ptr)&bleedner_stopped) return n <= sizeof bleedner_stopped;
    std::lock_guard<std::mutex> l(held);
    auto after = blocks.upper_bound(p);
    if (after == blocks.begin()) return false;
    auto b = std::prev(after);
    return n <= b->second.size && p - b->first <= b->second.size - n;
}

static int alloc(Ptr *p, size_t n) {
    if (int e = enter(ALLOC)) return e;
    std::lock_guard<std::mutex> l(held);
    if (n == 0) return note("alloc 0 bytes = 1"), 1;
    if (n > told_memory || used > told_memory - n) return note("alloc %zu bytes = 2, %zu of %zu in use", n, used, told_memory), 2;
    Block b = {n, nullptr, 0};
    if (told_guard) {
        size_t room = (n + 15) & ~(size_t)15, pages = (room + 4095) & ~(size_t)4095;
        b.mapped = pages + 4096;
        b.map = mmap(nullptr, b.mapped, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (b.map == MAP_FAILED || mprotect((char *)b.map + pages, 4096, PROT_NONE)) misused("no memory of its own left");
        *p = (Ptr)b.map + pages - room;
    } else {
        void *at = aligned_alloc(256, (n + 255) & ~(size_t)255);
        if (!at) misused("no memory of its own left");
        *p = (Ptr)at;
    }
    memset((void *)*p, 0xc5, n);  // a card's memory is not cleared either
    blocks[*p] = b;
    used += n;
    most = std::max(most, used);
    note("alloc %zu bytes at %#llx, %zu in use", n, (unsigned long long)*p, used);
    return 0;
}

// Memory of the driver's own for copies. A copy from it to the card may still be going on when the call returns, so here
// it is done only when something waits for it: who fills the memory again before that spoils what was sent.
struct Later {
    Ptr to;
    const char *from;
    size_t size;
};
static std::map<Ptr, size_t> hosts;
static std::vector<Later> later;

static void settle() {
    std::lock_guard<std::mutex> l(held);
    for (const Later &c : later) memcpy((void *)c.to, c.from, c.size);
    later.clear();
}

static int host(void **p, size_t n) {
    if (int e = enter(HOST)) return e;
    if (!n) return 1;
    size_t pages = (n + 4095) & ~(size_t)4095;  // and one behind them that nobody may touch
    char *at = (char *)mmap(nullptr, pages + 4096, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (at == MAP_FAILED || mprotect(at + pages, 4096, PROT_NONE)) misused("no memory of its own left");
    std::lock_guard<std::mutex> l(held);
    hosts[(Ptr)at] = n;
    *p = at;
    note("host %zu bytes", n);
    return 0;
}

// Whether p is in such memory, and that n bytes from there are.
static bool in_host(const void *p, size_t n, bool *whole) {
    std::lock_guard<std::mutex> l(held);
    auto after = hosts.upper_bound((Ptr)p);
    if (after == hosts.begin()) return false;
    auto b = std::prev(after);
    if ((Ptr)p >= b->first + b->second) return false;
    *whole = n <= b->second - ((Ptr)p - b->first);
    return true;
}

static int host_free(void *p) {
    settle();
    std::lock_guard<std::mutex> l(held);
    auto b = hosts.find((Ptr)p);
    if (b == hosts.end()) return note("free of no block of the host"), 1;
    note("host free %zu bytes", b->second);
    munmap(p, ((b->second + 4095) & ~(size_t)4095) + 4096);
    hosts.erase(b);
    return 0;
}

static int release(Ptr p) {
    settle();
    int e = enter(FREE);
    std::lock_guard<std::mutex> l(held);
    auto b = blocks.find(p);
    if (b == blocks.end()) {
        // The makers' own calls allow 0 in HIP only; nothing should ever ask for another.
        note("free of no block %#llx", (unsigned long long)p);
        return 1;
    }
    used -= b->second.size;
    note("free %zu bytes at %#llx, %zu in use", b->second.size, (unsigned long long)p, used);
    if (b->second.map) munmap(b->second.map, b->second.mapped);
    else release_memory((void *)p);
    blocks.erase(b);
    return e;
}

static std::atomic<Ptr> counters;  // of the queues: 256 numbers, in the block that the last bleedner_stream_ launch had
static Ptr drawn;                  // the same of the drawing: 4 numbers, how much of its lists it took
static std::atomic<size_t> looks;  // how often they were read

// The program reads how many pixels are left. What the kernels see stays right.
static void looked(Ptr card, void *to, size_t n) {
    Ptr from = counters && card >= counters && card < counters + 1024 ? (Ptr)counters : drawn;
    if (!from || card < from || card >= from + (from == drawn ? 16 : 1024) || n % 4) return;
    size_t k = ++looks, first = (card - from) / 4;
    unsigned *c = (unsigned *)to;
    // What the card had, not what a fault makes of it.
    note("counts %zu read, %zu numbers from %zu, the first %u, that of round 64 %u", k, n / 4, first, n ? c[0] : 0, first <= 64 && first + n / 4 > 64 ? c[64 - first] : 0);
    for (const Fault &f : faults)
        if (f.call >= CALLS + 2 && (k == f.at || (f.on && k > f.at)))
            // The upper half is that of the ways to lights.
            for (size_t i = 0; i < n / 4 && first + i < 256; ++i)
                if (f.call == CALLS + 2 || first + i >= 128) c[i] = (unsigned)f.code;
}

static int copy(Call call, Ptr card, const void *from, void *to, size_t n) {
    bool whole = true, own = in_host(call == UPLOAD ? from : to, n, &whole);
    if (int e = enter(call, own && call == UPLOAD)) return e;
    if (stuck) return 0;
    if (!inside(card, n)) return note("%s %zu bytes at %#llx, not in a block", CALL[call], n, (unsigned long long)card), 1;
    if (!whole) return note("%s %zu bytes, not in a block of the host", CALL[call], n), 1;
    note("%s %zu bytes%s", CALL[call], n, own ? " through the host's" : "");
    if (own && call == UPLOAD) {
        std::lock_guard<std::mutex> l(held);
        later.push_back({(Ptr)to, (const char *)from, n});
        return 0;
    }
    settle();
    memcpy(to, from, n);
    if (call == DOWNLOAD) looked(card, to, n);
    return 0;
}

// ---- The code handed over.
struct Entry {
    std::string name;
    size_t job;
    void (*group)(const void *, unsigned, unsigned);
};
struct Module {
    std::string code;
    std::string set;  // its name in the file of kernels, or nothing if it is from elsewhere
};
static std::vector<Module *> modules;   // a handle is a place in this list, plus one
static std::vector<Entry *> entries;    // and so is that of a function
static std::mutex listed;

static uint32_t crc(const std::string &s) {
    static const std::vector<uint32_t> table = [] {
        std::vector<uint32_t> t(256);
        for (uint32_t i = 0; i < 256; ++i) {
            t[i] = i;
            for (int k = 0; k < 8; ++k) t[i] = t[i] >> 1 ^ (t[i] & 1 ? 0xedb88320u : 0);
        }
        return t;
    }();
    uint32_t c = ~0u;
    for (unsigned char b : s) c = table[(c ^ b) & 255] ^ c >> 8;
    return ~c;
}

// Which set this code is. The kernels of --better have the names of the plain ones, so only the file tells, whose list
// has the CRC of every code: see gpu/build.py.
static std::string set_of(const std::string &code) {
    std::string path = word("BLEEDNER_GPU_KERNELS", "");
    if (path.empty()) {
        char own[4096];
        ssize_t n = own_path(own, sizeof own);
        path = std::string(own, n > 0 ? n : 0);
        path = path.substr(0, path.rfind('/') + 1) + "bleedner-gpu.kernels";
    }
    FILE *f = fopen(path.c_str(), "rb");
    if (!f) return "";
    uint32_t head[8] = {}, sum = crc(code), with = crc(code + '\0');  // PTX has its 0 counted
    std::string found;
    if (fread(head, 1, 32, f) == 32 && !memcmp(head, "BLEEDNR", 8) && head[4] < 1000) {
        const size_t each = head[2] == 1 ? 48 : 52;
        char entry[52];
        for (uint32_t i = 0; i < head[4] && fread(entry, 1, each, f) == each; ++i) {
            uint32_t is;
            memcpy(&is, entry + 36, 4);
            if (is == sum || is == with) found = std::string(entry, strnlen(entry, 8));
        }
    }
    fclose(f);
    return found;
}

static int keep(Ptr *module, std::string code) {
    std::string set = set_of(code);
    std::lock_guard<std::mutex> l(listed);
    modules.push_back(new Module{std::move(code), set});
    *module = modules.size();
    note("load %zu bytes, the set %s", modules.back()->code.size(), set.empty() ? "of no file" : set.c_str());
    return 0;
}

static int function(Ptr *f, Ptr module, const char *name) {
    if (int e = enter(FUNCTION)) return e;
    std::lock_guard<std::mutex> l(listed);
    if (module < 1 || module > modules.size()) return 400;
    // On a card it has to be in the code: as a text in an AMD file, declared in one for NVIDIA.
    const std::string &code = modules[module - 1]->code, bare = name;
    std::string there = code.compare(0, 4, "\x7f" "ELF") == 0 ? '\0' + bare + '\0' : ".entry " + bare + "(";
    if (code.find(there) == code.npos) return note("function %s is not in the code", name), 500;
    // The set that has it under this name. The plain kernels are the same in all three.
    bool rays = code.find('\0' + std::string(STOPPED) + '\0') != code.npos;
    if (rays && !&bleedner_stopped) return note("the code has ray instructions, the kernels of the stand-in have not"), 500;
    typedef const Kernel *Sets[3];
    const Sets two = {standin_kernels, standin_fur, standin_air}, four = {standin_kernels_rays, standin_fur_rays, standin_air_rays};
    std::vector<const Kernel *> sets(rays ? four : two, (rays ? four : two) + 3);
    if (&standin_draw[0]) sets.push_back(standin_draw);
    const bool better = modules[module - 1]->set == "better";
    if (better && !&standin_better[0]) return note("the code is for --better, which is not in the stand-in"), 500;
    if (better) sets = {rays ? standin_better_rays : standin_better};
    const bool split = modules[module - 1]->set == "split";
    if (split && !&standin_split[0]) return note("the code is the path tracer in pieces, which is not in the stand-in"), 500;
    if (split) sets = {standin_split};
    for (const Kernel *set : sets)
        for (; set->name; ++set)
            if (bare == set->name) {
                entries.push_back(new Entry{bare, set->job, set->group});
                *f = entries.size();
                note("function %s%s%s", name, rays ? " with ray instructions" : "", better ? " for --better" : split ? " in pieces" : "");
                return 0;
            }
    return note("function %s is not in the stand-in", name), 500;
}

// A variable in the code. There is one for all modules here, on a card each has its own.
static int global(Ptr *at, size_t *bytes, Ptr module, const char *name) {
    if (int e = enter(GLOBAL)) return e;
    std::lock_guard<std::mutex> l(listed);
    if (module < 1 || module > modules.size()) return 400;
    const std::string &code = modules[module - 1]->code;
    if (strcmp(name, STOPPED) || !&bleedner_stopped || code.find('\0' + std::string(STOPPED) + '\0') == code.npos) return 500;
    note("global %s", name);
    if (at) *at = (Ptr)&bleedner_stopped;
    if (bytes) *bytes = sizeof bleedner_stopped;
    return 0;
}

static int launch(Ptr f, unsigned wide, unsigned high, unsigned deep, unsigned x, unsigned y, unsigned z, void **args) {
    if (int e = enter(LAUNCH)) return e;
    Entry *entry;
    {
        std::lock_guard<std::mutex> l(listed);
        if (f < 1 || f > entries.size()) return 400;
        entry = entries[f - 1];
    }
    if (!wide || !high || deep != 1 || x != 64 || y != 1 || z != 1 || !args || !args[0]) return note("launch %s of a wrong size", entry->name.c_str()), 1;
    for (const Fault &f : faults)
        if (f.call == CALLS && calls[LAUNCH] >= f.at) {
            note("launch %zu %s loses the card", (size_t)calls[LAUNCH], entry->name.c_str());
            lost = f.code;
            return 0;  // the next call says so, as on a card
        }
    if (stuck) return 0;
    settle();
    note("launch %zu %s %u %u", (size_t)calls[LAUNCH], entry->name.c_str(), wide, high);
    alignas(16) char job[JOB];
    memcpy(job, args[0], entry->job);
    if (entry->name.compare(0, 16, "bleedner_stream_") == 0) {
        Ptr p;
        memcpy(&p, job + 392, 8);  // Job::b
        counters = p;
    }
    if (entry->name.compare(0, 5, "draw_") == 0) memcpy(&drawn, job + 272 + 8 * 12, 8);  // Job::count
    std::atomic<unsigned> next{0};
    const size_t all = (size_t)wide * high;
    auto work = [&] {
        running = entry->name.c_str();
        // By rows, or if there is only one, as with the queues, by a few groups.
        const unsigned each = high > 1 ? wide : 4;
        for (size_t at; (at = (size_t)next++ * each) < all;)
            for (size_t i = at; i < std::min(at + each, all); ++i) entry->group(job, i % wide, i / wide);
        running = nullptr;
    };
    size_t n = std::min<size_t>(number("BLEEDNER_STANDIN_THREADS", std::max(1u, std::thread::hardware_concurrency())), high > 1 ? high : (all + 3) / 4);
    std::vector<std::thread> others;
    for (size_t i = 1; i < n; ++i) others.emplace_back(work);
    work();
    for (std::thread &t : others) t.join();
    // Of the launches that walk rays, by the names of their kernels.
    static std::atomic<size_t> walks;
    size_t walk = 0;
    for (const char *w : {"bleedner_trace", "bleedner_flakes", "bleedner_stream_near", "bleedner_stream_shade", "bleedner_stream_dark"})
        if (entry->name.compare(0, strlen(w), w) == 0) walk = ++walks;
    for (const Fault &fault : faults)
        if (fault.call == CALLS + 1 && walk && (walk == fault.at || (fault.on && walk > fault.at))) {
            if (!&bleedner_stopped) misused("there is no bleedner_stopped in these kernels");
            note("launch %zu stopped %d walks", (size_t)calls[LAUNCH], fault.code);
            __atomic_fetch_add(&bleedner_stopped, (unsigned)fault.code, __ATOMIC_RELAXED);
        }
    return 0;
}

static int wait() {
    if (int e = enter(WAIT)) return e;
    settle();
    return (int)number("BLEEDNER_STANDIN_FAIL", 0);
}

static int query() {
    if (int e = enter(QUERY)) return e;
    if (stuck) return 600;
    settle();
    return 0;
}

static void put(char *to, size_t room, const char *s) {
    if (room) snprintf(to, room, "%s", s);
}

static int attribute(int *v, int what, int card, bool cuda) {
    if (int e = enter(ATTRIBUTE)) return e;
    *v = 1;
    // BLEEDNER_STANDIN_UNITS=1,8: how many units each card has, for its speed.
    if (what == (cuda ? 16 : 63)) {
        const char *s = word("BLEEDNER_STANDIN_UNITS", "1");
        for (int i = 0; i < card && strchr(s, ','); ++i) s = strchr(s, ',') + 1;
        *v = atoi(s);
    }
    return 0;
}

static bool there(int card) { return card >= 0 && (size_t)card < number("BLEEDNER_STANDIN_CARDS", 1); }
static int name_of(char *s, int n, int card) {
    if (int e = enter(NAME)) return e;
    if (!there(card) || n < 1) return 101;
    put(s, n, "stand-in on the CPU, not a card");
    return 0;
}
static int count(int *n) {
    if (int e = enter(COUNT)) return e;
    *n = (int)number("BLEEDNER_STANDIN_CARDS", 1);
    return 0;
}
static int total(size_t *n, int card) {
    if (int e = enter(MEMORY)) return e;
    if (!there(card)) return 101;
    *n = told_memory;
    return 0;
}
static int space(size_t *left, size_t *all) {
    std::lock_guard<std::mutex> l(held);
    if (lost) return lost;
    *all = told_memory, *left = told_memory - used;
    return 0;
}
static int version(int *v, int otherwise) {
    if (int e = enter(VERSION)) return e;
    *v = (int)number("BLEEDNER_STANDIN_VERSION", otherwise);
    return 0;
}
static int properties(char *to, int card, size_t at) {
    if (int e = enter(KIND)) return e;
    if (!there(card)) return 101;
    put(to, 256, "stand-in on the CPU, not a card");
    put(to + at, 256, word("BLEEDNER_STANDIN_KIND", "gfx1100"));
    return 0;
}

// ---- The same call under both makers' names.
API cuInit(unsigned) { return enter(INIT); }
API hipInit(unsigned) { return enter(INIT); }
API cuDeviceGetCount(int *n) { return count(n); }
API hipGetDeviceCount(int *n) { return count(n); }
API cuDeviceGetName(char *s, int n, int card) { return name_of(s, n, card); }
API hipDeviceGetName(char *s, int n, int card) { return name_of(s, n, card); }
API cuDeviceTotalMem_v2(size_t *n, int card) { return total(n, card); }
API hipDeviceTotalMem(size_t *n, int card) { return total(n, card); }
API cuDeviceGetAttribute(int *v, int what, int card) { return attribute(v, what, card, true); }
API hipDeviceGetAttribute(int *v, int what, int card) { return attribute(v, what, card, false); }
API cuDriverGetVersion(int *v) { return version(v, 12040); }
API hipRuntimeGetVersion(int *v) { return version(v, 60443484); }
API cuMemGetInfo_v2(size_t *left, size_t *all) { return space(left, all); }
API hipMemGetInfo(size_t *left, size_t *all) { return space(left, all); }
API cuModuleGetFunction(Ptr *f, Ptr module, const char *name) { return function(f, module, name); }
API hipModuleGetFunction(Ptr *f, Ptr module, const char *name) { return function(f, module, name); }
API cuModuleGetGlobal_v2(Ptr *at, size_t *bytes, Ptr module, const char *name) { return global(at, bytes, module, name); }
API hipModuleGetGlobal(Ptr *at, size_t *bytes, Ptr module, const char *name) { return global(at, bytes, module, name); }
API cuMemAlloc_v2(Ptr *p, size_t n) { return alloc(p, n); }
API hipMalloc(Ptr *p, size_t n) { return alloc(p, n); }
API cuMemFree_v2(Ptr p) { return release(p); }
API hipFree(Ptr p) { return release(p); }
API cuMemHostAlloc(void **p, size_t n, unsigned) { return host(p, n); }
API hipHostMalloc(void **p, size_t n, unsigned) { return host(p, n); }
API cuMemFreeHost(void *p) { return host_free(p); }
API hipHostFree(void *p) { return host_free(p); }
API cuMemcpyHtoD_v2(Ptr to, const void *from, size_t n) { return copy(UPLOAD, to, from, (void *)to, n); }
API hipMemcpyHtoD(Ptr to, const void *from, size_t n) { return copy(UPLOAD, to, from, (void *)to, n); }
API cuMemcpyDtoH_v2(void *to, Ptr from, size_t n) { return copy(DOWNLOAD, from, (void *)from, to, n); }
API hipMemcpyDtoH(void *to, Ptr from, size_t n) { return copy(DOWNLOAD, from, (void *)from, to, n); }
API cuLaunchKernel(Ptr f, unsigned wide, unsigned high, unsigned deep, unsigned x, unsigned y, unsigned z, unsigned, void *, void **args, void **) {
    return launch(f, wide, high, deep, x, y, z, args);
}
API hipModuleLaunchKernel(Ptr f, unsigned wide, unsigned high, unsigned deep, unsigned x, unsigned y, unsigned z, unsigned, void *, void **args, void **) {
    return launch(f, wide, high, deep, x, y, z, args);
}
API cuCtxSynchronize() { return wait(); }
API hipDeviceSynchronize() { return wait(); }
API cuStreamQuery(void *) { return query(); }
API hipStreamQuery(void *) { return query(); }
API hipSetDevice(int card) {
    if (int e = enter(SELECT)) return e;
    return there(card) ? 0 : 101;
}
API cuDevicePrimaryCtxRetain(Ptr *context, int card) {
    if (int e = enter(SELECT)) return e;
    *context = 1 + card;
    return there(card) ? 0 : 101;
}
API cuCtxSetCurrent(Ptr) { return lost; }
API cuDevicePrimaryCtxSetFlags_v2(int, unsigned) { return 0; }

API cuModuleLoadDataEx(Ptr *module, const char *code, unsigned n, const int *keys, void **values) {
    int e = enter(LOAD);
    if (!e && !strstr(code, ".version")) e = 218;
    if (e) {
        char *log = nullptr;
        size_t room = 0;
        for (unsigned i = 0; i < n; ++i) {
            if (keys[i] == 5) log = (char *)values[i];
            if (keys[i] == 6) room = (size_t)values[i];
        }
        if (log) put(log, room, "stand-in: the log of the compiler");
        return e;
    }
    return keep(module, code);
}
// Takes the code object of one kind of card.
API hipModuleLoadData(Ptr *module, const unsigned char *code) {
    if (int e = enter(LOAD)) return e;
    if (memcmp(code, "\x7f" "ELF\2\1", 6) || code[18] != 224 || (uintptr_t)code % 4096) return note("load: no AMD code on a page of its own"), 200;
    auto read = [&](size_t at, int n) {
        size_t sum = 0;
        while (n--) sum = sum << 8 | code[at + n];
        return sum;
    };
    return keep(module, std::string((const char *)code, read(40, 8) + read(58, 2) * read(60, 2)));
}
// As in HIP 6 and later: the name of the kind lies at 1160. In HIP 5 it lay elsewhere; where is made up here.
API hipGetDevicePropertiesR0600(char *to, int card) { return properties(to, card, 1160); }
API hipGetDeviceProperties(char *to, int card) { return properties(to, card, 700); }

struct Word {
    int code;
    const char *cuda, *hip;
};
static const Word WORDS[] = {{1, "CUDA_ERROR_INVALID_VALUE", "hipErrorInvalidValue"}, {2, "CUDA_ERROR_OUT_OF_MEMORY", "hipErrorOutOfMemory"},
    {3, "CUDA_ERROR_NOT_INITIALIZED", "hipErrorNotInitialized"}, {100, "CUDA_ERROR_NO_DEVICE", "hipErrorNoDevice"},
    {101, "CUDA_ERROR_INVALID_DEVICE", "hipErrorInvalidDevice"}, {200, "CUDA_ERROR_INVALID_IMAGE", "hipErrorInvalidImage"},
    {218, "CUDA_ERROR_INVALID_PTX", "hipErrorInvalidKernelFile"}, {222, "CUDA_ERROR_UNSUPPORTED_PTX_VERSION", nullptr},
    {400, "CUDA_ERROR_INVALID_HANDLE", "hipErrorInvalidHandle"}, {500, "CUDA_ERROR_NOT_FOUND", "hipErrorNotFound"},
    {600, "CUDA_ERROR_NOT_READY", "hipErrorNotReady"}, {700, "CUDA_ERROR_ILLEGAL_ADDRESS", "hipErrorIllegalAddress"}, {702, "CUDA_ERROR_LAUNCH_TIMEOUT", "hipErrorLaunchTimeOut"},
    {709, "CUDA_ERROR_CONTEXT_IS_DESTROYED", "hipErrorContextIsDestroyed"}, {719, "CUDA_ERROR_LAUNCH_FAILED", "hipErrorLaunchFailure"},
    {999, "CUDA_ERROR_UNKNOWN", "hipErrorUnknown"}};
API cuGetErrorName(int code, const char **s) {
    for (const Word &w : WORDS)
        if (w.code == code) return *s = w.cuda, 0;
    return *s = nullptr, 1;
}
extern "C" SHOWN const char *hipGetErrorName(int code) {
    for (const Word &w : WORDS)
        if (w.code == code && w.hip) return w.hip;
    return "hipErrorUnknown";
}

// What a driver does when the program ends.
__attribute__((destructor)) static void finish() { enter(EXIT); }

// Last in the file: the lists above are made in order, and would empty what was read before.
static const bool started = (start(), true);

// ---- OptiX, as far as Bleedner needs it to find out that it has to do without: BLEEDNER_STANDIN_OPTIX=units is one for a card that has
// no ray hardware, =refuse one that does not take the programs. Without the variable it is that of a driver too old for it.
static const char *optix_word(int) { return "standin"; }
static int optix_context(Ptr, const void *, Ptr *out) { return *out = 1, 0; }
static int optix_property(Ptr, int, unsigned *v, size_t) { return *v = strcmp(word("BLEEDNER_STANDIN_OPTIX", ""), "units") ? 30 : 0, 0; }
static int optix_module(Ptr, const void *, const void *, const char *code, size_t size, char *log, size_t *room, Ptr *) {
    // The text and its length have to fit together, as OptiX goes by the length.
    return *room = snprintf(log, *room, strlen(code) == size ? "refused as it was told" : "the length is wrong"), 7200;
}
static int optix_other() { return 7001; }
API optixQueryFunctionTable(int version, unsigned, const int *, const void **, void **table, size_t bytes) {
    if (version != 87 || bytes != 48 * sizeof(void *)) return 7801;
    if (!*word("BLEEDNER_STANDIN_OPTIX", "")) return 7801;
    for (int i = 0; i < 48; ++i) table[i] = (void *)optix_other;
    table[1] = (void *)optix_word, table[2] = (void *)optix_context, table[4] = (void *)optix_property, table[12] = (void *)optix_module;
    return 0;
}
