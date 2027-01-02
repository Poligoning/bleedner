More of what you'd open Blender for: shaping, painting and mending models, and checking them against a drawing. All of it is by riel ([@rielreal](https://github.com/rielreal)).
Thanks again!

### New

- **Sculpting.** `pull`, `inflate`, `pinch`, `flatten`, `relax` and `stretch` change a soft area of a part, on both sides at once if you like.
- **Paint in one place.** `paint()` puts a spot, a line, a gradient or a picture on a part, without UVs: blush, eyes, a logo. It goes into GLB files and Roblox exports too. Pictures
  with it are made on the processor for now, also with `--gpu`. More in [docs/LOOKS.md](https://github.com/Poligoning/bleedner/blob/main/docs/LOOKS.md#paint-in-one-place).
- **Compare with a picture.** `bleedner render --reference art.png` puts your model next to the picture and over it. It says how much of the outline matches, where your model is too
  wide or too narrow, and which colours the picture has. AI agents can do the same. More in [docs/MCP.md](https://github.com/Poligoning/bleedner/blob/main/docs/MCP.md).
- **Take a model apart.** `clean()` mends a loaded mesh, `split()` gives its pieces, and `take()` keeps or removes what you point at.
- **FBX files.** `load("hero.fbx")` reads meshes, materials and pictures. Skeletons and clips work as from a `.glb`. Shape keys are left out.
- **`--check`** looks for what is probably wrong: parts that float, flicker, are hidden or too thin to see, and with `--out f.glb` skin that tears or parts that come off in a clip. It says
  what to write, too. AI agents always get this. Exports and pictures don't look for it on their own, so they are as fast as before.
- **More in `bleedner view`.** Turn and scale parts, type exact numbers, pick several parts and change colours. More in [docs/VIEW.md](https://github.com/Poligoning/bleedner/blob/main/docs/VIEW.md).
- **Japanese and other fonts.** `text3d(font=)` reads `.otf` and `.ttc` files too, and finds the fonts of your system by file name.
- **`a, b = b, a`**, and `body, hat = split(...)`.

### Good to know

- Old scripts give the same files as in 1.3.0, and take as long.
- FBX files were tried with files from Blender and from tests, not with one from Mixamo or Maya yet. If one of yours doesn't load right, send it to me!
- `bleedner-gpu.kernels` is the same as in 1.3.0, so you can keep the one you have.

### Downloads

| System | File |
|---|---|
| Linux (64-bit PC) | `bleedner-VERSION-linux-x86_64.tar.gz` |
| Mac (Apple chip, macOS 15 or later) | `bleedner-VERSION-macos-arm64.tar.gz` |
| Windows 10 and 11 | `bleedner-VERSION-windows-x86_64.zip` |

Unpack it and open `START.txt`, it has the first commands. The programs aren't signed, so your Mac or Windows may complain the first time; `START.txt`
says what to do. The live preview needs SDL 3.
