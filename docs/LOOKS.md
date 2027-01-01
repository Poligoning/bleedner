# Materials

`mat()` takes a word for what something is made of (`mat("steel")`), a pattern (`shader=`) or pictures (`texture=`). This is about the newer
patterns, about putting one material over another, and about pictures on round things. All of it works in renders, with `--fast`, on a graphics card, and in the pictures that
`--roblox` makes.

## Patterns with a relief

| `shader=` | What | Worth knowing |
|---|---|---|
| `"cracks"` | dark rock with cracks | `emission=8` makes them glow like lava |
| `"rust"` | metal that rust has eaten | `grime=0.2` for little of it, `0.8` for much; `color2=` is the metal |
| `"timber"` | wood with rings and long grain | `plank=0.15` lays it in boards |
| `"veins"` | marble with fine veins | `color2=` is the veins |
| `"bricks"` | a brick wall | `color2=` is the mortar |
| `"cobbles"` | rough stones | `color2=` is what is between them |
| `"tiles"` | roof tiles, each row over the one below | follows the slope of the roof |
| `"shingles"` | wooden or slate shingles, no two as wide | the same |
| `"bark"` | the bark of a trunk | the cut ends show rings |

```
wall = box(3, 0.3, 2) | mat("wall", shader="bricks")
trunk = cyl(0.3, 2.5) | mat("trunk", shader="bark")
lava = sphere(0.5) | mat("lava", shader="cracks", emission=8)
```

Each brings its own colours, gloss and relief. `color=`, `color2=`, `roughness=`, `scale=` and `bump=` change them (`bump=0` is flat, `2` twice as deep).
Bricks, tiles and shingles go round a tower or a ball in whole numbers, so there is no seam, and meet at the corners of a box.

The older patterns (`brick`, `wood`, `marble`, `noise`, `voronoi`, ...) and the words for `mat()` look as they did.

## Brushed metal

`mat("brushed_steel")` has fine lines up its sides. `brush="spun"` turns them round the axis, as on a pan or a lid, and `brush="sunburst"` has them run out from the middle, as on a dial.
`aniso=` is how much the metal is brushed. `grooves=` is how much you see the single lines, 0 to 1. Far away they fade into an even sheen. In the pictures that `--roblox` makes they are only if you say `grooves=`,
so that old models stay as they are.

## One material over another

```
door = box(1, 0.1, 2) | mat("green_paint") | over("rust", shader="rust", where="edges") | over("moss", color="#5a5c33", where="bottom", much=0.2)
```

`over()` takes what `mat()` takes, but pictures, and says where: `patches`, `edges` (where paint wears off), `gaps` (between stones, bricks or tiles), `up` (what
faces up, for snow and moss), `top` or `bottom`. `much=` is how much, 0 to 1, and `size=` how large the patches are or how far it reaches from an edge.
Up to three lie over each other. Edges shade as round as `size=`, and inner corners count as edges too.

## Pictures on round things

```
ball = sphere(0.7) | mat(texture="stone.png", normal_tex="stone_normal.png", tscale=0.5)
```

Without `unwrap()`, a picture with a normal map goes round a sphere, cylinder, cone, torus, `revolve()`, `tube()` or `sweep()` by itself: a whole number of times, so no seam
shows if it repeats. `tscale=` is about how wide a tile is. On other parts it's put on from the sides and blended where the part turns. With `texture=` alone say `uv=true`
to get the same; without it you get the picture put on from the sides, as always. `unwrap(few=true)` cuts other shapes into fewer, larger pieces.

Near the poles of a ball the picture gets narrower, as in other programs.
