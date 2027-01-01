// The walk through the tree of the strands for Apple's chips, whose own trees have triangles only here: `tree_walk` of
// ../gpu/include/metal_raytracing and the two functions of ../gpu/fur.h that use it. Metal knows no lambdas, so what is done with a
// piece is a struct here.
#pragma once

inline float tree_box(float3 lo, float3 hi, float3 o, float3 inv, float from, float to) {
    float3 a = (lo - o) * inv, b = (hi - o) * inv, near = min(a, b), far = max(a, b);
    float enter = max(max3(near), from), leave = min(min(min(far.x, far.y), far.z), to);
    return enter <= leave * 1.0000004f ? enter : 1e38f;
}
inline float tree_inverse(float d) { return abs(d) < 1e-20f ? copysign(1e20f, d) : 1.0f / d; }

// `test` has `best`, how far off a piece may be, and is called for each that the ray may meet. True ends the walk.
template <class Test>
inline void tree_walk(const thread StrandRay &r, const device TreeNode *nodes, thread Test &test) {
    float3 inv = float3(tree_inverse(r.d.x), tree_inverse(r.d.y), tree_inverse(r.d.z));
    uint2 stack[32];  // src/gpu_tree.blood makes no tree that needs more
    uint n = 0u, at = 0u;
    for (;;) {
        while (!(at & TREE_LEAF)) {
            const device TreeNode &t = nodes[at];
            float4 lo0 = t.lo0, hi0 = t.hi0, lo1 = t.lo1, hi1 = t.hi1;
            float a = tree_box(lo0.xyz, hi0.xyz, r.o, inv, r.lo, test.best), b = tree_box(lo1.xyz, hi1.xyz, r.o, inv, r.lo, test.best);
            uint c = as_type<uint>(lo0.w), d = as_type<uint>(hi0.w);
            bool first = a <= b;
            at = first ? c : d;
            if (min(a, b) >= 1e38f) at = TREE_NONE;
            else if (max(a, b) < 1e38f && n < 32u) stack[n++] = uint2(first ? d : c, as_type<uint>(max(a, b)));
        }
        if (at != TREE_NONE) {
            uint i = at & 0x1fffffffu, end = i + ((at >> 29) & 3u) + 1u;
            for (; i < end; ++i)
                if (test.meets(r, i)) return;
        }
        for (;;) {
            if (n == 0u) return;
            uint2 top = stack[--n];
            at = top.x;
            if (as_type<float>(top.y) <= test.best) break;
        }
    }
}

struct Nearest {
    const device float4 *pieces;
    float best;
    uint found;
    float3 at;
    bool meets(const thread StrandRay &r, uint i) {
        if (strand_touch(r, pieces + 2u * i, best, at)) found = i, best = at.z;
        return false;
    }
};
struct Passing {
    const device float4 *pieces;
    const device uint4 *looks;
    float best;
    float3 tr;
    bool meets(const thread StrandRay &r, uint i) {
        float3 at;
        if (!strand_touch(r, pieces + 2u * i, best, at)) return false;
        tr *= strand_bright(strand_dark(looks[i].w)) * 0.5f;
        if (max3(tr) >= 1e-2f) return false;
        tr = 0.0f;
        return true;
    }
};
#undef ray
