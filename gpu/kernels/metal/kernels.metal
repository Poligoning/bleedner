// Every kernel of the path tracer for Apple's cards, which Metal compiles when a picture asks for them: gpu/build.py puts
// this file and all that it includes into one text. What ../gpu/kernels.cpp is for the cards of AMD and NVIDIA.
#include <metal_stdlib>
#include <metal_raytracing>

// Metal's own may be compiled to `true`, as its fast maths take for granted that there is no NaN.
inline bool bleedner_isfinite(float v) { return (as_type<uint>(v) & 0x7f800000u) != 0x7f800000u; }
inline metal::bool3 bleedner_isfinite(metal::float3 v) { return (as_type<metal::uint3>(v) & 0x7f800000u) != 0x7f800000u; }
#define isfinite bleedner_isfinite
// Metal adds to 32 bits at most. As the numbers are only read when all is done, the carry may come later.
inline void add_ulong(device ulong *p, ulong n) {
    device metal::atomic_uint *part = (device metal::atomic_uint *)p;
    uint low = uint(n), was = metal::atomic_fetch_add_explicit(part, low, metal::memory_order_relaxed);
    uint high = uint(n >> 32) + uint(was + low < was);
    if (high != 0u) metal::atomic_fetch_add_explicit(part + 1, high, metal::memory_order_relaxed);
}
// The shaders' kernels are called by the entries below, which take a Job each.
#define kernel inline
#define buffer(number) maybe_unused

#define FN inline
#define CALLED_RICH __attribute__((noinline))

#include "shaders/Shared.metal"
#ifdef BLEEDNER_FUR
// The trees of a Job, as in ../gpu/include/metal_raytracing, but that the first is Metal's.
struct TreeNode { float4 lo0, hi0, lo1, hi1; };
enum : uint { TREE_LEAF = 0x80000000u, TREE_NONE = 0xffffffffu };
struct Trees {
    primitive_acceleration_structure nodes;
    ulong corners;
    const device TreeNode *strands;
    const device float4 *pieces;
    const device uint4 *looks;
};
struct StrandRay {
    float3 o, d;
    float lo, hi;
    StrandRay(float3 a, float3 b, float c, float e) : o(a), d(b), lo(c), hi(e) {}
};
#define TREE(trees) trees.nodes
#define primitive_acceleration_structure Trees
#define bleedner_trace bleedner_trace_fur
#else
#define TREE(trees) trees
#endif
// Calls, as on NVIDIA's cards: copied into their callers they made macOS compile for 35 s in place of 5, for pictures no faster.
struct Sheet;
__attribute__((noinline)) float4 mat_fbm(float3 q, uint octaves);
__attribute__((noinline)) Mat eval_material(const device RawMat &m, float3 pw, thread float3 &n, float3 d, float fp,
                                            const device ImageInfo *info, const device float4 *pixels, thread const Sheet &sheet);
// What a ray meets. The card says which triangle, but on one of kilometres its distance is off by more than small things are
// large, and a surface then lies in its own shadow. So the distance is counted as on the other cards, from where the ray
// begins, and a hit that turns out to be behind that is passed by.
inline intersector<triangle_data>::result_type tree_hit(const thread intersector<triangle_data> &isect, ray r, primitive_acceleration_structure tree,
                                                        const device float4 *vertices) {
    intersector<triangle_data>::result_type h;
    for (uint i = 0u; i < 4u; ++i) {
        h = isect.intersect(r, TREE(tree));
        if (h.type == intersection_type::none) break;
        const device float4 *v = vertices + 3u * h.primitive_id;
        float3 a = v[0].xyz - r.origin, b = v[1].xyz - r.origin, c = v[2].xyz - r.origin;
        float3 ca = c - a, ab = a - b, bc = b - c, n = cross(ab, ca);
        float u = dot(cross(ca, c + a), r.direction), w = dot(cross(ab, a + b), r.direction), sum = u + w + dot(cross(bc, b + c), r.direction);
        float t = dot(a, n) / dot(n, r.direction);
        if (!bleedner_isfinite(t) || sum == 0.0f) break;  // along its plane: as the card has it
        if (t > r.min_distance && t < r.max_distance) {
            h.distance = t;
            h.triangle_barycentric_coord = saturate(float2(u, w) / sum);
            break;
        }
        r.min_distance = as_type<float>(as_type<uint>(max(h.distance, r.min_distance)) + 1u);
        h.type = intersection_type::none;
        if (r.min_distance >= r.max_distance) break;
    }
    return h;
}
#define TREE_HIT(isect, r, sc) tree_hit(isect, r, sc.geometry, sc.vertices)

#include "shaders/Random.metal"
#include "shaders/BSDF.metal"
#include "shaders/Materials.metal"
#include "shaders/Rich.metal"
#include "shaders/Lights.metal"
#include "../gpu/rims.h"
#include "shaders/Intersect.metal"
#include "shaders/Trace.metal"
#include "shaders/Denoise.metal"
#include "shaders/Finish.metal"
#include "shaders/Moment.metal"
#undef kernel
#undef buffer

// What a launch hands over: `Job` of ../gpu/kernels.cpp word for word, but that the tree is Metal's own.
struct Job {
    Config cfg;
    const device float4 *vertices;
    const device Attr *attrs;
    const device float4 *edges;
    const device RawMat *materials;
    const device Light *lights;
    const device Emitter *emitters;
    const device ImageInfo *info;
    const device float4 *pixels;
    primitive_acceleration_structure geometry;
#ifndef BLEEDNER_FUR
    ulong none[4];
#endif
    device Output *outputs;
    device float4 *a, *b, *c, *d;
    device void *out;
    uint2 size;
    float4 settings;
    uint4 batch;
    uint knob, other;
    const device void *air;
    device float *depth;
};
static_assert(sizeof(Job) == 496 && sizeof(Config) == 272 && sizeof(RawMat) == RAW_MAT && sizeof(Light) == 112 && sizeof(Output) == 64,
              "src/gpu.blood has other sizes");

// `top` is the first row of pixels of a launch: the kernel that traces adds it by itself.
#define EACH(name, top, call)                                                                          \
    [[kernel]] void name(constant Job &j [[buffer(0)]], uint2 at [[thread_position_in_grid]]) {       \
        uint2 p = at + uint2(0u, top);                                                                 \
        if (p.x < j.size.x && p.y < j.size.y) call;                                                    \
    }
#define EACH_ROW(name, call) EACH(name, j.batch.w, call)

EACH(bleedner_trace, 0u, trace_pixels(j.cfg, j.vertices, j.attrs, j.edges, j.materials, j.lights, j.emitters, j.info, j.pixels,
                                      j.geometry, j.outputs, j.batch, nullptr, (device uint *)j.out, j.settings.x, p))
EACH_ROW(bleedner_moment, add_moment((device Output *)j.a, j.outputs, j.knob, j.other, p.y * j.size.x + p.x))
EACH_ROW(bleedner_prepare, denoise_prepare(j.cfg, j.outputs, j.a, j.b, j.c, p))
EACH_ROW(bleedner_paint, denoise_paint(j.cfg, j.outputs, j.a, j.b, j.knob, p))
EACH_ROW(bleedner_filter, denoise_atrous(j.cfg, j.outputs, j.a, j.b, j.c, j.knob, j.other, p))
EACH_ROW(bleedner_resolve, resolve_color(j.cfg, j.settings, j.outputs, j.a, p))
EACH_ROW(bleedner_bloom_start, bloom_start(j.cfg, j.settings, j.a, j.b, p))
EACH_ROW(bleedner_bloom_pass, bloom_pass(j.cfg, j.settings, j.a, j.b, j.c, j.knob, p))
EACH_ROW(bleedner_finish, finish_image(j.cfg, j.settings, j.a, j.outputs, (device uchar4 *)j.out, p))
