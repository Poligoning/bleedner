// One hardware triangle acceleration structure. The infinite ground stays
// analytic so that huge planes do not diminish precision in small scenes.
#ifdef BLEEDNER_AIR
struct Air;
#endif
struct Scene {
    constant Config *cfg;
    device const float4 *vertices;
    device const Attr *attrs;
    device const float4 *edges;
    device const RawMat *materials;
    device const Light *lights;
    device const Emitter *emitters;
    device const ImageInfo *info;
    device const float4 *pixels;
    primitive_acceleration_structure geometry;
#ifdef BLEEDNER_AIR
    device const Air *air;
#endif
};

struct Hit {
    float3 p, n, ng;
    float t;
    uint mat, tri;
    bool front;
#ifdef BLEEDNER_FUR
    bool strand;        // then tri is the piece, and ng the way it goes
    float along, off;
#endif
#ifdef BLEEDNER_AIR
    bool flake;         // then along is how much light goes on ahead, and off how bright it is
#endif
};

#ifdef BLEEDNER_FUR
#include "../../gpu/fur.h"
#endif

#ifndef TREE_HIT  // Metal's own tree needs more: ../kernels.metal
#define TREE_HIT(isect, r, sc) isect.intersect(r, sc.geometry)
#endif

inline float epsilon_at(float3 p) { return 1e-5f * (1.0f + length(p)); }

inline float floor_distance(constant Config &cfg, float3 o, float3 d, float maxT) {
    if (cfg.counts.x != 0xffffffffu && abs(d.z) > 1e-12f) {
        float t = (cfg.params.x - o.z) / d.z;
        if (t > 1e-7f && t < maxT) return t;
    }
    return maxT;
}

inline float3 geometric_normal(const thread Scene &sc, uint tri) {
    const device float4 *v = sc.vertices + 3u * tri;
    return unit(cross(v[1].xyz - v[0].xyz, v[2].xyz - v[0].xyz));
}

inline bool surface(const thread Scene &sc, float3 o, float3 d, float maxT, thread Hit &s,
                    float minT = 1e-7f, bool enterFirst = false) {
#ifdef BLEEDNER_FUR
    s.strand = false;
#endif
#ifdef BLEEDNER_AIR
    s.flake = false;
#endif
    float floorT = floor_distance(*sc.cfg, o, d, maxT);
    if (floorT < minT) floorT = maxT;
    // Ties go to the ground, as on the CPU: a part standing on it (water in a basin, a glass) is in
    // contact. Its underside then lies in the ground's plane but for the rounding of floats.
    float reach = floorT;
    if (floorT < maxT)
        reach -= 2e-6f*floorT + 2.5e-7f*(abs(o.z) + abs(sc.cfg->params.x)) / abs(d.z);
    if (sc.cfg->counts.w > 0u && reach > minT) {
        intersector<triangle_data> isect;
        isect.assume_geometry_type(geometry_type::triangle);
        isect.force_opacity(forced_opacity::opaque);
#ifdef BLEEDNER_ENTER_FIRST
        if (enterFirst) isect.enter_first();
#endif
        auto h = TREE_HIT(isect, ray(o, d, minT, reach), sc);
#ifdef BLEEDNER_FUR
        if (strand_hit(sc, o, d, minT, h.type != intersection_type::none ? h.distance : reach, s)) return true;
#endif
        if (h.type != intersection_type::none) {
#ifndef BLEEDNER_ENTER_FIRST
            // Where two surfaces meet (a glass standing on a table), prefer entering the next
            // surface over leaving the first into a rounding gap, matching CPU and CUDA/HIP.
            if (enterFirst && !h.triangle_front_facing) {
                float pad = h.distance * 4e-6f + 0.1f * epsilon_at(o + d * h.distance);
                intersector<triangle_data> front;
                front.assume_geometry_type(geometry_type::triangle);
                front.force_opacity(forced_opacity::opaque);
                front.set_triangle_cull_mode(triangle_cull_mode::back);
                auto f = TREE_HIT(front, ray(o, d, max(minT, h.distance - pad), min(reach, h.distance + pad)), sc);
                if (f.type != intersection_type::none) h = f;
            }
#endif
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
            return true;
        }
    }
    if (floorT >= maxT) return false;
    s.p = o + d * floorT;
    s.t = floorT;
    s.front = d.z < 0.0f;
    s.n = s.ng = float3(0,0,s.front ? 1 : -1);
    s.mat = sc.cfg->counts.x;
    return true;
}

// What of the light along d passes triangle tri, `distance` from where the ray began.
inline float3 passes(const thread Scene &sc, uint tri, float3 d, float distance) {
    const device RawMat &m = sc.materials[as_type<uint>(sc.attrs[tri].n0.w)];
    float alpha = saturate(m.color.w);
#if defined(__NVPTX__) && defined(BLEEDNER_INLINE)
    return 1.0f - alpha;  // that set is for scenes without glass, and there this is all that is left of what follows
#else
    float tm = alpha * saturate(m.pbr.z) * (1.0f - saturate(m.pbr.x));
    if (alpha >= 1.0f && tm <= 0.0f) return 0.0f;
    float c = dot(geometric_normal(sc, tri), d);
    float ior = max(1.0001f, m.pbr.w);
    // The way goes straight on through glass, so its angle is that outside, where it leaves it too. Upstream takes it for
    // the angle inside there, but for water: then nothing comes through a pane at more than 42 degrees.
    float fr = fresnel_dielectric(abs(c), ior);
    float3 tint = 1.0f;
    if (m.finish.w > 0.0f) {
        if (c >= 0.0f) tint = pow(max(m.color.xyz, 1e-4f), float3(distance / m.finish.w));
    } else if (c < 0.0f) tint = m.color.xyz;
    return (1.0f-alpha) + tint * (tm*(1.0f-fr));
#endif
}

#if defined(BLEEDNER_RAYS) && defined(BLEEDNER_FUR)  // Only there: with the plain walk it was slower or faster by the compiler's choice of registers.
// Whether triangle tri lets no light through, as passes() finds.
inline bool blocks(const thread Scene &sc, uint tri) {
    const device RawMat &m = sc.materials[as_type<uint>(sc.attrs[tri].n0.w)];
    float alpha = saturate(m.color.w);
    return alpha >= 1.0f && alpha * saturate(m.pbr.z) * (1.0f - saturate(m.pbr.x)) <= 0.0f;
}
#endif

// How much light comes along d: none past anything opaque, less through cutouts and by the Fresnel loss at glass.
#ifdef BLEEDNER_FUR
#define PAST_FUR(tr) strand_shadow(sc, o, d, maxT, tr)
#else
#define PAST_FUR(tr) tr
#endif
inline float3 visibility(const thread Scene &sc, float3 o, float3 d, float maxT) {
    if (floor_distance(*sc.cfg, o, d, maxT) < maxT) {
        const device RawMat &gm = sc.materials[sc.cfg->counts.x];
        if (gm.color.w >= 1.0f && (gm.pbr.z <= 0.0f || gm.pbr.x >= 1.0f)) return 0.0f;
    }
    if (sc.cfg->counts.w == 0u) return PAST_FUR(1.0f);
#ifdef BLEEDNER_OPTIX
    // One walk: the card ends it at the first opaque triangle, and passes() is asked about the others (gpu/optix.h).
    float3 tr = 1.0f;
    float lo = 1e-7f;
    for (uint i = 0; i < TREE_AGAIN && lo < maxT; ++i) {
        uint3 words = as_type<uint>(1.0f);
        optix_walk((ulong)sc.geometry.nodes, o, d, lo, maxT, OPTIX_FIRST | OPTIX_NO_CLOSEST, OPTIX_TRIANGLES, words);
        tr = optix_light(words);
        if (!optix_met()) break;
        float met = optix_met_far(), at = met;
        float2 uv;
        if (tree_true(sc.vertices + 3u * optix_met_number(), o, d, lo, maxT, at, uv)) return 0.0f;
        lo = tree_behind(met, lo);  // what it came from, as a rule
    }
#elif !defined(BLEEDNER_FUR) && !defined(__METAL_VERSION__)  // Metal's walk takes no test of ours
    // One walk finds all that is on the way: something opaque ends it, and what lets light through takes its part of it, in
    // whatever order they come.
    bool opaque = sc.cfg->options.z != 0;
    intersector<triangle_data> isect;
    float3 tr = 1.0f;
    isect.all(ray(o, d, 1e-7f, maxT), sc.geometry, [&](uint tri, float distance) {
        tr = opaque ? float3(0.0f) : tr * passes(sc, tri, d, distance);
        return max3(tr) < 1e-3f;
    });
    if (max3(tr) < 1e-3f) return 0.0f;
#else
    // From surface to surface: with strands one walk was slower.
    bool opaque = sc.cfg->options.z != 0;
    intersector<triangle_data> isect;
    isect.assume_geometry_type(geometry_type::triangle);
    isect.force_opacity(forced_opacity::opaque);
    isect.accept_any_intersection(opaque);
    float3 tr = 1.0f;
    float lo = 1e-7f;
    // Every query advances beyond the last hit. A ray can meet at most
    // one surface per triangle, even through many layers of cutout glass.
    for (uint i = 0; i < sc.cfg->counts.w && lo < maxT; ++i) {
#ifdef BLEEDNER_RAYS
        // Something opaque anywhere on the way is enough: only what lets light through has to be met in order.
        bool blocked = false;
        auto h = isect.intersect(ray(o, d, lo, maxT), sc.geometry, [&](uint tri) { return blocked = opaque || blocks(sc, tri); });
        if (blocked) return 0.0f;
#else
        auto h = TREE_HIT(isect, ray(o, d, lo, maxT), sc);
#endif
        if (h.type == intersection_type::none) return PAST_FUR(tr);
        if (opaque) return 0.0f;
        tr *= passes(sc, h.primitive_id, d, h.distance);
        if (max3(tr) < 1e-3f) return 0.0f;
        lo = as_type<float>(as_type<uint>(h.distance) + 1u); // next positive float
    }
#endif
    return PAST_FUR(tr);
}
