// Final image stages. settings is (exp2(EV), tone, bloom, lens).
// The denoiser already resolves its input, so this pass runs only without denoising.
kernel void resolve_color(constant Config &cfg [[buffer(0)]],
                          constant float4 &settings [[buffer(1)]],
                          device const Output *pixels [[buffer(2)]],
                          device float4 *color [[buffer(3)]],
                          uint2 p [[thread_position_in_grid]]) {
    if (any(p >= cfg.frame.xy)) return;
    uint i = p.y * cfg.frame.x + p.x;
    float hits = pixels[i].normal.w;
    color[i] = float4(pixels[i].color.xyz / max(hits, 1.0f), hits);
}

// Subtract the light that will be redistributed by the three blur levels.
kernel void bloom_start(constant Config &cfg [[buffer(0)]],
                        constant float4 &settings [[buffer(1)]],
                        device float4 *color [[buffer(2)]],
                        device float4 *bright [[buffer(3)]],
                        uint2 p [[thread_position_in_grid]]) {
    if (any(p >= cfg.frame.xy)) return;
    uint i = p.y * cfg.frame.x + p.x;
    float3 c = color[i].xyz;
    float peak = max3(c);
    float3 b = c * (max(peak - 1.0f/settings.x, 0.0f) / max(peak, 1e-9f));
    bright[i] = float4(b, 0.0f);
    color[i] = float4(c - saturate(settings.z) * b, 1.0f);
}

// Two pairs of separable box passes per level. Each level continues blurring
// the previous one; near a frame edge the remaining taps are renormalized.
kernel void bloom_pass(constant Config &cfg [[buffer(0)]],
                       constant float4 &settings [[buffer(1)]],
                       device const float4 *source [[buffer(2)]],
                       device float4 *dest [[buffer(3)]],
                       device float4 *color [[buffer(4)]],
                       constant uint &pass [[buffer(5)]],
                       uint2 p [[thread_position_in_grid]]) {
    if (any(p >= cfg.frame.xy)) return;
    uint level = pass / 4u;
    uint radius = max(cfg.frame.y / 360u, 1u) << (level * 2u);
    bool vertical = (pass & 1u) != 0;
    uint pos = vertical ? p.y : p.x;
    uint length = vertical ? cfg.frame.y : cfg.frame.x;
    uint stride = vertical ? cfg.frame.x : 1u;
    uint i = p.y * cfg.frame.x + p.x;
    uint start = min(pos, radius);
    uint count = start + 1u + min(length - 1u - pos, radius);
    uint j = i - start * stride;
    float3 sum = 0.0f;
    for (uint k = 0; k < count; ++k, j += stride) sum += source[j].xyz;
    float3 blurred = sum / float(count);
    dest[i] = float4(blurred, 0.0f);
    if ((pass & 3u) == 3u) {
        float weight = level == 0 ? 0.55f : (level == 1 ? 0.30f : 0.15f);
        color[i] += float4(blurred * (weight * saturate(settings.z)), 0.0f);
    }
}

inline float finish_grain(uint2 p, uint2 seed) {
    ulong z = ulong(seed.x) | (ulong(seed.y) << 32);
    return mat_hash(long(p.x), long(p.y), as_type<long>(z));
}

inline float finish_bilinear(device const float4 *color, uint2 size, float2 uv, uint ch) {
    float2 xy = clamp(uv - 0.5f, float2(0.0f), float2(size) - 1.001f);
    uint2 lo = uint2(xy), hi = min(lo + 1u, size - 1u);
    float2 t = xy - float2(lo);
    uint top = lo.y * size.x, bottom = hi.y * size.x;
    return mix(mix(color[top + lo.x][ch],    color[top + hi.x][ch],    t.x),
               mix(color[bottom + lo.x][ch], color[bottom + hi.x][ch], t.x), t.y);
}

inline float3 finish_lens(constant Config &cfg, device const float4 *color, uint2 p, float k) {
    float2 center = float2(cfg.frame.xy) * 0.5f;
    float2 delta = float2(p) + 0.5f - center;
    float t = 1.0f + dot(delta, delta) / (center.y * center.y) * cfg.pos.w * cfg.pos.w;
    float v = mix(1.0f, 1.0f / (t*t), k);
    v *= 1.0f + k * 0.08f * (finish_grain(p, cfg.options.xy) - 0.5f);
    float e = k * 0.002f;
    float r = finish_bilinear(color, cfg.frame.xy, center + delta * (1.0f + e), 0);
    float g = color[p.y * cfg.frame.x + p.x].y;
    float b = finish_bilinear(color, cfg.frame.xy, center + delta * (1.0f - e), 2);
    return float3(r, g, b) * v;
}

inline float3 finish_agx(float3 c) {
    float3 x = float3(dot(c, float3(0.8425f, 0.0784f, 0.0792f)),
                      dot(c, float3(0.0423f, 0.8785f, 0.0792f)),
                      dot(c, float3(0.0424f, 0.0784f, 0.8791f)));
    float3 v = saturate((log(max(x, 1e-10f)) * 1.442695f + 12.47393f) / 16.5f);
    float3 v2 = v*v, v4 = v2*v2;
    float3 q = 15.5f*v4*v2 - 40.14f*v4*v + 31.96f*v4 - 6.868f*v2*v
             + 0.4298f*v2 + 0.1191f*v - 0.00232f;
    float3 o = float3(dot(q, float3( 1.1969f, -0.0980f, -0.0990f)),
                      dot(q, float3(-0.0529f,  1.1519f, -0.0990f)),
                      dot(q, float3(-0.0530f, -0.0980f,  1.1511f)));
    return pow(max(o, 0.0f), float3(2.2f));
}

inline float3 finish_tone(float3 c, uint tone) {
    if (tone == 1u) return finish_agx(c);
    if (tone == 2u) return saturate(1.0f - exp(-1.2f*c));
    if (tone >= 3u && tone != 6u) return saturate(c);
    // The ACES fit clips to white before x = 8. Cap the input to avoid overflow.
    float3 x = min(c * 0.8f, 8.0f);
    float3 aces = saturate(x * (2.51f*x + 0.03f) / (x * (2.43f*x + 0.59f) + 0.14f));
    // Photographic: half AgX with the contrast of a print, so that highlights roll off softly.
    return tone == 6u ? 0.5f*(aces + finish_agx(0.18f*pow(6.0f*max(c, 0.0f), float3(1.3f)))) : aces;
}

// Edges of what is brighter than white: see in_front(), mix_row() and mend_row() in src/render.blood, which have to stay the same. A
// pixel that shows something bright before something dark is taken apart into both, each with a tone of its own.
struct Shown { float3 a, n, l; float v, lv, lit; };

inline Shown finish_shown(device const Output &p) {
    Shown s;
    float inv = p.albedo.w;
    float3 a = p.albedo.xyz * inv, n = p.normal.xyz * inv;
    float k = 1.0f / (1.0f + max(max3(a), 0.0f));
    s.a = a * k, s.n = n * 0.5f, s.l = p.color.xyz * inv;
    s.v = max(p.squares.y * inv - dot(a, a), 0.0f) * k * k + max(p.squares.z * inv - dot(n, n), 0.0f) * 0.25f;
    s.lv = max(p.squares.x * inv - dot(s.l, s.l), 0.0f);
    s.lit = p.squares.w * inv;
    return s;
}
inline float finish_far(Shown p, Shown q) { return dot(p.a - q.a, p.a - q.a) + dot(p.n - q.n, p.n - q.n); }
inline float finish_rise(float lo, float hi, float x) {
    float t = saturate((x - lo) / (hi - lo));
    return t * t * (3.0f - 2.0f * t);
}
inline float finish_mixed(Shown own, Shown dark, Shown over, float part, bool blurred) {
    const float e = finish_far(own, dark), least = e / (e + own.v + 1e-12f), both = finish_far(own, over) + e;
    const float calm = 1.0f - finish_rise(0.2f, 0.5f, dark.lv / (own.lv + 1e-12f));
    float by_look = finish_rise(0.0003f, 0.001f, own.v) * (1.0f - finish_rise(0.3f, 0.6f, dark.v / (own.v + 1e-12f)))
                        * finish_rise(0.0005f, 0.002f, e) * finish_rise(0.3f, 0.55f, part / (least + 1e-12f));
    if (blurred) by_look *= 1.0f - min(finish_rise(0.3f, 0.6f, over.v / (own.v + 1e-12f)), finish_rise(0.04f, 0.1f, over.v / (finish_far(dark, over) + 1e-12f)));
    if (by_look >= 1.0f || both > 0.08f) return by_look * calm;
    const float3 d = over.l - dark.l;
    const float dd = max(dot(d, d), 1e-12f), u = saturate(dot(own.l - dark.l, d) / dd), like = own.lv / max(u * (1.0f - u) * dd, 1e-12f);
    const float3 off = own.l - dark.l - d * u;
    const float by_light = (1.0f - finish_rise(0.1f, 0.3f, over.lv / (own.lv + 1e-12f))) * (1.0f - finish_rise(0.03f, 0.08f, both))
                         * finish_rise(0.75f, 0.92f, like) * (1.0f - finish_rise(1.15f, 1.6f, like)) * (1.0f - finish_rise(0.01f, 0.03f, dot(off, off) / dd));
    return max(by_look, by_light) * calm;
}
// The light of a pixel times the exposure.
inline float3 finish_light(constant Config &cfg, constant float4 &settings, device const float4 *color, uint2 p) {
    return (settings.w > 0.0f ? finish_lens(cfg, color, p, settings.w) : color[p.y * cfg.frame.x + p.x].xyz) * settings.x;
}

inline float3 finish_edge(constant Config &cfg, constant float4 &settings, device const float4 *color,
                          device const Output *pixels, uint2 p, float3 c, float3 plain) {
    device const Output &here = pixels[p.y * cfg.frame.x + p.x];
    // Without a sample over white the two means are the same.
    if (here.normal.w < 0.5f || max3(here.color.xyz) * here.albedo.w * settings.x <= here.squares.w * here.albedo.w * 1.001f + 0.001f) return plain;
    const Shown own = finish_shown(here);
    const float light = own.l.x + own.l.y + own.l.z;
    float most = 0.0f, part = 1.0f, sure = 0.0f;
    uint2 behind = p;
    const bool blurred = cfg.right.w > 0.0f && !(cfg.forward.w > 0.0f);
    for (int k = 0; k < 16; ++k) {
        // One and two pixels off on one side, one and two on the other, in four ways.
        const int way = k / 4, by = k % 4 < 2 ? k % 4 + 1 : 1 - k % 4;
        const int2 step = (way == 0 ? int2(1, 0) : (way == 1 ? int2(0, 1) : (way == 2 ? int2(1, 1) : int2(-1, 1)))) * by;
        const uint2 a = uint2(int2(p) + step), b = uint2(int2(p) - step);  // left of the picture or above it is far beyond its size
        if (any(a >= cfg.frame.xy) || any(b >= cfg.frame.xy)) continue;
        device const Output &pa = pixels[a.y * cfg.frame.x + a.x];
        device const Output &pb = pixels[b.y * cfg.frame.x + b.x];
        if (pa.normal.w < 0.5f || pb.normal.w < 0.5f || pa.squares.w * pa.albedo.w >= 0.99f) continue;
        const Shown dark = finish_shown(pa);
        const float drop = light - dark.l.x - dark.l.y - dark.l.z;
        if (drop <= most || dark.lv > own.lv * 0.5f + 1e-12f) continue;
        const float f = saturate((own.lit - dark.lit) / (1.0f - dark.lit));
        const float s = finish_mixed(own, dark, finish_shown(pb), f, blurred) * finish_rise(0.01f, 0.03f, f);
        if (s * drop > most) most = s * drop, part = f, sure = s, behind = a;
    }
    if (sure <= 0.01f) return plain;
    const uint tone = uint(settings.y);
    const float3 dark = finish_light(cfg, settings, color, behind), bright = max(dark + (c - dark) / part, 0.0f);
    const float3 both = min(finish_tone(bright, tone) * part + finish_tone(dark, tone) * (1.0f - part), plain);
    return plain + (both - plain) * (sure * finish_rise(1.0f, 1.5f, max3(bright)));
}

// `pixels` has the sums of the samples, or is null where there are none.
kernel void finish_image(constant Config &cfg [[buffer(0)]],
                         constant float4 &settings [[buffer(1)]],
                         device const float4 *color [[buffer(2)]],
                         device const Output *pixels [[buffer(4)]],
                         device uchar4 *out [[buffer(3)]],
                         uint2 p [[thread_position_in_grid]]) {
    if (any(p >= cfg.frame.xy)) return;
    uint i = p.y * cfg.frame.x + p.x;
    float3 c = finish_light(cfg, settings, color, p);
    float3 t = finish_tone(c, uint(settings.y));
    if (pixels) t = finish_edge(cfg, settings, color, pixels, p, c, t);
    float3 srgb = select(1.055f * pow(t, float3(1.0f/2.4f)) - 0.055f,
                         12.92f * t, t <= 0.0031308f);
    // Round coverage once. At up to 65536 spp the numerator fits in a uint.
    uint alpha = cfg.options.w != 0u ? (uint(color[i].w) * 255u + cfg.frame.z / 2u) / cfg.frame.z : 255u;
    out[i] = uchar4(uchar3(saturate(srgb) * 255.0f + 0.5f), uchar(alpha));
}
