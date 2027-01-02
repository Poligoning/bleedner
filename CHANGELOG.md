# Changelog

## Unreleased

Made for AI agents building things for Roblox, and for models that looked plain next to those from Blender.

### New

- **Paint your own textures in the script.** `picture(4, 2, color="#8f5c33", tile=true)` is a picture, and `paint()` puts layers on it: shapes, lines, text, and formulas for grain, rust
  or moss, as in `where=fbm(x*0.7, y*12) > 0.5`. Put it on with `mat("wood", texture=wood)` or as a label with `paint(label, at=...)`. 1024 x 1024 pixels with six layers take about 20 ms.
  More in [docs/LOOKS.md](docs/LOOKS.md#your-own-textures).
- **Soft shadow in creases.** `part | shade(0.5)` darkens corners and the places where parts meet. It is in pictures, GLB files and Roblox exports.
- **Fine detail on a simple part.** `detail(_fine, look=true)` also brings over the colours, patterns, paint and glow of the fine part, not only its bumps.
- **Cut UVs where you say.** `unwrap(seams=edges(...))`.
- **Hair, leaves and trees.** `strands(head)` covers a part with locks, leaves, scales or feathers, `strand([...])` makes one, and `branches(10)` grows a tree, an antler or a coral as
  one closed mesh.
- **Smooth joins with few triangles.** `body | blend(arm, r=0.1)` rebuilds only the seam.
- **Shapes.** `symmetrize(x)` makes both halves the same, `hull()` makes stones and gems, `shrinkwrap(body)` lays a plate or a strap on a body, and `loopcut(z, n=8)` adds rings.
- **Weights by hand.** `part | bind(p) | weight("hand_l", at=(x,y,z), r=0.12)` gives a place of the skin to one bone, for a jaw or a stiff hand.
- **Faces that talk in Roblox.** A `person()` or a head with a few `morph()` shapes becomes a dynamic head: it talks, blinks and shows feelings. This hasn't been tried in Studio yet.
  More in [docs/ROBLOX.md](docs/ROBLOX.md#faces), with [guide.pipe](examples/roblox/guide.pipe) to start from.
- **Collision for each part.** `leaves | collide("none")` and `trunk | collide(8)`, for Roblox.
- **It says what is lost.** `load()` names what it leaves out of a file: shape keys, empties, a second UV set and more. An export as `.glb` or another format names the parts whose
  pattern it can't hold.
- **AI agents hear it in the first answer.** `edit` and `check` take a `budget` and say how far over it a model is and what to cut, and they give the warnings that only came with the
  export. What was said before is not said again at length.
- **`paint()` on a part takes the same words** as on a picture: lists of places and lines, `rot=`, `size=(w,h)`, `text=` and up to 4096 points.
- **Pictures on round parts** go round by the girth and up by the height with `uv=true`, so a pattern on a bowl or a can is where you put it.
- **Dots work too:** `box(1,1,1).move(0,0,2).mat("wood")` is the same as with `|`.
- **Faces on top of each other inside one part** get a warning with `--check` and from the agent server. `join()` of two boxes can leave them: they flicker in Roblox and come black in
  Blender.
- **A better and shorter guide for AI agents.** It has recipes for painted wood, iron, worn paint, scales and a tree, and an export says which large parts are still one flat colour. The
  list of parts says which ones aren't shown, because a later part is made from them.

### Mended

- `--fast` shows pictures on parts without UVs as finely as they are, no longer in 31 x 31 blocks. With `--gpu` it still shows the blocks.
- A part 0.05 studs thick is no longer told to be 0.05 or more.

### Good to know

- Automatic weights are better on thin arms and on clothes joined with the body, so a character that lost a hand or had stiff knees moves differently now. Others stay the same.
- Stiff parts of a rigged character, like horns or shoes, have fewer points in Roblox exports. They look the same.
- A Roblox export of a `person()` or another face with shapes now has the talking head in it, also from an old script, and takes a few seconds longer.

## 1.4.1 (2 January 2027)

A small one: scripts work more often on the first try, for AI agents and for you.

### New

- **Words that AI agents try first now work:** `cube([2,1,0.5], center=true)`, `cylinder(r1=, r2=, h=)`, `bevel(0.05)`, `mirror(x, keep=false)`, `shell(0.1, open_bottom=true)`, `color("#ff3344")`, `prism(6, r, h)`,
  `rot(..., origin="center")`, `fog(density=)`, `metalness=`, and the metals iron, silver, bronze and titanium. Where a word is missing, like `capsule`, the error says what to write.

### Mended

- Colours like `(220,40,40)` gave a white picture. Now the error tells you the right numbers.
- `bleedner motion` still finds the weapon when another part of the script has an error.

### Good to know

- Old scripts give the same files as in 1.4.0, unless they said `mat("iron")`, silver, bronze or titanium: those were plain and are real metals now.
- `bleedner-gpu.kernels` is the same as in 1.4.0, so you can keep the one you have.

## 1.4.0 (2 January 2027)

This one is about animations. AI agents can now tell what their motion really does, instead of guessing from a few pictures. And nearly everything around characters, painting and big models got faster.

### New

- **`bleedner motion`** tells in words what an animation really does: where hands, feet and the tip of a weapon are at the moments that matter, how fast, where the weight is, what your last
  change did, and what looks wrong (a foot that slides, a blade through the leg, a loop that jumps). Write what you want as `# goal slash: tip fastest at 0.38` and it says whether that holds.
  With `--out sheet.png` you get the whole motion in one picture. Made for AI agents, which have it as the tool `motion`. More in [docs/MOTION.md](docs/MOTION.md#see-what-a-clip-does-in-words).
- **`hold()`** puts a weapon or a tool into a fist: `sword = _sword | hold(p, "r")`.

### Faster

- Painted parts go to Roblox about 5 times as fast, and render in about half the time with many marks.
- Rigged characters from `.glb` files are loaded and exported about 4 times as fast, and those from `.fbx` files take a third to a half less. People take about a quarter less.
- Sculpting, `clean()` and `unwrap()` on large meshes, cuts and joins whose sides lie flush, and `mirror()` of parts with many holes: 1.3 to 4 times as fast.
- Exports for Roblox again after a change: 10 to 25 % less, a whole street in 100 ms where it took 134.
- `--views` of a large scene takes half the time.

### Mended

- **Loading a Roblox export again keeps its size and hinges.** A chest of 3 studs came back 10.7 studs wide, and its lid lost the pivot. The files now say that they are in studs, and
  parts of `.glb` and `.gltf` files keep their pivots. Files written by 1.3.1 and older don't say so: export them again, or write `load("chest.glb", parts=true, from="stud")`.
- **A part that Roblox can't take is an error now**, for AI agents too: over 2048 studs long, or still over 20,000 triangles. It was a warning that was easy to miss. `--no-strict`
  writes the file anyway.
- `load(..., parts=true)` says so when it changes the unit of your script.
- A function of your own that has a parameter `r` gets it: `def post(w, r=0.05)` and `post(1, r=0.1)` gave 0.1 to `w`.

### Good to know

- Old scripts give the same models and pictures as in 1.3.1. Only two things differ: a Roblox file now says that it is in studs, and parts of a loaded `.glb` keep their pivots.
- `bleedner-gpu.kernels` is the same as in 1.3.1, so you can keep the one you have.
- `bleedner motion` sees the body as bones with a thickness, not cloth or hair. Have a look at a picture too before you call it done.

## 1.3.1 (2 January 2027)

More of what you'd open Blender for: shaping, painting and mending models, and checking them against a drawing. All of it is by riel ([@rielreal](https://github.com/rielreal)).
Thanks again!

### New

- **Sculpting.** `pull`, `inflate`, `pinch`, `flatten`, `relax` and `stretch` change a soft area of a part, on both sides at once if you like.
- **Paint in one place.** `paint()` puts a spot, a line, a gradient or a picture on a part, without UVs: blush, eyes, a logo. It goes into GLB files and Roblox exports too. Pictures
  with it are made on the processor for now, also with `--gpu`. More in [docs/LOOKS.md](docs/LOOKS.md#paint-in-one-place).
- **Compare with a picture.** `bleedner render --reference art.png` puts your model next to the picture and over it. It says how much of the outline matches, where your model is too
  wide or too narrow, and which colours the picture has. AI agents can do the same. More in [docs/MCP.md](docs/MCP.md).
- **Take a model apart.** `clean()` mends a loaded mesh, `split()` gives its pieces, and `take()` keeps or removes what you point at.
- **FBX files.** `load("hero.fbx")` reads meshes, materials and pictures. Skeletons and clips work as from a `.glb`. Shape keys are left out.
- **`--check`** looks for what is probably wrong: parts that float, flicker, are hidden or too thin to see, and with `--out f.glb` skin that tears or parts that come off in a clip. It says
  what to write, too. AI agents always get this. Exports and pictures don't look for it on their own, so they are as fast as before.
- **More in `bleedner view`.** Turn and scale parts, type exact numbers, pick several parts and change colours. More in [docs/VIEW.md](docs/VIEW.md).
- **Japanese and other fonts.** `text3d(font=)` reads `.otf` and `.ttc` files too, and finds the fonts of your system by file name.
- **`a, b = b, a`**, and `body, hat = split(...)`.

### Good to know

- Old scripts give the same files as in 1.3.0, and take as long.
- FBX files were tried with files from Blender and from tests, not with one from Mixamo or Maya yet. If one of yours doesn't load right, send it to me!
- `bleedner-gpu.kernels` is the same as in 1.3.0, so you can keep the one you have.

## 1.3.0 (2 January 2027)

Rooms and streets look a lot better now, you can drag parts around with the mouse, and there's a plugin that shows your model in Roblox Studio after each save. AI agents need far
fewer words to get something done. A big part of this is by riel ([@rielreal](https://github.com/rielreal)), who sent it all in one go. Thanks riel!

### New

- **Click and drag in `bleedner view`**, by riel. Click a part, drag an arrow, and the `move()` in your script changes. Ctrl snaps, Ctrl+Z undoes, Ctrl+D copies a part and Delete takes
  it out. More in [docs/VIEW.md](docs/VIEW.md#moving-parts).
- **Your model in Roblox Studio after each save**, by riel. Run `bleedner sync chair.pipe`, press Connect in the plugin, and keep working. This has been tried in Studio. Bricks, wood and
  other patterns show their colours there too, which is newer than that try. It's a preview: to keep a model, export it as before. More in [docs/SYNC.md](docs/SYNC.md).
- **Painted pictures.** `--painted` (or `render(painted=0.7)`) makes a picture look painted by hand: fine detail melts into strokes, edges stay clear, lights glow. The strokes stick to
  the things in the picture, so films don't flicker. More in [docs/LOOKS.md](docs/LOOKS.md#painted-pictures).
- **Rigged characters from other programs**, by riel. `skeleton("hero.glb")`, `clips("hero.glb")` and `load("hero.glb", parts=true) | bind(p)` keep the bones, weights and clips of a file,
  and you can add clips of your own. More in [docs/MOTION.md](docs/MOTION.md#a-rigged-character-from-another-program).

### Materials

- **Nine new ones for rooms, streets and stations**: `mat("floor", shader="floortiles")`, and the same with `walltiles`, `concrete`, `panels`, `paper`, `floorboards`, `plaster`, `wornpaint`
  and `awning`. They come in real sizes, and rows fit a wall without a cut tile at the top. `paper` glows from within, for screens and lanterns. `wornpaint` is chipped at the edges.
- **Marble, roof tiles, cobbles, bark, cracks, shingles and timber** are made anew. Marble has veins that branch and fade, roof tiles are round and lie over each other, cobbles have
  even joints, timber has real rings and some knots. Dark marble works too: `mat("x", shader="veins", color="#16181c", color2="#d8d4c8")`.
- **Moss**, and whatever else you put in the gaps with `over(where="gaps")`, grows in tufts.
- **Gold** was a bit too green. It has the colour of measured gold now, in pictures and in files.
- A see-through wire fence and a dome of light are in `examples/places`. More in [docs/LOOKS.md](docs/LOOKS.md#for-rooms-streets-and-stations).

### Writing scripts, by riel

- **More of Python works**: `xs[::-1]`, `x in (1,2)`, `f(*xs)`, `1 < x < 3`, `for n, (a, b) in enumerate(xs)`. `a & b` is what two parts have in common.
- **Functions with steps**: `def post(h) = { w = h/8; box(w,w,h) }`.
- **One look for many parts**: `_skin = mat("clay", color="#cc9988")`, then `part | _skin`.
- **Scripts that use scripts.** `use("kit.pipe")` brings in the functions, variables and parts of another file, so a team can share one kit.
- **One face or one edge.** `faces(near=(0,-1,2))` and `edges(near=(0,-1,2))` pick what you mean by where it is, in `bevel`, `fillet` and `inset`. The new `extrude()` pulls a face out or
  pushes it in.
- **Less goes wrong in silence.** You get a warning for a value that nothing uses and for a part that is inside out, and errors say what to write if you come from Python.

### For AI agents, by riel

- **`edit` in `bleedner mcp`**: write a script once, then change a few lines. Each edit answers with the check and, if you like, a picture. In riel's six test jobs an agent cost about
  half of what it did with 1.2. That was one run each, so yours may differ.
- `render` looks at one part up close, from inside a room, without the roof, at a clip at several moments and at the collision boxes. Answers only tell what changed. More in
  [docs/MCP.md](docs/MCP.md).

### Roblox

- **`--budget N`** keeps an export to about N triangles, by riel. Parts get simpler where it shows least. More in [docs/ROBLOX.md](docs/ROBLOX.md#fewer-triangles).
- **Thin parts far apart**, like two window panes in one part, get a collision box each. They used to share one that filled the space between them. Found and fixed by riel.
- A picture with holes (`texture=` with alpha) keeps them in the `.glb`. Before, the file didn't say that it had any.

### Faster

- **Pictures on a graphics card.** On an RX 7900 GRE most scenes need 5 to 17 % less time for each sample, because the card's ray hardware tests the triangles now too, and the trees are better.
  Cards without it have the better trees as well. On an RTX 4070 Ti a house, a crate and a stair tower took 13 to 14 % less.
- **RTX cards** use their ray hardware from 120,000 triangles on, not only from 200,000. A scene of 189,000 took a fifth less time that way. Measured by Jack.
- `--fast` draws cobbles, tiles and bark about a fifth faster.

### Fixed

- `bleedner view` did not follow the script any more after the first save if it used `detail()`.
- `--gpu` crashed on AMD and NVIDIA cards when a scene had one of the patterns (bricks, tiles...) together with frosted glass or fur. Found and fixed by Jack
  ([@postdever](https://github.com/postdever)).
- Bricks on the side of a wall had other colours on a Mac's graphics chip than on the processor.

### Good to know

- `bleedner-gpu.kernels` changed, so update it together with the program. It's half as large now, 19 MB instead of 39.
- That file is packed in a new way. It runs on my RX 7900 GRE and on an Apple M4. An RTX 4070 Ti ran a test version of 1.3, but not the new file yet, so if you have an NVIDIA card, please run
  `bleedner devices --check` and tell me what it says.
- Pictures and Roblox textures with the materials that were made anew look different from 1.2.
- Scripts from 1.2 still run. A few get a new warning. One thing reads differently: a line that starts with `+`, `*`, `/` or `&` goes on from the line above, and a `+ 2` down there used to be
  ignored.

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
