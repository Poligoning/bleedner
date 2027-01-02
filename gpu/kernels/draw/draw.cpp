// `--fast --gpu`: plain drawing on a card, without rays. What src/draw.blood does on the CPU, with the materials, sky and
// lamps of the shaders beside it. src/gpu_draw.blood runs these kernels in the order in which they stand here.
#if defined(__CUDA__) || defined(__HIP__)
#pragma clang force_cuda_host_device begin
#define noinline always_inline
#endif
#define BLEEDNER_ENTER_FIRST
// Boxed pictures are looked up at 31 places a tile, as the CPU does when it draws (`tri` in shade.blood).
#define BLEEDNER_COARSE
#define CALLED_RICH CALLED

namespace {
#include "../metal/shaders/Shared.metal"
struct Sheet;
CALLED float4 mat_fbm(float3 q, uint octaves);
CALLED Mat eval_material(const device RawMat &m, float3 pw, thread float3 &n, float3 d, float fp,
                         const device ImageInfo *info, const device float4 *pixels, thread const Sheet &sheet);
#include "../metal/shaders/Random.metal"
#include "../metal/shaders/BSDF.metal"
#include "../metal/shaders/Materials.metal"
#include "../metal/shaders/Rich.metal"
#include "../metal/shaders/Lights.metal"
#include "../gpu/rims.h"
#include "../metal/shaders/Intersect.metal"
#include "../metal/shaders/Trace.metal"
#include "../metal/shaders/Finish.metal"

// Where things are seen from: `View` in draw.blood.
struct View {
    float4 o;      // w `far`, above 0 where nothing gets smaller
    float4 f;      // w how far off what it sees still matters
    float4 r;      // w its length
    float4 u;
    uint w, h;
    uint tiles;    // its first tile
    uint what;     // 1 the ground is in it, 2 all that is solid or glows, 4 what is seen through, 8 the numbers are kept
    uint map[3];   // where its points are among the depths, and those of the two smaller copies
    uint row;      // numbers of tiles before those of its smaller copies
};

// The numbers of Stage in draw.blood, and where in the same list its lists begin, in words.
struct Stage {
    uint lamps, of, dirs, table, tables, kinds, bulk, flags;  // flags: 1 a transparent picture, 2 the fog is lit
    float dim, metre, ball;
    uint views;
    float4 mid;
};

struct Setup {
    float e[3][3];  // how far inside of each side a point is, from (x, y) on
    uint id;
    double d[3];    // its depth, from (0, 0) on, in double precision: what lies in one plane has to have one depth
    uint kind;
    float x, y;
    uint pad;
};
struct Node { uint setup, next; };
struct Count { uint setups, nodes, lost, things, alone; };

struct Job {
    Config cfg;
    const float4 *vertices;
    const Attr *attrs;
    const float4 *edges;
    const RawMat *materials;
    const Light *lamps;
    const ImageInfo *info;
    const float4 *pixels;
    const View *views;
    const Stage *stage;
    uint *heads;
    Node *nodes;
    Setup *setups;
    Count *count;
    float *maps;
    uint *ids;      // eight a pixel, for up to three layers
    float *deep;    // the depth of the first of them in the layer of what is solid
    float *net;
    float4 *pic, *under, *other;
    uint *out;
    float4 *seen;
    float *box;
    float2 *light;
    uint knob[12];  // 0 the first of the views, 1 how many, 2 the layer, 3 the most setups, 4 the most nodes, 5 pass
};
static_assert(sizeof(View) == 96 && sizeof(Stage) == 64 && sizeof(Setup) == 80 && sizeof(Job) == 512);

constant uint GROUND = 1u << 31, NONE = 0xffffffffu, WAYS = 32, LONG = 32, TABLE = 512, LAMPS = 12;
constant uint SOLID = 1, CLEAR = 2, GLOWS = 4;
constant uint AT = 4, SKY = 8, SHUT = 12, OFF = 14, FREE = 16, LIT = 48;
constant uint STEPS = 1u << 16;  // no list is walked further
#ifndef DIRECT
#define DIRECT 512.0
#endif
constant uint MANY = 256;        // a triangle in more tiles than this is in the lists of blocks of 8 by 8 tiles instead
constant float ACROSS[8] = {0.5625f, 0.4375f, 0.8125f, 0.3125f, 0.1875f, 0.0625f, 0.6875f, 0.9375f};
constant float DOWN[8] = {0.3125f, 0.6875f, 0.5625f, 0.1875f, 0.8125f, 0.4375f, 0.9375f, 0.0625f};

#define ADD(p, v) __scoped_atomic_fetch_add(p, v, __ATOMIC_RELAXED, __MEMORY_SCOPE_DEVICE)
#define MOST(p, v) __scoped_atomic_fetch_max(p, v, __ATOMIC_RELAXED, __MEMORY_SCOPE_DEVICE)
#define SWAP(p, v) __scoped_atomic_exchange_n(p, v, __ATOMIC_RELAXED, __MEMORY_SCOPE_DEVICE)

FN const float4 *floats(const Job &j, uint at) { return (const float4 *)((const uint *)j.stage + at); }
FN uint kind_of(const Job &j, uint mat) { return ((const uint *)j.stage + j.stage->kinds)[mat]; }
FN uint across(const View &v) { return (v.w + 7u) / 8u; }
// The lists of a view: first one for each tile, then one for each block of 64 by 64 pixels.
FN uint blocks_of(const View &v) { return across(v) * ((v.h + 7u) / 8u); }

// ---- Views.
FN float3 place(const View &v, float3 p) {
    float3 q = p - v.o.xyz;
    float x = dot(q, v.r.xyz), y = -dot(q, v.u.xyz), z = dot(q, v.f.xyz), cx = v.w * 0.5f, cy = v.h * 0.5f;
    if (v.o.w > 0.0f) return float3(x + cx, y + cy, 1.0f - v.o.w * z);
    float k = 1.0f / z;
    return float3(x * k + cx, y * k + cy, k);
}
FN void ray_of(const View &v, float x, float y, thread float3 &o, thread float3 &d) {
    float3 off = v.r.xyz * ((x - v.w * 0.5f) / dot(v.r.xyz, v.r.xyz)) - v.u.xyz * ((y - v.h * 0.5f) / dot(v.u.xyz, v.u.xyz));
    o = v.o.xyz, d = v.f.xyz;
    if (v.o.w > 0.0f) o += off;
    else d += off;
}
// The depth of the plane through p that faces n: how it grows with x and y, and what it is at (0, 0).
FN float3 plane_of(const View &v, float3 p, float3 n) {
    float k0 = dot(n, p - v.o.xyz), far = v.o.w, nf = dot(n, v.f.xyz);
    float k = far > 0.0f ? nf / far : k0, c = far > 0.0f ? 1.0f - k0 / k : nf / k0;
    float x = dot(n, v.r.xyz) / dot(v.r.xyz, v.r.xyz) / k, y = -dot(n, v.u.xyz) / dot(v.u.xyz, v.u.xyz) / k;
    return float3(x, y, c - x * (v.w * 0.5f) - y * (v.h * 0.5f));
}

// ---- Triangles into tiles of 8 by 8 pixels.
FN void clear_tiles(const Job &j, uint i) {
    if (i < j.knob[6]) j.heads[i] = NONE;
    if (i < j.knob[7]) j.maps[i] = 0.0f;
    if (i == 0u) *j.count = Count{0u, 0u, 0u, 0u, 0u};
}

struct Dot { double x, y, z; };
// Whether some of the square of `wide` pixels from (x, y) on, counted from the first tile of s, may be in s.
FN bool meets(const Setup &s, float x, float y, float wide) {
    bool in = true;
    for (uint i = 0; i < 3; ++i)
        in = in && s.e[i][2] + s.e[i][0] * x + s.e[i][1] * y + max(s.e[i][0], 0.0f) * wide + max(s.e[i][1], 0.0f) * wide >= -1e-6f;
    return in;
}
FN Dot turned(Dot a, Dot b) { return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x}; }
FN double least(double a, double b) { return a < b ? a : b; }
FN double most(double a, double b) { return a > b ? a : b; }
FN double inner(float3 a, float3 b, float3 o) {
    return (double(b.x) - double(o.x)) * double(a.x) + (double(b.y) - double(o.y)) * double(a.y) + (double(b.z) - double(o.z)) * double(a.z);
}

// The depth at the first corner of a pixel; that of a point in it is a little more, in single precision: as `fill` in
// draw.blood has it.
FN float corner(const double *d, uint x, uint y) { return float(d[0] * double(x) + d[1] * double(y) + d[2]); }
FN float within_pixel(const double *d, float at, float x, float y) { return at + (float(d[0]) * x + float(d[1]) * y); }
// Whether the point (x, y), counted from the first tile of s, is inside.
FN bool inside(const Setup &s, float x, float y) {
    float a = s.e[0][0] * x + s.e[0][1] * y + s.e[0][2], b = s.e[1][0] * x + s.e[1][1] * y + s.e[1][2], c = s.e[2][0] * x + s.e[2][1] * y + s.e[2][2];
    return min(a, min(b, c)) >= 0.0f;
}
// The plane of the ground, as `plane` in draw.blood.
struct Plane { double d[3]; };
FN Plane ground_of(const View &v, float z) {
    double k0 = double(z) - double(v.o.z), far = v.o.w, nf = v.f.z, rr = 0.0, uu = 0.0;
    for (uint i = 0; i < 3; ++i) rr += double(v.r[i]) * double(v.r[i]), uu += double(v.u[i]) * double(v.u[i]);
    double k = far > 0.0 ? nf / far : k0, c = far > 0.0 ? 1.0 - k0 / k : nf / k0, x = double(v.r.z) / rr / k, y = -double(v.u.z) / uu / k;
    return {{x, y, c - x * (v.w * 0.5) - y * (v.h * 0.5)}};
}
// Puts what is needed to draw a triangle into the list, and it into the tiles that it may be in. In double precision, as
// the corners may be far outside of the picture: a card has few such sums to do here.
FN void sort_triangle(const Job &j, const View &v, uint view, uint tri) {
    uint kind = kind_of(j, as_type<uint>(j.attrs[tri].n0.w));
    if (!(((v.what & 2u) && kind == SOLID) || ((v.what & 16u) && kind == GLOWS) || ((v.what & 4u) && kind == CLEAR))) return;
    bool one = !(v.what & 32u);  // a point a pixel
    bool flat = v.o.w > 0.0f;
    double cx = v.w * 0.5, cy = v.h * 0.5, deep[3], x0 = 1e9, y0 = 1e9, z0 = 1e9, x1 = -1e9, y1 = -1e9, z1 = -1e9;
    Dot q[3];
    bool part = false;
    for (uint i = 0; i < 3; ++i) {
        float3 p = j.vertices[tri * 3u + i].xyz;
        double x = inner(v.r.xyz, p, v.o.xyz), y = -inner(v.u.xyz, p, v.o.xyz), z = inner(v.f.xyz, p, v.o.xyz);
        q[i] = flat ? Dot{x + cx, y + cy, 1.0} : Dot{x + cx * z, y + cy * z, z};
        deep[i] = flat ? 1.0 - double(v.o.w) * z : 1.0;
        double w = q[i].z;
        z1 = most(z1, w), z0 = least(z0, w);
        if (w > 1e-3) {
            double k = 1.0 / w, px = q[i].x * k, py = q[i].y * k;
            x0 = least(x0, px), x1 = most(x1, px), y0 = least(y0, py), y1 = most(y1, py);
        } else part = true;
    }
    if (part) x0 = y0 = z0 = -1e9, x1 = y1 = 1e9;
    double wide = double(across(v) * 8u), high = double(v.h);
    if (z1 <= 0.0 || z0 > double(v.f.w) || x1 <= 0.0 || y1 <= 0.0 || y0 >= high || x0 >= wide) return;
    // Many of a map are too small to be seen.
    if (one && (__builtin_floor(x1 + 0.5) == __builtin_floor(x0 + 0.5) || __builtin_floor(y1 + 0.5) == __builtin_floor(y0 + 0.5))) return;
    if (!one && flat && deep[0] >= 1.0 && deep[1] >= 1.0 && deep[2] >= 1.0) return;
    Dot l[3] = {turned(q[1], q[2]), turned(q[2], q[0]), turned(q[0], q[1])};
    double all = q[0].x * l[0].x + q[0].y * l[0].y + q[0].z * l[0].z, k = 1.0 / all;
    if (!(k < 1e12 && k > -1e12)) return;
    x0 = most(x0, 0.0), y0 = most(y0, 0.0), x1 = least(x1, wide - 1.0), y1 = least(y1, high - 1.0);
    uint tx0 = uint(x0) / 8u, ty0 = uint(y0) / 8u, tx1 = uint(x1) / 8u, ty1 = uint(y1) / 8u;
    double ox = tx0 * 8u, oy = ty0 * 8u;
    Setup s;
    Dot d = {0.0, 0.0, 0.0};
    for (uint i = 0; i < 3; ++i) {
        double ex = l[i].x * k, ey = l[i].y * k, ez = l[i].z * k;
        d.x += ex * deep[i], d.y += ey * deep[i], d.z += ez * deep[i];
        ez += (__builtin_fabs(ex) + __builtin_fabs(ey)) * 5e-4;
        if (ez + most(ex * wide, 0.0) + most(ey * high, 0.0) < 0.0) return;
        s.e[i][0] = float(ex), s.e[i][1] = float(ey), s.e[i][2] = float(ez + ex * ox + ey * oy);
    }
    s.d[0] = d.x, s.d[1] = d.y, s.d[2] = d.z;
    s.id = tri + 1u, s.kind = kind, s.x = float(ox), s.y = float(oy);
    // What is small in a map is drawn at once.
    if (one && !(v.what & 8u) && (x1 - x0 + 1.0) * (y1 - y0 + 1.0) < DIRECT) {
        uint *map = (uint *)j.maps + v.map[0];
        for (uint y = uint(y0); y <= min(uint(y1), v.h - 1u); ++y)
            for (uint x = uint(x0); x <= min(uint(x1), v.w - 1u); ++x) {
                float z = inside(s, float(x) - s.x + 0.5f, float(y) - s.y + 0.5f) ? within_pixel(s.d, corner(s.d, x, y), 0.5f, 0.5f) : 0.0f;
                if (z > 0.0f) MOST(map + y * v.w + x, as_type<uint>(z));
            }
        return;
    }
    // Those that find no room are counted, so that there is enough the next time.
    uint at = ADD(&j.count->setups, 1u);
    if (at < j.knob[3]) j.setups[at] = s;
    uint *heads = j.heads + v.tiles, wide8 = across(v);
    if ((tx1 - tx0 + 1u) * (ty1 - ty0 + 1u) > MANY) {
        for (uint by = ty0 / 8u; by <= ty1 / 8u; ++by)
            for (uint bx = tx0 / 8u; bx <= tx1 / 8u; ++bx) {
                // With room for rounding: what a tile has may not be missing from its block.
                float x = bx * 64u - s.x, y = by * 64u - s.y;
                bool in = true;
                for (uint i = 0; i < 3; ++i) {
                    float a = s.e[i][0] * x, b = s.e[i][1] * y, c = (max(s.e[i][0], 0.0f) + max(s.e[i][1], 0.0f)) * 64.0f;
                    in = in && s.e[i][2] + a + b + c >= -1e-6f * (1.0f + abs(s.e[i][2]) + abs(a) + abs(b) + c);
                }
                if (!in) continue;
                uint node = ADD(&j.count->nodes, 1u);
                if (node < j.knob[4]) j.nodes[node] = {at, SWAP(heads + blocks_of(v) + by * ((wide8 + 7u) / 8u) + bx, node)};
            }
        return;
    }
    for (uint ty = ty0; ty <= ty1; ++ty)
        for (uint tx = tx0; tx <= tx1; ++tx) {
            if (!meets(s, tx * 8u - s.x, ty * 8u - s.y, 8.0f)) continue;
            uint node = ADD(&j.count->nodes, 1u);
            if (node < j.knob[4]) j.nodes[node] = {at, SWAP(heads + ty * wide8 + tx, node)};
        }
}

// Goes through all that may be in a tile. `f` gets each once.
template <class F> FN void each_in(const Job &j, const View &v, uint tx, uint ty, F f) {
    uint *heads = j.heads + v.tiles, wide = across(v), steps = 0;
    for (uint list = 0; list < 2u; ++list) {
        uint n = heads[list ? ty * wide + tx : blocks_of(v) + ty / 8u * ((wide + 7u) / 8u) + tx / 8u];
        while (n < j.knob[4] && steps++ < STEPS) {
            Node node = j.nodes[n];
            if (node.setup < j.knob[3]) {
                const Setup &s = j.setups[node.setup];
                if (list || meets(s, tx * 8u - s.x, ty * 8u - s.y, 8.0f)) f(s);
            }
            n = node.next;
        }
    }
    if (steps >= STEPS) ADD(&j.count->lost, 1u);
}

// Whether some of the pixel from (x, y) on may be in s.
FN bool touches(const Setup &s, float x, float y) {
    bool in = true;
    for (uint i = 0; i < 3; ++i) in = in && s.e[i][0] * x + s.e[i][1] * y + s.e[i][2] + max(s.e[i][0], 0.0f) + max(s.e[i][1], 0.0f) >= -1e-6f;
    return in;
}
// Of two at the same depth the one with the lower number is seen, and the ground before all.
FN bool nearer(float d, uint id, float d0, uint id0) { return d > d0 || (d == d0 && d > 0.0f && id < id0 && id0 != GROUND); }

// A pixel of the picture: the numbers of what is solid at its eight points, and of the two nearest layers before that of
// what is seen through, the farther first.
FN void draw_pixel(const Job &j, uint2 p) {
    const View &v = j.views[0];
    uint i = p.y * v.w + p.x, all = v.w * v.h;
    float d[8], a[8], b[8];
    uint id[8], ia[8], ib[8];
    Plane g = ground_of(v, j.cfg.params.x);
    float g0 = corner(g.d, p.x, p.y);
    for (uint k = 0; k < 8; ++k) {
        float z = (v.what & 1u) ? within_pixel(g.d, g0, ACROSS[k], DOWN[k]) : 0.0f;
        bool on = z > 0.0f && !(v.o.w > 0.0f && z >= 1.0f);
        d[k] = on ? z : 0.0f, id[k] = on ? GROUND : 0u;
        a[k] = b[k] = 0.0f, ia[k] = ib[k] = 0u;
    }
    bool eye = v.o.w > 0.0f;
    each_in(j, v, p.x / 8u, p.y / 8u, [&](const Setup &s) {
        if (s.kind == CLEAR) return;
        float x = float(p.x) - s.x, y = float(p.y) - s.y;
        if (!touches(s, x, y)) return;
        float at = corner(s.d, p.x, p.y);
        for (uint k = 0; k < 8; ++k) {
            float z = inside(s, x + ACROSS[k], y + DOWN[k]) ? within_pixel(s.d, at, ACROSS[k], DOWN[k]) : 0.0f;
            if (nearer(z, s.id, d[k], id[k]) && !(eye && z >= 1.0f)) d[k] = z, id[k] = s.id;
        }
    });
    j.deep[i] = d[0];
    for (uint k = 0; k < 8; ++k) j.ids[i * 8u + k] = id[k];
    if (!(v.what & 4u)) return;
    each_in(j, v, p.x / 8u, p.y / 8u, [&](const Setup &s) {
        if (s.kind != CLEAR) return;
        float x = float(p.x) - s.x, y = float(p.y) - s.y;
        if (!touches(s, x, y)) return;
        float at = corner(s.d, p.x, p.y);
        for (uint k = 0; k < 8; ++k) {
            float z = inside(s, x + ACROSS[k], y + DOWN[k]) ? within_pixel(s.d, at, ACROSS[k], DOWN[k]) : 0.0f;
            if (z > d[k] && nearer(z, s.id, a[k], ia[k]) && !(eye && z >= 1.0f)) a[k] = z, ia[k] = s.id;
        }
    });
    each_in(j, v, p.x / 8u, p.y / 8u, [&](const Setup &s) {
        if (s.kind != CLEAR) return;
        float x = float(p.x) - s.x, y = float(p.y) - s.y;
        if (!touches(s, x, y)) return;
        float at = corner(s.d, p.x, p.y);
        for (uint k = 0; k < 8; ++k) {
            float z = inside(s, x + ACROSS[k], y + DOWN[k]) ? within_pixel(s.d, at, ACROSS[k], DOWN[k]) : 0.0f;
            if (z > d[k] && z < a[k] * 0.99999f && nearer(z, s.id, b[k], ib[k])) b[k] = z, ib[k] = s.id;
        }
    });
    for (uint k = 0; k < 8; ++k) j.ids[(all + i) * 8u + k] = ib[k], j.ids[(2u * all + i) * 8u + k] = ia[k];
}

// The view that tile t is of, and its place there.
FN uint view_at(const Job &j, uint t, bool small) {
    uint a = j.knob[0], b = a + j.knob[1];
    while (b - a > 1u) {
        uint m = (a + b) / 2u;
        if ((small ? j.views[m].row : j.views[m].tiles) <= t) a = m;
        else b = m;
    }
    return a;
}

// A tile of the maps: a point in the middle of each pixel.
FN void draw_map(const Job &j, uint tile, uint lane) {
    if (tile >= j.knob[6]) return;
    const View &v = j.views[view_at(j, tile, false)];
    uint t = tile - v.tiles, wide = across(v), tx = t % wide, ty = t / wide;
    if (t >= blocks_of(v)) return;
    uint x = tx * 8u + lane % 8u, y = ty * 8u + lane / 8u;
    if (x >= v.w || y >= v.h) return;
    float d = 0.0f;
    uint id = 0u;
    if (v.what & 1u) {
        Plane g = ground_of(v, j.cfg.params.x);
        float z = within_pixel(g.d, corner(g.d, x, y), 0.5f, 0.5f);
        if (z > 0.0f) d = z, id = GROUND;
    }
    each_in(j, v, tx, ty, [&](const Setup &s) {
        float z = inside(s, float(x) - s.x + 0.5f, float(y) - s.y + 0.5f) ? within_pixel(s.d, corner(s.d, x, y), 0.5f, 0.5f) : 0.0f;
        if (nearer(z, s.id, d, id)) d = z, id = s.id;
    });
    if (d <= 0.0f && !(v.what & 8u)) return;  // it is empty from the start
    j.maps[v.map[0] + y * v.w + x] = v.what & 8u ? as_type<float>(id) : max(d, j.maps[v.map[0] + y * v.w + x]);
}

// The smaller copies of the maps: each point the nearest of 16. knob 5: which.
FN void draw_small(const Job &j, uint tile, uint lane) {
    if (tile >= j.knob[6]) return;
    const View &v = j.views[view_at(j, tile, true)];
    uint k = j.knob[5], n = v.w >> (2u * k + 2u), t = tile - v.row, wide = (v.w / 4u + 7u) / 8u;
    if (v.map[k + 1u] == NONE) return;
    uint x = (t % wide) * 8u + lane % 8u, y = (t / wide) * 8u + lane / 8u;
    if (x >= n || y >= n) return;
    const float *from = j.maps + v.map[k] + (y * n * 4u + x) * 4u;
    float d = 0.0f;
    for (uint b = 0; b < 4; ++b)
        for (uint a = 0; a < 4; ++a) d = max(d, from[b * n * 4u + a]);
    j.maps[v.map[k + 1u] + y * n + x] = d;
}

// ---- Light.
struct Point { float3 p, n, ng, d; float t; uint mat, tri; bool front; };

FN Scene scene_of(const Job &j) {
    return {&j.cfg, j.vertices, j.attrs, j.edges, j.materials, j.lamps, nullptr, j.info, j.pixels, {}};
}

// What is at the point (x, y) of v, if it is of `id`: `hit` in draw.blood.
FN Point hit(const Job &j, const View &v, float x, float y, uint id) {
    Point s;
    float3 o, d;
    ray_of(v, x, y, o, d);
    s.d = d = unit(d);
    if (id == 0u || id == GROUND) {
        s.t = id == 0u ? 1e30f : (j.cfg.params.x - o.z) / d.z;
        s.front = d.z < 0.0f;
        s.n = s.ng = float3(0.0f, 0.0f, s.front ? 1.0f : -1.0f);
        s.p = id == 0u ? o : o + d * s.t;
        if (id == GROUND) s.p.z = j.cfg.params.x;
        s.mat = j.cfg.counts.x, s.tri = 0u;
        return s;
    }
    uint tri = id - 1u;
    const float4 *c = j.vertices + tri * 3u;
    float3 p0 = c[0].xyz, e1 = c[1].xyz - p0, e2 = c[2].xyz - p0, sp = o - p0, h = cross(d, e2);
    float k = 1.0f / dot(e1, h), a = dot(sp, h) * k, b = dot(d, cross(sp, e1)) * k;
    if (!(abs(a) + abs(b) < 3.0f)) a = b = 0.33f;  // seen from its edge
    float3 p = p0 + e1 * a + e2 * b;
    // Beyond an edge it faces as on the edge.
    a = saturate(a), b = clamp(b, 0.0f, 1.0f - a);
    float far = dot(p - o, d), fine = far * j.cfg.params.z * 6.0f;
    const Attr &at = j.attrs[tri];
    s.mat = as_type<uint>(at.n0.w), s.tri = tri, s.p = p, s.t = far;
    float w = 1.0f - a - b;
    float3 side = cross(e1, e2);
    float a2 = length(side);
    float3 ng = a2 > 1e-30f ? side / a2 : float3(0.0f, 0.0f, 1.0f), n = unit(at.n0.xyz * w + at.n1.xyz * a + at.n2.xyz * b);
    uint edge = as_type<uint>(at.n1.w);
    if (edge != NONE) {
        float r = j.materials[s.mat].fx.x, much = -1.0f;
        float3 bs = float3(w, a, b), ls = float3(length(e2 - e1), length(e2), length(e1));
        uint many = rims_near(j.edges, edge);
        if (many > 0u) n = rims_bend(j.edges, edge, many, n, p, bs * a2 / max(ls, 1e-30f), fine / max(abs(dot(ng, d)), 1e-30f));
        else for (uint i = 0; i < 3; ++i) {
            float3 nb = j.edges[edge * 3u + i].xyz;
            float dd = bs[i] * a2 / max(ls[i], 1e-30f);
            if (dd < r && dot(nb, nb) > 0.0f) {
                if (much < 0.0f) {
                    float small = min(r, a2 / max(ls.x, max(ls.y, ls.z))) * abs(dot(ng, d));
                    much = saturate(1.5f - fine / max(small, 1e-30f));
                }
                n = mix(n, nb, (0.5f - 0.5f * dd / r) * much);
            }
        }
        n = unit(n);
    }
    s.front = dot(ng, d) < 0.0f;
    s.ng = s.front ? ng : -ng;
    if (dot(n, s.ng) < 0.0f) n = -n;
    float cv = -dot(n, d);
    s.n = cv < 0.02f ? unit(n - d * (0.02f - cv)) : n;
    return s;
}

FN bool within(float x, float y, float row) { return min(x, y) >= 4.5f && max(x, y) <= row - 4.5f; }

// How much of the light from a map gets to p, on a surface that faces ng, or -1 outside of the map: `lit` in draw.blood.
FN float lit(const Job &j, uint map, float3 p, float3 ng, float soft) {
    const View &v = j.views[map];
    float far = v.o.w, z = place(v, p).z;
    if (max(z, far) <= 0.0f) return -1.0f;
    float one = far > 0.0f ? 1.0f : z, e = far > 0.0f ? far : z, size = v.r.w;
    float3 a = place(v, p + ng * (1.5f / (size * one)));
    if (!(max(a.z, far) > 0.0f && within(a.x, a.y, float(v.w)))) return -1.0f;
    float3 s = plane_of(v, p, ng);
    float dark = 0.0f;
    bool had = false;
    for (uint turn = 0; turn < 3; ++turn) {
        uint n = 2u - turn, row = v.w >> (n * 2u);
        bool end = turn == 2u;
        if (v.map[n] == NONE) continue;
        const float *m = j.maps + v.map[n];
        float c = n == 0u ? 1.0f : n == 1u ? 0.25f : 0.0625f, x = a.x * c, y = a.y * c;
        if (!within(x, y, float(row))) continue;
        float k0 = 0.7f / (size * c) * e, sx = clamp(s.x / c, k0 * -40.0f, k0 * 40.0f), sy = clamp(s.y / c, k0 * -40.0f, k0 * 40.0f);
        float k = end ? k0 * 0.5f : k0 + (abs(sx) + abs(sy)) * 0.6f, x0 = floor(x - 3.5f), y0 = floor(y - 3.5f);
        float base = a.z + (x0 - x) * sx + (y0 - y) * sy, wide = soft * size * c * one / e;
        float low = end ? 0.0f : 1.6f, high = had ? 7.5f : 1e9f, floorv = end ? max(a.z, 0.0f) : 0.0f, sum = 0.0f, any = 0.0f;
        uint from = uint(y0) * row + uint(x0);
        for (uint b = 0; b < 8; ++b)
            for (uint i = 0; i < 8; ++i) {
                float d = m[from + b * row + i], over = d - max(base + sx * (i + 0.5f) + sy * (b + 0.5f), floorv);
                any = max(any, over);
                if (!(over > k)) continue;
                float w = over * wide / max(d, one);
                if (w < low || w >= high) continue;
                float h = clamp(w, 1.5f, 7.0f) * 0.5f, per = 1.0f / (h + h);
                sum += saturate(h + 0.5f - abs(x - x0 - i - 0.5f)) * per * (saturate(h + 0.5f - abs(y - y0 - b - 0.5f)) * per);
            }
        dark += sum;
        if (dark >= 0.999f) return 0.0f;
        if (any <= 0.0f) break;
        had = true;
    }
    return had ? min(1.0f - dark, 0.999f) : 1.0f;
}

FN float3 toward(const Light &m, float3 p, thread float &t) {
    if (m.pos.w == 3.0f) {
        t = 1.0f;
        return -m.dir.xyz;
    }
    float3 q = m.pos.xyz - p;
    t = max(length(q), 1e-4f);
    return unit(q);
}

// How much of lamp k gets to p.
FN float free_of(const Job &j, uint k, float3 p, float3 ng) {
    const Light &m = j.lamps[k];
    uint2 of = ((const uint2 *)((const uint *)j.stage + j.stage->of))[k];
    float size = m.pos.w == 3.0f ? sqrt(2.0f * max(1.0f - m.bitangent.w, 0.0f)) * 2.0f
               : m.pos.w == 2.0f ? sqrt(m.dir.w * m.shape.z) : max(m.tangent.w * 2.0f, 0.02f / j.stage->metre), t;
    toward(m, p, t);
    for (uint i = of.x; i < of.x + min(of.y, 6u); ++i) {
        float s = lit(j, i, p, ng, size / t);
        if (s >= 0.0f) return m.pos.w == 2.0f ? s : max(s * 1.2f - 0.2f, 0.0f);
    }
    return 1.0f;
}

FN float smooth_t(float t) { return t * t * (3.0f - 2.0f * t); }

// What lights p, which faces n, from all round.
FN void around(const Job &j, float3 p, float3 n, float3 ng, thread float *a) {
    const float4 *dirs = floats(j, j.stage->dirs);
    const uint2 *of = (const uint2 *)((const uint *)j.stage + j.stage->of) + j.stage->lamps;
    float shut = 0.0f, off = 0.0f;
    float3 e = 0.0f, hid = 0.0f;
    for (uint k = 0; k < WAYS; ++k) {
        float3 w = dirs[k].xyz;
        float c = dot(w, n), free = of[k].y ? 1.0f : 0.0f;
        if (of[k].y && (c > 0.0f || dot(w, ng) > 0.0f)) {
            free = lit(j, of[k].x, p, ng, 0.5f);
            if (free < 0.0f) free = 1.0f, off += 1.0f;
        }
        free = smooth_t(free);
        a[FREE + k] = free;
        if (c > 0.0f) {
            e += dirs[k + WAYS].xyz * (c * free), hid += dirs[k + 2u * WAYS].xyz * (c * (1.0f - free));
            shut += (1.0f - free) * c / 8.0f;
        }
    }
    float s = j.stage->tables > 4u * TABLE ? saturate((0.95f - shut) * 6.0f) : 1.0f;
    e = e * s + hid * (1.0f - 0.5f * shut * shut) + (hid.x + hid.y + hid.z) * 0.12f * (1.0f - s);
    a[SKY] = e.x, a[SKY + 1u] = e.y, a[SKY + 2u] = e.z, a[SKY + 3u] = 0.0f;
    a[SHUT] = shut, a[SHUT + 1u] = 0.0f, a[OFF] = off, a[OFF + 1u] = 0.0f;
}
FN void lamps_at(const Job &j, float3 p, float3 ng, thread float *a) {
    for (uint k = 0; k < min(LAMPS, j.stage->lamps); ++k) a[LIT + k] = free_of(j, k, p, ng);
}

FN uint net_width(const View &v) { return v.w / 4u + 5u; }

// `between`: the same from the four points of the net about the pixel, if they are about in its plane and face its way.
FN bool between(const Job &j, float x, float y, float3 p, float3 n, float3 ng, float d, thread float *a, bool shine) {
    const View &v = j.views[0];
    float fx = floor(x) * 0.25f, fy = floor(y) * 0.25f, w[4], sum = 1e-9f;
    uint i = uint(fx), l = uint(fy), row = net_width(v);
    const float *q[4];
    for (uint k = 0; k < 4; ++k) {
        uint ii = i + k % 2u, jj = l + k / 2u;
        const float *f = q[k] = j.net + (jj * row + ii) * 64u;
        float near = saturate(1.0f - abs(dot(float3(f[AT], f[AT + 1], f[AT + 2]) - p, ng)) / (d * 0.02f));
        float same = saturate(dot(float3(f[0], f[1], f[2]), n) * 4.0f - 3.0f);
        w[k] = ((1.0f - abs(float(ii) - fx)) * (1.0f - abs(float(jj) - fy)) + 1e-3f) * near * same;
        sum += w[k];
    }
    if (sum < 0.02f) return false;
    sum = 1.0f / sum;
    for (uint b = SKY; b < 64u; ++b) {
        if (!shine && b == FREE) b = LIT;
        float all = 0.0f, lo = 1.0f, hi = 0.0f;
        for (uint k = 0; k < 4; ++k)
            if (w[k] > 0.0f) {
                float z = q[k][b];
                all += z * (w[k] * sum), lo = min(lo, z), hi = max(hi, z);
            } else hi = 1e6f;
        a[b] = b >= LIT && hi - lo > 0.12f ? -1.0f : all;
    }
    return true;
}

// With `net` only from there. Whether it could be had.
FN bool near_of(const Job &j, bool net, float x, float y, const thread Point &s, float3 n, thread float *a, bool shine) {
    if (net) return between(j, x, y, s.p, n, s.ng, s.t, a, shine);
    around(j, s.p, n, s.ng, a);
    for (uint k = LAMPS; k < 16u; ++k) a[LIT + k] = 0.0f;
    lamps_at(j, s.p, s.ng, a);
    return true;
}

// A point of the net: how it faces, where it is, and what `around` and the lamps give there.
FN void draw_net(const Job &j, uint2 g) {
    const View &v = j.views[0];
    uint2 most = uint2(net_width(v), v.h / 4u + 5u);
    if (!(g.x | g.y)) j.count->things = j.count->alone = 0u;  // the lists of draw_paint
    if (g.x >= most.x || g.y >= most.y) return;
    float *to = j.net + (g.y * most.x + g.x) * 64u, a[64];
    uint x = min(g.x * 4u, v.w - 1u), y = min(g.y * 4u, v.h - 1u), id = j.ids[((j.knob[2] * v.h + y) * v.w + x) * 8u];
    for (uint k = 0; k < 64; ++k) a[k] = 0.0f;
    if (id) {
        Point s = hit(j, v, x + 0.5f, y + 0.5f, id);
        around(j, s.p, s.n, s.ng, a);
        lamps_at(j, s.p, s.ng, a);
        for (uint k = 0; k < 3; ++k) a[k] = s.n[k], a[AT + k] = s.p[k];
    }
    for (uint k = 0; k < 64; ++k) to[k] = a[k];
}

// ---- What is mirrored.
FN float2 in_table(float3 d) {
    return float2(atan2(d.y, d.x) / PI * 16.0f + 47.5f, clamp(atan2(length(d.xy), d.z) / PI * 16.0f - 0.5f, 0.0f, 14.999f));
}
FN float3 far_of(const Job &j, float2 at, uint k) {
    const float4 *table = floats(j, j.stage->table);
    float3 sum = 0.0f;
    for (uint i = 0; i < 4; ++i) {
        uint a = uint(at.y) + i / 2u, b = uint(at.x) + i % 2u, n = k * TABLE + a * LONG + b % LONG;
        if (n < j.stage->tables) sum += table[n].xyz * ((1.0f - abs(at.y - float(a))) * (1.0f - abs(at.x - float(b))));
    }
    return sum;
}
FN float3 sky_of(const Job &j, float3 d, float2 at, float rough) {
    float l = rough < 0.05f ? 0.0f : min(rough * 4.0f, 2.999f);
    float3 sum = 0.0f;
    for (uint i = 0; i < 2; ++i) {
        uint k = uint(l) + i;
        float w = 1.0f - abs(l - float(k));
        if (w > 0.0f) sum += w * (k ? far_of(j, at, k) : environment(j.cfg.world, d, j.pixels));
    }
    return sum;
}

FN float lamp_at(const Job &j, const thread float *a, uint k, float3 p, float3 ng) {
    float near = k < LAMPS ? a[LIT + k] : 1.0f;
    if (near > 0.9999f || (near >= 0.0f && (near < 1e-5f || j.lamps[k].pos.w == 2.0f))) return near;
    return free_of(j, k, p, ng);
}
FN float overlap(float x, float w) { return max(min(x + w, 1.0f) - max(x - w, -1.0f), 0.0f) / (2.0f * w); }

// What is seen along r of the lamps themselves, by a mirror at p or, without `a`, by the camera.
FN float3 glow_of(const Job &j, const thread float *a, float3 p, float3 ng, float3 r, float rough) {
    float3 l = 0.0f;
    float much = smoothstep(0.45f, 0.25f, rough);
    if (much <= 0.0f) return l;
    for (uint k = 0; k < j.stage->lamps; ++k) {
        const Light &m = j.lamps[k];
        if (!a && m.le.w == 0.0f) continue;
        float dn = dot(r, m.dir.xyz), k2 = m.pos.w == 3.0f && !a && -dn > m.bitangent.w ? 1.0f : 0.0f;
        if (m.pos.w == 2.0f && dn < -1e-3f) {
            float t = dot(m.pos.xyz - p, m.dir.xyz) / dn;
            if (t > 0.0f) {
                float3 q = p + r * t - m.pos.xyz;
                float w = t * max(rough * rough * 2.0f, 0.003f), su = m.dir.w * 0.5f, sv = m.shape.z * 0.5f;
                float u = dot(q, m.tangent.xyz) / su, v = dot(q, m.bitangent.xyz) / sv;
                k2 = overlap(u, w / su) * overlap(v, w / sv) * much;
                if (k2 > 0.0f) k2 *= light_shape(m, float2(min(abs(u), 1.0f), min(abs(v), 1.0f)));
            }
        }
        if (k2 > 0.0f) l += m.le.xyz * (k2 * (a ? lamp_at(j, a, k, p, ng) : 1.0f));
    }
    return l;
}

FN float3 mirror(const Job &j, const thread float *a, float3 p, float3 ng, float3 r, float rough) {
    const float4 *dirs = floats(j, j.stage->dirs);
    float dull = smoothstep(0.3f, 0.6f, rough);
    float3 l = float3(a[SKY], a[SKY + 1], a[SKY + 2]) / PI;
    if (dull < 1.0f) {
        float sum = 0.0f, n = 1e-9f;
        for (uint k = 0; k < WAYS; ++k) {
            float c = dot(r, dirs[k].xyz) - 0.8f;
            if (c > 0.0f) sum += c * c * a[FREE + k], n += c * c;
        }
        float open = smoothstep(0.4f, 0.9f, sum / n) * smoothstep(0.95f, 0.75f, a[SHUT]);
        if (j.cfg.counts.x != NONE) open *= smoothstep(-0.3f * rough - 0.01f, 0.3f * rough + 0.01f, r.z);
        float2 at = in_table(r);
        l = mix(mix(far_of(j, at, 4u), sky_of(j, r, at, rough), open), l, dull);
    }
    return l + glow_of(j, a, p, ng, r, rough);
}

// ---- Shading.
FN float3 direct(const Job &j, const thread Point &s, const thread Mat &m, float3 n, float3 wo, const thread float *a, float3 dull) {
    float3 l = 0.0f;
    float glossy = smoothstep(0.25f, 0.45f, m.rough);
    for (uint k = 0; k < j.stage->lamps; ++k) {
        const Light &lt = j.lamps[k];
        float t, much = lt.color.w, wrap = 0.0f, sharp = 1.0f;
        float3 wi = toward(lt, s.p, t), color = lt.color.xyz;
        if (lt.pos.w == 2.0f) {
            float area = lt.dir.w * lt.shape.z;
            color = lt.le.xyz;
            much = max(-dot(wi, lt.dir.xyz), 0.0f) * area / (t * t + area / PI);
            wrap = min(sqrt(area / (t * t * PI)), 0.5f);
            sharp = glossy;
        } else if (lt.pos.w != 3.0f) {
            much /= 4.0f * PI * t * t;
            if (lt.pos.w == 1.0f) much *= smoothstep(lt.shape.x, lt.shape.y, -dot(wi, lt.dir.xyz));
        }
        float c0 = dot(n, wi), c = c0 < wrap ? max(c0 + wrap, 0.0f) * (c0 + wrap) / (4.0f * wrap) : c0;
        if (much * max3(color) < j.stage->dim || !(c > 0.0f)) continue;
        float3 f = dull * (c / PI);
        if (sharp > 0.0f) f = mix(f, eval_opaque(m, n, wo, wi), sharp);
        float free = lamp_at(j, a, k, s.p, s.ng), hid = saturate((c0 + wrap) / (2.0f * wrap + 0.02f));
        l += f * color * (much * (1.0f - (1.0f - free) * hid));
    }
    return l;
}

FN float3 shade(const Job &j, const thread Point &s, const thread Mat &m, float3 n, float3 wo, const thread float *a) {
    float nv = max(dot(n, wo), a[SHUT] * a[SHUT] * 0.4f + 0.2f), fw = bsdf_pow5(1.0f - nv), r = 1.0f - m.rough;
    float q = min(r * r, exp(-6.4324058358f * nv)) * r + 0.0425f - 0.0275f * m.rough, most = m.f0 + (max3(m.base) - m.f0) * m.metallic;
    float3 shine = mix(float3(m.f0), m.base, m.metallic) * (-1.04f * q + 1.04f - 0.572f * m.rough)
                 + max(1.04f * q + 0.022f * m.rough - 0.04f, 0.0f) * min(most * 50.0f, 1.0f);
    float coat = m.clearcoat * (0.04f + 0.96f * fw);
    float3 dull = m.base * ((1.0f - m.metallic) * (1.0f - coat)) * (1.0f - shine), e = float3(a[SKY], a[SKY + 1], a[SKY + 2]) / PI;
    float3 rv = unit(n * (2.0f * nv) - wo);
    float3 l = dull * e + (e * (m.sheen * 0.25f * fw) + shine * mirror(j, a, s.p, s.ng, rv, m.rough)) * (1.0f - coat);
    if (m.clearcoat > 0.0f) l += mirror(j, a, s.p, s.ng, rv, 0.05f) * coat;
    if (s.front) l += m.emit * (1.0f - coat);
    return l + direct(j, s, m, n, wo, a, dull);
}

// The grooves of brushed metal fade by themselves before they are too fine, and so do the slabs of built.blood.
#ifdef BLEEDNER_LOOKS
#define WIDER(raw) ((raw).pattern.x >= float(SH_FLOORTILES) ? 1.0f : (raw).finish.z > 0.0f ? 1.2f : 2.5f)
#else
#define WIDER(raw) 2.5f
#endif
FN Mat stuff(const Job &j, const thread Point &s, thread float3 &n) {
    Scene sc = scene_of(j);
    float pix = s.t * j.cfg.params.z, wide = pix / max(abs(dot(s.ng, s.d)), 0.1f);
    const RawMat &raw = j.materials[s.mat];
    n = s.n;
    Mat m = material_at(sc, raw, s.p, n, s.tri, s.d, wide * WIDER(raw), pix);
    uint sk = uint(raw.pattern.x);
    float bump = raw.pattern.y, scale = raw.secondary.w, far = bump > 0.0f && sk ? saturate(pix * scale * 4.0f - 0.3f) : 0.0f;
    n = unit(mix(n, s.n, far));
    m.rough += (1.0f - m.rough) * far * 0.3f * bump;
    if (sk == SH_CHECKER) m.base = mix(m.base, mix(raw.color.xyz, raw.secondary.xyz, 0.5f), smoothstep(0.35f, 1.0f, wide * scale));
    if (dot(n, s.ng) < 0.0f) n = s.n;
    return m;
}

// The colour of a pixel below, seen along d. Where a transparent picture has nothing, that of the sky.
FN float3 behind(const Job &j, uint x, uint y, float3 d) {
    const View &v = j.views[0];
    float4 c = j.under[min(y, v.h - 1u) * v.w + min(x, v.w - 1u)];
    return j.stage->flags & 1u ? mix(sky_of(j, d, float2(0.0f), 0.0f), c.xyz, c.w) : c.xyz;
}

FN float3 through(const Job &j, float x, float y, const thread Point &s, thread Mat &m, float3 n, float3 l, const thread float *a) {
    const View &v = j.views[0];
    const RawMat &raw = j.materials[s.mat];
    float3 d = s.d;
    if (m.transmission > 0.0f) {
        float z = j.deep[uint(y) * v.w + uint(x)], deep = v.o.w > 0.0f ? (1.0f - z) / v.o.w : 1.0f / max(z, 1e-6f);
        float2 b = ((const float2 *)((const uint *)j.stage + j.stage->bulk))[s.mat];
        float thick = clamp(deep / dot(v.f.xyz, d) - s.t, 0.0f, abs(b.x) * 2.0f / max(b.y, 1e-30f)), c = dot(n, d);
        float3 q = n * (thick * (1.0f - 1.0f / m.ior) / max(deep, 1e-6f) * 0.5f);
        float px = max(floor(x) - dot(q, v.r.xyz), 0.0f), py = max(floor(y) + dot(q, v.u.xyz), 0.0f);
        px = min(px, float(v.w)), py = min(py, float(v.h));
        float3 g = 0.0f;
        for (uint k = 0; k < 4; ++k) {
            uint ii = uint(px) + k % 2u, jj = uint(py) + k / 2u;
            g += behind(j, ii, jj, d) * ((1.0f - abs(float(ii) - px)) * (1.0f - abs(float(jj) - py)));
        }
        float f = fresnel_dielectric(abs(c), m.ior);
        float3 inside = raw.finish.w > 0.0f ? pow(max(raw.color.xyz, 1e-4f), float3(thick / raw.finish.w)) : m.base;
        g = mix(g * inside, mirror(j, a, s.p, s.ng, unit(d - n * (2.0f * c)), m.rough), f);
        m.base = 0.0f, m.rough = max(m.rough, 0.08f);
        l = mix(l, g + direct(j, s, m, n, -d, a, float3(0.0f)) + m.emit, m.transmission * (1.0f - m.metallic));
    }
    return mix(behind(j, uint(x), uint(y), d), l, saturate(raw.color.w));
}

// The colour of `id` at a point of v: `look` in draw.blood. With `probe`, what is dull there and how much stands about it.
// `net`: what lights it comes from the net, or if that has nothing for this point, `missed` is set.
FN float3 look(const Job &j, const View &v, bool net, float x, float y, uint id, bool over, thread float *probe, thread bool &missed) {
    constant World &w = j.cfg.world;
    Point s = hit(j, v, x, y, id);
    float3 l, o = s.p;
    if (id == 0u) {
        l = sky_of(j, s.d, float2(0.0f), 0.0f);
        if (probe) probe[7] = 1.0f;
        else l += glow_of(j, nullptr, o, o, s.d, 0.0f);
    } else {
        o -= s.d * s.t;
        float3 n;
        Mat m = stuff(j, s, n);
        float a[64];
#ifdef BLEEDNER_LOOKS
        // leaning() in draw.blood: for a deep relief a way nearer to that of the surface.
        const uint sk = uint(j.materials[s.mat].pattern.x);
        const float lean = dot(n, s.n);
        const bool deep = sk == SH_CRACKS || (sk >= SH_COBBLES && sk <= SH_BARK);
        const float3 way = deep && lean <= 0.94f ? unit(s.n + n*(0.4f*max(lean, 0.0f))) : n;
#else
        const float3 way = n;
#endif
        if (!near_of(j, net, x, y, s, way, a, m.rough < 0.6f || m.clearcoat + m.transmission > 0.0f)) {
            missed = true;
            return 0.0f;
        }
        if (probe) {
            m.clearcoat = 0.0f, m.f0 = 0.0f, m.emit = 0.0f;
            for (uint k = 0; k < 3; ++k) probe[8u + k] = m.base[k] * (a[SHUT] * (1.0f - m.metallic));
            probe[7] = a[OFF] > 4.0f ? 0.0f : 1.0f;
        }
        // Dirt, where little of the sky gets.
        float k = saturate(j.materials[s.mat].fx.z * a[SHUT]);
        m.base *= 1.0f - float3(0.7f, 0.74f, 0.8f) * k;
        m.rough += (1.0f - m.rough) * k;
        l = shade(j, s, m, n, -s.d, a);
        if (over) l = through(j, x, y, s, m, n, l, a);
        if (w.hdri.w > 0.0f && id == GROUND) {
            float3 p = s.p - float3(w.hdri.y, w.hdri.z, w.hdri.w);
            float r = length(p.xy) / w.hdri.w, far = smoothstep(2.5f, 12.0f, r);
            float3 glow = all(w.room.xyz == 0.0f) ? mix(float3(0.55f), w.horizon.xyz, far) : sky(w, unit(float3(p.x, p.y, 0.0f)));
            l = mix(l, glow * w.top.w, smoothstep(0.5f, 3.25f, r));
        }
    }
    if (w.bottom.w > 0.0f && !probe) {
        float3 haze = w.horizon.w > 0.0f || (j.stage->flags & 2u) ? sky(w, unit(float3(s.d.x, s.d.y, max(s.d.z, 0.03f)))) : w.fog.xyz * w.top.w;
        l = mix(haze, l, exp(-min(murk(w.bottom.w, w.fog.w, o, s.d, s.t), 80.0f)));
    }
    return l;
}

// What is seen of the triangles in the sides of a box or, every 16th pixel, in the picture: where it is and how far off.
FN void note(const Job &j, uint i) {
    if (i >= j.knob[6]) return;
    bool pic = j.knob[1] == 0u;
    const View &v = j.views[pic ? 0u : j.knob[0] + i / 256u];
    uint n = max(v.w / 16u, 1u), x = pic ? i % n * 16u + 8u : i % 16u, y = pic ? i / n * 16u + 8u : i % 256u / 16u;
    x = min(x, v.w - 1u), y = min(y, v.h - 1u);
    uint id = pic ? j.ids[(y * v.w + x) * 8u] : as_type<uint>(j.maps[v.map[0] + y * v.w + x]);
    Point s = hit(j, v, x + 0.5f, y + 0.5f, id);
    j.seen[i] = float4(s.p, s.t < 1e29f && length(s.p - j.stage->mid.xyz) < j.stage->ball * 1.05f ? s.t : 1e30f);
}

// What stands about the camera along way i of the table: `spot` in draw.blood.
FN void draw_box(const Job &j, uint i) {
    if (i >= TABLE) return;
    float row[12];
    for (uint k = 0; k < 12; ++k) row[k] = 0.0f;
    float3 w = floats(j, j.stage->dirs)[i + 3u * WAYS].xyz;
    for (uint k = 0; k < 6; ++k) {
        const View &v = j.views[j.knob[7] + k];
        float3 p = place(v, v.o.xyz + w);
        if (!(p.z > 0.0f && max(abs(p.x - 8.0f), abs(p.y - 8.0f)) < 8.0f)) continue;
        uint id = as_type<uint>(j.maps[v.map[0] + uint(p.y) * 16u + uint(p.x)]);
        bool missed;
        float3 l = look(j, v, false, p.x, p.y, id, false, row, missed);
        for (uint c = 0; c < 3; ++c) row[c] = l[c];
        break;
    }
    for (uint k = 0; k < 12; ++k) j.box[i * 12u + k] = row[k];
}

// Whether two things in a pixel are parts of one smooth surface.
FN bool alike(const Job &j, uint a, uint b) {
    if (min(a, b) == 0u || max(a, b) >= GROUND) return a == b;
    const Attr &p = j.attrs[a - 1u], &q = j.attrs[b - 1u];
    uint m = as_type<uint>(p.n0.w);
    return m == as_type<uint>(q.n0.w) && dot(p.n0.xyz, q.n0.xyz) > 0.96f && uint(j.materials[m].pattern.x) != SH_WINDOWS;
}

// A pixel of the picture: each thing in it once, in the middle of the points that it has. Few pixels have more than one, and
// few things are not in the net, but all lanes of a group would wait for those. So here each pixel paints its first thing,
// and the others go into lists, where they lie side by side: `other` has the things, `out` the numbers of those that are not
// in the net. Neither is used for anything else before the picture is done. knob 2 is the layer, 7 how many pixels there are.
struct Thing {
    uint pixel;  // with DONE its colour is there, and in bits 28 to 30 how many points it has, less one
    union {
        struct { uint id, points; };
        float l[3];
    };
};
constant uint DONE = 1u << 31, WHERE = (1u << 28) - 1u, NOTHING = NONE;
static_assert(sizeof(Thing) == 16);

FN float3 part(float3 c) { return all(isfinite(c)) ? c : float3(0.0f); }
FN uint done(uint pixel, uint points) { return pixel | DONE | (uint(__builtin_popcount(points)) - 1u) << 28; }
// The colour of the thing `id` that has these points of a pixel.
FN float3 thing(const Job &j, bool net, uint pixel, uint id, uint points, bool over, thread bool &missed) {
    const View &v = j.views[0];
    float sx = 0.0f, sy = 0.0f, n = 0.0f;
    for (uint q = 0; q < 8; ++q)
        if (points >> q & 1u) sx += ACROSS[q], sy += DOWN[q], n += 1.0f;
    if (points == 255u) sx = sy = 4.0f;
    return part(look(j, v, net, float(pixel % v.w) + sx / n, float(pixel / v.w) + sy / n, id, over, nullptr, missed));
}
FN void draw_paint(const Job &j, uint2 p) {
    const View &v = j.views[0];
    uint i = p.y * v.w + p.x, layer = j.knob[2];
    const uint *at = j.ids + (layer * v.w * v.h + i) * 8u;
    bool over = layer > 0u, clear = j.stage->flags & 1u;
    float4 below = over ? j.under[i] : float4(0.0f, 0.0f, 0.0f, 0.0f);
    uint id[8], left = 255u, any = 0u, many = 0u, points[8] = {0u};
    bool same = true;
    for (uint k = 0; k < 8; ++k) id[k] = at[k], same = same && id[k] == id[0], any |= id[k];
    if (over && !any) {
        j.pic[i] = below;
        return;
    }
    same = same && alike(j, id[0], id[0]);
    float cover = 0.0f;
    for (uint k = 0; k < 8 && left; ++k) {
        if (!(left >> k & 1u)) continue;
        uint mine = same ? 255u : 0u;
        for (uint q = k; q < 8 && !same; ++q)
            if ((left >> q & 1u) && (q == k || alike(j, id[q], id[k]))) mine |= 1u << q;
        left &= ~mine;
        if (id[k]) cover += __builtin_popcount(mine) * 0.125f;
        if (over || id[k] || !clear) id[many] = id[k], points[many++] = mine;
    }
    float3 l = 0.0f;
    bool missed = false;
    if (many && over && !id[0]) l = part(below.xyz);
    else if (many) l = thing(j, true, i, id[0], points[0], over, missed);
    l = l * (__builtin_popcount(points[0]) * 0.125f);
    uint first = missed ? 0u : 1u;
    if (many > first) {
        Thing *list = (Thing *)j.other;
        uint n = many - first, to = ADD(&j.count->things, n);
        if (to + n <= j.knob[7]) {
            for (uint k = 0; k < n; ++k) {
                Thing t;
                t.pixel = i, t.id = id[first + k], t.points = points[first + k];
                if (over && !t.id) {
                    float3 c = part(below.xyz);
                    t.pixel = done(i, t.points);
                    for (uint q = 0; q < 3; ++q) t.l[q] = c[q];
                }
                list[to + k] = t;
            }
            j.pic[i] = float4(missed ? float3(0.0f) : l, clear ? max(below.w, cover) : 1.0f);
            return;
        }
        // No room: what is left of it stays empty, and the pixel is for draw_whole.
        for (uint k = to; k < min(to + n, j.knob[7]); ++k) list[k].pixel = NOTHING;
        j.pic[i] = float4(0.0f, 0.0f, 0.0f, -1.0f);
        return;
    }
    if (clear && !over) l = l / max(cover, 0.125f);
    j.pic[i] = float4(l, clear ? max(below.w, cover) : 1.0f);
}
// A pixel that found no room in the list: all its things in turn.
FN void draw_whole(const Job &j, uint2 p) {
    const View &v = j.views[0];
    uint i = p.y * v.w + p.x, layer = j.knob[2];
    if (j.count->things <= j.knob[7] || j.pic[i].w >= 0.0f) return;
    const uint *at = j.ids + (layer * v.w * v.h + i) * 8u;
    bool over = layer > 0u, clear = j.stage->flags & 1u;
    float4 below = over ? j.under[i] : float4(0.0f, 0.0f, 0.0f, 0.0f);
    uint id[8], left = 255u, any = 0u;
    bool same = true;
    for (uint k = 0; k < 8; ++k) id[k] = at[k], same = same && id[k] == id[0], any |= id[k];
    if (over && !any) {
        j.pic[i] = below;
        return;
    }
    bool whole = same && alike(j, id[0], id[0]);
    float3 l = 0.0f;
    float cover = 0.0f;
    for (uint k = 0; k < 8 && left; ++k) {
        if (!(left >> k & 1u)) continue;
        float sx = 0.0f, sy = 0.0f, n = 0.0f;
        for (uint q = k; q < 8; ++q)
            if ((left >> q & 1u) && (q == k || whole || alike(j, id[q], id[k]))) left &= ~(1u << q), sx += ACROSS[q], sy += DOWN[q], n += 1.0f;
        if (whole) sx = sy = 4.0f;
        float3 c = 0.0f;
        if (over && id[k] == 0u) c = below.xyz;
        else if (over || id[k] || !clear) {
            bool missed = false;
            c = look(j, v, true, p.x + sx / n, p.y + sy / n, id[k], over, nullptr, missed);
            if (missed) c = look(j, v, false, p.x + sx / n, p.y + sy / n, id[k], over, nullptr, missed);
        }
        if (all(isfinite(c))) l += c * (n * 0.125f);
        if (id[k]) cover += n * 0.125f;
    }
    if (clear && !over) l = l / max(cover, 0.125f);
    j.pic[i] = float4(l, clear ? max(below.w, cover) : 1.0f);
}
// The things in the list; then those that are not in the net.
FN void draw_things(const Job &j, uint i) {
    if (i >= min(j.count->things, j.knob[7])) return;
    Thing &t = ((Thing *)j.other)[i];
    if (t.pixel & DONE) return;  // or NOTHING
    bool missed = false;
    float3 c = thing(j, true, t.pixel, t.id, t.points, j.knob[2] > 0u, missed);
    if (missed) {
        j.out[ADD(&j.count->alone, 1u)] = i;
        return;
    }
    t.pixel = done(t.pixel, t.points);
    for (uint q = 0; q < 3; ++q) t.l[q] = c[q];
}
FN void draw_alone(const Job &j, uint i) {
    if (i >= min(j.count->alone, j.knob[7])) return;
    Thing &t = ((Thing *)j.other)[j.out[i]];
    bool missed = false;
    float3 c = thing(j, false, t.pixel, t.id, t.points, j.knob[2] > 0u, missed);
    t.pixel = done(t.pixel, t.points);
    for (uint q = 0; q < 3; ++q) t.l[q] = c[q];
}
// Adds those of a pixel, which lie one after the other, to its first, in their order.
FN void draw_join(const Job &j, uint i) {
    uint n = min(j.count->things, j.knob[7]);
    const Thing *list = (const Thing *)j.other;
    if (i >= n || list[i].pixel == NOTHING || (i && ((list[i - 1u].pixel ^ list[i].pixel) & WHERE) == 0u)) return;
    uint pixel = list[i].pixel & WHERE;
    float3 l = j.pic[pixel].xyz;
    float cover = j.pic[pixel].w;
    for (uint k = i; k < n && (list[k].pixel & WHERE) == pixel; ++k)
        l += float3(list[k].l[0], list[k].l[1], list[k].l[2]) * (float((list[k].pixel >> 28 & 7u) + 1u) * 0.125f);
    if ((j.stage->flags & 1u) && !j.knob[2]) l = l / max(cover, 0.125f);
    j.pic[pixel] = float4(l, cover);
}

// The picture so far becomes what the next layer lies over, and in the end how much of a pixel is covered is counted in
// eighths, for finish_image.
FN void draw_keep(const Job &j, uint i) {
    if (i < j.knob[6]) j.under[i] = j.pic[i];
}
FN void draw_count(const Job &j, uint i) {
    if (i < j.knob[6]) j.pic[i].w = floor(j.pic[i].w * 8.0f + 0.5f);
}
// The light of a group of 64 pixels, for the exposure.
FN void draw_meter(const Job &j, uint i) {
    uint n = j.cfg.frame.x * j.cfg.frame.y;
    float2 sum = 0.0f;
    for (uint k = i * 64u; k < min(i * 64u + 64u, n); ++k) {
        float v = lum(j.pic[k].xyz);
        if (!(j.stage->flags & 1u) || v > 0.0f) sum += float2(min(v, 4.0f), 1.0f);
    }
    if (i * 64u < n) j.light[i] = sum;
}
// Bloom, as bloom_start and bloom_pass of Finish.metal do it. What is blurred is kept in half precision: these passes wait
// for memory, not for sums.
struct Half { _Float16 x, y, z, w; };
FN Half half_of(float3 v) { return {(_Float16)min(v.x, 65000.0f), (_Float16)min(v.y, 65000.0f), (_Float16)min(v.z, 65000.0f), (_Float16)0.0f}; }
FN void draw_bright(const Job &j, uint2 p) {
    uint i = p.y * j.cfg.frame.x + p.x;
    float3 c = j.pic[i].xyz;
    float peak = max3(c), much = as_type<float>(j.knob[10]);
    float3 b = c * (max(peak - 1.0f / as_type<float>(j.knob[8]), 0.0f) / max(peak, 1e-9f));
    ((Half *)j.under)[i] = half_of(b);
    j.pic[i] = float4(c - saturate(much) * b, 1.0f);
}
FN void draw_blur(const Job &j, uint2 p) {
    uint pass = j.knob[5], level = pass / 4u, radius = max(j.cfg.frame.y / 360u, 1u) << (level * 2u), i = p.y * j.cfg.frame.x + p.x;
    bool down = pass & 1u;
    const Half *from = (const Half *)(down ? j.other : j.under);
    uint pos = down ? p.y : p.x, length = down ? j.cfg.frame.y : j.cfg.frame.x, stride = down ? j.cfg.frame.x : 1u;
    uint start = min(pos, radius), count = start + 1u + min(length - 1u - pos, radius);
    const Half *at = from + (i - start * stride);
    float3 sum = 0.0f;
    for (uint k = 0; k < count; ++k, at += stride) sum += float3(float(at->x), float(at->y), float(at->z));
    sum /= float(count);
    ((Half *)(down ? j.under : j.other))[i] = half_of(sum);
    if ((pass & 3u) == 3u) j.pic[i] += float4(sum * ((level == 0u ? 0.55f : level == 1u ? 0.3f : 0.15f) * saturate(as_type<float>(j.knob[10]))), 0.0f);
}
// Three bytes a pixel, or four of a transparent picture.
FN void draw_finish(const Job &j, uint2 p) {
    uchar4 c;
    uint i = p.y * j.cfg.frame.x + p.x;
    finish_image(j.cfg, float4(as_type<float>(j.knob[8]), as_type<float>(j.knob[9]), as_type<float>(j.knob[10]), as_type<float>(j.knob[11])), j.pic, nullptr, &c - i, p);
    uint each = j.cfg.options.w ? 4u : 3u;
    uchar *out = (uchar *)j.out + i * each;
    out[0] = c.x, out[1] = c.y, out[2] = c.z;
    if (each == 4u) out[3] = c.w;
}
}
#undef noinline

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
#else  // the stand-in of the tests
#define LANE lane_
#define GROUP group_
#define ENTRY(name) static void name(const Job &j, uint lane_, uint2 group_)
#endif

#define PLACE uint lane = LANE; uint2 group = GROUP;
#define PIXEL(call) { PLACE uint2 p = group * 8u + uint2(lane & 7u, lane >> 3); if (p.x < j.cfg.frame.x && p.y < j.cfg.frame.y) call; }
#define LIST(call) { PLACE uint i = group.x * 64u + lane; call; }
ENTRY(draw_1_clear) LIST(clear_tiles(j, i))
ENTRY(draw_2_sort) { PLACE uint tri = group.x * 64u + lane, v = j.knob[0] + group.y; if (tri < j.cfg.counts.w) sort_triangle(j, j.views[v], v, tri); }
ENTRY(draw_3_pixels) PIXEL(draw_pixel(j, p))
ENTRY(draw_4_maps) { PLACE draw_map(j, group.x, lane); }
ENTRY(draw_5_small) { PLACE draw_small(j, group.x, lane); }
ENTRY(draw_6_note) LIST(note(j, i))
ENTRY(draw_7_box) LIST(draw_box(j, i))
ENTRY(draw_8_net) { PLACE draw_net(j, group * 8u + uint2(lane & 7u, lane >> 3)); }
ENTRY(draw_9_paint) PIXEL(draw_paint(j, p))
ENTRY(draw_things_) LIST(draw_things(j, i))
ENTRY(draw_alone_) LIST(draw_alone(j, i))
ENTRY(draw_join_) LIST(draw_join(j, i))
ENTRY(draw_whole_) PIXEL(draw_whole(j, p))
ENTRY(draw_keep_) LIST(draw_keep(j, i))
ENTRY(draw_count_) LIST(draw_count(j, i))
ENTRY(draw_meter_) LIST(draw_meter(j, i))
ENTRY(draw_bright_) PIXEL(draw_bright(j, p))
ENTRY(draw_blur_) PIXEL(draw_blur(j, p))
ENTRY(draw_finish_) PIXEL(draw_finish(j, p))

#if defined(__CUDA__) || defined(__HIP__)
#pragma clang force_cuda_host_device end
#endif
