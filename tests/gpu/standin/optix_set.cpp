// The programs for OptiX of one set as ordinary C++ for the CPU, for driver.cpp. SET is the name of the list to make.
#include "optix_state.h"
#include "kernels.cpp"

#define ONE(name) {#name, name}
static const OptixProgram programs[] = {
#ifdef BLEEDNER_SPLIT
    ONE(__raygen__near), ONE(__raygen__dark),
#ifdef BLEEDNER_AROUND
    ONE(__raygen__shade),
#endif
#else
    ONE(__raygen__trace),
#endif
#ifdef BLEEDNER_AIR
    ONE(__raygen__flakes),
#endif
#ifdef BLEEDNER_FUR
    ONE(__intersection__strand), ONE(__intersection__shade),
#endif
    ONE(__anyhit__light), {nullptr, nullptr}};

static void hand(const void *job, const OptixHit *hits, unsigned many) {
    __builtin_memcpy((void *)&bleedner_job, job, sizeof(Job));
    optix_hits = hits, optix_kinds = many;
}
static void at(unsigned x, unsigned y) { optix_now.x = x, optix_now.y = y; }
extern "C" const OptixSet SET = {programs, hand, at};
