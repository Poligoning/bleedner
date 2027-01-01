// Motion blur: adds a moment to those before, and after the last makes the samples of the whole frame.
// The noise is that within the moments, as on the CPU: what moves is not noise. In between, `squares`
// is the sum of the variances of the moments.
inline void add_moment(device Output *all, device Output *pixels, uint moment, bool last, uint i) {
    Output p = pixels[i], a = {};
    if (moment) a = all[i];
#ifdef __METAL_VERSION__  // there the function takes what is in the card's memory only
    a.squares.xyz += pixel_variances(pixels[i]);
#else
    a.squares.xyz += pixel_variances(p);
#endif
    a.squares.w += p.squares.w;
    a.color.xyz += p.color.xyz, a.albedo.xyz += p.albedo.xyz, a.normal.xyz += p.normal.xyz, a.normal.w += p.normal.w;
    if (!last) {
        all[i] = a;
        return;
    }
    float hits = max(a.normal.w, 1.0f), inv = a.albedo.w = 1.0f / hits, each = 1.0f / float(moment + 1u);
    float3 c = a.color.xyz * inv, b = a.albedo.xyz * inv, n = a.normal.xyz * inv;
    a.squares.xyz = (a.squares.xyz * (each * each) * hits + float3(dot(c, c), dot(b, b), dot(n, n))) * hits;
    pixels[i] = a;
}
