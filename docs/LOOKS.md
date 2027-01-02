# Materials

`mat()` takes a word for what something is made of (`mat("steel")`), a pattern (`shader=`) or pictures (`texture=`). This is about the newer
patterns, about putting one material over another, about painting on a part, and about pictures on round things. All of it works in renders, with `--fast`, on a graphics card (but for `paint()`), and in the pictures that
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

## Paint in one place

```
head = sphere(0.5) | smooth(60) | mat("skin") | paint("eye.png", at=(0.17, 0, 0), size=0.2, side=front, mirror=x) | paint(color="#ff6f7a", at=(0.25, 0, -0.15), side=front, size=0.2, soft=1, alpha=0.6, mirror=x)
hair = cone(0.1, 0.01, 0.8) | color(0.15, 0.1, 0.35) | paint(color="#ff66b8", from=-0.1, to=0.3)
```

`paint()` puts a mark on one part by its place in the model, without UVs. Write several one after the other: the last lies on top. Each is one of these:

| What | How |
|---|---|
| A spot: blush, dirt | `color=`, `at=(x,y,z)`, `size=`, `soft=` from 0 (a sharp edge) to 1. `at=` also takes a list of places, for freckles |
| A line: a scar, a stripe, a brow | `color=`, `line=[(x,y,z), ...]`, `size=`, `soft=`. It follows the surface between the points |
| A gradient: hair tips, a fade on cloth | `color=`, `from=`, `to=`: two heights or two points. None of the colour at `from=`, all of it from `to=` on |
| A picture: an eye, a logo, a tattoo | `"eye.png"`, `at=`, `size=`. What is clear in the PNG stays clear |
| A flat shape | `color=`, `shape=` as `extrude2d()` takes it, `at=` where its (0, 0) comes. A loop in another is a hole |

- `size=` is how wide it is, in the units of the script. `alpha=` is how much of it there is, 0 to 1.
- `side=front` (back, left, right, top, bottom or a way) puts it on as seen from there: then only the other two numbers of `at=` have to be right. Without it the mark goes to the nearest place of the part, and a picture faces the way the surface does there.
- A mark is not on the back of the part, and a picture not on what is turned away from it.
- `mirror=x` puts its mirror image on the other side of x = 0, `mirror=y` and `mirror=z` on that of y = 0 and z = 0.
- Paint has the gloss and the relief of what is under it. It covers light and glass, and metal under it looks painted.
- It goes along with `move()`, `rot()`, `scale()` and `bind()`. Put it after what changes the shape and after `mirror()`, `array()`, `radial()`, `add()` and `join()`, and before `bind()`.

A GLB gets a painted part with its whole look in pictures, patterns too. They are 1024 pixels wide, in a GLB and with `--roblox` (there unless you say how wide).
On glass the file says for each pixel how clear it is: a GLB in a picture of its own (`KHR_materials_transmission`), which not every viewer reads, and with `--roblox` in the alpha of the colours. If such a part looks solid in Studio, set `AlphaMode` of its SurfaceAppearance to Transparency.
A picture with holes that is on the part already loses them in a file when you paint over it.
A graphics card does not know paint: such a scene is rendered on the CPU, with a note if you asked for the card. Files without pictures (STL, OBJ) have none of it.

## Pictures on round things

```
ball = sphere(0.7) | mat(texture="stone.png", normal_tex="stone_normal.png", tscale=0.5)
```

Without `unwrap()`, a picture with a normal map goes round a sphere, cylinder, cone, torus, `revolve()`, `tube()` or `sweep()` by itself: a whole number of times, so no seam
shows if it repeats. `tscale=` is about how wide a tile is. On other parts it's put on from the sides and blended where the part turns. With `texture=` alone say `uv=true`
to get the same; without it you get the picture put on from the sides, as always. `unwrap(few=true)` cuts other shapes into fewer, larger pieces.

Near the poles of a ball the picture gets narrower, as in other programs.
