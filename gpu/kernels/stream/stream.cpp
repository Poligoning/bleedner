// The kernels of stream.h: ../gpu/kernels.cpp has this at its end, if BLEEDNER_STREAM is set.
namespace {
#include "stream.h"
FN Scene stream_scene(const thread Job &j) {
    Scene sc = {&j.cfg, j.vertices, j.attrs, j.edges, j.materials, j.lights, j.emitters, j.info, j.pixels, j.geometry};
#ifdef BLEEDNER_AIR
    sc.air = (const Air *)j.air;
#endif
    return sc;
}
}
// Each set has names of its own, as with bleedner_trace.
#if defined(BLEEDNER_AIR)
#define bleedner_stream_start bleedner_stream_start_air
#define bleedner_stream_near bleedner_stream_near_air
#define bleedner_stream_shade bleedner_stream_shade_air
#define bleedner_stream_dark bleedner_stream_dark_air
#elif defined(BLEEDNER_FUR)
#define bleedner_stream_start bleedner_stream_start_fur
#define bleedner_stream_near bleedner_stream_near_fur
#define bleedner_stream_shade bleedner_stream_shade_fur
#define bleedner_stream_dark bleedner_stream_dark_fur
#endif
#define STREAM_LANE (GROUP.x * 64u + LANE)
ENTRY(bleedner_stream_start) { stream_start(j, STREAM_LANE); }
ENTRY(bleedner_stream_near) { stream_near(j, stream_scene(j), STREAM_LANE); }
ENTRY(bleedner_stream_shade) { stream_shade(j, stream_scene(j), STREAM_LANE); }
ENTRY(bleedner_stream_dark) { stream_dark(j, stream_scene(j), STREAM_LANE); }
