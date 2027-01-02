# Materials

`mat()` takes a word for what something is made of (`mat("steel")`), a pattern (`shader=`) or pictures (`texture=`). This is about the newer
patterns, about putting one material over another, about painting on a part, and about pictures on round things. All of it works in renders, with `--fast`, on a graphics card (but for `paint()`), and in the pictures that
`--roblox` makes.

## Patterns with a relief

| `shader=` | What | Worth knowing |
|---|---|---|
| `"cracks"` | dark rock with cracks | `emission=8` makes them glow like lava |
| `"rust"` | metal that rust has eaten | `grime=0.2` for little of it, `0.8` for much; `color2=` is the metal |
| `"timber"` | wood with rings, long grain and some knots | `plank=0.15` lays it in boards |
| `"veins"` | marble with fine veins | `color2=` is the veins; light ones in dark stone work too |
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

## For rooms, streets and stations

| `shader=` | What | Worth knowing |
|---|---|---|
| `"floortiles"` | square tiles, 30 cm | `color2=` is the joints |
| `"walltiles"` | oblong tiles, 20 x 10 cm, each row moved by half a tile | the same |
| `"concrete"` | slabs with joints, bolt holes and streaks | `grime=0` is clean, `1` is very stained |
| `"panels"` | painted metal plates with rivets | `grime=` is how scratched |
| `"paper"` | paper with light behind it, for screens and lanterns | `grid=0.25` puts wooden bars over it, `emission=3` is brighter, `emission=0` is off |
| `"floorboards"` | long polished boards, along the longer side of a floor | `plank=0.2` for wider ones |
| `"plaster"` | a nearly smooth wall | |
| `"wornpaint"` | paint that is chipped, most at the edges | `on="wood"` or `"concrete"` in place of metal, `grime=` is how much is gone |
| `"awning"` | woven cloth with stripes | they run down a slope; `color2=` is the second stripe |

```
floor = box(6, 4, 0.1) | mat("floor", shader="floortiles")
screen = box(1, 0.04, 2) | mat("screen", shader="paper", grid=0.25)
locker = box(0.5, 0.5, 1.8) | mat("locker", shader="wornpaint", color="#b5401f")
```

The sizes are real ones, for a part in metres. `scale=` changes them: tiles are 1 / `scale` wide, so `scale=5` gives 20 cm. Rows fit a whole number of times up a wall, so nothing is cut at the top.
Parts under 60 cm get a finer pattern.

Plain woven cloth is `mat("fabric")`, with a colour in the name or `color=`. For a wire fence you can see through and a dome of light see [examples/places](../examples/places).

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

## Your own textures

```
wood = picture(4, 2, color="#8f5c33", tile=true)
 | paint(color="#54301a", alpha=0.8, where=smoothstep(0.4, 0.75, fbm(x*0.7, y*12)))
 | paint(color="#3a1f0e", at=[(rand(i)*4-2, rand(i,1)*2-1) for i in range(6)], size=(0.2,0.09), soft=0.8)
 | paint(color="#1d0f06", where=abs(y%0.5-0.25) > 0.235)
label = picture(1.6, 0.8) | paint(color="#f2e9d2", text="A-07", size=0.5)
door = box(3, 0.3, 5) | mat("wood", texture=wood, roughness=0.8) | paint(label, at=(0,-0.15,1), side=front)
```

`picture(w, h)` is a flat picture in the units of the script, with (0,0) in its middle, x to the right and y up. Each `paint()` is a layer, the last on top. Without `color=` it is clear, for
labels and faces. `tile=true` makes it repeat without seams, its shapes and its noise too. On a part one unit of the picture is one unit of the part, or `tscale=` says how wide it is.

A layer is a shape (`at=` with `size=`, `line=`, `shape=`, `text=`), another picture, or a formula. `where=` takes the formula and works it out for every pixel: 0 is nothing and 1 is all of the
colour. In it `x`, `y` and `r` are the place of the pixel, and `noise()`, `fbm()`, `cells()` and `smoothstep()` give grain, patches, cobbles and soft edges. Your own functions work there too.

Such pictures go wherever a file goes: `texture=`, `rough_tex=`, `bump_tex=`, `normal_tex=` and `paint()`. They are in renders, GLB files and Roblox exports, but on a part without UVs a plain GLB has
a flat colour in their place. All words: `bleedner spec picture`.

On round parts, such as a bowl, a can or a ring, `uv=true` puts the picture round the part: its width is the girth, and it goes up by the height. `paint()` right on a part takes the same words as on a picture, with points `(x,y,z)` in place of `(x,y)`.

## Pictures on round things

```
ball = sphere(0.7) | mat(texture="stone.png", normal_tex="stone_normal.png", tscale=0.5)
```

Without `unwrap()`, a picture with a normal map goes round a sphere, cylinder, cone, torus, `revolve()`, `tube()` or `sweep()` by itself: a whole number of times, so no seam
shows if it repeats. `tscale=` is about how wide a tile is. On other parts it's put on from the sides and blended where the part turns. With `texture=` alone say `uv=true`
to get the same; without it you get the picture put on from the sides, as always. `unwrap(few=true)` cuts other shapes into fewer, larger pieces.

Near the poles of a ball the picture gets narrower, as in other programs.

## Painted pictures

```
bleedner render --painted --out lane.png lane.pipe        or in the script: render(painted=0.7)
```

Makes the finished picture look painted by hand. 0.7 is the usual strength, and what you get without a number. `--painted 0.4` is a light touch, 1 has broad, rough strokes, 0 is off. It works for traced pictures, for `--fast` and for films.

Fine detail melts into flat strokes, edges stay where they are, lights get a glow and dark places keep their colour. Small things get a finer brush, so letters, eyes and little lamps stay readable. Strokes are as large
as the picture asks for: a small and a large picture look alike. Each stroke sits on the surface of its part and moves and bends with it, so a film doesn't crawl. When the camera comes closer, strokes are swapped for smaller ones one by one.

- It changes pictures only, never models. In a game, paint the strokes into the textures, or run a Kuwahara filter as a post effect if the engine lets you write one.
- Fur is painted as the body under it, and glass as one surface. With motion blur the strokes are where things are at the end of the blur.
- The preview window (`bleedner view`) shows the picture without it.
