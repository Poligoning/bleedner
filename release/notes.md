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

### Downloads

| System | File |
|---|---|
| Linux (64-bit PC) | `bleedner-VERSION-linux-x86_64.tar.gz` |
| Mac (Apple chip, macOS 15 or later) | `bleedner-VERSION-macos-arm64.tar.gz` |
| Windows 10 and 11 | `bleedner-VERSION-windows-x86_64.zip` |

Unpack it and open `START.txt`, it has the first commands. The programs aren't signed, so your Mac or Windows may complain the first time; `START.txt`
says what to do. The live preview needs SDL 3.
