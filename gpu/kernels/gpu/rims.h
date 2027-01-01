// Edges that shade as if they were rounded, for triangles that have a list of the hard edges near them: Ctx.rounded of
// src/rims.blood in single precision. Included after the Metal types.
//
// `edges` has three records for each triangle that has any. Without a list they are the normals across its sides, as
// at first, with w 0. With one, xyz of the first is 0 and the three w are: where the list starts in `edges`, counted in
// uints, how long it is, and the widest radius in it. The list has for each edge the record it starts at:
//   0: where the edge starts,   w: the radius there
//   1: the way to its end,      w: how much more the radius is there
//   2: the normal beyond at 0,  w: the number of its rim; edges of one rim come one after the other
//   3: the normal beyond at 1,  w: 1 / the square of its length
#pragma once

// How many edges have a list at this triangle, 0 for none.
inline uint rims_near(const device float4 *edges, uint edge) { return as_type<uint>(edges[3u * edge + 1u].w); }

// n at p, bent toward what is beyond the edges near it. `dist` is how far p is from the three sides: all edges are there or
// beyond. `fine`: what is finer fades, 0 for nothing.
inline float3 rims_bend(const device float4 *edges, uint edge, uint many, float3 n, float3 p, float3 dist, float fine) {
    if (min(dist.x, min(dist.y, dist.z)) >= edges[3u * edge + 2u].w) return n;
    const device uint *list = (const device uint *)edges + as_type<uint>(edges[3u * edge].w);
    float4 to[32];  // of each rim the normal beyond its nearest point, and k
    uint m = 0u;
    float rim = -1.0f, best = 0.0f;
    for (uint i = 0u; i < min(many, 32u); ++i) {
        const device float4 *e = edges + list[i];
        float3 q = p - e[0].xyz, d = e[1].xyz;
        float along = dot(q, d) * e[3].w, t = saturate(along);
        float3 off = q - d * t;
        float gap2 = dot(off, off), r = e[0].w + e[1].w * t;
        if (gap2 >= r * r) continue;
        if (e[2].w != rim) {
            if (best > 0.0f) ++m;
            best = 0.0f;
            rim = e[2].w;
        }
        float s = 0.5f - 0.5f * sqrt(gap2) / r;
        if (fine > 0.0f) s *= saturate(1.5f - fine / max(r, 1e-30f));
        float k = s / (1.0f - s);
        // Past its end an edge bends as far as p lies beside it and not ahead.
        if (along != t && gap2 > 0.0f) {
            float3 side = q - d * along;
            k *= min(sqrt(dot(side, side) / gap2), 1.0f);
        }
        if (k > best) {
            best = k;
            to[m] = float4(mix(e[2].xyz, e[3].xyz, t), k);
        }
    }
    if (best > 0.0f) ++m;
    float3 out = n;
    for (uint a = 0u; a < m; ++a) {
        float k = to[a].w;
        if (m > 1u) {
            // As far as two rims lead to the same normal they share.
            float k4 = k * k * k * k, sum = k4;
            for (uint b = 0u; b < m; ++b)
                if (b != a) {
                    float o = to[b].w * to[b].w;
                    sum += o * o * max(dot(to[a].xyz, to[b].xyz), 0.0f);
                }
            k *= k4 / max(sum, 1e-37f);
        }
        out += to[a].xyz * k;
    }
    return unit(out);
}
