// Every kernel of the GPU build, compiled for NVIDIA cards, for AMD cards and for the CPU
// (standin.cpp and standin.rs). The kernels are the shaders of the Metal build, taken as they are: include/ has the
// two headers they ask for.
#if defined(__CUDA__) || defined(__HIP__)
#pragma clang force_cuda_host_device begin
// The path loop belongs in its kernel: across a call its whole state would have to be in memory.
#define noinline always_inline
#endif

#ifndef BLEEDNER_OPTIX  // NVIDIA's ray hardware, by programs for OptiX (optix.h)
#define BLEEDNER_ENTER_FIRST  // include/metal_raytracing has it, Metal and OptiX have not
#endif

#define CALLED_RICH CALLED  // also on AMD's cards: only the sets with BLEEDNER_LOOKS have it, and copied in it is there many times

namespace {  // so that nothing is kept but the entries below

#include "../metal/shaders/Shared.metal"
struct Sheet;
// A call costs the path tracer much on AMD's cards: whatever is live around it goes to memory, on every way through the
// kernel. So the plain set has none there. On NVIDIA's the step is called, as upstream does it (see build.py), and the
// sets with strands stay as they were measured.
#if defined(__AMDGCN__) && !defined(BLEEDNER_FUR)
#define PATTERN FN
#define ROLLED _Pragma("clang loop unroll(disable)")
#define BLEEDNER_INLINE
#else
#define PATTERN CALLED
#endif
PATTERN float4 mat_fbm(float3 q, uint octaves);
PATTERN Mat eval_material(const device RawMat &m, float3 pw, thread float3 &n, float3 d, float fp,
                          const device ImageInfo *info, const device float4 *pixels, thread const Sheet &sheet);
#ifdef BLEEDNER_INLINE
struct Scene;
struct Path;
struct Hit;
struct Rng;
FN bool path_step(const thread Scene &sc, thread Path &path, thread Rng &rng);
FN bool path_shade(const thread Scene &sc, thread Path &path, thread Hit &s, thread Rng &rng);
#elif defined(BLEEDNER_OPTIX)
// In a function that is called, the lanes meet again after each step. Copied into the loop they never did: that took 1.6 to 2 times
// as long. To have the card sort the rays before they are shaded (optixReorder) was slower: 2.5 times in a small scene, 1.2 in a large one.
struct Scene;
struct Path;
struct Rng;
CALLED bool path_step(const thread Scene &sc, thread Path &path, thread Rng &rng);
#endif
#include "../metal/shaders/Random.metal"
#include "../metal/shaders/BSDF.metal"
#include "../metal/shaders/Materials.metal"
#include "../metal/shaders/Rich.metal"
#include "../metal/shaders/Lights.metal"
#include "rims.h"
#include "../metal/shaders/Intersect.metal"
#ifdef BLEEDNER_STREAM
#include "../stream/Trace.metal"
#else
#include "../metal/shaders/Trace.metal"
#endif
#include "../metal/shaders/Denoise.metal"
#include "filter.h"
#include "../metal/shaders/Finish.metal"
#include "../metal/shaders/Moment.metal"
#ifdef BLEEDNER_AIR
#include "fall.h"
#endif

}
#undef noinline

// What a launch hands over, the same for every kernel. bridge.rs has it too. The camera and the world
// go along by value, because reading an argument costs next to nothing on a card.
struct Job {
    Config cfg;
    const float4 *vertices;
    const Attr *attrs;
    const float4 *edges;
    const RawMat *materials;
    const Light *lights;
    const Emitter *emitters;
    const ImageInfo *info;
    const float4 *pixels;
    primitive_acceleration_structure geometry;
    Output *outputs;
    float4 *a, *b, *c, *d;  // images, in the order of the kernel's own arguments
    void *out;              // hit counts while tracing, then the picture
    uint2 size;             // of this launch in pixels
    float4 settings;
    uint4 batch;            // first sample, samples, left, top: of the flakes how many, samples, 0, top
    uint2 knobs;
    const void *air;        // the weather, and the depths of the samples
    float *depth;
};
static_assert(sizeof(Job) == 496 && sizeof(Config) == 272 && sizeof(RawMat) == RAW_MAT && sizeof(Light) == 112
              && sizeof(Output) == 64 && sizeof(TreeNode) == 64);

// Work goes out in groups of 8 by 8 pixels.
#if defined(__NVPTX__)
#define LANE __nvvm_read_ptx_sreg_tid_x()
#define GROUP uint2(__nvvm_read_ptx_sreg_ctaid_x(), __nvvm_read_ptx_sreg_ctaid_y())
#define ENTRY(name) extern "C" __attribute__((global)) void name(Job j)
#elif defined(__AMDGCN__)
#define LANE __builtin_amdgcn_workitem_id_x()
#define GROUP uint2(__builtin_amdgcn_workgroup_id_x(), __builtin_amdgcn_workgroup_id_y())
#define ENTRY(name) extern "C" __attribute__((global)) __attribute__((amdgpu_flat_work_group_size(64, 64))) void name(Job j)
#elif defined(__CUDA__) || defined(__HIP__)
#define LANE 0u
#define GROUP uint2(0u)
#define ENTRY(name) extern "C" __attribute__((global)) void name(Job j)
#else
#define LANE lane_
#define GROUP group_
#define ENTRY(name) static void name(const Job &j, uint lane_, uint2 group_)
#endif

// `top` is the first row of pixels of a launch: the kernel that traces adds it by itself.
#if !defined(BLEEDNER_FUR) || defined(BLEEDNER_LAST)
#include "uneven.h"
#endif
#define EACH_PIXEL(call) EACH(0u, call)
#define EACH_ROW(call) EACH(j.batch.w, call)
#define EACH(top, call)                                                       \
    {                                                                         \
        uint lane = LANE;                                                     \
        uint2 p = GROUP * 8u + uint2(lane & 7u, (lane >> 3) + top);           \
        if (p.x < j.size.x && p.y < j.size.y) call;                           \
    }
#if defined(BLEEDNER_AIR)  // the set of kernels that knows weather and strands (air.h)
#define bleedner_trace bleedner_trace_air
#define WEATHER (const Air *)j.air, j.depth,
#elif defined(BLEEDNER_FUR)  // that which knows strands (fur.h)
#define bleedner_trace bleedner_trace_fur
#define WEATHER
#else
#define WEATHER
#endif
// Fewer registers for a path let more waves wait for memory side by side: of 256 there is room for 5 waves, of 192 for 8.
// What then has to go to memory costs less than that brings; with 144 it costs more. For the kinds with 1536 registers
// a lane, in all sets. Not for bleedner_stream_shade: fur 16 % longer.
#if defined(__gfx1100__) || defined(__gfx1101__) || defined(__gfx1151__) || defined(__gfx1200__) || defined(__gfx1201__)
#define TRACE_VGPRS 192
// Of 1024 registers 256 leave room for 4 waves, 128 for 8. Nobody has run it on such a card. On gfx1100, with the plain walk and no
// more waves side by side than there, it was 13 % faster, in no scene slower. Not for gfx9: its waves have 64 lanes, which that
// says least about, and some of its kernels would use just the sizes of memory that `spread` in build.py is there to avoid.
#elif defined(__AMDGCN__) && !defined(BLEEDNER_FUR) && !defined(__GFX9__)
#define TRACE_VGPRS 128
#endif
#ifdef TRACE_VGPRS
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"  // amdgpu_waves_per_eu(8) says the same, but clang 23 makes slower code of it
__attribute__((amdgpu_num_vgpr(TRACE_VGPRS)))
#pragma clang diagnostic pop
#endif
// OptiX has programs in place of it, the set `last` has all but what traces, and `split` has the pieces of ../stream.
#if !defined(BLEEDNER_OPTIX) && !defined(BLEEDNER_LAST) && !defined(BLEEDNER_SPLIT)
#ifdef BLEEDNER_FUR
ENTRY(bleedner_trace) EACH_PIXEL(trace_pixels(j.cfg, j.vertices, j.attrs, j.edges, j.materials, j.lights, j.emitters,
                                               j.info, j.pixels, j.geometry, j.outputs, j.batch, (uint *)j.out, j.settings.x, WEATHER p))
#else
ENTRY(bleedner_trace) {
    const uint lane = LANE;
    uint2 p = GROUP * 8u + uint2(lane & 7u, lane >> 3);
    uint4 batch = j.batch;
    Output *part = nullptr;
    if (j.a) {  // portions, from batch.x to before batch.w
        const uint at = batch.x + GROUP.x * 64u + lane;
        if (at >= batch.w) return;
        const uint3 of = portion_of(j, at);
        p = of.xy, batch = uint4(of.z, PORTION, 0u, 0u), part = (Output *)j.c + (at - j.knobs.x);
    } else if (p.x >= j.size.x || p.y >= j.size.y) return;
    trace_pixels(j.cfg, j.vertices, j.attrs, j.edges, j.materials, j.lights, j.emitters,
                 j.info, j.pixels, j.geometry, j.outputs, batch, part, (uint *)j.out, j.settings.x, p);
}
#endif
#endif
#if !defined(BLEEDNER_OPTIX) && (!defined(BLEEDNER_FUR) || defined(BLEEDNER_LAST))
ENTRY(bleedner_need) EACH_ROW(need(j, p))
ENTRY(bleedner_soften) EACH_ROW(soften(j, p))
ENTRY(bleedner_deal) {
    const uint lane = LANE;
    deal(j, GROUP * 8u + uint2(lane & 7u, (lane >> 3) + j.batch.w), lane);
}
ENTRY(bleedner_gather) {
    const uint lane = LANE;
    gather(j, j.batch.x + GROUP.x, lane);
}
#endif
#ifdef BLEEDNER_AIR
// a: the flakes, b: of every 8 by 8 pixels the first of c, the numbers of those flakes that lie there.
FN void light_flakes(const Job &j, uint i) {
    Scene sc = {&j.cfg, j.vertices, j.attrs, j.edges, j.materials, j.lights, j.emitters, j.info, j.pixels, j.geometry,
                (const Air *)j.air};
    if (i < j.batch.x) light_flake(sc, ((Flake *)j.a)[i], j.batch.y, j.knobs);
}
FN void add_fall(const Job &j, uint2 p) {
    const uint *first = (const uint *)j.b + (p.y / 8u) * ((j.size.x + 7u) / 8u) + p.x / 8u;
    uint i = p.y * j.size.x + p.x, n = ((const Air *)j.air)->depths;
    float4 sum = strew((const Flake *)j.a, (const uint *)j.c + first[0], first[1] - first[0], float2(p), j.depth, i, n);
    j.d[i] = j.knobs.x == 0u ? sum : j.d[i] + sum;
}
FN void put_fall(const Job &j, uint i) {
    j.a[i] = fallen(j.a[i], j.d[i] / float(j.knobs.x), j.cfg.options.w != 0u, float(j.cfg.frame.z));
}
#ifdef BLEEDNER_OPTIX
#include "optix.h"
#else
#ifndef BLEEDNER_LAST
ENTRY(bleedner_flakes) EACH_ROW(light_flakes(j, p.y * j.size.x + p.x))
#endif
ENTRY(bleedner_strew) EACH_ROW(add_fall(j, p))
ENTRY(bleedner_fall) EACH_ROW(put_fall(j, p.y * j.size.x + p.x))
#endif
#elif defined(BLEEDNER_OPTIX)
#include "optix.h"
#endif
#ifndef BLEEDNER_OPTIX
ENTRY(bleedner_moment) EACH_ROW(add_moment((Output *)j.a, j.outputs, j.knobs.x, j.knobs.y, p.y * j.size.x + p.x))
ENTRY(bleedner_prepare) EACH_ROW(denoise_prepare(j.cfg, j.outputs, j.a, j.b, j.c, p))
ENTRY(bleedner_paint) EACH_ROW(denoise_paint(j.cfg, j.outputs, j.a, j.b, j.knobs.x, p))
#ifdef BLEEDNER_CARD
ENTRY(bleedner_filter) {
    // Of the whole group, also where the picture ends within it: its lanes work for each other.
    uint lane = LANE;
    filter_group(j.cfg, j.outputs, j.a, j.b, j.c, j.knobs.x, j.knobs.y, GROUP + uint2(0u, j.batch.w / 8u), lane);
}
#else
ENTRY(bleedner_filter) EACH_ROW(denoise_atrous(j.cfg, j.outputs, j.a, j.b, j.c, j.knobs.x, j.knobs.y, p))
#endif
ENTRY(bleedner_resolve) EACH_ROW(resolve_color(j.cfg, j.settings, j.outputs, j.a, p))
ENTRY(bleedner_bloom_start) EACH_ROW(bloom_start(j.cfg, j.settings, j.a, j.b, p))
ENTRY(bleedner_bloom_pass) EACH_ROW(bloom_pass(j.cfg, j.settings, j.a, j.b, j.c, j.knobs.x, p))
ENTRY(bleedner_finish) EACH_ROW(finish_image(j.cfg, j.settings, j.a, j.outputs, (uchar4 *)j.out, p))
#endif

#ifdef BLEEDNER_STREAM
#include "../stream/stream.cpp"
#endif

#if defined(__CUDA__) || defined(__HIP__)
#pragma clang force_cuda_host_device end
#endif
