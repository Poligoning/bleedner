Rooms and streets look a lot better now, you can drag parts around with the mouse, and there's a plugin that shows your model in Roblox Studio after each save. AI agents need far
fewer words to get something done. A big part of this is by riel ([@rielreal](https://github.com/rielreal)), who sent it all in one go. Thanks riel!

### New

- **Click and drag in `bleedner view`**, by riel. Click a part, drag an arrow, and the `move()` in your script changes. Ctrl snaps, Ctrl+Z undoes, Ctrl+D copies a part and Delete takes
  it out. More in [docs/VIEW.md](https://github.com/Poligoning/Bleedner/blob/main/docs/VIEW.md#moving-parts).
- **Your model in Roblox Studio after each save**, by riel. Run `bleedner sync chair.pipe`, press Connect in the plugin, and keep working. This has been tried in Studio. Bricks, wood and
  other patterns show their colours there too, which is newer than that try. It's a preview: to keep a model, export it as before. More in [docs/SYNC.md](https://github.com/Poligoning/Bleedner/blob/main/docs/SYNC.md).
- **Painted pictures.** `--painted` (or `render(painted=0.7)`) makes a picture look painted by hand: fine detail melts into strokes, edges stay clear, lights glow. The strokes stick to
  the things in the picture, so films don't flicker. More in [docs/LOOKS.md](https://github.com/Poligoning/Bleedner/blob/main/docs/LOOKS.md#painted-pictures).
- **Rigged characters from other programs**, by riel. `skeleton("hero.glb")`, `clips("hero.glb")` and `load("hero.glb", parts=true) | bind(p)` keep the bones, weights and clips of a file,
  and you can add clips of your own. More in [docs/MOTION.md](https://github.com/Poligoning/Bleedner/blob/main/docs/MOTION.md#a-rigged-character-from-another-program).

### Materials

- **Nine new ones for rooms, streets and stations**: `mat("floor", shader="floortiles")`, and the same with `walltiles`, `concrete`, `panels`, `paper`, `floorboards`, `plaster`, `wornpaint`
  and `awning`. They come in real sizes, and rows fit a wall without a cut tile at the top. `paper` glows from within, for screens and lanterns. `wornpaint` is chipped at the edges.
- **Marble, roof tiles, cobbles, bark, cracks, shingles and timber** are made anew. Marble has veins that branch and fade, roof tiles are round and lie over each other, cobbles have
  even joints, timber has real rings and some knots. Dark marble works too: `mat("x", shader="veins", color="#16181c", color2="#d8d4c8")`.
- **Moss**, and whatever else you put in the gaps with `over(where="gaps")`, grows in tufts.
- **Gold** was a bit too green. It has the colour of measured gold now, in pictures and in files.
- A see-through wire fence and a dome of light are in `examples/places`. More in [docs/LOOKS.md](https://github.com/Poligoning/Bleedner/blob/main/docs/LOOKS.md#for-rooms-streets-and-stations).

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
  [docs/MCP.md](https://github.com/Poligoning/Bleedner/blob/main/docs/MCP.md).

### Roblox

- **`--budget N`** keeps an export to about N triangles, by riel. Parts get simpler where it shows least. More in [docs/ROBLOX.md](https://github.com/Poligoning/Bleedner/blob/main/docs/ROBLOX.md#fewer-triangles).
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

### Downloads

| System | File |
|---|---|
| Linux (64-bit PC) | `bleedner-VERSION-linux-x86_64.tar.gz` |
| Mac (Apple chip, macOS 15 or later) | `bleedner-VERSION-macos-arm64.tar.gz` |
| Windows 10 and 11 | `bleedner-VERSION-windows-x86_64.zip` |

Unpack it and open `START.txt`, it has the first commands. The programs aren't signed, so your Mac or Windows may complain the first time; `START.txt`
says what to do. The live preview needs SDL 3.
