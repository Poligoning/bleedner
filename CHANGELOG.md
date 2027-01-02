# Changelog

## Not released yet

- **Made for AI agents.** `bleedner mcp` has an `edit` tool: write a script once, then change a few lines, and each edit answers with the check and a picture.
  `render` looks at one part up close, from inside a room, without a part, at a clip at chosen seconds and at the collision boxes. `check` and `export` count triangles against a
  budget. More in [docs/MCP.md](docs/MCP.md).
- **More of Python.** `xs[::-1]`, `x in (1,2)`, `f(*xs)`, `for n, (a, b) in enumerate(xs)`, `a & b`, and `_skin = mat(...)` for many parts. Values that nothing uses are no longer dropped in
  silence, and a part that is inside out gets a warning.
- **Click and drag in `bleedner view`.** Click a part, drag an arrow, and the `move()` in your script changes. Ctrl snaps, Ctrl+Z undoes, Ctrl+D copies a part
  and Delete takes it away. More in [docs/VIEW.md](docs/VIEW.md).
- **Compare with a picture.** `bleedner render --reference art.png` puts your model next to the picture and over it, and says how much of the shape
  matches, where it is too wide or too narrow, and which colours the picture has.
- **Sculpting.** `pull`, `inflate`, `pinch`, `flatten`, `relax` and `stretch` change a soft area of a part, on both sides at once if you like.
- **Paint in one place.** `paint()` puts a spot, a line, a gradient or a picture at a place of a part, without UVs: blush, eyes, a logo. Roblox exports have it too.
- **Take a model apart.** `clean()` mends a loaded mesh, `split()` gives its pieces and `take()` keeps or removes what you point at.
- **FBX files.** `load("hero.fbx")` reads meshes, materials and pictures. Skeletons and clips work as from a `.glb`.
- **Warnings about what looks wrong.** Parts that float, flicker, are hidden or too thin, and skin that tears in a clip.
- **Japanese and other fonts.** `text3d(font=)` reads `.otf` and `.ttc` files too and finds fonts of your system by file name.
- **More in `bleedner view`.** Turn, scale, type numbers, pick several parts and change colours.
- **`a, b = b, a`** and other lists of names on the left of `=`.
- **One face or one edge.** `faces(near=(0,-1,2))` and `edges(near=(0,-1,2))` pick what you mean by where it is, in `bevel`, `fillet` and `inset`. The new
  `extrude()` pulls a face out or pushes it in.
- **`--budget N`** keeps a Roblox export to about N triangles. Parts get simpler where it shows least.
- **Collision boxes for thin parts far apart.** Two window panes in one long part get a box each. They used to share one that filled the space between them.
- **`bleedner sync`** shows the model in Roblox Studio after each save, with the plugin in `studio/`. It has not run in Studio itself yet. More in
  [docs/SYNC.md](docs/SYNC.md).
- **Scripts that use scripts.** `use("kit.pipe")` brings in the functions, variables and parts of another file, so a team can share one kit. A `def` can have
  steps now: `def post(h) = { w = h/8; box(w,w,h) }`.
- **Rigged characters from other programs.** `skeleton("hero.glb")`, `clips("hero.glb")` and `load("hero.glb", parts=true) | bind(p)` keep the bones, weights and
  clips of a file. More in [docs/MOTION.md](docs/MOTION.md).

## 1.2.0 (2 January 2027)

The biggest one yet. Pictures look a lot better: smooth walls, clean edges, soft light and real materials. You can make animated characters now, also for Roblox. And animated
exports are about twice as fast.

### New

- **Soft light.** `--soft` (or `render(soft=0.5)`) spreads the light of the sun and of lamps, like on a hazy day. 0 is off, 1 is the softest. Quick renders
  (`--fast`) skip it.
- **Intel's denoiser, if you want it.** Put [Intel Open Image Denoise](https://github.com/RenderKit/oidn/releases) in a folder called `oidn` next to Bleedner and it gets
  used by itself. It's a bit smoother than ours and a bit slower. `--denoiser own` goes back to ours. More in [docs/DENOISER.md](docs/DENOISER.md).

### Characters, animation and modeling

- **Ten more motions**: crouch, climb, swim, sit down, sit, fall, dance, get hit, pick something up and die. Walking, running, jumping and the rest move more softly.
- **Motion from files.** `motion(rig, "run.bvh")` puts a BVH recording or a clip from a `.glb` on your character, whatever its size.
- **Faces.** `morph()` gives a part named shapes like a smile or a blink, and the `.glb` has them as morph targets. Flags and other parts that bend move in the `.glb` now too.
- `layer()` waves with one arm while the legs walk, `look()` turns the head to a point.
- **People.** `skeleton("person")` and `person()` make a dressed, rigged person in three lines: a closed body with a face and hands, eight hairstyles, beards, and clothes that bend with it. `body()` makes one part alone. See docs/PEOPLE.md.
  `person()` without `wear=` wears a shirt, trousers and shoes. `wear=[]` is the bare body.
- **Characters for Roblox.** `--roblox` now takes the skeleton and its clips along: you get a skinned character that stands, walks and attacks, with a small script
  that plays them. And `--r15` turns clips into emotes and attacks for the players' own avatars. Checked against a stand-in so far, not in Studio itself. If you
  try it, tell me how it goes! ([docs/ROBLOX.md](docs/ROBLOX.md#characters))
- **Smooth letters.** `text3d("Bakery", font="my.ttf")` writes with a TrueType font of yours, with kerning, any characters the font has, lines (`\n`) and
  slanted edges (`bevel=`). Without `font=` you still get the block letters. Bleedner comes with no font, and .otf files with PostScript outlines don't work.
- **`detail()`** gives a plain part the look of a finer one. Make a rock with 80,000 triangles, cut a copy down to 300, and the small one gets a normal map of the
  big one. Works in pictures, in GLB files and with `--roblox`.
- **`drape()`** drops a cloth on a part: tablecloths, tarps, banners. It lies still, it isn't an animation.

### Materials

- **Nine new patterns**: `mat("wall", shader="bricks")`, and the same with `cracks` (add `emission=8` for lava), `rust`, `timber`, `veins`, `cobbles`, `tiles`, `shingles` and `bark`. Each has
  its own colours, gloss and relief. Bricks and tiles go round towers and balls without a seam and meet at corners.
- **`over()`** puts one material over another: `mat("green_paint") | over("rust", shader="rust", where="edges")`. Also in patches, in the gaps between stones, at the top or bottom, or on
  what faces up, like snow.
- **Pictures on round things** look right now. A stone texture with a normal map goes round a ball, a pipe or a vase without a seam, with no `unwrap()` needed.
- `unwrap(few=true)` cuts a part into fewer, larger pieces.
- **Brushed metal looks brushed.** You see fine lines along the grooves, and it gets calmer towards the middle, like on a real pan. `grooves=0.5` shows less of them, `grooves=0` none. The hard line around the middle
  of a ball with `brush="spun"` is gone, and the grooves run around cylinders and boxes now too. Pictures with brushed metal change, models don't.
- More in [docs/LOOKS.md](docs/LOOKS.md). Old scripts keep their look and their models.

### Faster

- **Animated characters export about twice as fast** as in 1.1. A game character with six clips took 0.54 s of processor time on a small server, now 0.29.

### Fewer tries

- **All errors at once.** A script with five mistakes tells you all five, each with its line and what to write instead. It used to stop at the first. Lines that
  only fail because of an earlier mistake stay quiet.
- **Several views in one picture.** `--views front,right,back,iso` puts them next to each other, each with its name. AI programs get it in `bleedner mcp` too.
- `text3d("MOON TEA", wrap=4)` writes round a cup or a tin, `revolve(..., angle=120)` turns only part of the way, and `scale(2, origin=(x,y,z))` keeps that point in place.
- `bleedner spec characters` is a new short page on people and creatures that walk, with two examples to copy.

### Faster on NVIDIA cards, by Jack

- **RTX cards use their ray hardware now.** Jack ([@postdever](https://github.com/postdever)) wrote it. On an RTX 4070 Ti big scenes took about half the time of 1.1, one
  with 2 million triangles a third, and small ones 9 to 14 % less. It needs nothing but NVIDIA's driver, from version 535 on, and for now Linux. The first
  big picture takes a few seconds longer, while the driver gets ready.
- Without ray hardware, or if something goes wrong with it, pictures are made as before. More in [docs/GPU.md](docs/GPU.md#nvidias-cards).

### Better pictures

- **No more blotchy walls.** Plain walls came out patchy, with a dotted line at the ceiling and sometimes a black speck. All gone, and shadows and textures stay sharp.
- **Clean edges on bright things.** Windows, lamps and glints had little stairs along their edges, no matter how many samples you took.
- **Frosted glass** really scatters light now. Sunlight used to come through as sharp as through clear glass.
- **Porcelain** looked too grey. It's lighter and warmer now.
- **Skin, wax and the like** went dark where two parts touch, because the light inside them got lost there. Fixed, for everything with `subsurface=`.
- Materials with strong bump or normal maps had black patches. Fixed.

### Good to know

- Exports of things that don't move and quick renders take as long as in 1.1. On my Radeon most scenes are within 4 % of 1.1, some faster, some slower. My coffee
  cup (porcelain) takes about 20 % longer and a room behind frosted glass half again as long. Rooms on the processor take about 5 % longer.
- `bleedner-gpu.kernels` changed, so update it together with the program.
- Broken .obj files with faces that point at missing corners say so now, they used to load as nothing. Errors about `frames=`, `fps=` and `drop()` name their line.
- Models and exports of old scripts are the same as in 1.1, except animations that use `cycle()`, which move better now.
- The new graphics card code has run on a Radeon RX 7900 GRE, an Apple M4 and Jack's RTX 4070 Ti. On that one `bleedner devices --check` passes, with its ray hardware too. It
  tests your card in a few seconds.

## 1.1.0 (1 January 2027)

Big one. Macs and Windows get graphics card support, the live preview got a lot smoother, and Jack ([@postdever](https://github.com/postdever))
sent in the first two contributions. Thanks Jack!

### New

- **`--gpu` on Macs.** Runs on the graphics chip of Apple's M chips and is about twice as fast as the processor. The live preview works on Macs now too.
- **`--gpu` and the live preview on Windows.** AMD and NVIDIA. I don't have a Windows PC, so this is only tested in Wine so far. If you try it, tell
  me how it goes!
- **Gaussian splats**, by Jack. `splats("room.ply")` drops a 3D scan made from photos into your scene, with your own objects standing in it.
- **Smoother live preview with `--gpu`.** Big scenes used to go blurry while you moved around. My test street now stays sharp at 27 ms a frame (it took 70 before).
- **Cleaner renders with `--gpu`** on AMD and NVIDIA. From 48 samples up, the card looks where the picture is still noisy and spends its time there. Most scenes
  need a quarter to two thirds less time to look as clean, a few gain nothing.

### Faster

- Exporting the same thing again is much faster on Macs and Windows, because baked textures are kept (Linux already did that). A stair tower on my MacBook
  went from 0.9 s to 0.04 s.
- First exports are 7 to 10 % faster on my MacBook, and up to 22 % faster on a 4-core machine.
- Falling objects are 8 to 32 % faster, quick renders (`--fast`) about 8 %.

### Fixed

- **Security, Windows only:** `bleedner mcp` could be talked into writing files outside its folder. If you use it on Windows, please update.
- Labels, signs and other textures that aren't square came out blurry. Found and fixed by Jack.
- Tiny scripts or images that claim to be huge could eat all your memory. Now you get an error.
- Some broken 3D files loaded as bent models without a word. Now they say what's wrong.
- `bleedner mcp` couldn't show a picture of an animated script.
- If you let an AI write your scripts: errors now show the right way to write it, and a few mistakes that used to pass silently give a warning.

### Good to know

- `bleedner-gpu.kernels` changed, so update it together with the program.
- It's been run on a Radeon RX 7900 GRE, an Apple M4 and Jack's RTX 4070 Ti. The new sampling hasn't been on an NVIDIA card yet.
  `bleedner devices --check` tests yours in a few seconds, and I'd love to see the output.

## 1.0.0 (1 January 2027)

First release.
