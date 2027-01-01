// The analytic lights, sky and environment sampling (src/render.blood).
// LightSample.radiance already includes division by the solid-angle density.
// A zero density marks a delta light. A zero distance rejects the sample.

// The sun's radius field is its angular diameter in degrees. Evaluate
// 1-cos(half-angle) without subtracting nearly equal floats for small disks.
inline float sun_cap(const device Light &l) {
    float s = sin(min(180.0f, l.tangent.w) * (PI / 720.0f));
    float cap = 2.0f * s * s;
    return cap * (2.0f * PI) > 1e-9f ? cap : 0.0f;
}

// How bright an area light is at uv, each -1 to 1 across it, 1 on average. A softbox fades to its
// edges, a window has bars as well.
inline float light_shape(const device Light &l, float2 uv) {
    if (l.shape.w == 0.0f) return 1.0f;
    float2 f = 1.0f - uv*uv*uv*uv;
    float k = 1.5625f * f.x * f.y;
    if (l.shape.w == 1.0f) return k;
    return min(abs(uv.x), abs(uv.y)) < 0.05f ? 0.05f*k : 1.13f*k;
}

#ifdef BLEEDNER_BETTER
// Whether a sample of it takes two numbers: only a point without a size takes none.
inline bool light_wide(const device Light &l) { return uint(l.pos.w) >= 2u || l.tangent.w > 0.0f; }
#endif
inline LightSample sample_light(const device Light &l, float3 p, BETTER(float2 r2, thread Rng &rng)) {
    uint kind = uint(l.pos.w);
    if (kind == 3u) {
        float cap = sun_cap(l);
        float q = BETTER(r2.x, rng.f()) * cap;
        float r = sqrt(max(0.0f, q * (2.0f - q)));
        float phi = 2.0f * PI * BETTER(r2.y, rng.f());
        float3 wi = unit(r * (l.tangent.xyz * cos(phi) + l.bitangent.xyz * sin(phi))
                         - l.dir.xyz * (1.0f - q));
        float pdf = cap > 0.0f ? 1.0f / (2.0f * PI * cap) : 0.0f;
        return {wi, 1e30f, l.color.xyz * l.color.w, pdf};
    }
    if (kind == 2u) {
        float width = l.dir.w, height = l.shape.z;
        float u = (BETTER(r2.x, rng.f()) - 0.5f) * width;
        float v = (BETTER(r2.y, rng.f()) - 0.5f) * height;
        float3 d = (l.pos.xyz - p) + l.tangent.xyz * u + l.bitangent.xyz * v;
        float dist2 = dot(d, d);
        if (dist2 < 1e-18f) return {};
        float dist = sqrt(dist2);
        float3 wi = d / dist;
        float cosine = -dot(wi, l.dir.xyz);
        if (cosine <= 1e-6f) return {};
        float pdf = dist2 / (cosine * width * height);
        return {wi, dist * (1.0f - 1e-6f) - 1e-6f, l.le.xyz * light_shape(l, 2.0f*float2(u/width, v/height)) / pdf, pdf};
    }

    // Only consume the two point-source samples when soft shadows are requested.
    float3 d = l.pos.xyz - p;
    if (l.tangent.w > 0.0f) {
        float z = 2.0f * BETTER(r2.x, rng.f()) - 1.0f;
        float phi = 2.0f * PI * BETTER(r2.y, rng.f());
        float r = sqrt(max(0.0f, 1.0f - z*z));
        d += l.tangent.w * float3(r * cos(phi), r * sin(phi), z);
    }
    float dist2 = max(dot(d, d), 1e-8f);
    float dist = sqrt(dist2);
    float3 wi = d / dist;
    float intensity = l.color.w / (4.0f * PI * dist2);
    if (kind == 1u) {
        float ca = -dot(wi, l.dir.xyz);
        if (ca <= l.shape.x) return {};
        float s = saturate((ca - l.shape.x) / max(l.shape.y - l.shape.x, 1e-6f));
        intensity *= s * s * (3.0f - 2.0f * s);
    }
    return {wi, dist - 1e-4f, l.color.xyz * intensity, 0.0f};
}

#ifdef BLEEDNER_BETTER
inline LightSample sample_light(const device Light &l, float3 p, thread Rng &rng) {
    return sample_light(l, p, light_wide(l) ? rng.pair() : float2(0.0f));
}
#endif

// About how much light a source sends to p on a surface that faces n, or that takes light from all
// round, with nothing in the way: never 0 where sample_light and the surface could give some.
inline float light_guess(const device Light &l, float3 p, float3 n, bool round) {
    uint kind = uint(l.pos.w);
    float bright = l.color.x + l.color.y + l.color.z;
    if (kind == 3u) return bright * l.color.w * (round ? 1.0f : saturate(sqrt(2.0f * sun_cap(l)) - dot(n, l.dir.xyz)));
    float3 d = l.pos.xyz - p;
    float reach = l.tangent.w;
    float power = l.color.w * bright / (4.0f * PI);
    if (kind == 2u) {
        // All of it shines to one side of its plane.
        float cosine = -dot(d, l.dir.xyz);
        if (cosine <= 0.0f) return 0.0f;
        reach = 0.5f * length(float2(l.dir.w, l.shape.z));
        power = (l.le.x + l.le.y + l.le.z) * l.dir.w * l.shape.z * (cosine + 0.1f*reach) / sqrt(dot(d, d) + reach*reach);
    }
    float dist2 = max(dot(d, d), 1e-8f) + reach*reach, dist = sqrt(dist2);
    if (kind == 1u) {
        float s = saturate((-dot(d, l.dir.xyz) / dist - l.shape.x) / max(l.shape.y - l.shape.x, 1e-6f));
        power *= 0.02f + s;
    }
    return power / dist2 * (round ? 1.0f : saturate((dot(n, d) + reach) / dist));
}

// For MIS when a BSDF ray hits a source, return the competing light PDF.
// The radiance is l.le.xyz times `shape`, and the caller handles camera visibility.
inline float hit_light(const device Light &l, float3 o, float3 d, float tmax, float seg_t, thread float &shape) {
    shape = 1.0f;
    uint kind = uint(l.pos.w);
    if (kind == 2u) {
        float dn = dot(d, l.dir.xyz);
        if (dn >= -1e-9f) return 0.0f;
        float3 toLight = l.pos.xyz - o;
        float t = dot(toLight, l.dir.xyz) / dn;
        if (t <= 1e-6f || t >= tmax) return 0.0f;
        float3 q = d * t - toLight;
        float width = l.dir.w, height = l.shape.z;
        float2 uv = float2(dot(q, l.tangent.xyz) / width, dot(q, l.bitangent.xyz) / height) * 2.0f;
        if (abs(uv.x) > 1.0f || abs(uv.y) > 1.0f) return 0.0f;
        shape = light_shape(l, uv);
        float dist = t + seg_t;
        return dist * dist / (-dn * width * height);
    }
    if (kind == 3u && tmax >= 1e29f) {
        float cap = sun_cap(l);
        float3 delta = d + l.dir.xyz;
        if (dot(delta, delta) < 2.0f * cap) return 1.0f / (2.0f * PI * cap);
    }
    return 0.0f;
}

inline float3 sky_tr(constant World &w, float z, float k) {
    float elevation = max(z, 0.0f) * 800.0f;
    float airMass = 1601.0f / (sqrt(elevation * elevation + 1601.0f) + elevation);
    float3 scatter = float3(0.046f, 0.108f, 0.265f) + 0.023f * w.horizon.w;
    return exp(-airMass * (scatter * k + float3(0.03f, 0.035f, 0.002f)));
}

inline float3 sky(constant World &w, float3 d) {
    float z = d.z;
    float3 glow = w.glow.xyz * exp(-max(0.0f, z) / max(1e-3f, w.glow.w));
    if (w.horizon.w > 0.0f) {
        float3 s = w.sun.xyz;
        float cg = dot(d, s);
        float mie = 0.021f * w.horizon.w;
        float hg = 1.5776f - 1.52f * cg;
        float pm = mie * 0.0337f / (hg * sqrt(hg));
        float3 rayleigh = float3(0.046f, 0.108f, 0.265f);
        float3 scatter = rayleigh * (0.0597f * (1.0f + cg * cg)) + pm;
        float3 extinction = rayleigh + mie * 1.1f;
        float3 tv = sky_tr(w, z, 1.0f);
        float k = 1.0f - saturate(z);
        float3 ts = sky_tr(w, s.z, k*k*k*k) + 0.2f * sky_tr(w, s.z, 0.15f);
        float3 c = (scatter / extinction) * (1.0f - tv) * ts *
                   (4.0f * w.sun.w * w.top.w * smoothstep(-0.12f, 0.0f, s.z));
        return mix(c, w.bottom.xyz * lum(c), sqrt(max(-z, 0.0f))) + glow;
    }
    float3 c = z >= 0.0f ? mix(w.horizon.xyz, w.top.xyz, pow(z, 0.6f))
                         : mix(w.horizon.xyz, w.bottom.xyz, pow(-z, 0.4f));
    c = c * w.top.w + glow;
    if (all(w.room.xyz == 0.0f)) return c;
    // A room with its window toward `room`: light and cool there, dark and warm on the far side.
    float t = 0.5f + 0.5f*dot(d, w.room.xyz);
    float v = mat_noise(d*float3(2.5f, 2.5f, 5.0f) + 7.3f).w;
    return c * mix(float3(0.12f, 0.09f, 0.07f), float3(2.2f, 2.15f, 2.1f), t*t*t) * (0.2f + 1.6f*v*v);
}

// Lat-long coordinates in texel units, horizontal seam wrapped. Using atan2
// for elevation preserves angular precision when d.z rounds to +/-1.
inline float2 env_pixel(constant World &w, float3 d) {
    float r = length(d.xy);
    float phi = r > 0.0f ? atan2(d.y, d.x) : 0.0f;
    float u = 0.5f - (phi - w.hdri.x) / (2.0f * PI);
    float v = atan2(r, d.z) / PI;
    return float2(fract(u), saturate(v)) * float2(w.image.xy);
}

inline float3 environment(constant World &w, float3 d, const device float4 *pixels) {
    if (w.image.x == 0u) return sky(w, d);
    float2 pos = env_pixel(w, d) - 0.5f;
    pos.y = clamp(pos.y, 0.0f, float(w.image.y - 1u));
    float2 t = fract(pos);
    uint x0 = pos.x < 0.0f ? w.image.x - 1u : uint(pos.x);
    uint x1 = x0 + 1u == w.image.x ? 0u : x0 + 1u;
    uint row0 = w.image.z + uint(pos.y) * w.image.x;
    uint row1 = w.image.z + min(uint(pos.y) + 1u, w.image.y - 1u) * w.image.x;
    float3 a = mix(pixels[row0 + x0].xyz, pixels[row0 + x1].xyz, t.x);
    float3 b = mix(pixels[row1 + x0].xyz, pixels[row1 + x1].xyz, t.x);
    return mix(a, b, t.y) * w.top.w;
}

#ifdef BLEEDNER_BETTER
// Here pixels.w rises from 0 to 1 in each row anew, and behind the sky's picture there is a pixel for each row, whose x is
// the rising share of the rows.

// How likely pixel x of row y of the sky is picked, by solid angle.
inline float env_share(constant World &w, uint x, uint y, float sinTheta, const device float4 *pixels) {
    const device float4 *image = pixels + w.image.z, *rows = image + w.image.x * w.image.y, *row = image + y * w.image.x;
    float share = (rows[y].x - (y == 0u ? 0.0f : rows[y - 1u].x)) * (row[x].w - (x == 0u ? 0.0f : row[x - 1u].w));
    return share * float(w.image.x * w.image.y) / (2.0f * PI * PI * max(sinTheta, 1e-6f));
}
#endif

inline float env_pdf(constant World &w, float3 d, const device float4 *pixels) {
    uint count = w.image.x * w.image.y;
    if (count == 0u) return 0.0f;
    uint2 xy = min(uint2(env_pixel(w, d)), w.image.xy - 1u);
#ifdef BLEEDNER_BETTER
    return env_share(w, xy.x, xy.y, length(d.xy), pixels);
#endif
    uint i = xy.y * w.image.x + xy.x;
    const device float4 *image = pixels + w.image.z;
    float weight = image[i].w - (i == 0u ? 0.0f : image[i - 1u].w);
    float total = image[count - 1u].w;
    float sinTheta = max(length(d.xy), 1e-6f);
    return total > 0.0f ? (weight / total) * float(count) / (2.0f * PI * PI * sinTheta) : 0.0f;
}

// pixels.w is the prefix sum of luminance times the row's solid-angle factor.
inline float3 sample_env(constant World &w, thread Rng &rng, const device float4 *pixels) {
    uint count = w.image.x * w.image.y;
    if (count == 0u) return float3(0.0f, 0.0f, 1.0f);
    const device float4 *image = pixels + w.image.z;
    float u = rng.f() * image[count - 1u].w;
    uint lo = 0u, hi = count - 1u;
    while (lo < hi) {
        uint mid = lo + ((hi - lo) >> 1u);
        if (image[mid].w < u) lo = mid + 1u;
        else hi = mid;
    }
    float x = float(lo % w.image.x) + rng.f();
    float y = float(lo / w.image.x) + rng.f();
    float theta = PI * y / float(w.image.y);
    float phi = (0.5f - x / float(w.image.x)) * (2.0f * PI) + w.hdri.x;
    return float3(sin(theta) * cos(phi), sin(theta) * sin(phi), cos(theta));
}

#ifdef BLEEDNER_BETTER
// The colour of the sky at continuous pixel coordinates.
inline float3 env_at(constant World &w, float2 pos, const device float4 *pixels) {
    pos -= 0.5f;
    pos.y = clamp(pos.y, 0.0f, float(w.image.y - 1u));
    float2 t = fract(pos);
    uint x0 = pos.x < 0.0f ? w.image.x - 1u : min(uint(pos.x), w.image.x - 1u);
    uint x1 = x0 + 1u == w.image.x ? 0u : x0 + 1u;
    const device float4 *row0 = pixels + w.image.z + uint(pos.y) * w.image.x;
    const device float4 *row1 = pixels + w.image.z + min(uint(pos.y) + 1u, w.image.y - 1u) * w.image.x;
    return mix(mix(row0[x0].xyz, row0[x1].xyz, t.x), mix(row1[x0].xyz, row1[x1].xyz, t.x), t.y) * w.top.w;
}

// ---- What the first samples teach: where the light in each region of the scene comes from (Ctx.region, sky_pick, way and
// so on in src/render.blood). Behind the rows' shares in the buffer of pictures lie, for a sky of at least 16 by 8 pixels:
//   strips  16 h floats: for each upright strip of the sky, the rising share of what is in it, row by row
//   lead    LED_CELLS times LED_CELL counters of 64 bits: tiles of the sky, tiles of all directions, how many told of either
//   led     as many floats: rising shares of both, and whether they are learnt
// World::room.w says what this launch does with them.
constant uint LED_CELLS = 8192u, LED_CELL = 258u, LED_NONE = 0xffffffffu;
constant float LED_PLAIN = 0.3f, LED_PART = 0.5f;
inline bool led_teaches(constant World &w) { return w.room.w == 2.0f; }
inline bool led_knows(constant World &w) { return w.room.w == 3.0f; }
inline const device float *led_strips(constant World &w, const device float4 *pixels) {
    return (const device float *)(pixels + w.image.z + w.image.x * w.image.y + w.image.y);
}
inline device ulong *led_lead(constant World &w, const device float4 *pixels) { return (device ulong *)(led_strips(w, pixels) + 16u * w.image.y); }
inline const device float *led_cell(constant World &w, const device float4 *pixels, uint cell) {
    return (const device float *)(led_lead(w, pixels) + LED_CELLS * LED_CELL) + cell * LED_CELL;
}

// The region about p, faced n: the larger the further off the eye is.
inline uint led_region(float3 p, float3 n, float3 eye) {
    uint e = as_type<uint>(max(length(p - eye) * 0.3f, 1e-9f)) >> 23, h = e;
    float k = as_type<float>((254u - min(e, 253u)) << 23);
    float3 a = floor(p * k + 0.371f), b = floor(n * 1.4f + 0.5f);
    for (uint i = 0; i < 3u; ++i) h = hash32(h ^ uint(int(clamp(a[i], -1e9f, 1e9f)))) + 0x9e3779b9u, h = hash32(h ^ uint(int(b[i])));
    return h % LED_CELLS;
}
// The tile of a pixel of the sky: strip and band, whose ends are w k / 16 and h b / 8, rounded down.
inline uint led_tile(constant World &w, uint2 at) { return (16u * (at.x + 1u) - 1u) / w.image.x * 8u + (8u * (at.y + 1u) - 1u) / w.image.y; }
// The tile of a direction: all are as large.
inline uint led_way_tile(float3 d) {
    uint q = d.y < 0.0f ? (d.x < 0.0f ? 0u : 1u) : d.x >= 0.0f ? 2u : 3u;
    float a = q & 1u ? abs(d.y) : abs(d.x), b = q & 1u ? abs(d.x) : abs(d.y);
    uint x = q * 4u + (b < a ? (b < a * 0.41421356f ? 0u : 1u) : a > b * 0.41421356f ? 2u : 3u);
    return x * 8u + min(uint(max((d.z + 1.0f) * 4.0f, 0.0f)), 7u);
}
inline float led_share(const device float *rising, uint t) { return rising[t] - (t == 0u ? 0.0f : rising[t - 1u]); }
// The first of the rising numbers from lo to hi that is above v.
inline uint led_first(const device float *rising, uint lo, uint hi, float v) {
    while (lo < hi) {
        uint mid = (lo + hi) >> 1u;
        if (rising[mid] <= v) lo = mid + 1u;
        else hi = mid;
    }
    return lo;
}
// The tile that u falls in, and where in it.
inline uint led_pick(const device float *rising, float u, thread float &in) {
    uint t = led_first(rising, 0u, 127u, u);
    float a = t == 0u ? 0.0f : rising[t - 1u];
    in = clamp((u - a) / max(rising[t] - a, 1e-12f), 0.0f, 0x1.fffffep-1f);
    return t;
}
// What of the sky's strip k comes before band b, and the end of it.
inline float2 led_band(constant World &w, const device float *strips, uint t) {
    const device float *s = strips + (t >> 3u) * w.image.y;
    uint b = t & 7u, y0 = w.image.y * b / 8u, y1 = w.image.y * (b + 1u) / 8u;
    return float2(y0 == 0u ? 0.0f : s[y0 - 1u], s[y1 - 1u]);
}
// How much likelier than by its brightness alone a pixel of the sky is picked in this region.
inline float led_sky_more(constant World &w, const device float4 *pixels, uint cell, uint2 at) {
    if (cell == LED_NONE || !led_knows(w)) return 1.0f;
    const device float *led = led_cell(w, pixels, cell);
    if (led[256] <= 0.0f) return 1.0f;
    uint t = led_tile(w, at);
    float2 b = led_band(w, led_strips(w, pixels), t);
    return LED_PLAIN + (1.0f - LED_PLAIN) * led_share(led, t) / max(b.y - b.x, 1e-12f);
}
// What of the dull bounces of a region goes by what was learnt.
inline float led_part(constant World &w, const device float4 *pixels, uint cell) {
    return cell == LED_NONE || !led_knows(w) || led_cell(w, pixels, cell)[257] <= 0.0f ? 0.0f : LED_PART;
}
inline float3 led_way(constant World &w, const device float4 *pixels, uint cell, float2 r) {
    float in;
    uint t = led_pick(led_cell(w, pixels, cell) + 128, r.x, in);
    float phi = ((float(t >> 3u) + in) / 16.0f - 0.5f) * 2.0f * PI, z = (float(t & 7u) + r.y) / 8.0f * 2.0f - 1.0f;
    float s = sqrt(max(1.0f - z * z, 0.0f));
    return float3(s * cos(phi), s * sin(phi), z);
}
// What has to be added to pdf_opaque() for them; `dull` is the share of dull bounces.
inline float led_more(constant World &w, const device float4 *pixels, uint cell, float part, float dull, float3 n, float3 wi) {
    if (part <= 0.0f) return 0.0f;
    float g = led_share(led_cell(w, pixels, cell) + 128, led_way_tile(wi)) * (128.0f / (4.0f * PI));
    return dull * part * (g - max(dot(n, wi), 0.0f) / PI);
}
inline void led_tell(constant World &w, const device float4 *pixels, uint cell, uint group, uint t, float x) {
    device ulong *lead = led_lead(w, pixels) + ulong(cell * LED_CELL);
    if (isfinite(x)) add_ulong(lead + group * 128u + t, ulong(clamp(x, 0.0f, 10000.0f) * 65536.0f));
    add_ulong(lead + 256u + group, 1ul);
}

// Env.spread: the row by u, the column in it by v, and what is left of both says where in the pixel, so that points
// spread evenly over a square are so over the picture.
inline float3 env_spread(constant World &w, float2 r, const device float4 *pixels, uint cell, thread float3 &wi, thread float &pdf, thread uint2 &pixel) {
    const device float4 *image = pixels + w.image.z, *rows = image + w.image.x * w.image.y;
    // By what was learnt: a tile, a row of its strip, and a column within strip and row.
    const device float *led = cell != LED_NONE && led_knows(w) ? led_cell(w, pixels, cell) : (const device float *)nullptr;
    bool by_led = led && led[256] > 0.0f;
    uint x0 = 0u, x1 = w.image.x, y = 0u;
    float fy = 0.0f;
    if (by_led && r.x >= LED_PLAIN) {
        float in;
        uint t = led_pick(led, (r.x - LED_PLAIN) / (1.0f - LED_PLAIN), in), k = t >> 3u, b = t & 7u;
        const device float *strips = led_strips(w, pixels), *s = strips + k * w.image.y;
        float2 band = led_band(w, strips, t);
        float a = mix(band.x, band.y, in);
        y = led_first(s, w.image.y * b / 8u, w.image.y * (b + 1u) / 8u - 1u, a);
        float s0 = y == 0u ? 0.0f : s[y - 1u];
        fy = saturate((a - s0) / max(s[y] - s0, 1e-30f));
        x0 = w.image.x * k / 16u, x1 = w.image.x * (k + 1u) / 16u;
    } else {
    if (by_led) r.x /= LED_PLAIN;
    uint lo = 0u, hi = w.image.y - 1u;
    while (lo < hi) {
        uint mid = (lo + hi) >> 1u;
        if (rows[mid].x <= r.x) lo = mid + 1u;
        else hi = mid;
    }
    y = lo;
    float a = y == 0u ? 0.0f : rows[y - 1u].x;
    fy = saturate((r.x - a) / max(rows[y].x - a, 1e-30f));
    }
    const device float4 *row = image + y * w.image.x;
    uint lo = x0, hi = x1 - 1u;
    if (x0 > 0u || x1 < w.image.x) {
        float a = x0 == 0u ? 0.0f : row[x0 - 1u].w;
        r.y = a + r.y * (row[x1 - 1u].w - a);
    }
    while (lo < hi) {
        uint mid = (lo + hi) >> 1u;
        if (row[mid].w <= r.y) lo = mid + 1u;
        else hi = mid;
    }
    float a = lo == 0u ? 0.0f : row[lo - 1u].w;
    pixel = uint2(lo, y);
    float2 at = float2(float(lo) + saturate((r.y - a) / max(row[lo].w - a, 1e-30f)), float(y) + fy);
    float theta = PI * at.y / float(w.image.y), phi = (0.5f - at.x / float(w.image.x)) * (2.0f * PI) + w.hdri.x;
    wi = float3(sin(theta) * cos(phi), sin(theta) * sin(phi), cos(theta));
    pdf = env_share(w, lo, y, sin(theta), pixels) * led_sky_more(w, pixels, cell, pixel);
    return env_at(w, at, pixels);
}
#endif

// How much fog, this thick and thinning out this high up, a ray meets on its first t metres.
inline float murk(float thick, float high, float3 o, float3 d, float t) {
    if (high <= 0.0f) return thick * t;
    // Integrate from the lower endpoint. This keeps exp(-a) bounded
    // even for downward rays that never encounter geometry.
    float lowerZ = o.z + min(d.z, 0.0f) * t;
    float a = abs(d.z) * t / high;
    float integral = a < 1e-3f ? t * (1.0f - 0.5f * a + a*a / 6.0f)
                              : (1.0f - exp(-a)) * high / abs(d.z);
    return thick * integral * exp(clamp(-lowerZ / high, -80.0f, 80.0f));
}

inline void fog(constant World &w, float3 o, float3 d, float tmax,
                thread float3 &radiance, thread float3 &beta) {
    if (w.bottom.w <= 0.0f) return;
    float tr = exp(-min(80.0f, murk(w.bottom.w, w.fog.w, o, d, tmax)));
    float3 color = w.horizon.w > 0.0f ? sky(w, unit(float3(d.xy, max(d.z, 0.03f))))
                                      : w.fog.xyz * w.top.w;
    radiance += beta * color * (1.0f - tr);
    beta *= tr < 1e-4f ? 0.0f : tr;
}
