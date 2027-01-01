// What driver.cpp and the sets of optix_set.cpp share: OptiX for the stand-in, as far as Bleedner uses it.
#pragma once

// A program of a set. Of those that start a launch `place` is not asked.
struct OptixProgram {
    const char *name;
    void (*run)();
};
// What belongs to a kind of thing that a ray meets, by the table that the launch was given.
struct OptixHit {
    void (*asked)(), (*inside)();
};
struct OptixBox {
    float lo[3], hi[3];
    unsigned first, many;  // of the things; many 0: the two boxes from `first` on
};
// A tree, which lies in the card's memory with what it is over, as the real one does not look at the lists it was made of again.
struct OptixTree {
    unsigned magic, many, strands, flags[2];  // flags by kind of thing
    unsigned long long size;
    OptixBox *boxes;
    unsigned *order;
    float *things;         // nine numbers of a triangle, six of a box
    unsigned char *kinds;  // of each triangle
};
enum : unsigned { OPTIX_TREE = 0x7ee5u };
// What a name of a tree is for a place in memory: not the same, as on a card.
inline unsigned long long optix_name(const OptixTree *t) { return (unsigned long long)t ^ 0x5500000000000000ull; }

struct OptixSet {
    const OptixProgram *programs;
    void (*hand)(const void *job, const OptixHit *hits, unsigned many);  // before a launch
    void (*at)(unsigned x, unsigned y);                                  // for this thread, before each start
};
