// OptiX for the stand-in, a part of driver.cpp: what src/gpu_optix.blood hands over is read by NVIDIA's documentation of version 87 of the
// interface, checked, and carried out with the programs of optix_set.cpp. What is not as documented is an error, with a line in the log.
// BLEEDNER_STANDIN_OPTIX=works does all of it, =units is one for a card that has no ray hardware, =refuse one that does not take the
// programs. Without the variable it is that of a driver too old for it.
extern "C" __attribute__((weak)) const OptixSet standin_optix_kernels, standin_optix_better, standin_optix_fur, standin_optix_air, standin_optix_split, standin_optix_around;

static const size_t PATHS = 496;  // the job of the path tracer
static bool optix_is(const char *how) { return !strcmp(word("BLEEDNER_STANDIN_OPTIX", ""), how); }
static const char *optix_word(int) { return "standin"; }
static int optix_odd(const char *what) { return note("optix: %s", what), 7001; }
#define OPTIX_NEED(so) do { if (!(so)) return optix_odd("not so: " #so); } while (0)

// What OptiX has made, which goes with its state for the card.
struct OptixGroup {
    unsigned kind;
    const OptixSet *set;
    OptixHit hit;
    void (*start)();
    std::string name;
};
static std::vector<const OptixSet *> optix_sets;  // the handle of a module is a place in this list, plus one
static std::vector<OptixGroup *> optix_groups;
static std::vector<const OptixSet *> optix_lines;
static std::atomic<int> optix_there;

static unsigned u32(const void *p, size_t at) { unsigned v; return memcpy(&v, (const char *)p + 4 * at, 4), v; }
static Ptr u64(const void *p, size_t at) { Ptr v; return memcpy(&v, (const char *)p + 4 * at, 8), v; }

static int optix_context(Ptr from, const void *options, Ptr *out) {
    if (int e = enter(OPTIX)) return e;
    OPTIX_NEED(from == 0 && options);
    return note("optix context"), ++optix_there, *out = 77, 0;
}
static int optix_leave(Ptr context) {
    if (int e = enter(OPTIX)) return e;
    OPTIX_NEED(context == 77 && optix_there);
    return note("optix context destroyed"), --optix_there, 0;
}
static int optix_property(Ptr context, int what, unsigned *v, size_t bytes) {
    if (int e = enter(OPTIX)) return e;
    OPTIX_NEED(context == 77 && what == 0x2005 && bytes == 4);
    return *v = optix_is("units") ? 0 : 30, 0;
}
static bool optix_line(const void *w) {
    return u32(w, 0) == 0 && u32(w, 1) == 1 && u32(w, 2) == 3 && u32(w, 3) == 2 && u32(w, 4) == 0 && !strcmp((const char *)u64(w, 6), "bleedner_job") && u32(w, 8) >> 31;
}
static int optix_module(Ptr context, const void *how, const void *line, const char *code, size_t size, char *log, size_t *room, Ptr *out) {
    if (int e = enter(OPTIX)) return put(log, *room, "stand-in: the log of OptiX"), e;
    // The text and its length have to fit together, as OptiX goes by the length.
    if (optix_is("refuse")) return *room = snprintf(log, *room, strlen(code) == size ? "refused as it was told" : "the length is wrong"), 7200;
    OPTIX_NEED(context == 77 && optix_line(line) && u32(how, 1) == 0x2343 && u32(how, 2) == 0x2350 && u64(how, 4) == 0 && u32(how, 6) == 0 && u32(how, 7) == 0);
    OPTIX_NEED(strlen(code) == size && strstr(code, "bleedner_job[") && strstr(code, ".target sm_75"));
    const std::string set = set_of(code);
    const OptixSet *s = set == "kernels" ? &standin_optix_kernels : set == "better" ? &standin_optix_better : set == "fur" ? &standin_optix_fur
                        : set == "air" ? &standin_optix_air : set == "split" ? &standin_optix_split : set == "around" ? &standin_optix_around : nullptr;
    if (!s) return optix_odd("programs of a set that the stand-in has not");
    // Only what has strands in it may ask for boxes with programs of ours.
    OPTIX_NEED((u32(line, 8) & 1) == (set == "fur" || set == "air"));
    for (const OptixProgram *p = s->programs; p->name; ++p) OPTIX_NEED(strstr(code, (std::string(".entry ") + p->name + "(").c_str()));
    optix_sets.push_back(s), *out = optix_sets.size();
    return note("optix module, the set %s", set.c_str()), 0;
}
static int optix_find(const void *w, size_t at, const char *begins, void (**to)(), const OptixSet **set) {
    const Ptr module = u64(w, at), name = u64(w, at + 2);
    if (!module && !name) return 0;
    OPTIX_NEED(module && module <= optix_sets.size() && name);
    OPTIX_NEED(!strncmp((const char *)name, begins, strlen(begins)));
    *set = optix_sets[module - 1];
    for (const OptixProgram *p = (*set)->programs; p->name; ++p)
        if (!strcmp(p->name, (const char *)name)) return *to = p->run, 0;
    return note("optix: no program %s", (const char *)name), 7001;
}
static int optix_group(Ptr context, const char *all, unsigned many, const void *options, char *, size_t *, Ptr *out) {
    if (int e = enter(OPTIX)) return e;
    OPTIX_NEED(context == 77 && many && options && u64(options, 0) == 0);
    for (unsigned i = 0; i < many; ++i) {
        const char *w = all + 56 * i;
        OptixGroup g = {u32(w, 0), nullptr, {nullptr, nullptr}, nullptr, ""};
        OPTIX_NEED(u32(w, 1) == 0);
        int e = 0;
        if (g.kind == 0x2421) {
            e = optix_find(w, 2, "__raygen__", &g.start, &g.set);
            OPTIX_NEED(e || g.start);
            if (!e) g.name = (const char *)u64(w, 4);
        } else if (g.kind == 0x2424) {
            OPTIX_NEED(u64(w, 2) == 0 && u64(w, 4) == 0);
            e = optix_find(w, 6, "__anyhit__", &g.hit.asked, &g.set);
            if (!e) e = optix_find(w, 10, "__intersection__", &g.hit.inside, &g.set);
        } else OPTIX_NEED(g.kind == 0x2422);
        if (e) return e;
        optix_groups.push_back(new OptixGroup(g)), out[i] = optix_groups.size();
    }
    return 0;
}
static int optix_pipeline(Ptr context, const void *line, const void *link, const Ptr *groups, unsigned many, char *, size_t *, Ptr *out) {
    if (int e = enter(OPTIX)) return e;
    OPTIX_NEED(context == 77 && optix_line(line) && u32(link, 0) == 1 && many);
    const OptixSet *set = nullptr;
    for (unsigned i = 0; i < many; ++i) {
        OPTIX_NEED(groups[i] && groups[i] <= optix_groups.size());
        if (optix_groups[groups[i] - 1]->set) set = optix_groups[groups[i] - 1]->set;
    }
    OPTIX_NEED(set);
    return optix_lines.push_back(set), *out = optix_lines.size(), 0;
}
static int optix_record(Ptr group, char *to) {
    if (int e = enter(OPTIX)) return e;
    OPTIX_NEED(group && group <= optix_groups.size() && (Ptr)to % 16 == 0);
    memset(to, 0xee, 32);
    return memcpy(to, &group, 8), 0;
}

// What a tree is over, out of 258 words.
struct OptixInput {
    bool strands;
    unsigned many, each, kinds;
    Ptr list, kind;
    const unsigned *flags;
};
static int optix_input(const void *how, const void *w, unsigned inputs, OptixInput &in) {
    OPTIX_NEED(inputs == 1 && u32(how, 0) == 4 && u32(how, 1) == 0x2161 && u32(how, 2) == 0);
    const unsigned type = u32(w, 0);
    OPTIX_NEED(type == 0x2141 || type == 0x2142);
    in = {type == 0x2142, u32(w, 4), 0, 1, u64((const void *)u64(w, 2), 0), 0, nullptr};
    if (in.strands) {
        in.each = u32(w, 5), in.kinds = u32(w, 8), in.flags = (const unsigned *)u64(w, 6);
        OPTIX_NEED(in.each == 24 && in.kinds == 1 && in.list % 8 == 0 && u64(w, 10) == 0);
    } else {
        OPTIX_NEED(in.many % 3 == 0 && u32(w, 5) == 0x2121 && u64(w, 8) == 0 && u32(w, 10) == 0 && u32(w, 11) == 0 && u64(w, 14) == 0);
        in.many /= 3, in.each = u32(w, 6), in.flags = (const unsigned *)u64(w, 16), in.kinds = u32(w, 18), in.kind = u64(w, 20);
        OPTIX_NEED(in.each == 16 && in.kinds == 2 && u32(w, 22) == 1 && u32(w, 23) == 1);
        OPTIX_NEED(inside(in.kind, in.many));
    }
    OPTIX_NEED(in.many > 0 && in.many <= 1u << 29 && inside(in.list, (size_t)in.each * in.many * (in.strands ? 1 : 3)));
    return 0;
}
static size_t optix_size(const OptixInput &in) {
    const size_t n = in.many;
    return ((sizeof(OptixTree) + 15) & ~(size_t)15) + 2 * n * sizeof(OptixBox) + n * ((in.strands ? 6 : 9) * 4 + 4 + 1) + 64;
}
static int optix_measure(Ptr context, const void *how, const void *w, unsigned inputs, Ptr *sizes) {
    if (int e = enter(OPTIX)) return e;
    OptixInput in;
    OPTIX_NEED(context == 77);
    if (int e = optix_input(how, w, inputs, in)) return e;
    return sizes[0] = optix_size(in), sizes[1] = 128 + in.many, sizes[2] = 0, 0;
}
static int optix_build(Ptr context, Ptr stream, const void *how, const void *w, unsigned inputs, Ptr aside, size_t extra, Ptr to, size_t room, Ptr *name, Ptr tell, unsigned tells) {
    if (int e = enter(OPTIX)) return e;
    OptixInput in;
    OPTIX_NEED(context == 77 && stream == 0 && tell == 0 && tells == 0);
    if (int e = optix_input(how, w, inputs, in)) return e;
    OPTIX_NEED(aside % 128 == 0 && to % 128 == 0 && extra >= 128 + in.many && room >= optix_size(in) && inside(aside, extra) && inside(to, room));
    settle();
    memset((void *)aside, 0xdd, extra);
    OptixTree *t = (OptixTree *)to;
    const unsigned n = in.many, size = in.strands ? 6 : 9;
    *t = {OPTIX_TREE, n, in.strands, {in.flags[0], in.kinds > 1 ? in.flags[1] : 0}, room, nullptr, nullptr, nullptr, nullptr};
    t->boxes = (OptixBox *)(to + ((sizeof(OptixTree) + 15) & ~(size_t)15));
    t->order = (unsigned *)(t->boxes + 2 * (size_t)n), t->things = (float *)(t->order + n), t->kinds = (unsigned char *)(t->things + (size_t)size * n);
    for (size_t i = 0; i < n; ++i) {
        t->order[i] = i, t->kinds[i] = in.strands ? 0 : ((const unsigned char *)in.kind)[i];
        if (t->kinds[i] >= in.kinds) return optix_odd("a triangle of a kind that is not there");
        for (unsigned k = 0; k < size; ++k) t->things[size * i + k] = in.strands ? ((const float *)in.list)[6 * i + k] : ((const float *)in.list)[4 * (3 * i + k / 3) + k % 3];
    }
    auto low = [&](unsigned i, unsigned k) { const float *v = t->things + (size_t)size * i; return in.strands ? v[k] : std::min(v[k], std::min(v[k + 3], v[k + 6])); };
    auto high = [&](unsigned i, unsigned k) { const float *v = t->things + (size_t)size * i; return in.strands ? v[k + 3] : std::max(v[k], std::max(v[k + 3], v[k + 6])); };
    unsigned next = 1;
    std::vector<std::array<unsigned, 3>> todo = {{0, 0, n}};
    while (!todo.empty()) {
        auto [at, from, end] = todo.back();
        todo.pop_back();
        OptixBox b = {{1e38f, 1e38f, 1e38f}, {-1e38f, -1e38f, -1e38f}, from, end - from};
        for (unsigned i = from; i < end; ++i)
            for (unsigned k = 0; k < 3; ++k) b.lo[k] = std::min(b.lo[k], low(t->order[i], k)), b.hi[k] = std::max(b.hi[k], high(t->order[i], k));
        if (end - from > 4) {
            unsigned k = 0;
            for (unsigned i = 1; i < 3; ++i)
                if (b.hi[i] - b.lo[i] > b.hi[k] - b.lo[k]) k = i;
            const unsigned mid = (from + end) / 2;
            std::nth_element(t->order + from, t->order + mid, t->order + end, [&](unsigned x, unsigned y) { return low(x, k) + high(x, k) < low(y, k) + high(y, k); });
            b.first = next, b.many = 0, next += 2;
            todo.push_back({b.first, from, mid}), todo.push_back({b.first + 1, mid, end});
        }
        // Grown a little: a card misses nothing by rounding.
        for (unsigned i = 0; i < 3; ++i) { const float e = 1e-6f * (fabsf(b.lo[i]) + fabsf(b.hi[i])) + 1e-30f; b.lo[i] -= e, b.hi[i] += e; }
        t->boxes[at] = b;
    }
    *name = optix_name(t);
    return note("optix tree over %u %s", n, in.strands ? "boxes" : "triangles"), 0;
}

static int optix_launch(Ptr line, Ptr stream, Ptr params, size_t bytes, const void *table, unsigned wide, unsigned high, unsigned deep) {
    if (int e = enter(LAUNCH)) return e;
    for (const Fault &f : faults)
        if (f.call == CALLS && calls[LAUNCH] >= f.at) return note("launch %zu of OptiX loses the card", (size_t)calls[LAUNCH]), lost = f.code, 0;
    if (stuck) return 0;
    OPTIX_NEED(line && line <= optix_lines.size() && stream == 0 && bytes == PATHS && inside(params, bytes) && params % 16 == 0);
    OPTIX_NEED(wide && high && deep == 1 && (size_t)wide * high <= 1u << 30);
    settle();
    auto group = [&](Ptr at, unsigned kind) -> OptixGroup * {
        if (at % 16 || !inside(at, 32)) return nullptr;
        const Ptr g = u64((const void *)at, 0);
        return g && g <= optix_groups.size() && optix_groups[g - 1]->kind == kind ? optix_groups[g - 1] : nullptr;
    };
    const OptixGroup *start = group(u64(table, 0), 0x2421);
    const unsigned many = u32(table, 11);
    OPTIX_NEED(start && start->set == optix_lines[line - 1] && u64(table, 2) == 0);
    OPTIX_NEED(u32(table, 6) == 32 && u32(table, 7) == 1 && group(u64(table, 4), 0x2422) && u32(table, 10) == 32 && many >= 2 && many <= 4);
    OptixHit hits[4];
    for (unsigned i = 0; i < many; ++i) {
        const OptixGroup *g = group(u64(table, 8) + 32 * i, 0x2424);
        OPTIX_NEED(g && g->set == start->set);
        hits[i] = g->hit;
    }
    alignas(16) char job[PATHS];
    memcpy(job, (const void *)params, PATHS);
    note("launch %zu %s %u %u", (size_t)calls[LAUNCH], start->name.c_str(), wide, high);
    if (start->name == "__raygen__near") counters = u64(job, 98);  // Job::b
    start->set->hand(job, hits, many);
    const size_t all = (size_t)wide * high, each = high > 1 ? wide : 256;
    std::atomic<size_t> next{0};
    auto work = [&] {
        running = start->name.c_str();
        for (size_t at; (at = next++ * each) < all;)
            for (size_t i = at; i < std::min(at + each, all); ++i) start->set->at(i % wide, i / wide), start->start();
        running = nullptr;
    };
    std::vector<std::thread> others;
    const size_t n = std::min<size_t>(number("BLEEDNER_STANDIN_THREADS", std::max(1u, std::thread::hardware_concurrency())), (all + each - 1) / each);
    for (size_t i = 1; i < n; ++i) others.emplace_back(work);
    work();
    for (std::thread &t : others) t.join();
    return 0;
}

static int optix_other() { return optix_odd("a function that Bleedner does not use"); }
API optixQueryFunctionTable(int version, unsigned, const int *, const void **, void **table, size_t bytes) {
    if (version != 87 || bytes != 48 * sizeof(void *)) return 7801;
    if (!*word("BLEEDNER_STANDIN_OPTIX", "")) return 7801;
    for (int i = 0; i < 48; ++i) table[i] = (void *)optix_other;
    table[1] = (void *)optix_word, table[2] = (void *)optix_context, table[3] = (void *)optix_leave, table[4] = (void *)optix_property;
    table[12] = (void *)optix_module, table[18] = (void *)optix_group, table[21] = (void *)optix_pipeline, table[24] = (void *)optix_measure;
    table[25] = (void *)optix_build, table[38] = (void *)optix_record, table[39] = (void *)optix_launch;
    return 0;
}
