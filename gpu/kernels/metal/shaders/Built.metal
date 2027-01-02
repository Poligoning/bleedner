// Materials for built places: src/built.blood in single precision, where the comments on what is what are. Rich.metal has it in.
enum : uint { SH_FLOORTILES = 23, SH_WALLTILES, SH_CONCRETE, SH_PANELS, SH_PAPER, SH_AWNING, SH_PLASTER, SH_FLOORBOARDS };
constant float SLABS[8][22] = {
    {1.0f, 1.0f, 1.0f, 0.0f, 0.0075f, 0.022f, 0.006f, 0.13f, 2.2f, 0.16f, 0.006f, 0.3f, 0.012f, 0.0f, 0.0f, 1.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f},
    {1.0f, 0.5f, 0.5f, 0.5f, 0.01f, 0.022f, 0.006f, 0.13f, 2.2f, 0.16f, 0.006f, 0.3f, 0.012f, 0.0f, 0.0f, 1.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f},
    {1.8f, 1.8f, 0.9f, 0.0f, 0.004f, 0.012f, 0.005f, 0.2f, 1.7f, 0.9f, 0.01f, 0.3f, 0.014f, 0.45f, 0.225f, 0.8f, 0.014f, -1.0f, 7.0f, 0.3f, 0.5f, 0.8f},
    {1.0f, 1.0f, 0.6f, 0.0f, 0.0025f, 0.008f, 0.004f, 0.14f, 1.7f, 0.28f, 0.008f, 0.28f, 0.012f, 0.032f, 0.032f, 0.13f, 0.0075f, 1.0f, 80.0f, 6.0f, 0.85f, 0.9f},
    {1.0f, 1.0f, 1.0f, 0.0f, 0.1f, 0.06f, -0.025f, 0.0f, 0.9f, 0.12f, 0.02f, 0.0f, 0.0f, 0.0f, 0.0f, 1.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f},
    {1.0f, 1e4f, 1e4f, 0.0f, 0.0f, 0.01f, 0.0f, 0.0f, 0.5f, 0.24f, 0.02f, 0.0f, 0.0f, 0.0f, 0.0f, 1.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f},
    {1e4f, 1e4f, 1e4f, 0.0f, 0.0f, 0.03f, 0.0f, 0.0f, 2.3f, 0.3f, 0.022f, 0.14f, 0.0f, 0.0f, 0.0f, 1.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f},
    {1.82f, 0.13f, 0.13f, 0.37f, 0.0011f, 0.004f, 0.0012f, 0.5f, 35.0f, 0.12f, 0.0002f, 0.25f, 0.01f, 0.0f, 0.0f, 1.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f},
};

inline float built_band(float e, float half_, float r) { return saturate((min(e + r, half_) - max(e - r, -half_)) / (2.0f*r)); }
inline float2 built_rivet(float2 x, float2 w, float2 first, float each) {
    float2 n = floor((w - 2.0f*first)/each + 0.5f), step = (w - 2.0f*first)/max(n, 1.0f);
    return x - first - clamp(floor((x - first)/step + 0.5f), 0.0f, n)*step;
}

inline void built_at(const device RawMat &m, float3 p0, float3 n, float fp, thread Rich &o) {
    const uint sk = uint(m.pattern.x), kind = uint(m.lay.x), axis = uint(m.lay.y);
    constant float *t = SLABS[sk - SH_FLOORTILES];
    const float scale = m.secondary.w, low = m.how.x, grid = m.pattern.z;
    const float3 color = m.color.xyz, color2 = m.secondary.xyz;
    float3 p = p0*scale;
    float4 lay = m.lay;
    float up = abs(rich_upright(n, axis, false).z), w = t[0], h = up > 0.7f ? t[1] : t[2], half_ = t[4];
    const bool paper = sk == SH_PAPER, cloth = sk == SH_AWNING, wood = sk == SH_FLOORBOARDS, box = kind == LAY_BOX;
    if (paper) w = h = grid > 0.0f ? grid*scale : 1e4f, half_ = grid > 0.0f ? min(half_, w*0.08f) : 0.0f;
    if (wood && grid > 0.0f) h = grid*scale, w = h*14.0f;
    if ((cloth || wood) && box && up > 0.954f && lay.w > lay.z) lay = float4(lay.x, lay.y, lay.w, lay.z), p = float3(p.y, p.x, p.z);
    float high = scale*2.0f*(up > 0.7f ? box ? lay.w : 0.0f : box ? low : kind == LAY_TURNED ? low*lay.w : 0.0f);
    if (high > h*0.7f || (cloth && high > 0.0f)) h = high/max(floor(high/h + 0.5f), 1.0f);
    Slab s = rich_slab(lay, low, p, n, scale, w, h, t[3]);
    float3 luck = rich_luck(s.col, s.row);
    float4 c = rich_fbm(wood ? float3(s.x*1.5f + luck.x*90.0f, s.y*t[8], luck.y*70.0f) : p0*(scale*t[8]) + luck.x*20.0f, t[17] < 0.0f ? 7u : 5u, fp*t[8]);
    float near = rich_rise(t[5]*3.0f, t[5]*0.6f, fp), a = s.x, b = s.w - s.x, d = s.y, f = s.h - s.y, e = min(min(a, b), min(d, f)), joint = 0.0f;
    float3 way = e == a ? s.u : e == b ? -s.u : e == d ? s.v : -s.v;
    if (half_ > 0.0f) joint = mix(built_band(e, half_, max(fp*0.6f, half_*0.25f)), min(2.0f*half_*(1.0f/s.w + 1.0f/s.h), 1.0f), rich_rise(0.25f, 0.7f, fp/min(s.w, s.h)));
    float3 tone = float3(1.0f, 1.0f, 1.0f - 0.3f*t[7]*(luck.y - 0.5f))*(1.0f + t[7]*(luck.x - 0.5f) + t[9]*(c.w - 0.5f));
    float stripe = cloth ? mix(built_band(abs(s.x/s.w - 0.5f) - 0.5f, 0.25f, max(fp*0.6f, 0.004f)), 0.5f, rich_rise(0.4f, 0.9f, fp)) : 0.0f;
    if (wood) {
        float f = fract(rich_noise(float3(s.x*0.45f + luck.z*50.0f, s.y*9.0f, luck.x*60.0f)).w*9.0f);
        stripe = saturate(0.2f + 0.5f*mix(f*f*rich_rise(1.0f, 0.85f, f), 0.3f, rich_rise(0.005f, 0.02f, fp)) + 1.1f*(c.w - 0.5f));
    }
    o.base = mix(mix(color, color2, stripe)*tone, color2*(0.5f + c.w), joint);
    o.rough = mix(o.rough + t[11]*(c.w - 0.5f) + 0.3f*t[11]*(luck.z - 0.5f), 0.85f, joint);
    if (t[18] > 0.0f && grid > 0.0f && up < 0.7f) {
        const bool runs = t[17] < 0.0f;
        float v = rich_noise(float3(p0.xy*(scale*t[18]), p0.z*scale*t[19] + s.row*5.0f)).w;
        float there = rich_rise(t[20], t[21], v)*grid*(runs ? 0.3f + exp((s.y - s.h)*2.6f) : rich_rise(0.06f, 0.01f, fp)*(1.0f - joint));
        if (runs) o.base *= 1.0f - 0.6f*min(there, 1.0f);
        else o.base = mix(o.base, float3(0.45f), there), o.metal = mix(o.metal, 1.0f, there);
    }
    o.slope = (wood ? s.v*c.y : c.xyz)*(t[8]*t[10]);
    if (half_ > 0.0f) o.slope += way*rich_shoulder(e - half_*0.5f, t[5], t[6]) + (s.u*(luck.y - 0.5f) + s.v*(luck.z - 0.5f))*t[12];
    if (t[16] > 0.0f && (up < 0.7f || t[17] > 0.0f)) {
        const float2 at = float2(s.x, s.y), all = float2(s.w, s.h), first = float2(t[13], t[14]);
        float2 x = built_rivet(at, all, first, t[15]), y = built_rivet(at, all, first, 1e4f);
        x = x.x*x.x + y.y*y.y < y.x*y.x + x.y*x.y ? float2(x.x, y.y) : float2(y.x, x.y);
        float r = length(x)/t[16], there = built_band(r, 1.0f, max(fp*0.6f/t[16], 0.08f))*rich_rise(6.0f, 2.0f, fp/t[16]);
        o.base *= 1.0f - there*(t[17] < 0.0f ? 0.7f : 0.0f) - 0.4f*(1.0f - rich_rise(1.0f, 1.8f, r))*(1.0f - there)*near;
        o.slope -= (s.u*x.x + s.v*x.y)*(1.1f*t[17]*there*r/t[16]);
    }
    o.slope *= near;
    o.low = joint;
    if (paper) {
        float z = rich_upright(p0, axis, false).z/max(low, 1e-9f);
        o.glow = (0.8f + 0.4f*c.w)*(1.0f - 0.38f*min(z*z, 1.0f))*(1.0f - joint)*(half_ > 0.0f ? 0.5f + 0.5f*rich_rise(half_, half_ + w*0.22f, e) : 1.0f);
    }
}
