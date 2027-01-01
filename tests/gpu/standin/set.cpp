// One set of kernels as ordinary C++ for the CPU, for driver.cpp. SET is the name of the list to make.
// Before the kernels, whose headers have a "long" of their own.
struct Kernel {
    const char *name;
    __SIZE_TYPE__ job;  // bytes
    void (*group)(const void *job, unsigned x, unsigned y);  // the 64 lanes of a group
};
#include "kernels.cpp"

#define TEXT(name) #name
#define ONE(name) {TEXT(name), sizeof(Job), [](const void *job, unsigned x, unsigned y) { \
    for (uint lane = 0; lane < 64; ++lane) name(*(const Job *)job, lane, uint2(x, y)); }}

extern "C" const Kernel SET[] = {
#ifndef BLEEDNER_SPLIT
    ONE(bleedner_trace),
#endif
    ONE(bleedner_prepare), ONE(bleedner_paint), ONE(bleedner_filter), ONE(bleedner_resolve), ONE(bleedner_bloom_start),
    ONE(bleedner_bloom_pass), ONE(bleedner_finish), ONE(bleedner_moment),
#ifndef BLEEDNER_FUR
    ONE(bleedner_need), ONE(bleedner_soften), ONE(bleedner_deal), ONE(bleedner_gather),
#endif
#ifdef BLEEDNER_AIR
    ONE(bleedner_flakes), ONE(bleedner_strew), ONE(bleedner_fall),
#endif
#ifdef BLEEDNER_STREAM
    ONE(bleedner_stream_start), ONE(bleedner_stream_near), ONE(bleedner_stream_shade), ONE(bleedner_stream_dark),
#endif
    {nullptr, 0, nullptr}};
