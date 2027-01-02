# What was mended, and why

Pictures and models that came out wrong in the first version, what was the cause, and what changes. All else is kept the same to
the byte: 211 outputs (models, reports and pictures made on the CPU) are compared with approved ones before each change.

## `--fast`: no triangle is lost at a level edge

Since `5a2cd97`, in `Sheet.fill` of `src/draw.blood`.

**What the first version did.** It can leave out a whole triangle if one side of it lies exactly level in the picture. What is behind it
shows instead: often the dark back of the same wall, which looks as if a lamp did not light one half of it. The lamp has no
part in it. It happens when the camera looks straight along an axis, as in this scene:

```
wall = box(3,0.1,2, at=(0,0.9,1)) | mat(color=(0.55,0.2,0.12))
light("area", at=(-1.5,-2.5,2.5), look=(0,0,0.4), size=0.5, power=150)
camera((0,-3.6,1.2), (0,0,0.5), fov=36)
render(size=(320,180))
```

**Why.** Where a side crosses a row of the picture is found by dividing by how much the side leans. For a level side that is 0,
and rounding can make it -0. Dividing by it puts the start of every row infinitely far to the right, so nothing is drawn.

**What it does now.** A side that is level sets no start or end of a row. Each point is tested against all three sides
anyway, as before, so no other point changes.

**What changes.** Only `--fast` pictures on the CPU that had lost a triangle. Of 336 small scenes with the camera on an axis,
or near one, 47 jumped in the first version when the camera moved by a tenth of a millimetre, and none do now. The 211 outputs that are compared,
49 of them `--fast` pictures, are still the same files. `--fast --gpu` has code of its own and never had the fault.

`tests/draw/test_light.py` tests it.

## Things that glow light what is near them, and lamps may lie flush on a ceiling

In `trace` of `src/render.blood`: all lamps are aimed at and measured from `po`.

**What the first version did.** The way from a surface to a lamp starts a little above the surface, so as not to meet the surface itself, by a
hundred thousandth of 1 m and of how far the place is from the origin. But it is aimed and measured from the surface. To a part with
`mat(emissive=...)` nearer than about 1 m it then ends inside that part, which stands in its own light. To a `light("area")`
that lies flush on a ceiling it ends inside the ceiling.

| Light on a dull plate, over what is calculated | first version | now |
|---|---|---|
| under a glowing ball of 14 cm, 60 cm above | 0.002 | 0.99 |
| under one of 28 cm, 60 cm above | 0.04 | 0.99 |
| under one of 1 m, 3 m above | 0.98 | 0.99 |
| from an area lamp flush on a ceiling, over one 1 mm lower | 0 | 1.00 |

**What changes.** Scenes with things that glow near something get brighter there, some by much. Everything else that is lit by lamps
changes by rounding only. `--fast` does not trace such ways and is as before. `tests/render/test_lamps.py` tests it.

## Clear glass lets the light through that it should

In `pass_through` of `src/bvh.blood` and `trace` of `src/render.blood`.

**What the first version did.** A surface gets light in two ways: from places on lamps and in the sky picture that are picked, asked for by a ray that
goes straight on through glass, and from what its own rays happen to find. The two are weighed against each other. Behind glass both go wrong.
- Where the straight ray leaves the glass, its angle is taken for the angle inside the glass, though it is the one outside. Beyond 42
  degrees that is total reflection, so nothing comes through a pane. The sun at 60 degrees does not get into a room.
- What a ray finds behind glass is dropped, but picked light keeps the smaller weight that it has because of such rays. That part is lost, and
  with it nearly all that a polished floor mirrors of a glazed window. The rest of it is bright grain.

| Light, over what is right | first version | now |
|---|---|---|
| an even sky picture through a pane, on a plate under it | 0.06 | 0.99 |
| the sun at 60 degrees through a pane | 0 | 1.02 |
| a room under a sky picture, behind a glazed window | 0.68 | 1.00 |
| the same behind two panes | 0.68 | 1.00 |
| the bottom of a basin of water under a sky picture | 0.74 to 0.83 | 1.00 |

The first two are calculated. The others are compared with a plain sky of the same colour, which only rays find. The grain of a polished
floor under a glazed window was 0.76 of its mean light at 256 samples and is 0.11, as with rays alone.

**What it does now.** The angle is that outside on both sides. A ray that a surface has scattered keeps its weight through glass, over
the whole way since that surface, so what it finds there counts as it would without the glass. With `--better`, whose picks of the sky
are learnt, the way in which it left before the glass counts too.

**What changes.** Pictures with glass or water in them, by the path tracer. Rooms behind windows get brighter, and floors mirror the
windows. All others have the same bytes. A pane needs a thickness: a single
sheet of glass bends what is seen through it.

**What is still wrong.** A straight ray knows nothing of how glass turns and gathers light. So solid glass, as balls, and blocks that the light
enters at one side and leaves at one that is not parallel to it, throws too pale a shadow. A real one is dark, with bright spots in it. That of the first version is
dark too, for the wrong reason, and for balls it comes nearer to the truth than it is now. How far small pictures are from true ones, of 255:

| | first version | now |
|---|---|---|
| a block, a cup and a pool of water in the sun | 8.5 | 8.0 |
| a glass ball of 12 sides under two lamps | 6.1 | 7.0 |
| a round glass ball among others | 2.1 | 2.4 |

`tests/render/test_glass.py` tests what is mended.

## Frosted glass spreads light, soft light, porcelain
**Frosted glass** (`mat("glass", roughness=0.35)`, and anything else rough that lets light through, as a lampshade) let the sun and lamps
through as sharply as clear glass. Now a second ray goes to each light, in a direction spread as the glass may have spread it (`bent_way`), and
`veil` works out how much comes from there. Clear glass and water are as before (roughness up to 0.03). Against paths that nothing helps the
light is within 1 to 8 % (most where a lamp stands close to curved glass). A way through several rough panes is bent at the first one only.

**`render(soft=0..1)`, `--soft [0..1]`** makes the sun and lamps larger with the light they had in all, for shadows with wide edges as on a hazy day.
At 1 the sun is 100 degrees wide and lamps 50, seen from the middle of the scene; no lamp grows into what is near it. The sun in an HDRI is taken
out of the picture and made a lamp. An overcast sky has none and stays, and so do things that glow: make them larger. `--fast` draws
without it and says so; `view` shows it once the picture is traced.

**Under the surface** (porcelain, marble, wax) the walk of light began in a direction that had nothing to do with the eye's and lost light at a slant; it ended
at once where a pixel was coarser than a quarter of `sss_radius`, which left edges and grey patches on a cup; and with a radius for each
colour red and blue were lost. Now it is within a few per cent of Cycles. Porcelain takes 1.2 times as long on the CPU and 1.7 times on a card,
as more of it is scattered light.


## Rounded edges: how a face is cut into triangles does not show

In `src/rims.blood`.

**What the first version did.** Hard edges shade as if they were rounded a little. Each triangle bends its normals toward what is beyond its own
hard edges only. Where two triangles of one flat face meet, one may know of an edge near by and the other not, and their common side
shows: as teeth along the thin rim of a saucer, as a fan of fine lines on a ring, as breaks on the teeth of a gear, and as a small
wedge at most corners.

**What it does now.** Each triangle has a list of all hard edges of its face that are near enough, and a point is bent by how far it is
from them, whichever triangle it is in.
- On a strip the rounding is at most half as wide as the strip, and where two edges meet at a sharp angle it narrows toward the point.
- Round a rim that is made of many pieces the normal beyond turns evenly, and only the nearest point of the rim counts.
- Several edges add up, so that the faces at the corner of a box have the same normal there. Where a face turns inwards the bend
  goes round the corner. There the normals of the faces that meet differ a little at the point itself.
- A triangle has at most 32 edges in its list. If there are more, the farthest are made narrower until they do not reach it.

An edge alone on a wide face looks as it did, and how wide the rounding is by itself has not changed.

**What changes.** Pictures of parts with hard edges, by the path tracer and by `--fast`, but no model. It costs 1 to 2 % of the time of most
renders and 5 % on gears, where nearly all places are near an edge. Parts of 50,000 triangles or more have no rounding unless
`round=` asks for it, as before. `tests/render/test_edges.py` cuts shapes in three ways and wants the same picture.

## `bevel` of plates with holes: no bevel is lost, and no long wait

In `bevel` of `src/ops.blood` and `in_planes` of `src/csg.blood`.

**What the first version did.** A flat face with holes is stored as triangles, many of which run from one corner of the plate, or one
point of a hole, to all points of another hole. Next to that point they are thinner than the distance within which points
are joined, so the cutters for the edges there leave folded slivers. The cutter is then tried on the whole part, in up to ten
ways that take longer the more holes there are, and in the end it may be left out.

| `bevel(all,0.03,segs=2)` of a plate with round holes | first version | now |
|---|---|---|
| 16 holes: volume off by | 3.5 l | 0.001 l |
| 25 holes | 5 l | 0.001 l |
| 36 holes | 11 l; no bevel on the lower outer edges | 0.001 l |

**What it does now.** When a cutter fails close by, the bevel starts again on triangles as even as can be, and after each step the
faces that lie in one plane are joined to one outline and cut anew, and the fill around the foot of a boss is one ring, not a piece for
each side with a gap between. Only if that fails too does it go on as the first version did.

The first version also left an edge sharp, without a word, when the slivers of a cut touch in one corner, which looks to it like a new tunnel: a
plate of 3 by 6 with two bosses has no bevel on its four lower edges. Here that starts the bevel again as well. An edge that
does stay sharp, as over a hole that would lie open, gives a warning with its place. Of 430 random plates with holes, pockets or
bosses, all come out right here; in the old way 12 were wrong without a word and 15 took more than 5 s.

**What changes.** Parts where a cutter failed or was left out: plates with nine holes or more, some with one, and many with bosses. All others stay the same to the
byte, and with them the 211 outputs that are compared. `tests/model/test_bevel.py` tests it.

## `load()` of a file of several parts: each keeps its UVs

In `Loaded.mesh` of `src/read.blood`.

**What the first version did.** `load("x.glb")` makes one part of all that the file has. If its parts do not all have one material with
pictures, only the UVs of the first go with it. When the model is saved, each triangle of the others looks for its UVs on the
nearest triangle of the first and has them go on from there, which gives numbers that mean nothing. In a file of 200 parts with
UVs from 0 to 1 they went from -7 to 8.5. It is also slow: nearly all triangles are searched for.

**What it does now.** The part gets the UVs of all of them. A part that has none among others that do has zeros.

**What changes.** The UVs, and with them how many points there are, in a GLB made from a script that loads a file of several parts with
UVs; and where a picture put on such a part with `mat(texture=...)` lies. Saving the 200 parts took 3.3 s and takes 0.04 s.
`load(..., parts=true)`, `part=`, `bleedner convert` and files of one part are as before. `tests/model/test_load.py` tests it.

## Pictures that are not square are as sharp as square ones

In `Ctx.uv` of `src/render.blood` and `sheet` of `src/uv.blood`, and the same in `gpu/kernels`.

**What the first version did.** A picture put on by UVs that is much wider than high, or higher than wide, comes out blurred: the label of a can
of 6 to 1 as if it had a sixth of its pixels. Black and white stripes on a strip of 1.2 x 0.2 m kept 14 % of their contrast.

**Why.** From afar a smaller copy of the picture is looked up, whose texels are about as big as what the ray covers. How much that is was
taken as a part of the picture's shorter side on the surface, and then counted in texels of its longer side. In a square
picture that is not stretched these are the same, in one of 6 to 1 it is six times too much.

**What it does now.** The width and the height that the ray covers are each counted in the texels of that side, and the one with more decides.

**What changes.** Pictures of parts that have a picture by their UVs which is not square, by the path tracer and by `--fast`, on the CPU and on a card.
With a square picture nothing changes. The kernels are other ones, so their number is now 6: make `bleedner-gpu.kernels` again with the
program. `tests/render/test_wide.py` tests it.

## Edges of what is brighter than white are smooth

A pixel's samples are averaged as light, and what is over white is cut off afterwards. So a pixel that a lamp five times as bright as
white covers by a quarter was white too, and windows, lamps and glints had steps, no matter how many samples. To cut each sample
instead, as some renderers do, makes smooth edges but takes the light of rare bright paths away: caustics get dark and lamps glow less.

Now the light stays as it was, for the glow and the denoiser too. Each pixel also keeps the mean of its samples cut at white. When
the picture becomes bytes, a pixel that shows something bright before something dark is taken apart into both, each goes through the
tone curve by itself, and they are mixed by how much each covers. That it shows two things, albedo and normal tell, as they have no
noise: they differ among its samples, but not in the dark pixel beside it. Everything else keeps its bytes, and no pixel gets brighter.

| Edge pixels, off from samples cut at white (of 255, 256 samples) | before | now |
|---|---|---|
| window | 25.8 | 7.7 |
| lamps | 42.3 | 2.4 |
| thin bright lines | 62.0 | 1.8 |
| lamps out of focus | 74.0 | 11.2 |
| glints on metal | 30.8 | 14.5 |

Two cases stay as they were: bright spots in noisy light, and a thin line that has the colour and the direction of what is behind it.
`--fast` has steps too and is not changed: it does not know the exposure yet when it adds up a pixel. `tests/render/test_bright_edges.py`

With the same work a picture without a drop in it, as of `rain(0.001)`, is no longer black.

## Light under the surface where parts touch

A walk of light under a surface ended at the first surface it met. Where another part lay on it or was sunk into it, that was the inside of the
other part, where no light comes: lips on a face were black. This was so in 1.1 too, and Cycles has it as well. Now parts that both have
`subsurface=` are as one body: two plates look as if cut from one piece (`inside_of` tells where the walk is really outside). What is solid hides in
the material: as much comes back as if that went on there, so that no white eye shines through dark lids. In coloured material, as skin, that
also goes for what lies within a quarter of `sss_radius`. Strands of `fur()` do not end a walk. `tests/render/test_skin.py`

To pay for it, half of the steps in coloured material are led back to where the light came in (Krivanek and d'Eon 2014), and of walks longer than 32
steps half end while the rest count double. Both leave the light as it is.

## Pictures made on a card

`render --gpu` is not byte for byte what the CPU makes. See [`GPU.md`](GPU.md).

## Errors say what to write

Too many arguments by position: the error ends with the form of the call as `bleedner spec` has it, such as
`loft([(z,[(x,y),...]),...],segs=24,t=0,align=true)`. Before, it said "name the others" and no names. `color("red")`, `array(3, 2)`,
`hexagon`, `wedge`, `rename` and `emissive` name what to use, and a keyword of one letter is no longer taken for a misspelling of
any other one. `tests/script/test_errors.py` tests it.

## Warnings for what a script says and the model does not show

Models and pictures stay as they were; the report gets a line for a colour word on a metal (`black_steel`), for a colour that is
not known beside a preset that is (`cyan_neon`), for `mat("brick", color=)`, which has no bricks, and for `text3d(size=, h=)`, where `h=`
does nothing. `tests/script/test_silent.py` tests it.

## Names that are taken too

`rot(z=45)` is `rot(rz=45)`, and `array(3, x=2)` is `array(3, (2, 0, 0))`. Both were errors. `tests/script/test_names.py` tests it.

## Fewer first-try stumbles and `bleedner motion` weapon tracking

In `src/stumble.blood`, `src/lang.blood`, `src/feel.blood` and `src/packed.blood`.

- **`bleedner motion`** no longer drops held weapons when a script falls back to full evaluation (`plan.whole`), nor wipes valid parts when an unrelated part errors; `--how tip` reports the part error if no weapon was found.
- **No silent wrong meanings:** `rot(..., origin="center"|"base"|"origin")` works and rejects unknown strings (previously treated as `(0,0,0)`); `center=true` is accepted and `center=false` explains `z0=0`/`at=`; `prism(n, r, h)` makes an n-sided prism while `prism(pts, h)` stays `extrude2d`; `mat(color=(220,40,40))` and `color(220,40,40)` fail with the 0..1 values instead of blowing out the picture; `mat("panels", ...)` warns to add `shader="panels"`.
- **Common options that simply work:** `fog(density=)`, `box([sx,sy,sz])` / `box(size=)`, `bevel(w)` / `fillet(w)`, `mirror(x, keep=false)`, `shell(t, open_bottom=true)`, `color("#rrggbb")`, `cylinder(r1=, r2=, h=)`, `cone(r1=, r2=, h=)`, `metalness=`, `degrees=`, presets `iron`, `silver`, `bronze`, `titanium`.
