// gpu/kernels/gpu/include/optix_words.h for the stand-in: the same words, carried out on the CPU. Where a ray meets a triangle is
// worked out by other arithmetic than the kernels have, and then made coarser, as the card's is: what tree_true() is there for.
#pragma once
#include "optix_state.h"

enum : uint {
    OPTIX_NO_ANYHIT = 1u, OPTIX_FIRST = 4u, OPTIX_NO_CLOSEST = 8u, OPTIX_CULL_BACK = 16u,
    OPTIX_TRIANGLES = 0u, OPTIX_STRANDS = 2u, OPTIX_SHADE = 3u,
};
#ifndef OPTIX_COARSE  // how far off a distance is, times up to 2: as a card does on triangles of kilometres
#define OPTIX_COARSE 1e-5f
#endif
static const OptixHit *optix_hits;
static uint optix_kinds;
// The ray of this thread and what it has met.
static thread_local struct {
    uint x, y, number, side, met_number, met_side;
    float3 o, d;
    float lo, hi, far, met_far, a, b, met_a, met_b;
    uint words[3];
    bool met, passed;
} optix_now;

FN void optix_take(float t, float a, float b) {
    auto &n = optix_now;
    n.met = true, n.hi = n.met_far = t, n.met_number = n.number, n.met_side = n.side, n.met_a = a, n.met_b = b;
}
// Whether the ray ends there.
inline bool optix_try(const OptixTree &tree, uint i, uint flags, uint place) {
    auto &n = optix_now;
    const float *v = tree.things + (tree.strands ? 6u : 9u) * i;
    const uint kind = tree.strands ? 0u : tree.kinds[i];
    if (place + kind >= optix_kinds) __builtin_trap();  // on a card: whatever lies behind the table
    const OptixHit &hit = optix_hits[place + kind];
    n.number = i;
    if (tree.strands) {
        const float was = n.hi;
        const bool had = n.met;
        n.far = n.hi, n.side = 0u, n.met = false;
        hit.inside();
        const bool now = n.met;
        n.met = had || now;
        if (!now) n.hi = was;
        return now && (flags & OPTIX_FIRST);
    }
    const float3 p = float3(v[0], v[1], v[2]), e = float3(v[3], v[4], v[5]) - p, f = float3(v[6], v[7], v[8]) - p;
    const float3 h = cross(n.d, f), s = n.o - p, q = cross(s, e);
    const float det = dot(e, h), inv = 1.0f / det, a = dot(s, h) * inv, b = dot(n.d, q) * inv;
    if (det == 0.0f || !(a >= 0.0f && b >= 0.0f && a + b <= 1.0f)) return false;
    const bool front = det > 0.0f;
    if ((flags & OPTIX_CULL_BACK) && !front) return false;
    const float t = dot(f, q) * inv * (1.0f + OPTIX_COARSE * (float(i % 5u) - 2.0f));
    if (!(t > n.lo && t < n.hi)) return false;
    n.side = front ? 0xfeu : 0xffu;
    if (!((flags | tree.flags[kind]) & OPTIX_NO_ANYHIT) && hit.asked) {
        n.far = t, n.passed = false;
        hit.asked();
        if (n.passed) return false;
    }
    optix_take(t, a, b);
    return flags & OPTIX_FIRST;
}
inline void optix_walk(ulong name, float3 o, float3 d, float lo, float hi, uint flags, uint place, thread uint3 &w) {
    auto &n = optix_now;
    const OptixTree &tree = *(const OptixTree *)(name ^ 0x5500000000000000ull);
    if (tree.magic != OPTIX_TREE) __builtin_trap();
    n.o = o, n.d = d, n.lo = lo, n.hi = hi, n.met = false;
    n.words[0] = w.x, n.words[1] = w.y, n.words[2] = w.z;
    const float3 inv = float3(d.x != 0.0f ? 1.0f / d.x : 1e30f, d.y != 0.0f ? 1.0f / d.y : 1e30f, d.z != 0.0f ? 1.0f / d.z : 1e30f);
    uint stack[64], many = 1u;
    stack[0] = 0u;
    bool done = tree.many == 0u;
    while (many && !done) {
        const OptixBox &b = tree.boxes[stack[--many]];
        float from = lo, to = n.hi;
        for (uint k = 0; k < 3u; ++k) {
            const float s = (b.lo[k] - o[k]) * inv[k], e = (b.hi[k] - o[k]) * inv[k];
            from = max(from, min(s, e) * (min(s, e) > 0.0f ? 0.99999f : 1.00001f)), to = min(to, max(s, e) * 1.00001f + 1e-30f);
        }
        if (from > to) continue;
        if (!b.many) stack[many++] = b.first, stack[many++] = b.first + 1u;
        for (uint i = 0; i < b.many && !done; ++i) done = optix_try(tree, tree.order[b.first + i], flags, place);
    }
    w = uint3(n.words[0], n.words[1], n.words[2]);
}
FN uint optix_met() { return optix_now.met; }
FN uint optix_met_number() { return optix_now.met_number; }
FN uint optix_met_side() { return optix_now.met_side; }
FN float optix_met_far() { return optix_now.met_far; }
FN float optix_met_at(uint i) { return i ? optix_now.met_b : optix_now.met_a; }
FN uint optix_number() { return optix_now.number; }
FN float optix_from() { return optix_now.lo; }
FN float optix_far() { return optix_now.far; }
FN float optix_ox() { return optix_now.o.x; }
FN float optix_oy() { return optix_now.o.y; }
FN float optix_oz() { return optix_now.o.z; }
FN float optix_dx() { return optix_now.d.x; }
FN float optix_dy() { return optix_now.d.y; }
FN float optix_dz() { return optix_now.d.z; }
FN uint optix_x() { return optix_now.x; }
FN uint optix_y() { return optix_now.y; }
FN float optix_word(uint i) { return as_type<float>(optix_now.words[i]); }
FN void optix_put(uint i, float v) { optix_now.words[i] = as_type<uint>(v); }
FN void optix_pass() { optix_now.passed = true; }
FN void optix_tell(float t, float a, float b) {
    if (t >= optix_now.lo && t <= optix_now.hi) optix_take(t, a, b);
}
FN float3 optix_light(thread uint3 &w) { return float3(as_type<float>(w.x), as_type<float>(w.y), as_type<float>(w.z)); }
