// The path tracer in pieces (BLEEDNER_STREAM, with or without BLEEDNER_RAYS), for cards where lanes wait for each other in fur and rooms: all rays of a round are walked
// by a kernel that does nothing else, then all surfaces they met are shaded, then the ways to the lights are walked.
// Between the pieces a path is in memory, and lists say which pixels go on. What is computed for a pixel, and in which
// order, is what trace_path() does: a pixel has one path at a time, and its samples follow each other.
//
// Job, where it is not as for bleedner_trace: a the paths and what glass left for later, b counters and lists, c what the
// rays met, d the ways to lights; size: the pixels of this part, from row batch.w; batch.x lights a surface asks at
// most, batch.y samples; knobs: the round among those launched together, and which of the two lists it reads.
#pragma once

// From surface() in Intersect.metal and strand_hit() in fur.h, which are left as they are: what follows the walk.
// Where the ray met a triangle, and where the ground.
template <class Found>
inline void triangle_met(const thread Scene &sc, float3 o, float3 d, const thread Found &h, thread Hit &s) {
    uint tri = h.primitive_id;
    const device Attr &at = sc.attrs[tri];
    float2 uv = h.triangle_barycentric_coord;
    float3 bary = float3(1.0f-uv.x-uv.y, uv);
    float3 ng = geometric_normal(sc, tri);
    float3 n = unit(at.n0.xyz*bary.x + at.n1.xyz*bary.y + at.n2.xyz*bary.z);
    s.mat = as_type<uint>(at.n0.w);
    s.tri = tri;
    uint edge = as_type<uint>(at.n1.w);
    if (edge != 0xffffffffu) {
        float radius = sc.materials[s.mat].fx.x;
        const device float4 *v = sc.vertices + 3u * tri;
        float3 e1 = v[1].xyz - v[0].xyz, e2 = v[2].xyz - v[0].xyz;
        float3 sides = float3(length(e2-e1), length(e2), length(e1));
        float3 dist = bary * length(cross(e1,e2)) / max(sides, 1e-30f);
        uint many = rims_near(sc.edges, edge);
        if (many > 0u) n = rims_bend(sc.edges, edge, many, n, v[0].xyz + e1*uv.x + e2*uv.y, dist, 0.0f);
        else for (uint k = 0; k < 3; ++k) {
            float3 nb = sc.edges[3u*edge+k].xyz;
            if (dist[k] < radius && dot(nb,nb) > 0.0f)
                n = mix(n, nb, 0.5f - 0.5f * dist[k] / radius);
        }
        n = unit(n);
    }
    s.t = h.distance;
    s.p = o + d * s.t;
    s.front = dot(ng,d) < 0.0f;
    s.ng = s.front ? ng : -ng;
    if (dot(n,s.ng) < 0.0f) n = -n;
    float cv = -dot(n,d);
    s.n = cv < 0.02f ? unit(n - d*(0.02f-cv)) : n;
}
inline void floor_met(const thread Scene &sc, float3 o, float3 d, float floorT, thread Hit &s) {
    s.p = o + d * floorT;
    s.t = floorT;
    s.front = d.z < 0.0f;
    s.n = s.ng = float3(0,0,s.front ? 1 : -1);
    s.mat = sc.cfg->counts.x;
}
// How far to look for triangles; floorT: how far off the ground is, or maxT.
inline float surface_reach(const thread Scene &sc, float3 o, float3 d, float maxT, float minT, thread float &floorT) {
    floorT = floor_distance(*sc.cfg, o, d, maxT);
    if (floorT < minT) floorT = maxT;
    // Ties go to the ground, as on the CPU: a part standing on it (water in a basin, a glass) is in
    // contact. Its underside then lies in the ground's plane but for the rounding of floats.
    float reach = floorT;
    if (floorT < maxT)
        reach -= 2e-6f*floorT + 2.5e-7f*(abs(o.z) + abs(sc.cfg->params.x)) / abs(d.z);
    return reach;
}

#ifdef BLEEDNER_FUR
// Where the ray met piece `found`.
inline void strand_met(const thread Scene &sc, uint found, float3 at, float3 d, thread Hit &s) {
    const device float4 *pieces = sc.geometry.pieces;
    uint4 look = sc.geometry.looks[found];
    s.strand = true;
#ifdef BLEEDNER_AIR
    s.flake = false;
#endif
    s.front = false;
    s.tri = found;
    s.mat = (look.x >> 24) | (look.y >> 24) << 8 | (look.z >> 30) << 16;
    s.along = at.x;
    s.off = at.y;
    s.t = at.z;
    s.p = pieces[2u * found].xyz + pieces[2u * found + 1u].xyz * at.x;
    s.ng = unit(mix(strand_way(look.x), strand_way(look.y), at.x));
    s.n = unit(s.ng * dot(s.ng, d) - d);
}

#endif

struct Flow {      // what every round needs
    float4 L, beta;  // w: blur, travel
    uint4 what;    // bits, bounce and strands, first way to a light, pdf
    uint4 rng;     // state, next, sample and dim
};
struct Cold {      // what is needed up to the first surface that is no mirror, in glass, and at the end of a sample
    float4 tint, extinction, albedo, normal;  // w: hits, along, far
};
static_assert(sizeof(Flow) == 64 && sizeof(Cold) == 64);
// These lie in the order of the lists, so that lanes side by side read side by side.
struct Way { float4 o, d; };                                 // w: seg, pixel; of a way to a light: how far
struct Met { uint what; float t, u, v; };                    // the top two bits: a triangle or a strand
enum : uint { FLOW_GUIDE = 1u, FLOW_OPAQUE = 2u, FLOW_MISSED = 4u, FLOW_FUR = 8u, FLOW_ENDED = 16u, FLOW_GLASS = 32u, FLOW_CAP = 64u, FLOW_COUNTERS = 256u, FLOW_ROUNDS = 64u };

// Room for n (below 8) things of each lane in a list whose length is `count`: where those of this lane begin. One
// atomic for all that take together, so that neighbours stay neighbours. Every lane of the group has to come here.
#if defined(__AMDGCN__)
FN ulong wave_bits(bool on) { return __builtin_amdgcn_ballot_w64(on); }
FN uint wave_before(ulong bits) { return __builtin_amdgcn_mbcnt_hi(uint(bits >> 32), __builtin_amdgcn_mbcnt_lo(uint(bits), 0u)); }
FN uint take(device uint *count, uint n) {
    // In waves of 32 or 64 lanes, whichever this kind of card has.
    ulong a = wave_bits(n & 1u), b = wave_bits(n & 2u), c = wave_bits(n & 4u);
    uint all = __builtin_popcountll(a) + 2u * __builtin_popcountll(b) + 4u * __builtin_popcountll(c), at = 0u;
    if (wave_before(wave_bits(true)) == 0u && all > 0u) at = __atomic_fetch_add(count, all, __ATOMIC_RELAXED);
    return __builtin_amdgcn_readfirstlane(at) + wave_before(a) + 2u * wave_before(b) + 4u * wave_before(c);
}
#elif defined(__NVPTX__) && !defined(BLEEDNER_OPTIX)
__attribute__((shared, loader_uninitialized)) static uint taken_[65];
FN uint take(device uint *count, uint n) {
    // By way of the group's memory, as PTX for old cards has no word for what the others of a warp hold.
    uint lane = LANE, before = 0u, all = 0u;
    taken_[lane] = n;
    __nvvm_bar_sync(0);
    for (uint i = 0; i < 64u; ++i) {
        uint m = taken_[i];
        if (i < lane) before += m;
        all += m;
    }
    if (lane == 0u) taken_[64] = all > 0u ? __scoped_atomic_fetch_add(count, all, __ATOMIC_RELAXED, __MEMORY_SCOPE_DEVICE) : 0u;
    __nvvm_bar_sync(0);
    uint at = taken_[64];
    __nvvm_bar_sync(0);  // before the next one writes there
    return at + before;
}
#else
FN uint take(device uint *count, uint n) { return n ? __atomic_fetch_add(count, n, __ATOMIC_RELAXED) : 0u; }
#endif

#ifdef BLEEDNER_SPLIT
// For the second pass over a picture (../gpu/uneven.h): then each place has not a pixel but a portion of samples, and takes the next one
// when that is done. This lies behind the counters, which have no more than FLOW_ROUNDS + 1 each in use.
struct Deal { const uint *tiles, *within; Output *sums; uint first, total, some; };
enum : uint { FLOW_DEAL = 200u, FLOW_NEXT = 240u };
#endif
struct Stream {
#ifdef BLEEDNER_SPLIT
    uint4 *where;             // of each place the pixel, the first sample and the number of the portion
    const Deal *deal;         // `total` is 0 in the first pass
#endif
    device Flow *flows;
    device Cold *cold;
    device Branch *later;     // three a pixel
    device uint *near, *dark; // how many of each there are in a round
    device Way *list, *next;
    device Met *met;
    device Way *ways;
    device float4 *light, *before;  // that of the ways of this round, and of the last; w how many lights it stands for
    uint pixels;
    FN Stream(const thread Job &j) {
        pixels = j.size.x * j.size.y;
        uint most = pixels * j.batch.x;
        bool odd = j.knobs.y != 0u;
#ifdef BLEEDNER_SPLIT
        where = (uint4 *)j.a, deal = (const Deal *)((uint *)j.b + FLOW_DEAL);
        flows = (Flow *)(where + pixels);
#else
        flows = (Flow *)j.a;
#endif
        cold = (Cold *)(flows + pixels), later = (Branch *)(cold + pixels);
        near = (uint *)j.b, dark = near + FLOW_COUNTERS / 2u;
        device Way *lists = (Way *)(near + FLOW_COUNTERS);
        list = lists + (odd ? pixels : 0u), next = lists + (odd ? 0u : pixels);
        met = (Met *)j.c;
        ways = (Way *)j.d;
        device float4 *lights = (float4 *)(ways + most);
        light = lights + (odd ? most : 0u), before = lights + (odd ? 0u : most);
    }
};
FN uint stream_id(const thread Job &j, uint slot) { return j.batch.w * j.cfg.frame.x + slot; }

// `all`: also what is not needed every round.
FN void flow_save(const thread Stream &m, uint slot, const thread Path &p, const thread Rng &rng, uint s, uint hits, float along, uint more, uint first, uint ways, bool all) {
    uint bits = (p.guide ? FLOW_GUIDE : 0u) | (p.opaque ? FLOW_OPAQUE : 0u) | (p.missed ? FLOW_MISSED : 0u) | more | p.passes << 8 | p.splits << 16 | p.queued << 20 | ways << 24;
    if (any(p.extinction != 0.0f) || p.glass != 0) bits |= FLOW_GLASS;
    uint bounce = p.bounce;
    float far = 0.0f;
#ifdef BLEEDNER_FUR
    if (p.fur) bits |= FLOW_FUR;
    bounce |= p.more << 16;
#endif
#ifdef BLEEDNER_AIR
    far = p.far;
#endif
    device Flow &f = m.flows[slot];
    f.L = float4(p.L, p.blur), f.beta = float4(p.beta, p.travel);
    f.what = uint4(bits, bounce, first, as_type<uint>(p.pdf));
#ifdef BLEEDNER_BETTER
    // The dimension is 24 for good after the camera; in its place the region, 13 bits and all ones for none.
    f.rng = uint4(uint(rng.state), uint(rng.state >> 32), s, p.cell);
#else
    f.rng = uint4(uint(rng.state), uint(rng.state >> 32), rng.next, s << 5 | rng.dim);
#endif
    if (!all) return;
    device Cold &c = m.cold[slot];
    c.tint = float4(p.tint, as_type<float>(hits)), c.extinction = float4(p.extinction, along);
    c.albedo = float4(p.albedo, far), c.normal = float4(p.normal, as_type<float>(p.glass));
}
FN Way flow_way(const thread Path &p, uint slot) { return {float4(p.o, p.seg), float4(p.d, as_type<float>(slot))}; }

#ifdef BLEEDNER_SPLIT
// Begins portion k of those at hand in a place, with a sum of its own as trace_pixels() has it. Gives its first sample.
FN uint portion_start(const Job &j, const Stream &m, uint slot, uint k, Path &path, Rng &rng) {
    const Deal &deal = *m.deal;
    uint3 of = portion_in(j.cfg, deal.tiles, deal.within, deal.some, deal.first + k);
    uint id = of.y * j.cfg.frame.x + of.x;
    m.where[slot] = uint4(id, of.z, k, 0u);
    deal.sums[k] = {};
    rng.init(j.cfg.options.xy, id, 0u, 0u);
    rng.state += (ulong(hash32(of.z)) << 32) | hash32(~of.z);
    rng.start(of.z);
    camera_ray(j.cfg, of.xy, float(j.cfg.frame.x) / float(j.cfg.frame.y), rng, path);
    return of.z;
}
#endif
inline void stream_start(const thread Job &j, uint i) {
    Stream m(j);
    uint wide = (j.size.x + 7u) / 8u, tile = i >> 6;
    uint2 at = uint2(tile % wide, tile / wide) * 8u + uint2(i & 7u, (i >> 3) & 7u);
#ifdef BLEEDNER_SPLIT
    if (m.deal->total) {
        bool any = i < m.pixels;
        uint place = take(m.near, uint(any));
        if (!any) return;
        Path path;
        Rng rng;
        uint first = portion_start(j, m, i, i, path, rng);
        flow_save(m, i, path, rng, first, 0u, dot(path.d, j.cfg.forward.xyz), 0u, 0u, 0u, true);
        m.list[place] = flow_way(path, i);
        return;
    }
#endif
    bool on = at.x < j.size.x && at.y < j.size.y;
    uint slot = at.y * j.size.x + at.x, place = take(m.near, uint(on));
    if (!on) return;
    uint id = stream_id(j, slot);
    Rng rng;
#if defined(BLEEDNER_BETTER) || defined(BLEEDNER_SPLIT)
    // From sample batch.z on, behind those that were done before.
    Output sum;
    uint hits;
    pixel_start(j.cfg, id, j.outputs, uint4(j.batch.z, 0u, 0u, 0u), (const device uint *)j.out, sum, hits, rng);
    j.outputs[id] = sum;
    rng.start(j.batch.z);
#else
    j.outputs[id] = {};
    rng.init(j.cfg.options.xy, id, 0u, 0u);
    rng.start(0u);
#endif
    Path path;
    camera_ray(j.cfg, uint2(at.x, at.y + j.batch.w), float(j.cfg.frame.x) / float(j.cfg.frame.y), rng, path);
#ifdef BLEEDNER_SPLIT
    flow_save(m, slot, path, rng, j.batch.z, hits, dot(path.d, j.cfg.forward.xyz), 0u, 0u, 0u, true);
#else
    flow_save(m, slot, path, rng, BETTER(j.batch.z, 0u), BETTER(hits, 0u), dot(path.d, j.cfg.forward.xyz), 0u, 0u, 0u, true);
#endif
    m.list[place] = flow_way(path, slot);
}

// The nearest thing along a path: surface() up to the hit.
inline Met stream_look(const thread Job &j, const thread Scene &sc, float4 o4, float4 d4) {
    float3 o = o4.xyz, d = d4.xyz;
    float lo = o4.w + 1e-7f, floorT, reach = surface_reach(sc, o, d, 1e30f, lo, floorT);
    Met met = {0u, 0.0f, 0.0f, 0.0f};
    if (j.cfg.counts.w > 0u && reach > lo) {
        intersector<triangle_data> isect;
#ifdef BLEEDNER_ENTER_FIRST
        isect.enter_first();
#endif
        auto h = isect.intersect(ray(o, d, lo, reach), sc.geometry);
        bool hit = h.type != intersection_type::none;
#ifndef BLEEDNER_ENTER_FIRST
        if (hit && !h.triangle_front_facing) {  // as surface() does it
            float pad = h.distance * 4e-6f + 0.1f * epsilon_at(o + d * h.distance);
            intersector<triangle_data> front;
            front.set_triangle_cull_mode(triangle_cull_mode::back);
            auto f = front.intersect(ray(o, d, max(lo, h.distance - pad), min(reach, h.distance + pad)), sc.geometry);
            if (f.type != intersection_type::none) h = f;
        }
#endif
        if (hit) met = {h.primitive_id | 1u << 30, h.distance, h.triangle_barycentric_coord.x, h.triangle_barycentric_coord.y};
#ifdef BLEEDNER_FUR
        if (sc.geometry.strands) {
            const device float4 *pieces = sc.geometry.pieces;
            float most = hit ? h.distance : reach;
            ray r(o, d, lo, most);
            uint found = TREE_NONE;
            float3 at = most;
            tree_walk(r, sc.geometry.strands, at.z, 1.0f, [&](uint k) {
                if (strand_touch(r, pieces + 2u * k, at.z, at)) found = k;
                return false;
            });
            if (found != TREE_NONE) met = {found | 2u << 30, at.z, at.x, at.y};
        }
#endif
    }
    return met;
}
inline void stream_near(const thread Job &j, const thread Scene &sc, uint i) {
    Stream m(j);
    if (i >= m.near[j.knobs.x]) return;
    float4 o4 = m.list[i].o;
    if (o4.w < 0.0f) return;  // a path that has ended, whose last lights are to be counted
    m.met[i] = stream_look(j, sc, o4, m.list[i].d);
}

// The ways to lights.
inline void stream_dark(const thread Job &j, const thread Scene &sc, uint i) {
    Stream m(j);
    if (i >= m.dark[j.knobs.x]) return;
    float4 from = m.ways[i].o, way = m.ways[i].d, light = m.light[i];
    m.light[i] = float4(light.xyz * arrives(sc, from.xyz, way.xyz, way.w, as_type<uint>(from.w)), light.w);
}

// What the rays met, and what the paths do next.
inline void stream_shade(const thread Job &j, const thread Scene &sc, uint i) {
    Stream m(j);
    constant Config &cfg = j.cfg;
    bool on = i < m.near[j.knobs.x], alive = false;
    uint slot = 0u;
    Shadows later;
    later.count = 0u;
    Path path;
    Rng rng;
    uint s = 0u, hits = 0u;
    float along = 0.0f;
    bool more = true, all = false;
    uint id = 0u;
#ifdef BLEEDNER_SPLIT
    const bool dealt = m.deal->total != 0u;
    bool next = false;   // whether this place is free for another portion
    uint end = j.batch.z + j.batch.y;
    Output *own = j.outputs;
#endif
    auto thaw = [&]() {
        const device Cold &c = m.cold[slot];
        float4 g = c.tint, h = c.extinction, k = c.albedo, l = c.normal;
        path.tint = g.xyz, path.extinction = h.xyz, path.albedo = k.xyz, path.normal = l.xyz, path.glass = as_type<Glass>(l.w);
        hits = as_type<uint>(g.w), along = h.w;
#ifdef BLEEDNER_AIR
        path.far = k.w;
#endif
    };
    if (on) {
        float4 o4 = m.list[i].o, d4 = m.list[i].d;
        slot = as_type<uint>(d4.w);
#ifdef BLEEDNER_SPLIT
        if (dealt) {
            const uint4 at = m.where[slot];
            id = at.x, end = at.y + PORTION, own = m.deal->sums + at.z;
        } else id = stream_id(j, slot), own += id;
#else
        id = stream_id(j, slot);
#endif
        {
            const device Flow &f = m.flows[slot];
            float4 c = f.L, e = f.beta;
            uint4 w = f.what, r = f.rng;
            uint bits = w.x, bounce = w.y;
            path.o = o4.xyz, path.seg = o4.w, path.d = d4.xyz, path.pdf = as_type<float>(w.w);
            path.L = c.xyz, path.blur = c.w, path.beta = e.xyz, path.travel = e.w;
            path.guide = bits & FLOW_GUIDE, path.opaque = bits & FLOW_OPAQUE, path.missed = bits & FLOW_MISSED;
            path.passes = bits >> 8 & 255u, path.splits = bits >> 16 & 15u, path.queued = bits >> 20 & 15u;
            path.bounce = bounce & 0xffffu;
#ifdef BLEEDNER_FUR
            path.fur = bits & FLOW_FUR, path.more = bounce >> 16;
#endif
#ifdef BLEEDNER_AIR
            path.flake = 0.0f;
#endif
            path.tint = 1.0f, path.extinction = path.albedo = path.normal = 0.0f, path.glass = 0;
            all = bits & (FLOW_GUIDE | FLOW_GLASS);
            if (all) thaw();
            rng.init(cfg.options.xy, id, 1u, r.xy);
#ifdef BLEEDNER_BETTER
            rng.next = 0u, rng.dim = 24u, rng.idx = s = r.z, path.cell = r.w, path.tells = 0u;
#else
            rng.next = r.z, rng.dim = r.w & 31u, rng.idx = s = r.w >> 5;
#endif
            more = !(bits & FLOW_ENDED);
            // The light of the last surface, now that it is known what is in its way.
            const float cap = bits & FLOW_CAP ? cfg.params.y : 0.0f;
            for (uint n = 0; n < bits >> 24; ++n) {
                float4 light = m.before[w.z + n];
                if (max3(light.xyz) > 0.0f) path.L += limit_energy(light.xyz, cap) * light.w;
            }
        }
        if (more) {
            Met met = m.met[i];
            Hit hit;
            bool found = true;
            uint what = met.what & 0x3fffffffu;
            float floorT, lo = path.seg + 1e-7f;
            surface_reach(sc, path.o, path.d, 1e30f, lo, floorT);
#ifdef BLEEDNER_FUR
            hit.strand = false;
#endif
#ifdef BLEEDNER_AIR
            hit.flake = false;
#endif
#ifdef BLEEDNER_FUR
            if (met.what >> 31) strand_met(sc, what, float3(met.u, met.v, met.t), path.d, hit);
            else
#endif
            if (met.what >> 30) {
                intersector<triangle_data>::result h = {intersection_type::triangle, what, float2(met.u, met.v), met.t, false};
                triangle_met(sc, path.o, path.d, h, hit);
            } else if (floorT < 1e30f) floor_met(sc, path.o, path.d, floorT, hit);
            else found = false;
            uint queued = path.queued;
            more = path_met(sc, path, found, hit, rng) && path_shade_as<true>(sc, path, hit, rng, later);
            if (!all && (any(path.extinction != 0.0f) || path.glass != 0)) {
                // Into glass: the rest of what is kept there must not be lost.
                float3 inside = path.extinction;
                Glass was = path.glass;
                thaw();
                path.extinction = inside, path.glass = was;
                all = true;
            }
            if (path.queued > queued) m.later[3u * slot + queued] = path.split;
        }
        alive = true;
        if (!more && later.count == 0u) {
            // This way has ended, and all light on it is counted.
            more = true;
            if (path.queued != 0u) {
                Branch b = m.later[3u * slot + path.queued - 1u];
                if (!all) thaw();
                all = true;
                path_turn(path, b);
            } else {
                if (!all) thaw();
                all = true;
#ifdef BLEEDNER_SPLIT
                Output sum = *own;
#else
                Output sum = j.outputs[id];
#endif
                add_sample(path, sum, hits);
                sum.squares.w += sample_lit(path, j.settings.x);
#ifdef BLEEDNER_AIR
                if (s < sc.air->depths) j.depth[ulong(id) * sc.air->depths + s] = path.far < 0.0f ? 1e30f : path.far * along;
#endif
#ifdef BLEEDNER_SPLIT
                if (++s >= end) {
                    if (dealt) sum.normal.w = float(hits), *own = sum;
                    else pixel_end(cfg, id, j.outputs, uint4(j.batch.z, j.batch.y, 0u, 0u), (uint *)j.out, sum, hits, rng);
                    alive = false, next = dealt;
                } else {
                    *own = sum;
                    rng.start(s);
                    camera_ray(cfg, uint2(id % cfg.frame.x, id / cfg.frame.x), float(cfg.frame.x) / float(cfg.frame.y), rng, path);
                    along = dot(path.d, cfg.forward.xyz);
                }
#else
                if (++s >= cfg.frame.z) {
                    pixel_end(cfg, id, j.outputs, uint4(0u, cfg.frame.z, 0u, 0u), (uint *)j.out, sum, hits, rng);
                    alive = false;
                } else {
                    j.outputs[id] = sum;
                    rng.start(s);
                    camera_ray(cfg, uint2(slot % j.size.x, slot / j.size.x + j.batch.w), float(cfg.frame.x) / float(cfg.frame.y), rng, path);
                    along = dot(path.d, cfg.forward.xyz);
                }
#endif
            }
        }
    }
#ifdef BLEEDNER_SPLIT
    if (dealt) {
        const uint k = take((uint *)j.b + FLOW_NEXT, uint(next));
        if (next && k < m.deal->total) {
            s = portion_start(j, m, slot, k, path, rng);
            hits = 0u, along = dot(path.d, cfg.forward.xyz);
            alive = true;
        }
    }
#endif
    uint first = take(m.dark + j.knobs.x, later.count), place = take(m.near + j.knobs.x + 1u, uint(alive));
    if (!alive) return;
    for (uint n = 0; n < later.count; ++n) {
        m.ways[first + n] = {float4(later.from, as_type<float>(later.to[n].turned)), float4(later.to[n].way, later.to[n].dist)};
        m.light[first + n] = float4(later.to[n].light, later.to[n].many);
    }
    // The limit that path_shade() set for them.
    flow_save(m, slot, path, rng, s, hits, along, (more ? 0u : FLOW_ENDED) | (later.count > 0u && later.cap > 0.0f ? FLOW_CAP : 0u), first, later.count, all);
    Way way = flow_way(path, slot);
    if (!more) way.o.w = -1.0f;
    m.next[place] = way;
}
