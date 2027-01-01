// The kernels that draw --fast, as ordinary C++ for the CPU: as set.cpp, but their Job is another.
// Before the kernels, whose headers have a "long" of their own.
struct Kernel {
    const char *name;
    unsigned long job;  // bytes
    void (*group)(const void *job, unsigned x, unsigned y);
};
#include "../draw/draw.cpp"

#define TEXT(name) #name
#define ONE(name) {TEXT(name), sizeof(Job), [](const void *job, unsigned x, unsigned y) { \
    for (uint lane = 0; lane < 64; ++lane) name(*(const Job *)job, lane, uint2(x, y)); }}

#ifndef SET
#define SET standin_draw
#endif
extern "C" const Kernel SET[] = {
    ONE(draw_1_clear), ONE(draw_2_sort), ONE(draw_3_pixels), ONE(draw_4_maps), ONE(draw_5_small), ONE(draw_6_note), ONE(draw_7_box),
    ONE(draw_8_net), ONE(draw_9_paint), ONE(draw_keep_), ONE(draw_count_), ONE(draw_meter_), ONE(draw_bright_), ONE(draw_blur_),
    ONE(draw_finish_), ONE(draw_things_), ONE(draw_alone_), ONE(draw_join_), ONE(draw_whole_), {nullptr, 0, nullptr}};
