# Intel's denoiser in place of our own: --denoiser

A traced picture has noise, which a denoiser takes away at the end. Bleedner has its own. If [Intel Open Image Denoise](https://www.openimagedenoise.org)
(OIDN) 2 is on the machine, it can do it instead: walls come out without patches. That is what Blender uses too.

```sh
bleedner render --denoiser oidn --out room.png room.pipe
```

or in the script `render(denoiser="oidn")`. The command line counts more than the script.

| | |
|---|---|
| `auto` (the default) | Intel's if it lies in a folder `oidn` beside the program, else our own. If it is there and does not work, a note says why, and our own does it |
| `own` | our own, always: the same bytes on every machine of a kind |
| `oidn` | Intel's, wherever it is found. If it is missing or breaks, that is an error, and no picture is written |

The line about the picture ends with the one that ran: `denoiser=own` or `denoiser=oidn-2.5.1`. `--fast`, `denoise=false`, pictures of 4096 samples and
more, and files of models never touch it.

**Why `auto` does not take one that is only installed somewhere.** Many machines have it without anyone knowing, as it comes with other programs. The same
script would then give other bytes there, and again after an update of the system. Who puts the folder there has chosen it, and has it used from then on
without another word. Where bytes are compared, say `denoiser="own"`.

## Where to get it

- **Any system:** unpack the archive for yours from [Intel's releases](https://github.com/RenderKit/oidn/releases), and put its folder beside the program with the name `oidn`.
  Needed are `lib/libOpenImageDenoise.so.2` (`lib/libOpenImageDenoise.2.dylib`, `bin\OpenImageDenoise.dll`) and the files beside it with `core`, `device_cpu` and `tbb` in their names.
- **For `--denoiser oidn` also:** the packages `openimagedenoise` (Arch), `oidn-libs` (Fedora), and `brew install open-image-denoise`.

It is never looked for in the folder that you work in. Any version 2 will do by its functions; 2.5.1 is the one that was tried.

## What it is given

The light before exposure and tone mapping (`hdr`), with the albedo and the normals of the first surface that is no mirror and no clear glass. With fewer than
64 samples, and where a lens, motion or fur blurs things, those two are cleaned by themselves first. That takes three times as long, and
from 64 samples on it changed the error by 1 % at most in sharp scenes. A transparent picture goes in as if it stood before black. Strands go in without normals. Splats, rain and snow
are put over the picture afterwards, as ever.

It runs on the processor, also with `--gpu`, with the threads of `threads=`, and asks for a quarter of the free memory (on Linux), 1000 MB at most, beside the three images. The same
machine gives the same bytes with any number of threads. Another processor or another version may not. For the checks, `BLEEDNER_OIDN` names one library in place of all others.

## Against our own

Error against 4095 samples and patches on even surfaces (both of 255), eight scenes of 720x480:

| | 64 samples: own | OIDN | 256 samples: own | OIDN |
|---|---|---|---|---|
| error, mean of eight | 1.64 | 1.54 | 1.37 | 1.32 |
| patches, mean of eight | 0.33 | 0.24 | 0.25 | 0.19 |

- OIDN has less error in six scenes of eight at 64 samples, and in seven at 256. It was worse by 9 % on metal with many bright edges (`edges`).
- Fur at 32 samples: 1 to 3 % more error than with our own. A film of 12 frames with a wooden floor, at 32 samples: 20 % more error, and 10 % more change from frame to frame. Neither knows the picture before, so what is left of the noise moves in a film; give it more samples.
- **Time:** 0.15 s for 720x480, three times that when the other two are cleaned too, and some 30 ms to start. Our own takes 10 ms. With `--gpu` at 1920x1080 the last steps take 0.63 s in place of 0.02, 0.18 of that for the way to the processor and back.
  OIDN can also run on a Radeon: its own work took 0.20 s there in place of 0.43. That saves 0.2 s of a picture, and needs more of the card's memory and a second user of the driver. So it is not used.
- **Where samples go** ([SAMPLING.md](SAMPLING.md)): two passes put them where our own denoiser needs them. With the same number for every pixel OIDN had about the same error (3 % more to 5 % less) and walls 6 to 7 % calmer. So nothing changes there.

## Shipping it along

Its license is Apache 2.0, which allows that. Add to the package, beside the libraries, three files out of `doc` in Intel's archive: `LICENSE.txt`, `third-party-programs.txt` and
`third-party-programs-oneTBB.txt`, and name it in THIRD-PARTY.md. There is no NOTICE file. Do not change the libraries, or say so.
The parts for the processor alone make each download 48 MB larger.

## How our own works

Each pixel is averaged with those around that differ from it by no more than their noise explains, in light, in paint and in direction (`denoise` in
`src/render.blood`, and the kernels `prepare`, `paint` and `filter`). Paint is filtered first and taken out of the light. Then the light goes through four passes of 21 taps, 1, 2, 8 and 4 pixels apart.

Up to 1.1.0 even walls got patches with edges, like a map. What made them, and what was done:

- **Patches of pixels side by side.** Two pixels are compared by the 3x3 pixels around each. After a pass or two, pixels beside each other share their noise, so those nine
  say the same thing nine times: the weights took what noise was left for a shape, and kept it. In the two wide passes the nine are now as far apart as the taps. That alone takes about a quarter of the patches away, and nothing gets softer.
- **The widest pass was the last.** It left a faint weave. Now it is the third.
- **A glint is no noise.** With nine pixels so far apart, a small bright reflection, whose own noise is great, was taken for noise by the quiet pixels around, and they got dots of it. So of
  the other pixel's noise no more counts than ten times the own, but for places so poor in light that the own noise is not known.
- **The line where two planes meet.** A pixel there shows both, so none near it is like it, and its noise stayed: a dotted line. Its mean normal is shorter than 1. Such a pixel may now take from either side,
  unless most pixels around are mixed as well, as in hair and leaves. What is left of the dots is faint.
- **Black specks.** A pixel whose paths all missed the light has no light and no noise, and was taken for surely black. Now it is as noisy as the pixels around it, and as those three pixels apart.

Error against 8192 samples or more, and patches (the error in the slope on plain places), as a part of what they were in 1.1.0, means of 27 scenes:

| Samples | Error | Patches |
|---|---|---|
| 16 | 0.88 | 0.70 |
| 64 | 0.91 | 0.73 |
| 256 | 0.94 | 0.82 |

The mean brightness is the same. Time: the denoiser takes about a tenth longer on the processor and a seventh on a card, which is not to be seen in the time of a picture.

Tried and left out: more noise allowed for everywhere (fewer patches, but soft shadows and bevels: up to a fifth more error), weights of another shape (no gain), a
last pass that puts back what was lost (no gain), a fifth pass (no gain), patches that are spread from the first pass on (soft edges).
