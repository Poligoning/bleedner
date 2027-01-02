# Bleedner

**3D modeling and rendering from short scripts.** Write a few lines, get a model, a picture or a film. It is one small
program without an installer, fast enough to run on every save, and made to be driven by people and by AI agents alike.

![A small house made with the building pieces, rendered by Bleedner](docs/images/house.jpg)

This line, saved as `crate.pipe`, is a whole script:

```
crate = box(1, 1, 1) | bevel(all, 0.04, segs=3) | mat("wood")
```

- **Real modeling:** cuts, bevels, shells, sketches, lofts, gears, threads, text, terrain, skeletons and falling bodies.
- **Real rendering:** path traced on the processor or the graphics card, or drawn in a few hundredths of a second.
- **Gaussian splats:** `splats("room.ply")` shows a place rebuilt from photographs, with your parts in it.
- **Live preview:** a window that follows your script each time you save it, where you can move, turn and scale parts, and the script changes too.
- **Sculpting and paint:** pull and smooth a soft area of a part, and put colours or pictures on one place.
- **Comparing with a picture:** your model next to concept art, with what does not match yet.
- **Characters:** people, animals and anything with a skeleton, with ready motions or your own from BVH and GLB files.
- **Animations that AI agents can check:** `bleedner motion` says in words, or in one picture, what a clip does, what your last change did, and what looks wrong.
- **Materials:** bricks, rust, bark, marble, tiles, floorboards, brushed metal and more, which need no pictures, and one over another.
- **Building pieces:** walls, floors, stairs, roofs, windows and fences that snap together.
- **For AI agents:** a built-in [MCP server](docs/MCP.md), by which an agent reads the language, writes and mends its scripts, looks
  at pictures of them and exports files.
- **Formats:** GLB, STL, OBJ, 3MF, STEP, USDZ, PLY, SVG and more, both ways for most of them. FBX files can be loaded.
- **Game engines:** GLB goes into most of them as it is. For Roblox there is a mode of its own, with textures, collision
  boxes and animated characters ([docs/ROBLOX.md](docs/ROBLOX.md)), and a plugin that shows the model in Studio after each
  save ([docs/SYNC.md](docs/SYNC.md)).

| | | |
|---|---|---|
| ![Brick tower](docs/images/tower.jpg) | ![Wooden crate](docs/images/crate.jpg) | ![Fur, traced on a graphics card](docs/images/fur.jpg) |

## Get it

Download it from the [releases](../../releases), unpack it and run it: there is nothing to install. Linux on x86-64 is where
it is at home. There are builds for Macs with Apple chips and for Windows 10 and 11 too. On Windows, graphics cards and the preview are
new and [not tried on a real card](docs/GPU.md#windows).

## Try it

```sh
bleedner render --fast --out crate.png crate.pipe   # a quick picture
bleedner render --out crate.png crate.pipe          # a traced one
bleedner render --gpu --out crate.png crate.pipe    # on the graphics card
bleedner eval --out crate.glb crate.pipe            # a model
bleedner view crate.pipe                            # look around in it, click a part and drag it
bleedner sync crate.pipe                            # show it in Roblox Studio after each save
bleedner spec                                       # the language
```

You don't have to learn the language: give `bleedner spec` to your AI agent, or add the MCP server, and say what you want.
Every part comes back with checks (closed, pieces, holes, volume, size), so the agent can find and fix its own mistakes.

## Side by side

Bleedner grew out of [Bob](https://github.com/Bndrwe/bob) 1.4. Scripts for it still run, and most of them look better now. The same scenes in Bob 1.4,
Blender 5.3.1 and Bleedner 1.3, with the same light and the same number of samples:

![A room with a window, and glowing balls](docs/images/compare/light.jpg)
![Metal and bevels up close](docs/images/compare/edges.jpg)
![A can with a label, and a bottle with a glass](docs/images/compare/objects.jpg)
![A coffee cup and a living room](docs/images/compare/scenes.jpg)

What was wrong and why is in [docs/DIFFERENCES.md](docs/DIFFERENCES.md).

## How fast

Whole runs on a graphics card, start to picture, at 1280x720 with 128 samples a pixel and no denoiser:

| Scene | Bleedner 1.3 | Bob 1.4 | Blender 5.3.1, Cycles |
|---|---|---|---|
| still life | **0.8 s** | 1.7 s | 2.5 s |
| cup | **0.8 s** | 2.1 s | 3.1 s |
| interior | **1.2 s** | 2.8 s | 4.7 s |

On the processor Bleedner 1.1 takes 6 to 10 s for the same scenes, and Bob 12 to 14 % longer. Blender took about twice as long as Bleedner 1.0.
Models of large scenes are written in about 70 % of Bob's time: a street of houses in 28 ms instead of 37.

Measured on a Radeon RX 7900 GRE and a Ryzen 9 9950X, Blender with hardware ray tracing on the card. The samples are the same,
not the noise: against Blender, Bleedner's is a little lower in the first two scenes and higher in the interior, where it takes
about half as many samples again to be level. Blender does far more than this, of course.

## Build

It is written in [Blood](https://blood-lang.org). You need version 0.0.22 of it and Clang 16 or later, on Linux (x86-64 with
AVX2) or macOS (Apple chips).

```sh
blood build --release --lto=full bleedner.main -o bleedner
python3 gpu/build.py    # only for --gpu: bleedner-gpu.kernels; on a Mac it needs no other tools
```

[`release/build.sh`](release/README.md) makes a somewhat faster program from the same sources, on Linux.

- **`--gpu`** needs an AMD card with the HIP runtime, an NVIDIA card with its driver, or a Mac with a chip of Apple's. It has
  run on three so far, a Radeon RX 7900 GRE, an Apple M4 and a GeForce RTX 4070 Ti; for all others the code is only compiled.
  `bleedner devices --check` tests yours in a few seconds and prints a report to put into an issue. Without a card, everything runs on the processor.
- **`bleedner view`** needs SDL 3, on a Mac `brew install sdl3`; [docs/VIEW.md](docs/VIEW.md) has the other ways.

## Read on

| | |
|---|---|
| [CHANGELOG.md](CHANGELOG.md) | what changed in each version |
| [docs/VIEW.md](docs/VIEW.md) | the live preview and its keys |
| [docs/SYNC.md](docs/SYNC.md) | a model in Roblox Studio that follows the script |
| [docs/MCP.md](docs/MCP.md) | for AI agents: how to add the server, and what it can do |
| [docs/LOOKS.md](docs/LOOKS.md) | materials, and painted pictures |
| [docs/MOTION.md](docs/MOTION.md) | moving characters, checking a motion, and rigs from other programs |
| [docs/GPU.md](docs/GPU.md) | graphics cards: which ones, how to test yours |
| [docs/SAMPLING.md](docs/SAMPLING.md) | `--better` and `--adaptive`: cleaner pictures in the same time |
| [docs/DENOISER.md](docs/DENOISER.md) | `--denoiser`: Intel Open Image Denoise, for walls without patches |
| [docs/ROBLOX.md](docs/ROBLOX.md) | models for Roblox Studio, step by step |
| [docs/DIFFERENCES.md](docs/DIFFERENCES.md) | what was mended in the pictures and models, and why |

## License

[MIT](LICENSE); [THIRD-PARTY.md](THIRD-PARTY.md) names the code that has licenses of its own. Bleedner is not affiliated with Blender or Roblox.
