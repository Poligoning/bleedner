This one is about animations. AI agents can now tell what their motion really does, instead of guessing from a few pictures. And nearly everything around characters, painting and big models got faster.

### New

- **`bleedner motion`** tells in words what an animation really does: where hands, feet and the tip of a weapon are at the moments that matter, how fast, where the weight is, what your last
  change did, and what looks wrong (a foot that slides, a blade through the leg, a loop that jumps). Write what you want as `# goal slash: tip fastest at 0.38` and it says whether that holds.
  With `--out sheet.png` you get the whole motion in one picture. Made for AI agents, which have it as the tool `motion`. More in [docs/MOTION.md](https://github.com/Poligoning/bleedner/blob/main/docs/MOTION.md#see-what-a-clip-does-in-words).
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

### Downloads

| System | File |
|---|---|
| Linux (64-bit PC) | `bleedner-VERSION-linux-x86_64.tar.gz` |
| Mac (Apple chip, macOS 15 or later) | `bleedner-VERSION-macos-arm64.tar.gz` |
| Windows 10 and 11 | `bleedner-VERSION-windows-x86_64.zip` |

Unpack it and open `START.txt`, it has the first commands. The programs aren't signed, so your Mac or Windows may complain the first time; `START.txt`
says what to do. The live preview needs SDL 3.
