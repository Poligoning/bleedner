# What a graphics card needs for --better

These were the notes for adding it to the kernels, which have it now: `gpu/kernels/README.md` says how. They are kept for the reasons
in them. [SAMPLING.md](SAMPLING.md) says what `--better` is for. The CPU has it in `src/render.blood`,
`src/shade.blood` and `src/math.blood`; names in backticks are functions there. Parts 1 to 3 need no new pass and give most of the gain
in open scenes. Part 4 is for rooms lit by a sky picture.

All measurements here are from the CPU.

## 1. Even pairs per bounce (Random.metal, stream/Trace.metal, shaders/Trace.metal)

Now `Rng.f()` hands out dimensions in the order of the calls. A single draw (lobe, sky pixel) shifts all later ones, so the two numbers of a direction come from two different pairs, and after 24 draws all is left to chance.

- New: `float2 pair_at(uint bounce, uint k)`, for bounce < 7 and k = 0..7. It is the code of `f()` with `d = (bounce + 1) * 16 + 2 * k`, giving both numbers. It must not change `dim`.
- After the camera ray set `dim = 24`, so that `f()` gives PCG numbers. From bounce 7 on use `f()` for all.
- Who gets which pair of a bounce:

| k | for |
|---|---|
| 0 | y: transmission, or whether to walk into the surface if transmission is 0 |
| 1 | lobe and direction, see part 2 |
| 2 | place in the sky picture |
| 3 | x: the mark for picking among many lights; y: which emissive triangle |
| 4 | place on the emissive triangle |
| 5 | the short ray for dirt |
| 6, 7 | places on the first and second light sampled |
| 2, 4 | third and fourth light, if there is no sky picture / no emissive triangle |

- Everything else keeps `f()`: alpha, rough glass, the walk, Russian roulette, strands. (The CPU gives strands pair 1 for their first two numbers.)

## 2. One number for lobe and direction

With `u = pair_at(bounce, 1)` and the lobe chances pd, ps, pc:

- `u.x < pd`: diffuse, with `u.x / pd`
- `u.x < pd + ps`: specular, with `(u.x - pd) / ps`
- else: clearcoat, with `(u.x - pd - ps) / (1 - pd - ps)`

Limit the result to below 1 (the CPU uses 0.9999999; in float use 0x1.fffffep-1f). `u.y` is the second number. Drawing the lobe from another pair made shader_showcase worse than now (0.96 against 0.90); this made it better (0.79).

## 3. The sky picture (gpu_pack.blood, Lights.metal)

- **Weight of a pixel.** `environment()` blends neighbours, but the table has the pixel's own brightness. A dim pixel beside the sun is then picked rarely and counts for very much. Use the mean of the blended lookup over the pixel: weights 1/8, 3/4, 1/8 in x (wrapping) times the same in y (clamped), as in `env_mean`, times the row's sine as now.
- **Pick by row, then column** (`Env.spread`), with the pair (u, v): the row by u from a table of h rising row sums, the column by v within the row. What is left of u and v is the place in the pixel. No third and fourth number.
- **Precision.** `pixels.w` is one float running sum over all pixels (2 million for a 2k picture), so late in the table a dim pixel's share is lost in rounding. Let `w` start again in each row, and put the row sums (h floats) in a buffer of their own. Then pdf = (row share) * (pixel's share of its row) * w * h / (2 pi^2 sin).
- The pick knows its pixel coordinates. Use them for colour and pdf in place of `env_pixel(wi)`: this saves two atan2 per pick. `env_pdf` stays for rays that leave the scene.

## 4. Learning where the light comes from (rooms)

Only if there is a sky picture of at least 16 x 8 pixels, and from 16 samples on. Constants: 8192 regions, 16 x 8 tiles, PLAIN 0.3, LED 0.5, HIDDEN 2.4.

**Buffers**
- `lead`: 8192 x 258 counters: 128 for tiles of the sky, 128 for tiles of all directions, 2 for how many told. The CPU has 64-bit counters in units of 1/65536, limited to 10000 a time. With 32 bits a sum can overflow: use two words with a carry, or float atomics (then two runs may differ in the last bits).
- `led`: 8192 x 258 floats: rising shares of both groups, and two flags for "learnt".
- `strips`: 16 x h floats: for each upright strip of the sky, rising sums over its rows.

**Pass A**, the first max(4, min(32, spp / 8)) samples of all pixels, which stay in the picture:
- Region of a hit (`Ctx.region`): cells of a size that is a power of two near 0.3 x the distance from the camera, and the coarse normal, hashed.
- After each sky pick, add `lum(what it gave, with 0 if blocked) / lum(beta)` to its tile. The shadow ray must have been answered first: in the streaming kernels this belongs where `Shadows` are resolved, which needs region and tile kept with the shadow ray. Picks that count for nothing must be told too, as 0.
- For the first 6 bounces of a path keep {region, tile of wi, lum(L) so far, cos / (pdf * lum(beta))}, beta being that after the bounce. When the path ends, or the branch does, add `(lum(L) - was) * by` to the direction's tile. That is 16 bytes a bounce in the path's state.

**Between**: `hidden` over `lead`. If it is 2.4 or less, drop all of part 4 for this picture (open scenes lose 5 to 15 % otherwise). Else `learnt` makes `led`; a group with fewer than 48 told, or a sum of 0, stays unlearnt. This may well run on the CPU.

**Pass B**, all other samples (sample numbers go on, so the pairs stay even):
- Sky pick (`Ctx.sky_pick`): u < 0.3: as in part 3 with u / 0.3. Else a tile by `led`, a row of its strip by `strips`, a column within strip and row by v.
- Its pdf is that of part 3 times `Ctx.sky_more`: 0.3 + 0.7 * (learnt share of the tile) / (the tile's share of the sky). **The same factor belongs in the weight of a ray that leaves the scene**, by the region of the surface it left. So the region has to be in the path's state (4 bytes).
- Diffuse directions: with the stretched number x of part 2, x < 0.5 takes a tile of directions by `led` (`Ctx.way`, all tiles have the same solid angle), else the cosine with (x - 0.5) / 0.5.
- `pdf_opaque` gains `pd * 0.5 * (g(wi) - cos / pi)`, where g is the tile's learnt share * 128 / (4 pi). **It is needed in all three places**: for the direction taken, in the weight of every light sample (lamps, sky, emissive triangles), and so in the path's pdf.

A wrong mean shows at once with `clamp=0`: compare 8192 samples with and without, in linear light.

## The clamp

With the clamp on (the default, 10) the mean is not the same as now, and should not be: the picture of today loses light because the spikes of part 3 are cut off. In the room it is 0.33 of 255 darker than the same picture with `clamp=0`; with `--better` nothing measurable is lost.

## Checking the mean in 8-bit pictures

Smooth areas with little noise mislead: in fur.pipe the ground near the horizon lies on a rounding edge (243.5), and a check at 8192 samples showed a "bias" of 0.024 of 255 that was only rounding. Repeat with slightly different exposures and take the mean of the differences, or compare before rounding.
