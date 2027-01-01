// The programs for NVIDIA's ray hardware (-DBLEEDNER_OPTIX), in place of the kernels that trace: the same path tracer, started by
// OptiX for every pixel of a launch, and what OptiX calls for what lies on the way of a ray. See include/optix_words.h.

// What a launch hands over. OptiX copies it there before it starts.
#ifdef __NVPTX__
extern "C" {
__attribute__((__constant__)) Job bleedner_job;
}
#define PROGRAM(name) extern "C" __attribute__((global)) void name()
#else  // the stand-in of the tests, tests/gpu/standin/optix_set.cpp
static Job bleedner_job;
#define PROGRAM(name) static void name()
#endif

#ifndef BLEEDNER_SPLIT  // there the programs that start are in ../stream/stream.cpp
PROGRAM(__raygen__trace) {
    const Job &j = bleedner_job;
    uint2 p = uint2(optix_x(), optix_y());
#ifdef BLEEDNER_FUR
    trace_pixels(j.cfg, j.vertices, j.attrs, j.edges, j.materials, j.lights, j.emitters, j.info, j.pixels, j.geometry, j.outputs, j.batch,
                 nullptr, (uint *)j.out, j.settings.x, WEATHER p);
#else
    uint4 batch = j.batch;
    Output *part = nullptr;
    if (j.a) {  // portions, in groups of 64 as bleedner_trace has them
        const uint at = batch.x + (p.x >> 3) * 64u + (p.y & 7u) * 8u + (p.x & 7u);
        if (at >= batch.w) return;
        const uint3 of = portion_of(j, at);
        p = of.xy, batch = uint4(of.z, PORTION, 0u, 0u), part = (Output *)j.c + (at - j.knobs.x);
    }
    trace_pixels(j.cfg, j.vertices, j.attrs, j.edges, j.materials, j.lights, j.emitters, j.info, j.pixels, j.geometry, j.outputs, batch, part,
                 (uint *)j.out, j.settings.x, p);
#endif
}
#endif

#ifdef BLEEDNER_AIR
PROGRAM(__raygen__flakes) {
    const Job &j = bleedner_job;
    light_flakes(j, (optix_y() + j.batch.w) * j.size.x + optix_x());
}
#endif

// A shadow ray is at a triangle that lets some light through. What is opaque ends it without being asked about.
PROGRAM(__anyhit__light) {
    const Job &j = bleedner_job;
    Scene sc = {&j.cfg, j.vertices, j.attrs, j.edges, j.materials, j.lights, j.emitters, j.info, j.pixels, j.geometry};
    float3 tr = float3(optix_word(0), optix_word(1), optix_word(2));
    float3 o = float3(optix_ox(), optix_oy(), optix_oz()), d = float3(optix_dx(), optix_dy(), optix_dz());
    float at = optix_far();
    float2 uv;
    if (!tree_true(j.vertices + 3u * optix_number(), o, d, optix_from(), __builtin_huge_valf(), at, uv)) {
        optix_pass();
        return;
    }
    tr *= passes(sc, optix_number(), d, at, false);
    if (max3(tr) < 1e-3f) return;  // it counts as met, and the first that is met ends the ray
    optix_put(0, tr.x), optix_put(1, tr.y), optix_put(2, tr.z);
    optix_pass();
}

#ifdef BLEEDNER_FUR
FN ray optix_ray() { return ray(float3(optix_ox(), optix_oy(), optix_oz()), float3(optix_dx(), optix_dy(), optix_dz()), optix_from(), optix_far()); }

// A ray is in the box of a piece of a strand.
PROGRAM(__intersection__strand) {
    ray r = optix_ray();
    float3 at;
    if (strand_touch(r, bleedner_job.geometry.pieces + 2u * optix_number(), r.hi, at)) optix_tell(at.z, at.x, at.y);
}

// The same for a shadow ray: the strand takes its part of the light, and only where nothing is left the ray is told of it.
PROGRAM(__intersection__shade) {
    ray r = optix_ray();
    float3 at;
    uint i = optix_number();
    if (!strand_touch(r, bleedner_job.geometry.pieces + 2u * i, r.hi, at)) return;
    float3 tr = float3(optix_word(0), optix_word(1), optix_word(2));
    tr *= strand_bright(strand_dark(bleedner_job.geometry.looks[i].w)) * 0.5f;
    optix_put(0, tr.x), optix_put(1, tr.y), optix_put(2, tr.z);
    if (max3(tr) < 1e-2f) optix_tell(at.z, 0.0f, 0.0f);
}
#endif
