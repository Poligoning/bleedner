// Patterns with a colour, a gloss and a height of their own, and materials that lie over others: src/rich.blood in single precision.
// Only for kernels with BLEEDNER_LOOKS, as scenes without them should not pay for it. The comments on what is what are there.
#ifdef BLEEDNER_LOOKS
enum : uint { SH_CRACKS = 14, SH_RUST, SH_TIMBER, SH_VEINS, SH_BRICKS, SH_COBBLES, SH_TILES, SH_SHINGLES, SH_BARK };
enum : uint { LAY_BOX = 0, LAY_TURNED, LAY_BALL };
enum : uint { OVER_PATCHES = 0, OVER_EDGES, OVER_GAPS, OVER_UP, OVER_TOP, OVER_BOTTOM };

struct Rich { float3 base, glow, slope; float rough, metal, low; };
struct Slab { float3 u, v; float x, y, w, h, row, col; };
struct Stone { float3 away; float d, id; };

inline float4 rich_seed(long3 c) {
    ulong h = (ulong(c.x) * 73856093ul) ^ (ulong(c.y) * 19349663ul) ^ (ulong(c.z) * 83492791ul);
    h = (h ^ (h >> 33)) * 0xff51afd7ed558ccdul;
    h = (h ^ (h >> 33)) * 0xc4ceb9fe1a85ec53ul;
    h ^= h >> 33;
    return float4(float(h & 0xfffful), float((h >> 16) & 0xfffful), float((h >> 32) & 0xfffful), float(h >> 48)) * (1.0f / 65536.0f);
}

CALLED_RICH Stone rich_stone(float3 q) {
    float3 cell = floor(q);
    long3 c0 = long3(clamp(cell, -4.6e18f, 4.6e18f));
    float3 t = q - cell, p = 0.0f;
    float best = 1e9f, id = 0.0f;
    uint at = 0u;
    ROLLED for (uint i = 0u; i < 27u; ++i) {
        long3 k = long3(long(i / 9u) - 1, long(i / 3u % 3u) - 1, long(i % 3u) - 1);
        float4 s = rich_seed(c0 + k);
        float3 e = float3(k) - t + s.xyz;
        float d = dot(e, e);
        if (d < best) best = d, at = i, id = s.w, p = e;
    }
    float far = 1e9f;
    float3 away = float3(0.0f, 0.0f, 1.0f);
    ROLLED for (uint i = 0u; i < 27u; ++i) {
        if (i == at) continue;
        long3 k = long3(long(i / 9u) - 1, long(i / 3u % 3u) - 1, long(i % 3u) - 1);
        float3 o = float3(k) - t + rich_seed(c0 + k).xyz, e = o - p;
        float l = dot(e, e);
        if (l <= 1e-12f) continue;
        float3 n = e * rsqrt(l);
        float d = 0.5f * dot(n, o + p);
        if (d < far) far = d, away = -n;
    }
    Stone r;
    r.d = max(far, 0.0f), r.away = away, r.id = id;
    return r;
}

// Noise by a call, so that it is there once.
CALLED_RICH float4 rich_noise(float3 p) { return mat_noise(p); }

inline float3 rich_stray(float3 q, float f, float k) {
    float3 p = q * f;
    return q + (float3(rich_noise(p).w, rich_noise(p + float3(17.3f, 5.1f, 9.7f)).w, rich_noise(p + float3(3.7f, 29.9f, 14.2f)).w) - 0.5f) * k;
}

// smoothstep() with its ends in any order.
inline float rich_rise(float a, float b, float x) {
    float t = saturate((x - a) / (b - a));
    return t*t*(3.0f - 2.0f*t);
}
inline float rich_shoulder(float d, float wide, float high) { return 2.0f*high/wide*(1.0f - saturate(d/wide)); }
inline float3 rich_upright(float3 v, uint axis, bool back) {
    return axis == 0u ? v : (axis == 1u) != back ? float3(v.y, v.z, v.x) : float3(v.z, v.x, v.y);
}
inline float rich_chance(float x, float y, float z) { return mat_hash(long(x), long(y), long(z)); }

inline Slab rich_slab(float4 lay, float low, float3 p, float3 n, float scale, float w0, float h0, float shift) {
    uint kind = uint(lay.x), axis = uint(lay.y);
    p = rich_upright(p, axis, false);
    n = rich_upright(n, axis, false);
    low *= scale;
    float nr = length(n.xy);
    Slab s;
    if (kind == LAY_BALL || (kind == LAY_TURNED && nr > 0.3f)) {
        bool ball = kind == LAY_BALL;
        float h = h0, v, r = 0.0f, lean = 0.0f, big = lay.z * scale;
        float3 out = n;
        if (ball) {
            out = unit(float3(p.xy, p.z - lay.w*scale));
            h = big * PI / max(floor(big*PI/h0 + 0.5f), 2.0f);
            v = (atan2(out.z, length(out.xy)) + 0.5f*PI) * big;
        } else {
            r = dot(p.xy, n.xy) / nr;
            lean = r < 0.0f ? n.z : -n.z;
            r = abs(r);
            v = (p.z + low) * lay.w;
        }
        float row = floor(v / h), mid = (row + 0.5f)*h;
        float rc = ball ? big * sin(clamp(mid/big, 0.0f, PI)) : max(r + (mid - v)*lean, 0.0f);
        float many = max(floor(rc*2.0f*PI/w0 + 0.5f), 3.0f);
        float w = max(ball ? big*length(out.xy) : r, 1e-6f) * 2.0f*PI / many;
        float t = (atan2(p.y, p.x) / (2.0f*PI) + 0.5f)*many + fract(row*shift), col = floor(t);
        float2 a = p.xy / max(length(p.xy), 1e-9f);
        float level = max(length(out.xy), 1e-6f);
        s.x = (t - col)*w, s.y = v - row*h, s.w = w, s.h = h, s.row = row, s.col = col >= many ? col - many : col;
        s.u = rich_upright(float3(-a.y, a.x, 0.0f), axis, true);
        s.v = rich_upright(float3(-out.z*out.xy/level, level), axis, true);
        return s;
    }
    float x, y, w = w0, extra = 0.0f, across = 0.0f;
    float3 u = float3(1.0f, 0.0f, 0.0f), up = float3(0.0f, 1.0f, 0.0f);
    if (nr < 0.3f) {
        x = p.x + lay.z*scale, y = p.y + lay.w*scale, across = 2.0f*lay.z*scale;
    } else {
        const float step = PI / 24.0f;
        float turn = floor(atan2(n.x, -n.y)/step + 0.5f) * step;
        u = float3(cos(turn), sin(turn), 0.0f);
        y = (p.z + low) / max(floor(nr*8.0f + 0.5f)/8.0f, 0.25f);
        if (abs(u.x) > 0.999f) {
            u = float3(1.0f, 0.0f, 0.0f), x = p.x + lay.z*scale, across = 2.0f*lay.z*scale;
        } else if (abs(u.y) > 0.999f) {
            u = float3(0.0f, 1.0f, 0.0f), x = p.y + lay.w*scale, across = 2.0f*lay.w*scale, extra = shift;
        } else {
            x = dot(p, u);
        }
        up = float3(-n.z*n.xy/nr, nr);
    }
    if (kind == LAY_BOX && across > w0*0.7f) w = across / floor(across/w0 + 0.5f);
    float row = floor(y/h0), t = x/w + fract(row*shift + extra), col = floor(t);
    s.x = (t - col)*w, s.y = y - row*h0, s.w = w, s.h = h0, s.row = row, s.col = col + floor(u.y*64.0f + 0.5f);
    s.u = rich_upright(u, axis, true), s.v = rich_upright(up, axis, true);
    return s;
}

inline float3 rich_luck(float col, float row) {
    float a = rich_chance(col, row, 31.0f), b = mat_again(a);
    return float3(a, b, mat_again(b + 0.137f));
}

// mat_fbm(), where of what is finer than the footprint only the mean counts, as fbm_d() in shade.blood has it.
CALLED_RICH float4 rich_fbm(float3 q, uint octaves, float fp) {
    float4 sum = 0.0f;
    float a = 0.5f, f = 1.0f;
    ROLLED for (uint i = 0u; i < octaves; ++i) {
        float4 v = f*fp <= 2.0f ? rich_noise(q) : float4(0.0f, 0.0f, 0.0f, 0.5f);
        sum += float4(v.xyz*(a*f), v.w*a);
        q = q*2.03f + float3(1.7f, 9.2f, 3.1f);
        a *= 0.5f, f *= 2.03f;
    }
    return sum / (1.0f - 2.0f*a);
}

// The pattern of m at p on a face that faces n.
CALLED_RICH Rich rich_at(const device RawMat &m, float3 p, float3 n, float fp0) {
    uint k = uint(m.pattern.x);
    float scale = m.secondary.w, fp = fp0*scale, low = m.how.x;
    float3 q = p*scale + 1.234e-4f, color = m.color.xyz, color2 = m.secondary.xyz;
    Rich o;
    o.base = color, o.glow = 1.0f, o.slope = 0.0f, o.rough = m.pbr.y, o.metal = m.pbr.x, o.low = 0.0f;
    if (k == SH_CRACKS) {
        Stone c = rich_stone(rich_stray(q, 1.7f, 0.45f));
        float w = (0.025f + 0.06f*rich_noise(q*0.9f + 5.0f).w) * (1.0f - 0.9f*rich_rise(0.66f, 0.78f, rich_noise(q*0.7f + 11.0f).w));
        float line = 1.0f - rich_rise(w*0.45f, w + fp, c.d);
        Stone fine = rich_stone(rich_stray(q*2.6f + 31.0f, 1.3f, 0.5f));
        float some = rich_rise(0.58f, 0.72f, rich_noise(q*1.1f + 23.0f).w);
        float thin = (1.0f - rich_rise(0.008f, 0.035f + fp*2.6f, fine.d)) * some;
        float4 rock = rich_fbm(q*3.0f, 5, fp*3.0f);
        float dark = max(line, thin*0.8f);
        o.base = mix(color*(0.55f + 0.9f*rock.w), color2, dark);
        float hot = line * (1.0f - saturate(c.d / max(w, 1e-6f))), near = 1.0f - rich_rise(0.0f, 0.05f + w*3.0f, c.d);
        o.glow = mix(float3(1.0f, 0.16f, 0.03f), float3(1.0f), hot)*(line*(0.35f + 0.65f*hot)) + float3(1.0f, 0.1f, 0.01f)*(0.05f*near*near)
               + float3(1.0f, 0.2f, 0.04f)*(0.25f*thin);
        o.slope = c.away*rich_shoulder(c.d, w*2.0f + 0.1f, 0.1f) + fine.away*(rich_shoulder(fine.d, 0.12f, 0.02f)*some*2.6f) + rock.xyz*(3.0f*0.05f);
        o.low = line;
        o.rough += (1.0f - o.rough)*0.5f*dark;
    } else if (k == SH_RUST) {
        float4 big = rich_fbm(q, 6, fp), fine = rich_fbm(q*7.0f + 3.0f, 4, fp*7.0f);
        float much = m.pattern.z > 0.0f ? m.pattern.z : 0.5f, c = 0.72f - 0.44f*saturate(much), v = big.w + 0.16f*(fine.w - 0.5f);
        float a = rich_rise(c - 0.02f, c + 0.02f + fp*0.3f, v);
        float t = rich_fbm(q*3.1f + 7.0f, 5, fp*3.1f).w + 0.5f*(fine.w - 0.5f);
        float3 rust = mix(mix(color*0.22f, color, rich_rise(0.33f, 0.56f, t)), color*float3(1.5f, 2.0f, 2.2f), 0.8f*rich_rise(0.56f, 0.74f, t));
        rust *= 0.45f + 0.55f*rich_rise(c, c + 0.09f, v);
        float stain = rich_rise(c - 0.13f, c, v)*(1.0f - a);
        float3 bare = color2*(0.86f + 0.28f*fine.w)*mix(float3(1.0f), float3(0.62f, 0.42f, 0.3f), stain*0.8f);
        o.base = mix(bare, rust, a);
        o.metal = (1.0f - a)*(1.0f - 0.5f*stain);
        o.rough = mix(o.rough + 0.25f*(fine.w - 0.5f) + 0.25f*stain, 0.93f, a);
        o.slope = fine.xyz*(7.0f*0.03f*a) + big.xyz*(0.9f*a*(1.0f - a));
    } else if (k == SH_TIMBER) {
        float3 ax = m.grain.xyz, ay = unit(cross(m.thin.xyz, ax)), az = cross(ax, ay);
        float3 g = float3(dot(q, ax), dot(q, ay), dot(q, az));
        float2 board = float2(1.0f, 0.0f);
        if (m.pattern.z != 0.0f) {
            float3 b = g / scale;
            board = mat_planks(b, m.pattern.z, fp0);
            g = b*scale;
        }
        float r = length(float2(g.y + 2.6f, g.z*1.2f + 1.1f)) + 0.55f*rich_fbm(g*float3(0.22f, 0.6f, 0.6f), 3, fp).w + 0.05f*rich_noise(g*float3(0.7f, 3.0f, 3.0f)).w;
        float f = r*7.0f, ring = fract(f), wide = rich_rise(1.4f, 0.35f, fp*7.0f);
        float late = rich_rise(0.25f, 0.9f, ring)*rich_rise(1.0f, 0.93f, ring)*(0.55f + 0.45f*rich_chance(floor(f), 5.0f, 9.0f));
        late = late*wide + 0.28f*(1.0f - wide);
        float near = rich_rise(0.12f, 0.03f, fp);
        float4 hair = rich_noise(g*float3(0.7f, 26.0f, 26.0f));
        float fibre = (hair.w*0.6f + rich_noise(g*float3(1.8f, 85.0f, 85.0f)).w*0.4f - 0.5f)*near;
        float pore = rich_rise(0.72f, 0.86f, rich_noise(g*float3(3.5f, 70.0f, 70.0f)).w)*near;
        o.base = mix(color, color2, saturate(0.9f*late + 0.55f*fibre))*(board.x*(1.0f - 0.4f*pore)*(1.0f - 0.8f*board.y));
        o.rough += 0.12f*(0.4f - late) + 0.15f*pore + (0.9f - m.pbr.y)*board.y;
        float3 s = hair.xyz*float3(0.7f, 26.0f, 26.0f)*(0.006f*near);
        o.slope = ax*s.x + ay*s.y + az*s.z;
        o.low = board.y;
    } else if (k == SH_VEINS) {
        float3 way = float3(0.62f, 0.35f, 0.702f), w = rich_stray(q, 0.7f, 0.9f);
        w -= way*(dot(w, way)*0.76f);
        float cloud = rich_fbm(w*0.7f, 4, fp).w, t = 0.0f, soft = 0.0f;
        const float3 size = float3(0.9f, 1.9f, 4.1f), wide = float3(0.06f, 0.034f, 0.022f), dark = float3(0.95f, 0.65f, 0.4f);
        ROLLED for (uint i = 0u; i < 3u; ++i) {
            float f = size[i];
            float4 v = rich_fbm(w*f + float(i)*13.7f, 2, fp*f);
            float d = abs(v.w - 0.5f) / max(length(v.xyz), 0.35f), here = rich_noise(q*(0.9f*f) + 41.0f + float(i)*7.0f).w;
            float line = wide[i]*(0.35f + 1.3f*here), on = rich_rise(0.3f, 0.62f, here)*dark[i];
            t = max(t, (1.0f - rich_rise(0.0f, line + fp*f, d))*on);
            if (i == 0u) soft = (1.0f - rich_rise(0.0f, 0.3f, d))*on*0.28f;
        }
        o.base = mix(color, color2, saturate(t + soft*(1.0f - t)))*(1.0f - 0.3f*max(cloud - 0.5f, 0.0f));
        o.rough += 0.06f*t;
    } else if (k == SH_COBBLES) {
        Stone c = rich_stone(rich_stray(q, 1.6f, 0.3f));
        float b = mat_again(c.id), s = rich_rise(0.035f, 0.085f + fp, c.d), near = rich_rise(1.2f, 0.3f, fp);
        float4 face = rich_fbm(q*3.3f + c.id*50.0f, 5, fp*3.3f);
        float3 own = color*((0.6f + 0.75f*c.id)*(0.5f + face.w))*float3(1.04f - 0.08f*b, 1.0f, 0.94f + 0.12f*b);
        own *= 0.55f + 0.45f*rich_rise(0.03f, 0.26f, c.d);
        o.base = mix(color2*(0.5f + face.w), own, s);
        o.rough = min(o.rough + 0.2f*(face.w - 0.5f) + 0.1f*(1.0f - s), 1.0f);
        o.slope = (c.away*rich_shoulder(c.d, 0.34f, 0.2f) + face.xyz*(3.3f*(0.03f + 0.03f*s)))*near;
        o.low = 1.0f - rich_rise(0.03f, 0.2f, c.d);
    } else if (k == SH_BARK) {
        float3 ax = rich_upright(float3(0.0f, 0.0f, 1.0f), uint(m.lay.y), true);
        float along = dot(q, ax);
        if (abs(dot(n, ax)) > 0.9f && uint(m.lay.x) != LAY_BALL) {
            float3 side = q - ax*along;
            float f = (length(side) + 0.48f*(rich_fbm(q*0.8f, 3, fp).w - 0.5f))*7.0f;
            float late = rich_rise(0.3f, 0.9f, fract(f))*rich_rise(1.0f, 0.92f, fract(f))*rich_rise(1.5f, 0.4f, fp*7.0f);
            o.base = mix(float3(0.5f, 0.33f, 0.18f), float3(0.25f, 0.13f, 0.06f), 0.7f*late)*(0.7f + 0.6f*rich_noise(q*5.0f).w);
            o.rough = 0.85f;
            o.slope = unit(side)*(late*0.1f);
            return o;
        }
        float3 t = rich_stray(q, 1.1f, 0.7f);
        Stone c = rich_stone((t - ax*(dot(t, ax)*0.74f))*1.7f);
        float4 rough = rich_fbm((q - ax*(along*0.8f))*5.0f + c.id*20.0f, 5, fp*5.0f);
        float deep = 1.0f - rich_rise(0.0f, 0.24f, c.d + 0.1f*(rough.w - 0.5f)), b = mat_again(c.id);
        float moss = rich_rise(0.56f, 0.72f, rich_fbm(q*0.8f + 19.0f, 4, fp).w);
        o.base = mix(color*((0.7f + 0.5f*c.id)*(0.45f + 1.1f*rough.w)), color2, deep*0.93f)*mix(float3(1.0f), float3(0.9f, 1.0f + 0.1f*b, 0.8f), moss);
        float3 away = c.away - ax*(dot(c.away, ax)*0.74f), rs = rough.xyz - ax*(dot(rough.xyz, ax)*0.8f);
        o.slope = (away*(1.7f*rich_shoulder(c.d, 0.27f, 0.19f)) + rs*(5.0f*0.05f))*rich_rise(1.0f, 0.2f, fp);
        o.low = deep;
    } else if (k == SH_BRICKS) {
        float3 ax = rich_upright(float3(0.0f, 0.0f, 1.0f), uint(m.lay.y), true);
        bool top = abs(dot(n, ax)) > 0.95f && uint(m.lay.x) != LAY_BALL;
        Slab s = rich_slab(m.lay, low, p*scale, n, scale, 2.0f, top ? 1.0f : 0.625f, 0.5f);
        float3 luck = rich_luck(s.col, s.row);
        float4 face = rich_fbm(q*4.5f + luck.x*30.0f, 4, fp*4.5f);
        float l = s.x, r = s.w - s.x, b = s.y, t = s.h - s.y, e = min(min(l, r), min(b, t));
        float3 way = e == l ? s.u : e == r ? -s.u : e == b ? s.v : -s.v;
        e += 0.05f*(rich_noise(q*6.0f).w - 0.5f);
        float on = rich_rise(0.05f, 0.085f + fp*0.7f, e), near = rich_rise(0.9f, 0.25f, fp);
        float tone = (0.72f + 0.5f*luck.x)*(luck.y > 0.92f ? 0.5f : 1.0f);
        float3 own = color*(tone*(0.6f + 0.8f*face.w))*float3(1.0f, 1.06f - 0.16f*luck.y, 1.08f - 0.22f*luck.z);
        o.base = mix(color2*(0.72f + 0.4f*face.w), own, on*near + 0.84f*(1.0f - near));
        o.rough = mix(0.95f, o.rough, on);
        o.slope = (way*rich_shoulder(e - 0.04f, 0.09f, 0.05f) + face.xyz*(4.5f*0.012f) + (s.u*(luck.y - 0.5f) + s.v*(luck.z - 0.5f))*(0.06f*on))*near;
        o.low = 1.0f - rich_rise(0.04f, 0.13f, e);
    } else if (k == SH_TILES) {
        Slab s = rich_slab(m.lay, low, p*scale, n, scale, 1.0f, 1.25f, 1.0f);
        float3 luck = rich_luck(s.col, s.row);
        float4 face = rich_fbm(q*4.0f + luck.x*30.0f, 4, fp*4.0f);
        float near = rich_rise(0.8f, 0.2f, fp), a = s.x/s.w*2.0f*PI, back = sqrt(max(0.5f - 0.5f*cos(a), 0.0f));
        float under = rich_rise(s.h - 0.22f, s.h, s.y), lip = 1.0f - rich_rise(0.0f, 0.07f, s.y);
        float old = rich_rise(0.52f, 0.72f, rich_fbm(q*0.9f + 3.0f, 5, fp).w);
        float3 own = color*((0.72f + 0.55f*luck.x)*(0.6f + 0.8f*face.w))*float3(1.0f, 1.08f - 0.2f*luck.y, 1.1f - 0.3f*luck.y);
        o.base = mix(own, color2, 0.55f*old)*((1.0f - 0.75f*under*near)*(1.0f - 0.7f*near*(1.0f - rich_rise(0.0f, 0.55f, back))));
        o.slope = (s.u*(0.3f*PI*sin(a)/s.w) + s.v*(1.5f*lip - 0.1f) + face.xyz*(4.0f*0.012f))*near;
        o.rough += 0.15f*old;
        o.low = max(under, 1.0f - rich_rise(0.0f, 0.25f, back));
    } else if (k == SH_SHINGLES) {
        Slab s = rich_slab(m.lay, low, p*scale, n, scale, 0.75f, 0.8f, 0.37f);
        float left = (rich_chance(s.col, s.row, 7.0f) - 0.5f)*0.45f*s.w, right = s.w + (rich_chance(s.col + 1.0f, s.row, 7.0f) - 0.5f)*0.45f*s.w;
        float x = s.x, whole = s.w;
        if (x < left) s.col -= 1.0f, s.w = left + whole, s.x = x - left + s.w;
        else if (x > right) s.col += 1.0f, s.x = x - right;
        else s.x = x - left, s.w = right - left;
        float3 luck = rich_luck(s.col, s.row);
        float near = rich_rise(0.7f, 0.18f, fp), y = s.y - 0.09f*luck.z;
        if (y < 0.0f) y += s.h;
        float4 hair = rich_noise(float3(s.x*11.0f + luck.x*90.0f, s.y*0.9f, luck.y*70.0f + s.row));
        float gap = (1.0f - rich_rise(0.008f, 0.03f + fp, min(s.x, s.w - s.x)))*near;
        float under = rich_rise(s.h - 0.2f, s.h, y), lip = 1.0f - rich_rise(0.0f, 0.05f, y), old = rich_fbm(q*0.8f, 4, fp).w;
        o.base = mix(color, color2, saturate(luck.y*0.8f + 0.7f*(old - 0.5f)))
               * ((0.6f + 0.65f*luck.x)*(0.72f + 0.56f*hair.w)*(1.0f - 0.7f*under*near)*(1.0f - 0.85f*gap));
        o.slope = (s.u*(hair.x*11.0f*0.012f + (luck.y - 0.5f)*0.1f) + s.v*(1.4f*lip - 0.07f))*near;
        o.low = max(gap, under);
    }
    return o;
}

inline float rich_covers(const device RawMat &o, float low_half, float3 p, float up, float edge, float low, float fp) {
    uint w = uint(o.how.y);
    float much = o.how.z, k = 1.0f / max(o.how.w, 1e-9f), more = 1.0f - much;
    const float f = w == OVER_EDGES ? k*1.3f : k;
    float v = rich_fbm(p*f + 7.7f, 5, fp*f).w - 0.5f;
    if (w == OVER_PATCHES) return rich_rise(-0.025f, 0.025f, v - (more - 0.5f)*0.56f);
    float h = 0.5f*p.z/max(low_half, 1e-9f);
    float t = w == OVER_TOP ? 0.5f + h + v*0.5f : w == OVER_BOTTOM ? 0.5f - h + v*0.5f : w == OVER_UP ? up + v*1.1f
            : w == OVER_GAPS ? low*0.8f + v*0.9f : edge + v*1.3f*min(edge*6.0f, 1.0f);
    return rich_rise(more - 0.06f, more + 0.06f, t)
         * (w == OVER_EDGES ? rich_rise(0.0f, 0.1f, edge) : w == OVER_GAPS ? rich_rise(0.0f, 0.2f, low + much - 0.5f) : 1.0f);
}

inline float3 rims_bend(const device float4 *edges, uint edge, uint many, float3 n, float3 p, float3 dist, float fine);

// At p on triangle tri, the way it faces. Gives how near an edge is, if the material has a layer there: edge_near() in rich.blood.
inline float rich_face(const device float4 *vertices, const device Attr *attrs, const device float4 *edges, const device RawMat &raw, uint tri, float3 p, thread float3 &face) {
    const device Attr &at = attrs[tri];
    const device float4 *v = vertices + 3u * tri;
    float3 e1 = v[1].xyz - v[0].xyz, e2 = v[2].xyz - v[0].xyz, q = p - v[0].xyz, z = cross(e1, e2);
    face = unit_or_z(z);
    const uint edge = as_type<uint>(at.n1.w);
    if (raw.how.y == 0.0f || edge == 0xffffffffu) return 0.0f;
    const uint many = as_type<uint>(edges[3u*edge + 1u].w);
    if (many == 0u) return 0.0f;
    float2 uv = float2(dot(cross(q, e2), z), dot(cross(e1, q), z)) / max(dot(z, z), 1e-30f);
    float3 even = unit(at.n0.xyz*(1.0f - uv.x - uv.y) + at.n1.xyz*uv.x + at.n2.xyz*uv.y);
    float3 round = rims_bend(edges, edge, many, even, p, float3(0.0f), 0.0f);
    return min(sqrt(max((1.0f - min(abs(dot(round, even)), 1.0f))*3.414f, 0.0f)), 1.0f);
}

// How light each of many lines side by side is: lines() in rich.blood.
inline float rich_lines(float x, float y, float px, float py, float k) {
    float a = floor(x), b = floor(y);
    float a1 = px > 0.0f && a + 1.0f >= px ? 0.0f : a + 1.0f, b1 = py > 0.0f && b + 1.0f >= py ? 0.0f : b + 1.0f;
    float t = x - a, u = y - b;
    t = t*t*(3.0f - 2.0f*t), u = u*u*(3.0f - 2.0f*u);
    return mix(mix(rich_chance(a, b, k), rich_chance(a1, b, k), t), mix(rich_chance(a, b1, k), rich_chance(a1, b1, k), t), u) - 0.5f;
}

CALLED_RICH float rich_groove(float x, float y, float f, float px, float length_, float py, float fp) {
    const float3 size = float3(0.3f, 1.0f, 3.1f), much = float3(0.26f, 0.62f, 0.9f);
    float sum = 0.0f;
    ROLLED for (uint i = 0u; i < 3u; ++i) {
        float g = f*size[i], near = 1.0f - rich_rise(0.3f, 0.8f, fp*g);
        if (near <= 0.0f) continue;
        float n = floor(px*size[i] + 0.5f);
        sum += near*much[i]*rich_lines(px > 0.0f ? x*n : x*g, y*length_, n, py, 61.0f + float(i));
    }
    return sum;
}

// The grooves of brushed metal: brushed() in rich.blood.
CALLED_RICH void rich_brushed(const device RawMat &m, float strength, float3 p, float3 n, thread float3 &nn, thread Mat &x, float fp) {
    const uint kind = uint(m.lay.x), brush = m.images.w & 255u;
    const float from_axis = length(p.xy);
    const bool upright = kind != LAY_BOX && m.lay.y == 0.0f;
    if (brush > 0u) x.bt = brush == 1u ? float3(p.xy*nn.z, -dot(p.xy, nn.xy)) : float3(-p.y, p.x, 0.0f);
    float calm = 1.0f, middle = 1.0f;
    if (brush > 0u || kind == LAY_BALL) {
        const float part = from_axis / max(kind == LAY_BOX ? min(m.lay.z, m.lay.w) : m.lay.z, 1e-9f);
        calm = rich_rise(0.0f, 0.22f, part);
        middle = rich_rise(0.01f, 0.07f, part);
        x.asp = 1.0f + (x.asp - 1.0f)*calm;
    }
    const float scale = abs(m.secondary.w), much = strength * min(m.finish.z*1.25f, 1.0f);
    if (much <= 0.0f || fp*scale*12.0f > 0.8f) return;
    const float f = scale*40.0f, turn = atan2(p.y, p.x)/(2.0f*PI) + 0.5f, level = min(n.z*n.z, 1.0f);
    float v;
    if (brush == 1u) {
        v = rich_groove(from_axis, turn, f, 0.0f, 5.0f, 5.0f, fp)*sqrt(level) + rich_groove(p.z, turn, f, 0.0f, 5.0f, 5.0f, fp)*sqrt(1.0f - level);
        v *= middle;
    } else if (brush == 2u || (upright && level < 0.98f)) {
        float many = max(floor(2.0f*PI*f*max(m.lay.z*0.6f, 1e-9f) + 0.5f), 8.0f), here = many/(2.0f*PI*max(from_axis, 1e-9f));
        v = rich_groove(turn, level > 0.5f ? from_axis : p.z, here, many, f*0.02f, 0.0f, fp)*calm;
    } else {
        v = rich_groove(p.x, level > 0.5f ? p.y : p.z, f, 0.0f, f*0.02f, 0.0f, fp)*sqrt(n.y*n.y + level)
          + rich_groove(p.y, p.z, f, 0.0f, f*0.02f, 0.0f, fp)*abs(n.x);
    }
    v *= much;
    x.base *= 1.0f + 0.42f*v;
    x.rough = clamp(x.rough*(1.0f + 0.5f*v), 0.02f, 1.0f);
    float3 t, b;
    brush_frame(nn, x.bt, t, b);
    nn = unit(nn + t*(0.24f*v));
}

// eval_material() for the kernels with BLEEDNER_LOOKS: `edge` is how near an edge is, `face` the normal of the triangle. The layers
// that lie over a material come one after the other behind it, so that what one looks like is asked for in one place.
inline Mat rich_material(const device RawMat &raw, float3 pw, thread float3 &n, float edge, float3 face, float3 d, float fp,
                         const device ImageInfo *info, const device float4 *pixels, thread const Sheet &sheet) {
    if (dot(face, n) < 0.0f) face = -face;
    const uint over = raw.images.w >> 8, layers = over & 15u, first = over >> 4;
    const float3 p = pw - raw.tex.xyz, n0 = n;
    Mat out;
    float low = 0.0f;
    ROLLED for (uint i = 0u; i <= layers; ++i) {
        const device RawMat &m = i == 0u ? raw : (&raw)[first + i - 1u];
        float k = i == 0u ? 1.0f : rich_covers(m, raw.how.x, p, n.z, edge, low, fp);
        if (k <= 0.0f) continue;
        float3 nn = n0;
        Mat y = eval_material(m, pw, nn, d, fp, info, pixels, sheet);
        uint kind = uint(m.pattern.x);
        if (kind < SH_CRACKS && m.finish.z > 0.0f) rich_brushed(m, i == 0u ? m.how.z : 2.0f*fract(m.how.y), p - m.mid.xyz, n0, nn, y, fp);
        if (kind >= SH_CRACKS) {
            Rich r = rich_at(m, p, face, fp);
            if (m.pattern.z > 0.0f && (kind == SH_BRICKS || kind == SH_COBBLES || kind == SH_TILES || kind == SH_SHINGLES)) {
                float sm = m.secondary.w / 9.0f;
                r.base *= mat_grime(pw*sm, (p.z + m.tex.w)*sm, (m.tex.w - p.z)*sm, n0, m.pattern.z);
            }
            y.base = r.base;
            y.rough = clamp(r.rough + y.rough - m.pbr.y, 0.02f, 1.0f);
            y.metallic = saturate(r.metal);
            y.emit = m.emission.xyz*r.glow;
            float3 s = r.slope*m.pattern.y;
            nn = unit(nn - (s - n0*dot(s, n0)));
            float cv = -dot(nn, d);
            if (cv < 0.02f) nn = unit(nn - d*(0.02f - cv));
            if (i == 0u) low = r.low;
        } else if (i == 0u && kind == SH_BRICK) {
            float3 q = p*m.secondary.w + 1.234e-4f;
            q.z = (p.z*m.secondary.w + 1.234e-4f)*1.6f;
            q += 0.5f*float3(abs(n0) > 0.99999f && fract(q) < 2.5e-4f);
            low = mat_mortar(q) ? 1.0f : 0.0f;
        }
        if (i == 0u) {
            out = y;
            n = nn;
            continue;
        }
        out.base = mix(out.base, y.base, k);
        out.emit = mix(out.emit, y.emit, k);
        out.metallic = mix(out.metallic, y.metallic, k);
        out.rough = mix(out.rough, y.rough, k);
        out.transmission = mix(out.transmission, y.transmission, k);
        out.clearcoat = mix(out.clearcoat, y.clearcoat, k);
        out.sheen = mix(out.sheen, y.sheen, k);
        out.f0 = mix(out.f0, y.f0, k);
        out.asp = mix(out.asp, y.asp, k);
        if (k > 0.5f) out.edge = y.edge, out.bt = y.bt;
        n = unit(mix(n, nn, k));
    }
    return out;
}
#endif
