# A live window

```sh
bleedner view chair.pipe             # on the graphics card if there is one, else on the CPU; on a Mac on the CPU
bleedner view --cpu chair.pipe
bleedner view --device 1 --size 1600x900 chair.pipe
```

It shows the model as `--fast` draws it. Save the script, or a mesh or picture that it uses, and the model changes; the
camera stays where you left it. When the camera rests, the picture is path traced and gets cleaner for some seconds.

| Mouse or key | What it does |
|---|---|
| left button | turns around the target |
| middle or right button, or Shift and the left one | moves |
| wheel | goes nearer or farther, to what is under the mouse |
| C | the script's own camera |
| F | all in view, from the side you look from |
| B | the collision boxes that `--roblox` would write, over the model, each in another colour than the next |
| G | a figure of 5 studs beside it, as large as a Roblox character |
| P | path tracing off, or on again |
| R | loads the script again |
| H | these keys, in the window |
| Q or Esc | ends |

If the script has an error, the last model that worked stays. The error is written over it, in the title and on the terminal,
and goes with the next good save. A script that takes long runs beside the window, which says `loading ...` meanwhile.

For Roblox, `--studs`, `--collide N` and `--collide-ramps` count for the boxes as they do in `bleedner eval --roblox`. Without
`units("stud")` or `--studs` a stud is 0.28 m.

## What it needs

SDL 3: the package is `sdl3` on Arch, `SDL3` on Fedora, and `libsdl3-0` on Debian and Ubuntu. On a Mac it is `brew install sdl3`,
or `SDL3.framework` out of the `.dmg` of [SDL's releases](https://github.com/libsdl-org/SDL/releases), in the folder of the
program or in `/Library/Frameworks`. Bleedner is not linked with it. It is loaded when `bleedner view` starts, so everything else works without it.

On Windows, take `SDL3.dll` out of `SDL3-3.x.x-win32-x64.zip` from [SDL's releases](https://github.com/libsdl-org/SDL/releases) and put it
beside `bleedner.exe`, or into a folder of `PATH`. One in the folder where you work is not loaded.

With a card it needs what [GPU.md](GPU.md) says. It has been tried on Linux with Wayland. The Windows program has
only run in Wine, with a screen of SDL's that nobody sees.

## What it does not show

- Gaussian splats (`splats()`): they are in the pictures of `bleedner render` only. It says so when it loads such a script.
- A script that moves things with `t` stands still at its first frame.
- While the camera moves, a picture that takes too long gets smaller if that makes it much faster: past 30 ms on a card and
  50 ms on the CPU. A few pictures of another size at the start of a move tell. At rest it has the size of the window.
- Depth of field and motion blur: the first only in the traced picture, the second not at all.
- The traced picture is the mean of finished pieces. Very bright spots can be a little darker than in `bleedner render`.
- An orthographic camera becomes one with perspective when you use the wheel.
