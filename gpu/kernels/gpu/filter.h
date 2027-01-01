// denoise_atrous() of ../metal/shaders/Denoise.metal for a group of 8 by 8 pixels at once. There every pixel works out how
// far each of the 3 by 3 pixels around it is from the 3 by 3 around each of its 25 taps, 225 distances and 450 reads. The
// 3 by 3 of neighbours are nearly the same, so here a group works out each distance once, for its pixels and a rim of one,
// and keeps them in its own memory: 25 times 100 for 64 pixels, 39 for each. What is added up is the same, in the same
// order; only the last bit may differ, as a sum is no longer rounded together with its last product.
#ifdef BLEEDNER_CARD
__attribute__((shared, loader_uninitialized)) static float apart_[25][100];

FN void group_wait() {
#if defined(__NVPTX__)
    __nvvm_bar_sync(0);
#else
    __builtin_amdgcn_fence(__ATOMIC_RELEASE, "workgroup");
    __builtin_amdgcn_s_barrier();
    __builtin_amdgcn_fence(__ATOMIC_ACQUIRE, "workgroup");
#endif
}

FN void filter_group(const Config &cfg, const Output *pixels, const float4 *src, float4 *dst, const float4 *guides,
                     uint spacing, uint more, uint2 first, uint lane) {
    const uint2 size = cfg.frame.xy;
    // The distances: of cell (x, y) of 10 by 10, whose pixel is `first` - 1 + (x, y).
    for (uint k = lane; k < 100u; k += 64u) {
        const uint2 a = uint2(first.x + k % 10u - 1u, first.y + k / 10u - 1u);  // below 0 is far above the size
        if (any(a >= size)) continue;
        const uint ai = a.y * size.x + a.x;
        float4 u = src[ai];
        if (more != 0u) u.w *= guides[ai].z;
        const float uu = dot(u.xyz, u.xyz);
        for (uint t = 0; t < 25u; ++t) {
            const uint2 b = uint2(a.x + uint((int(t % 5u) - 2) * int(spacing)), a.y + uint((int(t / 5u) - 2) * int(spacing)));
            if (any(b >= size)) continue;
            const uint bi = b.y * size.x + b.x;
            float4 v = src[bi];
            if (more != 0u) v.w *= guides[bi].z;
            const float3 e = u.xyz - v.xyz;
            apart_[t][k] = (dot(e, e) - u.w - min(u.w, v.w)) / (0.5f * (u.w + v.w) + 2e-4f * (uu + dot(v.xyz, v.xyz)) + 3e-6f);
        }
    }
    group_wait();
    const uint2 xy = first + uint2(lane & 7u, lane >> 3);
    if (any(xy >= size)) return;
    const uint i = xy.y * size.x + xy.x, cell = ((lane >> 3) + 1u) * 10u + (lane & 7u) + 1u;
    const float inv = pixels[i].albedo.w;
    const float4 own = guides[i];
    const float allowed = more != 0u ? own.z : 1.0f;
    const float4 p = src[i] * float4(1.0f, 1.0f, 1.0f, allowed);
    const float3 pa = pixels[i].albedo.xyz * inv, pn = pixels[i].normal.xyz * inv;
    const float level = 1e-4f + dot(p.xyz, p.xyz);
    const float strict = (level + 2.0f * p.w) / (level + 5.0f * p.w);
    const float taps[5] = {0.0625f, 0.25f, 0.375f, 0.25f, 0.0625f};
    float3 sum = 0.0f;
    float weightSum = 0.0f, variance = 0.0f;
    for (int ty = -2; ty <= 2; ++ty) {
        for (int tx = -2; tx <= 2; ++tx) {
            const int2 shift = int2(tx, ty) * int(spacing);
            const uint2 at = uint2(int2(xy) + shift);
            if (any(at >= size)) continue;
            const uint j = at.y * size.x + at.x, t = uint((ty + 2) * 5 + tx + 2);
            float d = 0.0f, count = 0.0f;
            for (int dy = -1; dy <= 1; ++dy) {
                for (int dx = -1; dx <= 1; ++dx) {
                    const uint2 a = uint2(int2(xy) + int2(dx, dy)), b = uint2(int2(a) + shift);
                    if (any(a >= size) || any(b >= size)) continue;
                    d += apart_[t][uint(int(cell) + dy * 10 + dx)];
                    count += 1.0f;
                }
            }
            const float4 there = guides[j], q = src[j], albedo = pixels[j].albedo;
            float s = max(apart(pa, albedo.xyz * albedo.w, own.x, there.x, 2.5f, 0.0f, 0.006f),
                          apart(pn, pixels[j].normal.xyz * albedo.w, own.y, there.y, 2.5f, 0.0f, NORMAL_LEAST));
            float g = saturate(1.0f - 0.25f * max(s * strict, d / count));
            g *= g;
            g *= g * taps[tx + 2] * taps[ty + 2];
            sum += g * q.xyz;
            variance += g * g * q.w * (more != 0u ? there.z : 1.0f);
            weightSum += g;
        }
    }
    const float r = 1.0f / max(weightSum, 1e-30f);
    const float left = variance * r * r;
    dst[i] = float4(sum * r, sqrt(left * sqrt(left * p.w)) / allowed);
}
#endif
