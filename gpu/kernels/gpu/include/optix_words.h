// The few words of NVIDIA's OptiX that the kernels use (-DBLEEDNER_OPTIX): a walk through a tree by the card's ray hardware, and
// what it met. Nothing here is from NVIDIA's headers, whose licence does not let them be passed on with this program.
// What a program for OptiX calls are functions whose names begin with _optix, which the driver puts in when it compiles the PTX.
// These names and the order of their arguments belong to version 87 of the interface (OptiX 8.0, drivers from 535 on), which
// src/gpu_optix.blood asks the driver for. It keeps old versions as they were.
#pragma once

enum : uint {
    OPTIX_NO_ANYHIT = 1u, OPTIX_FIRST = 4u, OPTIX_NO_CLOSEST = 8u, OPTIX_CULL_BACK = 16u,  // flags of a ray
    // Places in the table of programs: triangles have two, what is opaque and what lets light through; then strands that are
    // looked for, and strands that take light away.
    OPTIX_TRIANGLES = 0u, OPTIX_STRANDS = 2u, OPTIX_SHADE = 3u,
};

// The walk. Three words go along with the ray, which the programs below may change. What was met is then asked for by optix_met.
FN void optix_walk(ulong tree, float3 o, float3 d, float lo, float hi, uint flags, uint place, thread uint3 &w) {
    uint r[32];
#define R4(i) "=r"(r[i]), "=r"(r[i + 1]), "=r"(r[i + 2]), "=r"(r[i + 3])
#define Z4 "r"(0), "r"(0), "r"(0), "r"(0)
    // OptiX wants registers of floats for floats, and clang 23 has one kind for all of 32 bits.
    asm volatile("{ .reg .f32 f<9>; mov.f32 f0, %34; mov.f32 f1, %35; mov.f32 f2, %36; mov.f32 f3, %37; mov.f32 f4, %38; mov.f32 f5, %39; "
                 "mov.f32 f6, %40; mov.f32 f7, %41; mov.f32 f8, %42; "
                 "call (%0,%1,%2,%3,%4,%5,%6,%7,%8,%9,%10,%11,%12,%13,%14,%15,%16,%17,%18,%19,%20,%21,%22,%23,%24,%25,%26,%27,%28,"
                 "%29,%30,%31), _optix_hitobject_traverse, "
                 "(%32,%33,f0,f1,f2,f3,f4,f5,f6,f7,f8,%43,%44,%45,%46,%47,%48,%49,%50,%51,%52,%53,%54,%55,%56,%57,%58,%59,%60,%61,"
                 "%62,%63,%64,%65,%66,%67,%68,%69,%70,%71,%72,%73,%74,%75,%76,%77,%78,%79,%80); }"
                 : R4(0), R4(4), R4(8), R4(12), R4(16), R4(20), R4(24), R4(28)
                 // Kind of words, tree, ray, its time, mask, flags, place, step between kinds of one tree, what to call on a miss, words.
                 : "r"(0), "l"(tree), "f"(o.x), "f"(o.y), "f"(o.z), "f"(d.x), "f"(d.y), "f"(d.z), "f"(lo), "f"(hi), "f"(0.0f), "r"(255),
                   "r"(flags), "r"(place), "r"(1), "r"(0), "r"(3), "r"(w.x), "r"(w.y), "r"(w.z), "r"(0), Z4, Z4, Z4, Z4, Z4, Z4, Z4);
#undef R4
#undef Z4
    w = uint3(r[0], r[1], r[2]);
}

#define OPTIX_ASK(type, letter, name, call)                          \
    FN type name() {                                                 \
        type v;                                                      \
        asm volatile("call (%0), " call ", ();" : "=" letter(v));    \
        return v;                                                    \
    }
#define OPTIX_ASK_FLOAT(name, call)                                                                          \
    FN float name() {                                                                                        \
        float v;                                                                                             \
        asm volatile("{ .reg .f32 f; call (f), " call ", (); mov.f32 %0, f; }" : "=f"(v));                   \
        return v;                                                                                            \
    }
// What the last walk met.
OPTIX_ASK(uint, "r", optix_met, "_optix_hitobject_is_hit")
OPTIX_ASK(uint, "r", optix_met_number, "_optix_hitobject_get_primitive_idx")
OPTIX_ASK(uint, "r", optix_met_side, "_optix_hitobject_get_hitkind")
OPTIX_ASK_FLOAT(optix_met_far, "_optix_hitobject_get_ray_tmax")
FN float optix_met_at(uint i) {
    uint v;
    asm volatile("call (%0), _optix_hitobject_get_attribute, (%1);" : "=r"(v) : "r"(i));
    return as_type<float>(v);
}
// For the programs that are asked about what lies on the way.
OPTIX_ASK(uint, "r", optix_number, "_optix_read_primitive_idx")
OPTIX_ASK_FLOAT(optix_from, "_optix_get_ray_tmin")
OPTIX_ASK_FLOAT(optix_far, "_optix_get_ray_tmax")
OPTIX_ASK_FLOAT(optix_ox, "_optix_get_world_ray_origin_x")
OPTIX_ASK_FLOAT(optix_oy, "_optix_get_world_ray_origin_y")
OPTIX_ASK_FLOAT(optix_oz, "_optix_get_world_ray_origin_z")
OPTIX_ASK_FLOAT(optix_dx, "_optix_get_world_ray_direction_x")
OPTIX_ASK_FLOAT(optix_dy, "_optix_get_world_ray_direction_y")
OPTIX_ASK_FLOAT(optix_dz, "_optix_get_world_ray_direction_z")
OPTIX_ASK(uint, "r", optix_x, "_optix_get_launch_index_x")
OPTIX_ASK(uint, "r", optix_y, "_optix_get_launch_index_y")
#undef OPTIX_ASK
#undef OPTIX_ASK_FLOAT
FN float optix_word(uint i) {
    uint v;
    asm volatile("call (%0), _optix_get_payload, (%1);" : "=r"(v) : "r"(i));
    return as_type<float>(v);
}
FN void optix_put(uint i, float v) { asm volatile("call _optix_set_payload, (%0, %1);" : : "r"(i), "r"(as_type<uint>(v))); }
FN void optix_pass() { asm volatile("call _optix_ignore_intersection, ();"); }
FN void optix_tell(float t, float a, float b) {
    uint taken;
    asm volatile("{ .reg .f32 f; mov.f32 f, %1; call (%0), _optix_report_intersection_2, (f, %2, %3, %4); }"
                 : "=r"(taken) : "f"(t), "r"(0), "r"(as_type<uint>(a)), "r"(as_type<uint>(b)));
}
FN float3 optix_light(thread uint3 &w) { return float3(as_type<float>(w.x), as_type<float>(w.y), as_type<float>(w.z)); }
