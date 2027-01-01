// The second pass over a picture that is denoised: samples where the noise is, by `want`, `soft` and `deal` of src/render.blood, which says
// why. Its first samples are in `outputs`. What the others are spread by is worked out here in three steps; then src/gpu.blood has them
// traced in portions of PORTION samples, each with a sum of its own, side by side: a pixel whose samples came one after the other would
// hold up the card. Sums that lanes share are of whole numbers, so the same picture comes out every time.
#define PORTION 4u

// The light, paint and normal that the first samples of a pixel found, the variance of the light, and how much is covered there.
struct Seen { float3 light, paint, normal; float noise, cover; };
FN Seen seen_at(const Job &j, uint i) {
    const Output &p = j.outputs[i];
    const float some = float(j.batch.x), hits = j.cfg.options.w != 0u ? float(((const uint *)j.out)[i]) : some, inv = 1.0f / max(hits, 1.0f);
    Seen s = {p.color.xyz * inv, p.albedo.xyz * inv, p.normal.xyz * inv, 0.0f, hits / some};
    s.noise = max(p.squares.x * inv - dot(s.light, s.light), 0.0f) * inv;
    return s;
}
FN float likeness(const Seen &s, const Seen &to, float step) {
    const float3 a = s.paint - to.paint, n = s.normal - to.normal;
    const float far = 1.0f + 100.0f * (dot(a, a) + dot(n, n) * 2.0f / (1.0f + dot(to.normal, to.normal)) + step);
    return 1.0f / (far * far);
}
// The noise of one sample as the eye has it, from sums of brightness and variance with their weights.
FN float noise_in(float3 sum, float some, float exposure) {
    return max(sum.y, 0.0f) * exposure * exposure * some / (sum.x * exposure + sum.z * 0.05f);
}
// Pixel p moved by (x, y), at the edge of the picture if that leads out of it: the edge counts twice.
FN uint beside(const Job &j, uint2 p, int x, int y) {
    const int w = int(j.cfg.frame.x), h = int(j.cfg.frame.y), c = int(p.x) + x, r = int(p.y) + y;
    return uint((r < 0 ? 0 : r < h ? r : h - 1) * w + (c < 0 ? 0 : c < w ? c : w - 1));
}
// What all pixels have in common, in 65536ths: how many samples they need, and the noise of one sample of each. Then how many pixels
// there are in each sixteenth of a doubling of what they need. src/gpu.blood reads it as 4098 numbers.
struct Needs { ulong all, noise, bins[4096]; };

// b: what each pixel needs; a: the same without one of the pairs of pixels around it that are compared, for `soften`.
FN void need(const Job &j, uint2 p) {
    const uint i = p.y * j.cfg.frame.x + p.x;
    const float some = float(j.batch.x), spp = float(j.cfg.frame.z), exposure = j.settings.x;
    const Seen own = seen_at(j, i);
    float3 pairs[4], sum = 0.0f;
    float likes[4], like = 0.0f, cover = own.cover, bright = lum(own.light);
    for (uint k = 0; k < 4u; ++k) {
        const int x = int(k % 3u) - 1, y = int(k / 3u) - 1;
        const Seen s = seen_at(j, beside(j, p, x, y)), t = seen_at(j, beside(j, p, -x, -y));
        const float3 d = s.light - t.light;
        const float aa = dot(s.light, s.light), bb = dot(t.light, t.light);
        // How far the light differs beyond its noise.
        const float step = max(dot(d, d) - s.noise - t.noise, 0.0f) / (aa + bb + 0.01f);
        const float near = likeness(s, own, step), near2 = likeness(t, own, step);
        likes[k] = near + near2;
        pairs[k] = float3(sqrt(aa), s.noise, 1.0f) * (near + 0.15f) + float3(sqrt(bb), t.noise, 1.0f) * (near2 + 0.15f);
        sum += pairs[k], like += likes[k], cover += s.cover + t.cover, bright += lum(s.light) + lum(t.light);
    }
    cover /= 9.0f;
    const float edge = cover * (1.0f - cover), v = noise_in(sum, some, exposure) + edge;
    ((float *)j.b)[i] = sqrt(min(v, 0.4f)) / (like + 0.6f) + edge;
    float4 without;
    for (uint k = 0; k < 4u; ++k) {
        const float v2 = noise_in(sum - pairs[k], some, exposure) + edge;
        without[k] = sqrt(min(v2, 0.4f)) / ((like - likes[k]) * (4.0f / 3.0f) + 0.6f) + edge;
    }
    j.a[i] = without;
    // Its own noise against the brightness around it, in which one speck does not count for more than many pixels.
    const float noise = own.noise * exposure * exposure * some / (bright * exposure / 9.0f + 0.05f);
    add_ulong(&((Needs *)j.c)->noise, ulong(min(noise, 16.0f) * 65536.0f));
    add_ulong(&((Needs *)j.c)->all, ulong(min(sqrt(v) * (spp * 2.0f + 14.0f), (spp - some) * 1.15f) * 65536.0f));
}
// d: the mean of what the 3 by 3 pixels need. Those around it have looked at its light: of them it takes what they need without that.
FN void soften(const Job &j, uint2 p) {
    const uint2 size = j.cfg.frame.xy;
    float sum = 0.0f, count = 0.0f;
    for (uint n = 0; n < 9u; ++n) {
        const uint2 q = uint2(p.x + n % 3u - 1u, p.y + n / 3u - 1u);  // below 0 is far above the size
        if (any(q >= size)) continue;
        const uint i = q.y * size.x + q.x;
        sum += n == 4u ? ((const float *)j.b)[i] : j.a[i][min(n, 8u - n)];
        count += 1.0f;
    }
    const float v = sum / count;
    ((float *)j.d)[p.y * size.x + p.x] = v;
    add_ulong(&((Needs *)j.c)->bins[(as_type<uint>(v) >> 19) & 4095u], 1ul);
}
// How many portions pixel i gets. a: what it needs; knobs: by how much that is taken, and the fewest samples in all, as floats.
FN uint portions(const Job &j, uint i) {
    const float some = float(j.batch.x);
    return uint(max(clamp(((const float *)j.a)[i] * as_type<float>(j.knobs.x), as_type<float>(j.knobs.y), float(j.cfg.frame.z) * 8.0f) - some, 0.0f) / float(PORTION) + 0.5f);
}
// b: for each tile of 8 by 8 pixels how many portions those before each pixel have; c: how many the whole tile has.
FN void deal(const Job &j, uint2 p, uint lane) {
    const uint2 size = j.cfg.frame.xy, first = uint2(p.x & ~7u, p.y & ~7u);
    const uint tile = (p.y >> 3) * ((size.x + 7u) >> 3) + (p.x >> 3);
    uint before = 0u, own = 0u;
    for (uint k = 0; k <= lane; ++k) {
        const uint2 q = first + uint2(k & 7u, k >> 3);
        before += own;
        own = all(q < size) ? portions(j, q.y * size.x + q.x) : 0u;
    }
    ((uint *)j.b)[tile * 64u + lane] = before;
    if (lane == 63u) ((uint *)j.c)[tile] = before + own;
}
// Which pixel portion `at` of the picture is for, and the first of its samples. tiles: where the portions of each tile begin, and behind
// the last where they end; in: as `deal` left it; some: how many samples all pixels had before.
FN uint3 portion_in(const Config &cfg, const uint *tiles, const uint *in, uint some, uint at) {
    const uint2 size = uint2((cfg.frame.x + 7u) >> 3, (cfg.frame.y + 7u) >> 3);
    uint lo = 0u, hi = size.x * size.y - 1u;  // the last tile that does not begin behind it
    while (lo < hi) {
        const uint mid = (lo + hi + 1u) >> 1;
        if (tiles[mid] <= at) lo = mid;
        else hi = mid - 1u;
    }
    const uint left = at - tiles[lo];
    uint k = 0u;
    for (uint by = 32u; by != 0u; by >>= 1)
        if (in[lo * 64u + k + by] <= left) k += by;
    return uint3((lo % size.x) * 8u + (k & 7u), (lo / size.x) * 8u + (k >> 3), some + (left - in[lo * 64u + k]) * PORTION);
}
// The same with the lists in a and b of the job.
FN uint3 portion_of(const Job &j, uint at) { return portion_in(j.cfg, (const uint *)j.a, (const uint *)j.b, j.batch.z, at); }
// Adds to each pixel of a tile what its portions found, always in the same order. c: their sums, from that of portion knobs.x on.
FN void gather(const Job &j, uint tile, uint lane) {
    const uint across = (j.cfg.frame.x + 7u) >> 3;
    const uint2 p = uint2((tile % across) * 8u + (lane & 7u), (tile / across) * 8u + (lane >> 3));
    if (any(p >= j.cfg.frame.xy)) return;
    const uint *tiles = (const uint *)j.a, *in = (const uint *)j.b + tile * 64u, i = p.y * j.cfg.frame.x + p.x;
    const uint from = tiles[tile] + in[lane], to = lane < 63u ? tiles[tile] + in[lane + 1u] : tiles[tile + 1u];
    Output a = j.outputs[i];
    float hits = j.cfg.options.w != 0u ? float(((const uint *)j.out)[i]) : float(j.batch.z);
    for (uint k = from; k < to; ++k) {
        const Output &o = ((const Output *)j.c)[k - j.knobs.x];
        a.color.xyz += o.color.xyz, a.squares.xyz += o.squares.xyz, a.albedo.xyz += o.albedo.xyz, a.normal.xyz += o.normal.xyz, hits += o.normal.w;
    }
    a.albedo.w = 1.0f / max(hits, 1.0f);
    // What is covered of a transparent picture is told from this as if each pixel had had all samples: see finish_image().
    a.normal.w = j.cfg.options.w != 0u ? floor(hits * float(j.cfg.frame.z) / float(j.batch.z + (to - from) * PORTION) + 0.5f) : hits;
    j.outputs[i] = a;
}
