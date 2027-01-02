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
| a click with the left button | picks the part under the mouse, or none |
| Shift and a click | picks one part more, or lets go of that one |
| left button on an arrow of the picked part | moves the part along that axis; with Ctrl in steps |
| left button on an arc | turns the part about that axis; with Ctrl in steps of 15 degrees |
| left button on a small square | makes the part longer or shorter along that axis; with Ctrl in steps of 0.1 |
| left button on a colour at the top | gives the part that colour; on the first one, the colour it has, you type another |
| middle or right button, or Shift and the left one | moves |
| wheel | goes nearer or farther, to what is under the mouse |
| C | the script's own camera |
| F | all in view, from the side you look from |
| B | the collision boxes that `--roblox` would write, over the model, each in another colour than the next |
| G, with no part picked | a figure of 5 studs beside it, as large as a Roblox character |
| P | path tracing off, or on again |
| R, with no part picked, or Ctrl+R | loads the script again |
| G, R or S, with a part picked | moves, turns or scales it with the mouse: see below |
| K | the colour of the picked part, typed as six digits |
| H | these keys, in the window |
| Ctrl+Z | undoes the last change that this window made to the script |
| Ctrl+Y or Ctrl+Shift+Z | does it again |
| Ctrl+D | writes the picked parts once more, under free names |
| Delete, or Backspace | takes the picked parts out of the script |
| Esc | stops a change, then lets go of the picked part, then ends |
| Q | ends |

On a Mac, Cmd does the same as Ctrl.

If the script has an error, the last model that worked stays. The error is written over it, in the title and on the terminal,
and goes with the next good save. A script that takes long runs beside the window, which says `loading ...` meanwhile.

For Roblox, `--studs`, `--collide N` and `--collide-ramps` count for the boxes as they do in `bleedner eval --roblox`. Without
`units("stud")` or `--studs` a stud is 0.28 m.

## Moving parts

Click a part. Its name and its line in the script stand at the bottom and in the title, and it gets a box and three arrows: x red,
y green, z blue. Drag an arrow and let go. The window tries out the script with the move, and if it runs, writes it once, with the
move in the line that makes the part:

```
seat = box(0.5, 0.5, 0.05) | mat("walnut")                     # before
seat = box(0.5, 0.5, 0.05) | mat("walnut") | move(0,0,0.42)    # after
```

If the line already ends with `move(...)` of three plain numbers, those change instead. They do so too if only the look of the
part comes after them: `mat`, `color`, `shader`, `over`, `fur`, `hair`, `smooth`, `flat`, or `pivot` with `center`, `base` or
`origin`. After anything else, such as `rot`, `cut`, `bevel` or a `mat` with `uv` or `normal_tex`, the move goes to the end of the
line. If the name is given in several lines, the last of them counts. Nothing else in the file changes. The numbers are in the
units of the script, as fine as a pixel on the screen. With Ctrl held a move goes in steps of 0.1, or of a whole stud after
`units("stud")`. Parts made from the moved one later in the script move with it.

## Turning, scaling and typing numbers

With a part picked, press G to move it, R to turn it or S to scale it. Move the mouse, then click or press Enter to keep the change.
Esc or the right button drops it. X, Y or Z chooses the axis. R starts with z, G follows the mouse on the screen, and S scales all
ways at once. Type a number for an exact amount: `R X 90 Enter` turns by 90 degrees about x, `S 1.5 Enter` makes the part half as
large again, `G Z -2 Enter` moves it down by 2. Backspace takes back a digit. With Ctrl held a turn goes in steps of 15 degrees and
a scale in steps of 0.1. Without it they go in whole degrees and in hundredths.

A part turns and scales about its own middle:

```
a = box(1) | move(2,0,0)                                       # before
a = box(1) | rot(0,0,30) | move(2,0,0)                         # after R 30
a = box(1) | scale(1.5,1,1) | rot(0,0,30) | move(2,0,0)        # after S X 1.5
```

If the line already has a `rot()` or `scale()` of plain numbers near its end, that one changes. Otherwise a new one is added, with
`origin=` if the middle of the part is not at zero there. If the old one turns about another point, the `move()` after it changes
too, or one is added, so that the middle stays where it is. X, Y and Z are those of the scene for a move and a turn. For a scale
they are the part's own, as far as its last `rot()` in the line tells.

## Several parts

Click one part, then others with Shift held. They move, turn, scale, and are copied or taken out together, as one change for Ctrl+Z.
They turn and scale about the middle of all of them, and scale only all ways at once. If one of them cannot be changed, none is.
With `--scene`, which also shows parts that others are made from, a part that is only a moved copy of another picked one moves with
it. To turn or scale the two, pick only one of them.

## Colours

If the part has `mat(..., color=...)` with `(r,g,b)` or `"#rrggbb"`, a row of colours stands at the top left. Click one, or press K,
type six digits such as `3fa07c` and press Enter. Only that colour changes in the script, and it is written as `"#3fa07c"`. K says why
if a part has no such colour, or if a note (`#`) stands between its numbers. With several parts picked, the row is there if each of them has one.

## What cannot be changed

Some parts cannot be changed here, and the window says why:

- Those without a line of their own (`name = ...`): copies from `inst()`, and what `load(..., parts=true)`, `person()` and the
  functions of a `use("kit.pipe")` make. The file that `use()` names is never written.
- One that is made together with others, as in `body, hat = split(...)`. Write `hat = hat | move(0,0,0)` on a line after it, and the
  window changes that line.
- A part whose name a later line gives to something else, such as `a = 42` after `a = box(1)`.
- A part made by a loop, `[... for ...]`, and one that `bind()` ties to a skeleton.
- One that falls with `drop()` can be moved sideways where it lands the same way. If it does not end where it was dragged to, or is
  not there any more, the script stays as it was.

A turn, a scale or a colour is checked in the same way: if the part does not come out as it was shown, nothing is written.

If the script fails with a change, the change is not written. Nor is one that is still being tried out when the window closes. A file
that may only be read, or that has a second name (a hard link), is left alone.

If the file was changed by something else since the window read it, nothing is written and the window loads it again. On Linux and
macOS that also holds for a save at the very moment of the write: the two files change places in one step, and what was there is
compared and put back if it is not what the window had read. On Windows, and on disks that cannot do this, the script is put aside for
a moment first. If both versions cannot be sorted out, the message names the file that has the other one.

Undo works as long as the file is as this window left it. What cannot be moved for one of the reasons above is not copied or taken
out either. A part that other lines use is not taken out, nor is one whose name is given anew in between, and one that is made in
several lines is not copied. A note behind a part on its line goes with the part.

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
