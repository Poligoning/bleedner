// ../metal/shaders/Trace.metal for the kernels in stream.h, with three changes that leave the arithmetic as it is: path_hit() has its part
// after the walk as path_met(), path_shade() can leave the ways to lights in Shadows for the caller, and what trace_pixels()
// does at the start and the end of a pixel are functions.
// The path integrator. Each thread accumulates a bounded batch of
// samples for one pixel. All BSDFs and area densities use solid-angle PDFs.
inline float3 limit_energy(float3 v, float cap) {
    float peak = max3(v);
    return cap > 0.0f && peak > cap ? v * (cap / peak) : v;
}

// eval_material() at p on triangle tri. A part that bind() bent has it as it was before the bend, so
// that patterns and brushed grooves stay on it.
inline Mat material_at(const thread Scene &sc, const device RawMat &raw, float3 p, thread float3 &n,
                       uint tri, float3 d, float fp, float pix) {
    uint rest = as_type<uint>(raw.sssRadius.w);
    Sheet sheet;
    sheet.at = sheet.u = sheet.v = 0.0f;
    sheet.covers = 0.0f;
#ifdef BLEEDNER_LOOKS
    float3 face = n;
    float edge = 0.0f;
    if (&raw != sc.materials + sc.cfg->counts.x) edge = rich_face(sc.vertices, sc.attrs, sc.edges, raw, tri, p, face);  // not the ground
#define LOOK_AT(p, d) rich_material(raw, p, n, edge, face, d, fp, sc.info, sc.pixels, sheet)
#else
#define LOOK_AT(p, d) eval_material(raw, p, n, d, fp, sc.info, sc.pixels, sheet)
#endif
    if (rest == 0u && raw.pattern.w >= 0.0f) return LOOK_AT(p, d);
    const device float4 *v = sc.vertices + 3u * tri;
    const device float4 *first = sc.edges + 3u * as_type<uint>(sc.attrs[tri].n1.w), *r = first + rest;
    float3 e1 = v[1].xyz - v[0].xyz, e2 = v[2].xyz - v[0].xyz, q = p - v[0].xyz;
    float3 z = cross(e1, e2);
    float area = max(dot(z, z), 1e-30f);
    float2 uv = float2(dot(cross(q, e2), z), dot(cross(e1, q), z)) / area;
    if (raw.pattern.w < 0.0f) {
        // Pictures on by UVs: Ctx::uv in render.rt.
        const device float4 *t = first + uint(-raw.pattern.w);
        float3 at = t[0].xyz, s1 = t[1].xyz - at, s2 = t[2].xyz - at;
        if (at.z * t[1].z * t[2].z > 0.0f) {
            float turn = s1.x*s2.y - s2.x*s1.y;
            float3 u = e1*s2.y - e2*s1.y, v = e2*s1.x - e1*s2.x;
            sheet.at = at + s1*uv.x + s2*uv.y;
            sheet.at.z = 1.0f;
            sheet.covers = pix * abs(turn) / max(float2(length(u), length(v)), 1e-30f);
            // Where all of a triangle has one colour, turn is 0; match CPU V3::norm().
            sheet.u = unit_or_z(turn < 0.0f ? -u : u);
            sheet.v = unit_or_z(turn < 0.0f ? -v : v);
        }
    }
    if (rest == 0u) return LOOK_AT(p, d);
    float3 a = r[0].xyz, r1 = r[1].xyz - a, r2 = r[2].xyz - a;
    float3x3 from = transpose(triangle_frame(e1, e2)), to = triangle_frame(r1, r2);
    n = to * (from * n);
    sheet.u = to * (from * sheet.u);
    sheet.v = to * (from * sheet.v);
#ifdef BLEEDNER_LOOKS
    face = to * (from * face);
#endif
    Mat m = LOOK_AT(a + r1*uv.x + r2*uv.y, to * (from * d));
#undef LOOK_AT
    m.bt = transpose(from) * (transpose(to) * m.bt);
    n = transpose(from) * (transpose(to) * n);
    return m;
}

inline LightSample emissive_sample(const thread Scene &sc, float3 p, BETTER(float3 r3, thread Rng &rng)) {
    float total = sc.cfg->params.w;
    float x = BETTER(r3.x, rng.f()) * total;
    uint lo = 0, hi = sc.cfg->counts.z - 1;
    while (lo < hi) {
        uint mid = lo + ((hi - lo) >> 1);
        if (sc.emitters[mid].cdf < x) lo = mid + 1;
        else hi = mid;
    }
    Emitter e = sc.emitters[lo];
    const device float4 *v = sc.vertices + e.tri * 3u;
    float u = sqrt(BETTER(r3.y, rng.f()));
    float r = BETTER(r3.z, rng.f());
    float3 q = mix(v[0].xyz, mix(v[1].xyz, v[2].xyz, r), u);
    float3 dv = q - p;
    float dsq = dot(dv,dv);
    if (dsq < 1e-12f) return {};
    float dist = sqrt(dsq);
    float3 wi = dv / dist;
    float3 ng = geometric_normal(sc, e.tri);
    float co = -dot(ng,wi);
    if (co <= 1e-6f) return {};
    float pdf = e.lum * dsq / (total * co);
    const device RawMat &raw = sc.materials[as_type<uint>(sc.attrs[e.tri].n0.w)];
    float3 le = raw.emission.xyz;
    if (raw.pattern.x != 0.0f || raw.images.x > 0) {
        float3 n = ng;
        le = material_at(sc, raw, q, n, e.tri, wi, 1000.0f, 0.0f).emit;
    }
    // It ends a little before the lamp, and by more where the numbers are so large that single precision gets coarse.
    return {wi, dist * (1.0f - 1e-5f) - 5e-7f * length(q), le / pdf, pdf};
}

#ifdef BLEEDNER_BETTER
inline LightSample emissive_sample(const thread Scene &sc, float3 p, thread Rng &rng) {
    float x = rng.f();
    return emissive_sample(sc, p, float3(x, rng.pair()));
}
#endif

// The light of one source on the surface, if nothing is in the way along wi up to dist.
inline float3 direct_sample(const thread Scene &sc, const thread Mat &m, float3 p,
                            float3 n, float3 ng, float3 wo, float3 probs,
                            thread Rng &rng, uint index, bool spread, thread float3 &wi, thread float &dist, thread uint &turned
#ifdef BLEEDNER_BETTER
                            , bool even, uint bounce, uint turn  // the turn-th light at this bounce
                            , uint cell, float part, thread uint &tile  // the region, how much of it is led, and the sky's tile
#endif
                            ) {
    LightSample ls;
#ifdef BLEEDNER_BETTER
    if (index < sc.cfg->counts.y) {
        // The pairs that nothing else needs here; the lights after those take what comes.
        uint k = turn < 2u ? turn + 6u : turn == 2u && sc.cfg->world.image.x == 0u ? 2u : turn == 3u && sc.cfg->counts.z == 0u ? 4u : 0u;
        ls = sample_light(sc.lights[index], p, even && k > 0u ? rng.pair_at(bounce, k) : light_wide(sc.lights[index]) ? rng.pair() : float2(0.0f));
    } else if (index == sc.cfg->counts.y && sc.cfg->world.image.x != 0u) {
        float pdf;
        uint2 pixel;
        float3 c = env_spread(sc.cfg->world, even ? rng.pair_at(bounce, 2u) : rng.pair(), sc.pixels, cell, wi, pdf, pixel);
        if (pdf <= 0.0f) return 0.0f;
        if (!spread && led_teaches(sc.cfg->world) && cell != LED_NONE) tile = led_tile(sc.cfg->world, pixel);
        ls = {wi, 1e30f, c / pdf, pdf};
    } else {
        ls = emissive_sample(sc, p, even ? float3(rng.pair_at(bounce, 3u).y, rng.pair_at(bounce, 4u)) : float3(rng.f(), rng.pair()));
    }
#else
    if (index < sc.cfg->counts.y) {
        ls = sample_light(sc.lights[index], p, rng);
    } else if (index == sc.cfg->counts.y && sc.cfg->world.image.x != 0u) {
        wi = sample_env(sc.cfg->world, rng, sc.pixels);
        float pdf = env_pdf(sc.cfg->world, wi, sc.pixels);
        if (pdf <= 0.0f) return 0.0f;
        ls = {wi, 1e30f, environment(sc.cfg->world, wi, sc.pixels) / pdf, pdf};
    } else {
        ls = emissive_sample(sc,p,rng);
    }
#endif
    turned = 0u;
#ifdef BLEEDNER_FROST
    if (spread && ls.dist > 0.0f) {
        // What comes by frosted glass.
        float over, r = rng.f();
        turned = way_pack(ls.wi);
        ls.wi = bent_way(*sc.cfg, ls.wi, ls.dist > 1e29f, r, rng.pair(), over);
        ls.radiance *= over;
    }
#endif
    wi = ls.wi;
    dist = ls.dist;
#ifdef BLEEDNER_FUR
    // Light reaches a strand from all round, and no way that it scatters has a density.
    if (m.strand) return ls.dist > 0.0f ? strand_light(m, wo, ls.wi) * ls.radiance : float3(0.0f);
#endif
    if (ls.dist <= 0.0f || dot(ls.wi,ng) <= 0.0f) return 0.0f;
    float3 f = eval_opaque(m, n, wo, ls.wi);
    if (max3(f) <= 0.0f) return 0.0f;
    float weight = ls.pdf > 0.0f ? power_heuristic(ls.pdf, pdf_opaque(m,n,wo,ls.wi,probs) BETTER(+ led_more(sc.cfg->world COMMA sc.pixels COMMA cell COMMA part COMMA probs.x COMMA n COMMA ls.wi),)) : 1.0f;
    return f * ls.radiance * weight;
}

// What a light may give at p, against the others. In a surface that shines, what it mirrors counts more.
inline float light_share(const device Light &l, const thread Mat &m, float3 p, float3 n, float3 wo) {
#ifdef BLEEDNER_FUR
    if (m.strand) return light_guess(l, p, n, true);
#endif
    float share = light_guess(l, p, n, false);
    if (m.lam || m.rough > 0.4f || share <= 0.0f) return share;
    float3 wi = uint(l.pos.w) == 3u ? -l.dir.xyz : unit(l.pos.xyz - p);
    return share * (1.0f + 3.0f * max3(eval_opaque(m, n, wo, wi)) / max(dot(n, wi), 0.05f));
}

inline float3 sample_diffuse(float3 n, thread Rng &rng) {
    float2 r = rng.pair();
    return cosine_sample(n,r.x,r.y);
}

// Random-walk subsurface scattering, with a different mean free path per channel.
inline bool scatter(const thread Scene &sc, const device RawMat &raw, thread Mat &m,
                    thread Hit &s, thread float3 &n, thread float3 &wo,
                    thread float3 &beta, float fine, bool seen, thread Rng &rng BETTER(COMMA float first,)) {
    // `fine`: how many pixels wide the scattering is. Where it is too few to see there is none, and no edge before that.
    float weight = saturate(raw.fx.w) * (1.0f - m.metallic) * smoothstep(0.5f, 1.5f, fine);
    if (BETTER(first, rng.f()) >= 0.5f * weight) {
        m.base *= 1.0f - weight;
        beta /= 1.0f - 0.5f * weight;
        return true;
    }
    float3 alb = saturate(max3(raw.sssColor.xyz) > 0.0f ? raw.sssColor.xyz : m.base);
    float3 a = min(alb, 0.999f);
    float3 extinction = 1.0f / max(raw.sssRadius.xyz, 1e-7f);
    float3 sigma = extinction * (1.0f - exp(a * (-5.09406f + a * (2.61188f - a * 4.31805f))));
    // As walk() of src/render.blood: light goes in as the way of the eye is bent there.
    float3 w = (1.0f - m.f0) * (1.0f - 0.04f * m.clearcoat) / (0.8f + 0.2f * alb);
    float3 h = m.rough <= 0.03f ? n : dielectric_normal(n, wo, m.rough*m.rough, rng);
    float c = dot(wo, h), e = 1.0f / max(m.ior, 1.0001f);
    float3 d = unit(h * (e*c - sqrt(max(1.0f - e*e*(1.0f - c*c), 0.0f))) - wo*e);
    if (dot(d, s.ng) >= 0.0f) d = -s.ng;
    float3 o = s.p - s.ng*epsilon_at(s.p);
    // Into other parts, as lips on a face, and out again: walk() and inside_of() of src/render.blood in one loop, so that the tree is
    // walked at one place. What lies near is looked for where the eye sees it, and not in what is nearly white. `nest` is above 0 while it is looked what lies over `out`, where the walk left a part.
    const float close = 0.25f * max3(raw.sssRadius.xyz);  // as near as this counts as touching
    Hit out;
    float3 way = 0.0f;
    // Half of the steps are led to where the light came in, see walk(): `like` times as likely as another, as long as in a medium
    // `thin` times as thick.
    const float3 up = s.ng;
    float3 side, over;
    onb(up, side, over);
    const float most = clamp(max3(sigma / extinction), 0.2f, 0.9999f);
    const float far = 1.0f / sqrt(1.0f - pow(most, 2.44294f - 0.0215813f * most + 0.578637f / most)), span = log((far + 1.0f) / (far - 1.0f));
    float like = 0.0f, thin = 1.0f;
    const bool leads = most < 0.995f;
    bool led = false, free = true;  // free: the step's way was not picked here
    bool deep = false;
    uint nest = 0u, looks = 0u;
    for (uint i = 0; i < 256; ++i) {
        if (i >= 32u && (i & (i - 1u)) == 0u) {
            // What is lost deep inside brings little back: half of it ends, and the rest counts for both.
            if (rng.f() < 0.5f) return false;
            w *= 2.0f;
        }
        float all = w.x + w.y + w.z, dist = deep ? 1e30f : close;
        if (nest == 0u) {
            // By what is left of each colour, so that no weight gets large.
            float u = rng.f() * all;
            if (all <= 0.0f) return false;
            uint k = u < w.x ? 0u : u < w.x + w.y ? 1u : 2u;
            dist = -log(1.0f - rng.f()) / (extinction[k] * (led ? thin : 1.0f));
        }
        Hit at;
        bool hit = surface(sc, o, d, dist, at, 1e-7f, !WALK_TWICE || deep || (seen && !leads), false, WALK_TWICE && nest > 0u && !deep), met = false, leaves = false;
        if (nest > 0u) {
            met = hit && at.front && looks == 0u && at.t < close;
            if (!met) {
                bool inside = hit && !at.front && nest == 1u;
                if (deep && hit && !inside && ++looks < 4u) {
                    nest = at.front ? nest + 1u : nest - 1u;
                    o = at.p + d*epsilon_at(at.p);
                    continue;
                }
                leaves = !inside;
            }
            nest = 0u;
            d = way;
            o = out.p + d*epsilon_at(out.p);
            if (!met && !leaves) continue;
        } else {
            const float gone = hit ? at.t : dist;
            float3 tr = exp(-extinction * gone), pass = tr;
            if (!free) pass = 0.5f * (tr + exp(-extinction * (gone * thin)) * (hit ? like : like * thin));
            if (!hit) {
                float3 pd = extinction * pass;
                w *= sigma * tr * (all / max(dot(w, pd),1e-30f));
                o += d * dist;
                led = leads && rng.f() < 0.5f;
                float v = rng.f();
                float z = led ? far - (far + 1.0f) * exp(-v * span) : 1.0f - 2.0f * v;
                float r = sqrt(max(1.0f-z*z, 0.0f));
                float angle = 2.0f * PI * rng.f();
                d = unit(side * (r*cos(angle)) + over * (r*sin(angle)) + up * z);
                like = 2.0f / ((far - z) * span);
                thin = 1.0f - z / far;
                free = !leads;
                continue;
            }
            w *= tr * (all / max(dot(w, pass),1e-30f));
            led = false, free = true;
            out = at;
            met = at.front;
            leaves = !met && !deep && !(seen && leads);
            if (!met && !leaves) {
                way = d, d = -at.ng;
                // Metal and OptiX look for what is entered alone, and from before the surface, as another may lie in the same plane.
                o = at.p + d*(WALK_TWICE && !deep ? -epsilon_at(at.p) : epsilon_at(at.p));
                nest = 1u, looks = 0u;
                continue;
            }
        }
        if (met) {
            const device RawMat &b = sc.materials[at.mat];
            if (b.pbr.z <= 0.0f) {
                // Both are as one body, but what is solid hides in it: as much comes back as if this material went on there.
                float eps = epsilon_at(out.p);
                if (b.fx.w > 0.0f || b.color.w < 1.0f) deep = true, o = at.p + d*eps;
                else {
                    w *= alb;
                    o = out.p + out.ng*eps;
                    float2 r = rng.pair();
                    d = cosine_sample(out.ng, r.x, r.y);
                }
                continue;
            }
        }
        beta *= w * 2.0f;
        s = out;
        s.ng = -s.ng;
        s.n = n = wo = -s.n;
        m.lam = true;
        m.base = 1.0f;
        m.metallic = m.clearcoat = 0.0f;
        m.rough = m.asp = 1.0f;
        return true;
    }
    return false;
}

#ifdef BLEEDNER_AIR
#include "../gpu/air.h"
#endif

// What a path keeps of glass: how far it is from the last surface that scattered it, whose density pdf is, 0 before glass.
#ifdef BLEEDNER_BETTER
// And how likely the sky is picked in the direction in which it left there, as what a room has learnt of its window changes
// abruptly: two numbers from 0 on in one word, each to 0.2 %.
typedef uint Glass;
inline uint glass_pack(float x) { return (as_type<uint>(x) + 0x4000u) >> 15; }
inline float glass_far(Glass glass) { return as_type<float>(glass >> 16 << 15); }
inline float glass_sky(Glass glass) { return as_type<float>((glass & 0xffffu) << 15); }
#else
typedef float Glass;
inline float glass_far(Glass glass) { return glass; }
#endif

struct Branch {
    float3 origin, direction, weight, extinction;
    uint bounce;
};

// One path of a sample: the segment it is on, what it has gathered, and how many side ways it left for later.
struct Path {
    float3 o, d, L, beta, tint, extinction, albedo, normal;
    float pdf, blur, travel;
    Glass glass;
    float seg;          // how far along the ray the cutouts it has passed reach
    uint passes;        // and how many those were
    uint bounce, queued, splits;
    bool guide, opaque;
    bool missed;        // nothing but a transparent background in this sample
#ifdef BLEEDNER_FUR
    bool fur;           // the last thing met was a strand
    uint more;          // strands met: light coats are light by what goes from strand to strand
#endif
#ifdef BLEEDNER_AIR
    float far;          // how far off the first thing met is, below 0 where fog hides it
    float flake;        // how far along the first ray a flake is, 0: there is none
#endif
    Branch split;       // the last of those
#ifdef BLEEDNER_BETTER
    uint cell;          // the region of the last surface that light was scattered at
    uint tells;         // of so many bounces it is to be told what they found, the last of them
    struct { uint at; float was, by; } told;
#endif
};

inline void path_start(thread Path &path, float3 o, float3 d) {
    path.o = o;
    path.d = d;
    path.L = path.extinction = path.albedo = path.normal = 0.0f;
    path.beta = path.tint = 1.0f;
    path.pdf = path.blur = path.travel = path.seg = 0.0f;
    path.glass = 0;
    path.passes = path.bounce = path.queued = path.splits = 0u;
#ifdef BLEEDNER_BETTER
    path.cell = LED_NONE;
    path.tells = 0u;
#endif
    path.guide = true;
    path.opaque = path.missed = false;
#ifdef BLEEDNER_FUR
    path.fur = false;
    path.more = 0u;
#endif
#ifdef BLEEDNER_AIR
    path.far = -1.0f;
    path.flake = 0.0f;
#endif
}

#ifdef BLEEDNER_BETTER
// How likely the sky is picked in direction d, at the last surface that scattered this path.
inline float sky_density(const thread Scene &sc, const thread Path &path, float3 d) {
    constant World &w = sc.cfg->world;
    return env_pdf(w, d, sc.pixels) * led_sky_more(w, sc.pixels, path.cell, min(uint2(env_pixel(w, d)), w.image.xy - 1u));
}
#endif

// Follows the path to the next surface. False where there is none and this way ends.
inline bool path_met(const thread Scene &sc, thread Path &path, bool found, thread Hit &s, thread Rng &rng) {
    constant Config &cfg = *sc.cfg;
    thread float3 &o = path.o, &d = path.d, &L = path.L, &beta = path.beta, &tint = path.tint;
    thread float3 &extinction = path.extinction, &albedo = path.albedo, &normal = path.normal;
    float pdf = path.pdf, blur = path.blur, seg = path.seg;
    uint bounce = path.bounce;
    bool guide = path.guide, opaque = path.opaque;
    float dist = found ? s.t - seg : 1e30f;
    float3 start = o + d * seg;
    if (any(extinction != 0.0f)) beta *= exp(-extinction * dist);
    if (cfg.world.bottom.w > 0.0f) {
#ifdef BLEEDNER_AIR
        air_fog(sc, start, d, dist, bounce == 0u, rng, L, beta);
#else
        fog(cfg.world, start, d, dist, L, beta);
#endif
        if (max3(beta) <= 0.0f) return false;
    }
    if (found && cfg.world.hdri.w > 0.0f && s.mat == cfg.counts.x) {
        // The default ground runs out into the colour of the studio's backdrop.
        float2 p = (o + d * s.t).xy - cfg.world.hdri.yz;
        float r = length(p) / cfg.world.hdri.w;
        float k = smoothstep(0.5f, 3.25f, r);
        float3 glow = all(cfg.world.room.xyz == 0.0f)
            ? mix(float3(0.55f), cfg.world.horizon.xyz, smoothstep(2.5f, 12.0f, r))
            : sky(cfg.world, unit(float3(p, 0.0f)));
        // The part sees less of the backdrop than the camera does.
        L += beta * glow * ((blur > 0.0f ? 0.5f*k : k) * cfg.world.top.w);
        beta *= 1.0f - k;
    }
    float cap = bounce >= 2 ? cfg.params.y : 0.0f;
    bool counted = opaque && pdf == 0.0f;
    if (!counted) {
        for (uint i = 0; i < cfg.counts.y; ++i) {
            const device Light &lt = sc.lights[i];
            if (bounce == 0 && lt.le.w == 0.0f) continue;
            float shape;
            float lpdf = hit_light(lt,start,d,dist,seg+glass_far(path.glass),shape);
            if (lpdf > 0.0f) {
                float w = pdf > 0.0f ? power_heuristic(pdf,lpdf) : 1.0f;
                L += limit_energy(beta * lt.le.xyz * (shape * w), cap);
            }
        }
    }
    if (!found) {
#ifdef BLEEDNER_AIR
        if (bounce == 0u) path.far = 1e30f;
#endif
        // Cutouts keep bounce at zero. Reflected and refracted sky still lights the object.
        if (bounce == 0 && cfg.options.w != 0u) {
            path.missed = true;
            return false;
        }
        float3 skyColor = environment(cfg.world, d, sc.pixels);
        if (cfg.world.image.x == 0u && cfg.world.hdri.w > 0.0f && blur > 0.0f) skyColor *= 0.5f;
        if (cfg.world.image.x == 0u || !counted) {
            float w = cfg.world.image.x > 0u && pdf > 0.0f
                ? power_heuristic(pdf, BETTER(max(sky_density(sc COMMA path COMMA d) COMMA glass_sky(path.glass)), env_pdf(cfg.world,d,sc.pixels))) : 1.0f;
            L += limit_energy(beta * skyColor * w, cap);
        }
        if (guide) {
            albedo = tint * skyColor;
            normal = -d;
        }
        return false;
    }
    path.travel += dist;
    return true;
}

inline bool path_hit(const thread Scene &sc, thread Path &path, thread Hit &s, thread Rng &rng) {
#ifdef BLEEDNER_AIR
    bool found = path.flake > 0.0f || surface(sc, path.o, path.d, 1e30f, s, path.seg + 1e-7f, true);
    if (path.flake > 0.0f) air_hit(sc, path.o, path.d, path.flake, s);
    path.flake = 0.0f;
#else
    bool found = surface(sc, path.o, path.d, 1e30f, s, path.seg + 1e-7f, true);
#endif
    return path_met(sc, path, found, s, rng);
}

// The light that comes to a surface if nothing is in its way, which is found out later: that takes no random
// numbers, and nothing else is added to the path's light in between. Up to four lights, the sky and what glows.
struct Shadows {
    uint count;
    float cap;
    float3 from;
    struct { float3 way, light; float dist, many; uint turned; }
#ifdef BLEEDNER_FROST
        to[12];  // twice as many
#else
        to[6];
#endif
};
// Goes on from the surface it met. False where this way ends. `Queued`: the ways to lights are left in `later`, else they
// are walked here, as upstream does. A choice of the compiler's, as bleedner_trace is some 9 % slower if it leaves them for later.
template <bool Queued>
inline bool path_shade_as(const thread Scene &sc, thread Path &path, thread Hit &s, thread Rng &rng, thread Shadows &later) {
    later.count = 0u;
    constant Config &cfg = *sc.cfg;
    thread float3 &o = path.o, &d = path.d, &L = path.L, &beta = path.beta, &tint = path.tint;
    thread float3 &extinction = path.extinction, &albedo = path.albedo, &normal = path.normal;
    thread float &pdf = path.pdf, &blur = path.blur, &travel = path.travel, &seg = path.seg;
    thread uint &passes = path.passes, &bounce = path.bounce, &queued = path.queued, &splits = path.splits;
    thread bool &guide = path.guide, &opaque = path.opaque;
    uint nSamples = cfg.counts.y + uint(cfg.world.image.x > 0) + uint(cfg.counts.z > 0);
    float cap = bounce >= 2 ? cfg.params.y : 0.0f;
    bool counted = opaque && pdf == 0.0f;
    const device RawMat &raw = sc.materials[s.mat];
    float3 n = s.n;
    float fp = travel * cfg.params.z * (1.0f + 300.0f * blur);
    uint most = cfg.frame.w;
#ifdef BLEEDNER_FUR
    Mat m;
    if (s.strand) {
        m = strand_material(sc, s);
    } else {
        m = material_at(sc, raw, s.p, n, s.tri, d, fp, travel * cfg.params.z);
        m.strand = false;
#ifdef BLEEDNER_AIR
        m.flake = false;
        if (sc.air->wet > 0.0f) n = wet(*sc.air, m, s.p, n);
#endif
    }
#else
    Mat m = material_at(sc, raw, s.p, n, s.tri, d, fp, travel * cfg.params.z);
#endif
    if (blur > 0.0f && m.transmission <= 0.0f) {
        m.rough = max(m.rough,blur);
#ifdef BLEEDNER_FUR
        if (!m.strand)  // of a strand it is where the ray met it
#endif
        m.cc_a = max(m.cc_a,blur*blur);
    }
    if (dot(n,s.ng) < 0.0f) n = s.n;
    float eps = epsilon_at(s.p);
#ifdef BLEEDNER_BETTER
    // Each choice of the first bounces has a pair of numbers of its own.
    const bool even = bounce < 7u;
    const float which = even ? rng.pair_at(bounce, 0u).y : 0.0f;
#endif
    if (m.alpha < 1.0f && (m.alpha <= 0.0f || rng.f() >= m.alpha)) {
        if (++passes > 64) return false;
        // Advance the same ray past the cutout. Restarting at the rounded
        // hit point can count a large triangle twice and inflate coverage.
        seg = max(s.t + eps, as_type<float>(as_type<uint>(s.t) + 1u));
        return true;
    }
#ifdef BLEEDNER_AIR
    if (bounce == 0u) path.far = travel;
#endif
#ifdef BLEEDNER_FUR
    if (s.strand) {
        // What comes through this strand to the one before has been counted there, by visibility().
        if (path.fur) m.asp = 0.0f;
        ++path.more;
    }
    path.fur = s.strand;
    most += path.more;
#endif
    if (raw.fx.z > 0.0f && bounce < 2) {
        float r = clamp(raw.tex.w * 0.5f, 0.005f, 0.2f);
        Hit occlusion;
        if (surface(sc,s.p + s.ng * eps,BETTER(even ? cosine_sample(n, rng.pair_at(bounce, 5u)) : sample_diffuse(n COMMA rng), sample_diffuse(n,rng)),r,occlusion)) {
            float k = saturate(raw.fx.z * 2.0f * (1.0f - occlusion.t/r));
            m.base *= mix(float3(1),float3(0.3f,0.26f,0.2f),k);
            m.rough = mix(m.rough,1.0f,k);
        }
    }
    bool mirror = m.rough < 0.15f && (m.transmission > 0.5f || m.metallic > 0.5f || max3(m.base) < 0.03f);
    if (guide && (!mirror || bounce >= 3)) {
        albedo = tint*m.base;
        normal = n;
#ifdef BLEEDNER_FUR
        // Of a strand how far off it is, in pixels, as that tells it from others, and a mark no normal has.
        if (s.strand) normal = float3(log(travel) / cfg.params.z, 0.0f, 100.0f);
#endif
        guide = false;
    }
    if (max3(m.emit) > 0.0f && s.front && !counted) {
        float w = 1.0f;
        if (pdf > 0.0f && cfg.params.w > 0.0f) {
            float dt = s.t + glass_far(path.glass);
            float lpdf = lum(raw.emission.xyz)*dt*dt / (cfg.params.w*max(-dot(s.ng,d),1e-9f));
            w = power_heuristic(pdf,lpdf);
        }
        L += limit_energy(beta*m.emit*w,cap);
    }
    if (bounce >= most) return false;
    passes = 0;
    seg = 0.0f;
    float3 wo = -d;
#ifdef BLEEDNER_BETTER
    const float3 before = d;
#endif
    if (m.transmission > 0.0f && BETTER((even ? which : rng.f()), rng.f()) < m.transmission * (1.0f - m.metallic)) {
        // Follow the bumped normal for both smooth and rough dielectrics.
        bool smooth = m.rough <= 0.03f;
        float a = m.rough*m.rough;
        float eta = s.front ? m.ior : 1.0f/m.ior;
        float k = 1.0f/eta;
        float3 h = smooth ? n : dielectric_normal(n,wo,a,rng);
        float3 reflected, transmitted;
        bool refl = false;
        for (uint tries = 0; tries < 8; ++tries) {
            float ci = dot(wo,h);
            float fr = fresnel_dielectric(max(ci,0.0f),eta);
            float c2 = 1.0f - k*k*(1.0f-ci*ci);
            reflected = unit(h*(2.0f*ci)-wo);
            transmitted = unit(d*k+h*(k*ci-sqrt(max(0.0f,c2))));
            // Trace both directions for the first three sharp interactions.
            if (!opaque && smooth && splits < 3u && fr > 0.0f && fr < 1.0f &&
                c2 >= 0.0f && dot(reflected,s.ng) > 0.0f && dot(transmitted,s.ng) < 0.0f) {
                ++queued;
                path.split = {s.p+reflected*eps, reflected, beta*fr, extinction, bounce+1};
                ++splits;
                beta *= (1.0f-fr);
                break;
            }
            refl = c2 < 0.0f || rng.f() < fr;
            float3 wi = refl ? reflected : transmitted;
            // Resample a masked direction or one on the wrong side, as in render.rt.
            if (refl == (dot(wi,s.ng) > 0.0f) &&
                (smooth || rng.f() < smith_g1(abs(dot(wi,n)),a))) break;
            if (!smooth) h = dielectric_normal(n,wo,a,rng);
        }
        if (refl) {
            if (dot(reflected,s.ng) <= 0.0f) return false;
            d = reflected;
        } else {
            if (dot(transmitted,s.ng) >= 0.0f) return false;
            // Radiance scales by (n_i / n_t)^2 on transmission, including split paths.
            beta *= k*k;
            extinction = 0.0f;
            if (s.front) {
                if (raw.finish.w > 0.0f) extinction = -log(max(raw.color.xyz,1e-4f)) / raw.finish.w;
                else beta *= m.base;
                tint *= m.base;
            }
            d = transmitted;
        }
        o = s.p + d*eps;
        // Behind glass a path still finds lights, with the weight against picked ones that it has without the glass: through a
        // pane it goes on as before. Upstream drops what it finds there, and with it what a polished floor mirrors of a window.
        if (!opaque) pdf = 0.0f;
        else if (pdf > 0.0f) {
#ifdef BLEEDNER_BETTER
            // Where glass bends the way, the light picked straight on through it has its share by the direction before.
            uint of_sky = path.glass & 0xffffu;
            if (path.glass == 0u && smooth && cfg.world.image.x > 0u) of_sky = glass_pack(sky_density(sc, path, before));
            path.glass = glass_pack(glass_far(path.glass) + s.t) << 16 | of_sky;
#else
            path.glass += s.t;
#endif
        }
        ++bounce;
        return true;
    }

    if (guide) tint *= mix(float3(m.f0), m.base, m.metallic);
    if (raw.fx.w > 0.0f && s.front && max3(raw.sssRadius.xyz) > travel * cfg.params.z * 0.5f && !scatter(sc,raw,m,s,n,wo,beta,max3(raw.sssRadius.xyz) / (travel * cfg.params.z),bounce < 2u,rng BETTER(COMMA even && m.transmission <= 0.0f ? which : rng.f(),))) return false;
    float3 probs = lobe_probs(m,dot(n,wo));
    // Ways to lights start here, a little above the surface, and are aimed from here. Upstream aims them from the surface
    // itself: then one to a lamp of triangles that is near ends inside it, the lamp stands in its own light, and most of its
    // light on what is about it is missing.
    float3 po = s.p + s.ng * epsilon_at(s.p);
#ifdef BLEEDNER_FUR
    // Deep in fur one light, picked at random, stands for all.
    uint lights = cfg.counts.y, pick = 0u;
    bool few = m.strand && bounce > 0u && lights <= 4u;
    if (few) pick = uint(BETTER((even ? rng.pair_at(bounce, 3u).x : rng.f()), rng.f()) * float(lights));
#endif
#ifdef BLEEDNER_BETTER
    const bool sky_led = cfg.world.image.x > 0u && cfg.world.room.w > 1.0f;
    path.cell = LED_NONE;
#ifdef BLEEDNER_FUR
    if (sky_led && !m.strand) path.cell = led_region(s.p, n, cfg.pos.xyz);
#else
    if (sky_led) path.cell = led_region(s.p, n, cfg.pos.xyz);
#endif
    const float part = led_part(cfg.world, sc.pixels, path.cell);
#endif
    // Of more than four lights some are picked, by how much of the light at this place is about theirs:
    // two at the first surface, one after that, where the sky and the glowing triangles take turns too.
    uint picks = 0u, from = 0u;
    float guessed = 0.0f, passed = 0.0f, mark = 0.0f;
    bool turns = false;
    if (cfg.counts.y > 4u) {
        picks = bounce == 0u ? 2u : 1u;
        turns = bounce > 0u && nSamples == cfg.counts.y + 2u;
        nSamples = nSamples - cfg.counts.y + picks - uint(turns);
        for (uint i = 0; i < cfg.counts.y; ++i) guessed += light_share(sc.lights[i], m, s.p, n, wo);
        mark = BETTER(even ? rng.pair_at(bounce, 3u).x : rng.f(), rng.f());
    }
    later.from = po;
    later.cap = bounce >= 1 ? cfg.params.y : 0.0f;
    // All once more by frosted glass, if there is any.
    const uint straight = nSamples;
    if (frosted(cfg)) nSamples *= 2u;
    for (uint each = 0; each < nSamples; ++each) {
        const bool spread = each >= straight;
        const uint i = spread ? each - straight : each;
        if (i == 0u) from = 0u, passed = 0.0f;
        uint j = i;
        float many = 1.0f;
        if (i < picks) {
            // Evenly spread marks, so that two picks are seldom the same.
            float want = (float(i) + mark) / float(picks) * guessed, share = 0.0f;
            for (; from < cfg.counts.y; ++from) {
                share = light_share(sc.lights[from], m, s.p, n, wo);
                if (passed + share > want) break;
                passed += share;
            }
            if (from == cfg.counts.y) continue;
            j = from;
            many = guessed / (share * float(picks));
        } else if (picks > 0u) {
            j = i - picks + cfg.counts.y;
            if (turns) {
                j += uint(rng.f() < 0.5f);
                many = 2.0f;
            }
        }
        float3 way;
        float dist;
        uint turned;
#ifdef BLEEDNER_BETTER
        uint tile = LED_NONE;
        const float before = lum(L);
#endif
#ifdef BLEEDNER_FUR
        if (few && j < lights && j != pick) continue;
#endif
        float3 light = beta * direct_sample(sc,m,po,n,s.ng,wo,probs,rng,j,spread,way,dist,turned BETTER(COMMA even && !spread COMMA bounce COMMA i COMMA path.cell COMMA part COMMA tile,));
#ifdef BLEEDNER_FUR
        if (few && j < lights) light *= float(lights);
#endif
#ifdef BLEEDNER_BETTER
        if (max3(light) <= 0.0f && tile != LED_NONE) led_tell(cfg.world, sc.pixels, path.cell, 0u, tile, 0.0f);
#endif
        if (max3(light) <= 0.0f) continue;
        if constexpr (Queued) {
            later.to[later.count++] = {way, light, dist, many, turned};
        } else {
            light *= arrives(sc, po, way, dist, turned);
            // One light in place of many counts for them only after the limit.
            if (max3(light) > 0.0f) L += limit_energy(light, bounce >= 1 ? cfg.params.y : 0.0f) * many;
#ifdef BLEEDNER_BETTER
            if (tile != LED_NONE) led_tell(cfg.world, sc.pixels, path.cell, 0u, tile, (lum(L) - before) / max(lum(beta), 1e-9f));
#endif
        }
    }

#ifdef BLEEDNER_BETTER
    const float2 turn = even ? rng.pair_at(bounce, 1u) : float2(rng.f(), 0.0f);
#endif
    float r = BETTER(turn.x, rng.f());
    float3 wi;
#ifdef BLEEDNER_FUR
    if (m.strand) {
        blur = 0.6f;
        beta *= strand_sample(m,wo,rng,wi);
        // Lights were sampled for all of what a strand scatters, and are passed by after it.
        pdf = 0.0f;
    } else
#endif
    {
        float2 u = BETTER(turn, rng.pair());
#ifdef BLEEDNER_BETTER
        if (even) {
            // What picks the lobe says where in it, too: so its points stay evenly spread.
            float lo = r < probs.x ? 0.0f : r < probs.x + probs.y ? probs.x : probs.x + probs.y;
            float wide = r < probs.x ? probs.x : r < probs.x + probs.y ? probs.y : max(1.0f - probs.x - probs.y, 1e-9f);
            u.x = clamp((r - lo) / wide, 0.0f, 0x1.fffffep-1f);
        } else {
            u = rng.pair();
        }
#endif
        if (r < probs.x) {
            blur = 0.6f;
#ifdef BLEEDNER_BETTER
            if (u.x < part) wi = led_way(cfg.world, sc.pixels, path.cell, float2(u.x / part, u.y));
            else wi = cosine_sample(n, (u.x - part) / (1.0f - part), u.y);
#else
            wi = cosine_sample(n,u.x,u.y);
#endif
        } else {
            wi = sample_specular(m,n,wo,r>=probs.x+probs.y,u.x,u.y);
        }
        if (dot(wi,s.ng) <= 0.0f) return false;
        pdf = pdf_opaque(m,n,wo,wi,probs) BETTER(+ led_more(cfg.world COMMA sc.pixels COMMA path.cell COMMA part COMMA probs.x COMMA n COMMA wi),);
        if (pdf <= 1e-12f) return false;
        beta *= eval_opaque(m,n,wo,wi) / pdf;
#ifdef BLEEDNER_BETTER
        if (led_teaches(cfg.world) && path.cell != LED_NONE && path.tells < 6u) {
            path.told = {path.cell << 7 | led_way_tile(wi), lum(L), max(dot(n, wi), 0.0f) / (pdf * max(lum(beta), 1e-9f))};
            ++path.tells;
        }
#endif
    }
    opaque = true;
    path.glass = 0;
    o = po;
    d = wi;
    if (++bounce > 3) {
        float q = clamp(max3(beta),0.05f,0.95f);
        if (rng.f() > q) return false;
        beta /= q;
    }
    beta = limit_energy(beta,20.0f);
    return true;
}

inline bool path_shade(const thread Scene &sc, thread Path &path, thread Hit &s, thread Rng &rng) {
    Shadows none;
    return path_shade_as<false>(sc, path, s, rng, none);
}

inline bool path_step(const thread Scene &sc, thread Path &path, thread Rng &rng) {
    Hit s;
    return path_hit(sc, path, s, rng) && path_shade(sc, path, s, rng);
}

// Turns to a way that a split at glass left for later.
inline void path_turn(thread Path &path, const thread Branch &branch) {
    --path.queued;
#ifdef BLEEDNER_FUR
    path.fur = false;
#endif
    path.o = branch.origin;
    path.d = branch.direction;
    path.beta = branch.weight;
    path.extinction = branch.extinction;
    path.bounce = branch.bounce;
    path.pdf = path.blur = path.seg = 0.0f;
    path.glass = 0;
    path.passes = 0u;
    path.opaque = path.guide = false;
}

// Keep the path loop out of the sample loop. With both inlined on an M5 Max,
// accumulated guide normals varied between repeated runs of the same scene.
// The repeatability test covers the final filtered image.
__attribute__((noinline)) void trace_path(const thread Scene &sc, thread Path &path, thread Rng &rng) {
    Branch pending[3];
#ifdef BLEEDNER_BETTER
    struct { uint at; float was, by; } told[6];
#endif
    for (;;) {
        uint queued = path.queued;
#ifdef BLEEDNER_BETTER
        const uint tells = path.tells;
#endif
        bool more = path_step(sc, path, rng);
#ifdef BLEEDNER_BETTER
        if (path.tells > tells) told[tells] = {path.told.at, path.told.was, path.told.by};
        if (!more && path.tells > 0u) {
            // This way has ended: what each of its first bounces has found.
            for (uint i = 0; i < path.tells; ++i)
                led_tell(sc.cfg->world, sc.pixels, told[i].at >> 7, 1u, told[i].at & 127u, (lum(path.L) - told[i].was) * told[i].by);
            path.tells = 0u;
        }
#endif
        if (path.queued > queued) pending[queued] = path.split;
        if (more) continue;
        if (path.queued == 0u) return;
        path_turn(path, pending[path.queued - 1u]);
    }
}

inline void camera_ray(constant Config &cfg, uint2 xy, float aspect, thread Rng &rng, thread Path &path) {
    float2 uv = (float2(xy)+rng.pair()) / float2(cfg.frame.xy) * 2.0f - 1.0f;
    float3 delta = cfg.right.xyz * (uv.x*aspect) - cfg.up.xyz * uv.y;
    float3 o = cfg.pos.xyz;
    float3 d = cfg.forward.xyz;
    if (cfg.forward.w > 0.0f) {
        o += delta * cfg.forward.w;
    } else {
        d = unit(d + delta * cfg.pos.w);
        if (cfg.right.w > 0.0f) {
            float3 focus = o + d * (cfg.up.w / dot(d,cfg.forward.xyz));
            float radius = cfg.right.w * 0.5f * sqrt(rng.f());
            float angle = 2.0f * PI * rng.f();
            o += radius * (cfg.right.xyz*cos(angle) + cfg.up.xyz*sin(angle));
            d = unit(focus - o);
        }
    }
    path_start(path, o, d);
#ifdef BLEEDNER_BETTER
    rng.dim = 24u;  // behind the camera only pair_at() has even pairs
#endif
}

// The brightest channel of a sample, cut at white, for finish_edge().
inline float sample_lit(const thread Path &path, float exposure) {
    return path.missed || !all(isfinite(path.L)) ? 0.0f : saturate(max3(path.L) * exposure);
}

inline void add_sample(const thread Path &path, thread Output &sum, thread uint &hits) {
    if (path.missed) return;
    ++hits;
    float3 c = path.L, albedo = path.albedo, normal = path.normal;
    if (!all(isfinite(c))) c = 0.0f;
    if (!all(isfinite(albedo))) albedo = 0.0f;
    if (!all(isfinite(normal))) normal = 0.0f;
    sum.color.xyz += c;
    sum.squares.xyz += float3(dot(c,c), dot(albedo,albedo), dot(normal,normal));
    sum.albedo.xyz += albedo;
    sum.normal.xyz += normal;
}

// What earlier launches found for a pixel, and leaving it to later ones.
inline void pixel_start(constant Config &cfg, uint id, const device Output *outputs, uint4 job, const device uint *hitCounts,
                        thread Output &sum, thread uint &hits, thread Rng &rng) {
    sum = {};
    if (job.x != 0u) sum = outputs[id];
    hits = job.x;
    if (cfg.options.w != 0u && job.x != 0u) hits = hitCounts[id];
    rng.init(cfg.options.xy,id,job.x,as_type<uint2>(float2(sum.albedo.w,sum.normal.w)));
}
inline void pixel_end(constant Config &cfg, uint id, device Output *outputs, uint4 job, device uint *hitCounts,
                      thread Output &sum, uint hits, const thread Rng &rng) {
    if (job.x + job.y == cfg.frame.z) {
        // Average over hits only for straight (unassociated) alpha.
        sum.albedo.w = 1.0f / float(max(hits, 1u));
        sum.normal.w = float(hits);
    } else {
        if (cfg.options.w != 0u) hitCounts[id] = hits;
        sum.albedo.w = as_type<float>(uint(rng.state));
        sum.normal.w = as_type<float>(uint(rng.state >> 32));
    }
    outputs[id] = sum;
}

kernel void trace_pixels(constant Config &cfg [[buffer(0)]],
                         const device float4 *vertices [[buffer(1)]],
                         const device Attr *attrs [[buffer(2)]],
                         const device float4 *edges [[buffer(3)]],
                         const device RawMat *materials [[buffer(4)]],
                         const device Light *lights [[buffer(5)]],
                         const device Emitter *emitters [[buffer(6)]],
                         const device ImageInfo *info [[buffer(7)]],
                         const device float4 *pixels [[buffer(8)]],
                         primitive_acceleration_structure geometry [[buffer(9)]],
                         device Output *outputs [[buffer(10)]],
                         constant uint4 &job [[buffer(11)]],
                         device uint *hitCounts [[buffer(12)]],
                         float exposure,
#ifdef BLEEDNER_AIR
                         device const Air *air, device float *depth,
#endif
                         uint2 tid [[thread_position_in_grid]]) {
    uint2 xy = tid + job.zw;
    if (any(xy >= cfg.frame.xy)) return;
    uint id = xy.y * cfg.frame.x + xy.x;
    Scene sc = {&cfg,vertices,attrs,edges,materials,lights,emitters,info,pixels,geometry};
#ifdef BLEEDNER_AIR
    sc.air = air;
#endif
    Output sum;
    uint hits;
    Rng rng;
    pixel_start(cfg, id, outputs, job, hitCounts, sum, hits, rng);
    float aspect = float(cfg.frame.x)/float(cfg.frame.y);
    Path path;
    ASIDE float lit = 0.0f, gain = exposure;
    for (uint s = job.x; s < job.x + job.y; ++s) {
        rng.start(s);
        camera_ray(cfg, xy, aspect, rng, path);
#ifdef BLEEDNER_AIR
        float along = dot(path.d, cfg.forward.xyz);
        trace_path(sc, path, rng);
        // Where fog hides all, what falls does not go behind it.
        if (s < air->depths) depth[ulong(id) * air->depths + s] = path.far < 0.0f ? 1e30f : path.far * along;
#else
        trace_path(sc, path, rng);
#endif
        add_sample(path, sum, hits);
        lit = lit + sample_lit(path, gain);
    }
    sum.squares.w += lit;
    pixel_end(cfg, id, outputs, job, hitCounts, sum, hits, rng);
}
