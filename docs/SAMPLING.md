# Less noise for the same time: --better

```sh
bleedner render --better --out room.png room.pipe
```

or in the script `render(better=true)`. It is off unless asked for: without it, pictures have the same bytes as
ever. With it a picture differs from the usual one as it would with another seed. The same scene gives the same bytes
each time, with any number of threads.

## What it does

1. **Even numbers for every bounce.** Each of the first seven bounces has its own pairs of evenly spread random numbers, one pair
   for each thing that is chosen. Usually one draw too many splits the pairs, and after 24 numbers all is left to chance.
   One number picks both the kind of reflection and its direction, so each kind keeps an even set.
2. **The sky picture is picked by what is seen of it.** `world(hdri=)` is looked up blended between pixels, but usually picked
   by single pixels. A dim pixel beside the sun is then picked rarely and counts for very much, which gives bright specks. With
   `--better` the chance of each pixel follows the blended picture.
3. **The first samples teach the others.** Where much of the sky picture is hidden, as in a room with a window, the first eighth
   of the samples (4 to 32) records for each region of the scene which parts of the sky arrive there, and from which directions
   light comes. The others look there more often, and count for less where they do. The first samples stay in the picture. This
   needs 16 samples, and is left out with the denoiser on (`denoise=true`, the default).

The mean stays what it was. Eight scenes at 8192 samples with and without it, with `clamp=0`, differ by no more than chance. With
the usual `clamp=10` a room under a sky with a sun gets a little brighter (0.33 of 255 in the first scene below): the specks of the usual way
are cut off by the clamp, and their light with them.

## Where it helps

128 samples at 400x225, no denoiser, a Ryzen 9950X. Noise is how far apart pictures with different seeds are, of 255. "At equal
time" is the noise that `--better` has in the time of the usual way; the last column is how many times the samples that way would
need for it.

| Scene | Usual noise | `--better` | Time | At equal time | Times the samples |
|---|---|---|---|---|---|
| room with a window, low sun | 10.52 | 7.45 | x1.31 | 8.53 | 1.52 |
| the same room, evening sky | 6.28 | 3.60 | x1.21 | 3.97 | 2.50 |
| another room with a window, and a glowing ball | 5.86 | 4.15 | x1.29 | 4.71 | 1.55 |
| porcelain cup, evening sky and a lamp | 3.39 | 2.50 | x1.17 | 2.70 | 1.57 |
| metal bottle and glass, three lamps | 2.46 | 2.15 | x1.03 | 2.18 | 1.27 |
| the same, evening sky | 3.59 | 2.94 | x1.27 | 3.32 | 1.17 |
| three balls, evening sky | 2.37 | 1.62 | x1.18 | 1.76 | 1.81 |
| three balls, sky with a sun | 5.17 | 2.55 | x1.18 | 2.77 | 3.48 |
| glowing shapes | 2.46 | 2.32 | x1.11 | 2.44 | 1.01 |
| nine patterns, two lamps | 0.86 | 0.75 | x1.16 | 0.81 | 1.13 |
| table lamp | 1.74 | 1.72 | x1.03 | 1.75 | 0.99 |
| fur | 3.45 | 3.46 | x0.96 | 3.39 | 1.04 |

Times are medians of 7 runs, and still uncertain by up to 10 %: a gain of less than 1.1 may be none.

- **Use it** for rooms lit through windows by a sky picture, for skies with a sun, and for porcelain in small pictures.
- **Do not expect much** from scenes lit by lamps, and nothing for fur. At 1280x720 the noise of the cup fell from 6.43 to 5.74, which
  its longer time about uses up.
- **With the denoiser on** the noise that is left was 2 to 14 % less in five scenes.

## Where it does nothing yet

- `--gpu` with fur, snow or rain: the card renders these with its usual kernels, and a note says so. All else has it there too.
- `--fast` draws without samples; a warning says so.
- The light on snowflakes and raindrops is sampled in the usual way; the scene behind them is not.

Intel's denoiser in place of ours: [DENOISER.md](DENOISER.md).

## The denoiser: an idea for later

Most of the noise that the denoiser leaves is on edges and in fine texture. At night much of it is around lit windows: the
light that a surface gives off itself is not in the albedo and the normal by which the denoiser tells surfaces apart.

A trial kept that light in a picture of its own, filtered the rest without it, and added it back unfiltered. Error against
4095 samples, of 255, at 640x360:

| Scene | Samples | Denoiser as it was | Emitted light apart |
|---|---|---|---|
| night_skyline | 8 | 4.75 | 4.24 |
| night_skyline | 32 | 2.48 | 2.13 |
| evening_round | 32 | 1.31 | 1.28 |
| material_spheres | 8 | 2.39 | 2.49 |
| material_spheres | 32 | 1.44 | 1.48 |

Seven other scenes stayed within 1 %; fur was not tried. The table is from before the denoiser kept textures (0.1 in place of 0.2 added to the albedo).
It needs one more colour and its variance for each pixel from the tracer, on the CPU and in `Output` on the card, so it
is not done yet.

# Samples where the noise is: --adaptive

```sh
bleedner render --adaptive --out house.png house.pipe
```

or in the script `render(adaptive=true)`. It is off unless asked for, and may be used together with `--better`. The same scene
gives the same bytes each time, with any number of threads. On a card it is for pictures of few samples, see below.

**With the denoiser** (the default) a picture is made in two passes anyway: the first, of a seventh of the samples, tells how many
more each pixel gets. Once the denoiser is done, what is left of the noise is nearly all at edges and in small things, for which the
usual rule has too few samples and even walls too many. `--adaptive` has another rule (`want` in `src/render.blood`): it looks for how
many neighbours are like the pixel in paint, in direction and in light, as only those help the denoiser. The numbers are then smoothed
over 3x3 pixels, as one noisy neighbour spoils what many samples made of a pixel.

**Without it** every pixel usually gets the same samples. With `--adaptive` (`uneven`) the first quarter tells how much noise there
is around each pixel as the eye has it, that is after the tone curve. The others are shared out by that until the whole picture is as
clean as it would have been, or until there are as many as usual.

What keeps it right:
- The light of a pixel's own first samples has no say in how many it gets (with the denoiser next to none, by the smoothing). If it had,
  one that missed the light by chance would get few more and stay dark.
- Each pixel has a place of its own around it that is looked at. There are no blocks, so no borders of blocks.
- A few samples may miss what is rare. So every pixel gets a quarter of the usual number (with the denoiser a seventh), none
  gets more than three times (eight times), and half of what counts comes from farther off, 17x17 pixels.

From before the denoiser kept fine textures: the time the usual way needs for the same error against a picture of 2048 samples, over that of `--adaptive` (time of the processor; a
Ryzen 9950X, 320x240 to 480x336 pixels):

| Scene | with the denoiser, 48 samples | without, 64 samples |
|---|---|---|
| house (`examples/roblox`) | 1.65 | 1.26 |
| sun on a lawn, a chrome ball | 1.45 | 1.19 |
| metal knob, three lamps | 1.30 | 1.27 |
| stair tower (`examples/roblox`) | 1.13 | 1.10 |
| street | 1.02 | 1.03 |

For the same `spp=` a picture with the denoiser takes up to a fifth longer than usual and is cleaner; one without it is about as clean and
mostly sooner. Do not expect anything where all is small detail, as in little pictures or a street from far off, nor where the noise is
rare bright specks, as in a room lit by the sun through a window: a few samples cannot tell where those fall.

It changes nothing for rain and snow, for motion blur that is put together from several moments, for fewer than 5 samples, or 8 without the denoiser.

## On a card

With the denoiser a card of AMD's or NVIDIA's makes pictures of 48 samples and more in two passes too, and with `--adaptive` those of fewer: the first of a seventh of the samples, at least four, and
the second by the rule `want`. Together that is about three quarters of `spp=` where all is noisy, and less than half in most other pictures.

A few samples cannot tell where rare bright specks fall, like those of the sun in a window. If they find that much noise, every pixel gets at
least 16, and if `spp=` is below 48 all get the same.

Fur, rain, snow, motion blur from several moments, pictures without the denoiser and those of fewer than 5 samples are sampled evenly, and so
is everything on a Mac, whose kernels do not have the second pass yet.

Below 48 samples the first pass is too small for some pictures: a room that the sun lights through a window had twice the error
with 16 samples, and looked restless in a film. So there it is `--adaptive` that asks for it.

How long evenly spread samples need for the same error against a picture of 2048 samples, over what two passes need (tracing on an
RX 7900 GRE at 1920x1080, two seeds):

| Scene | `spp=16`, `--adaptive` | `spp=48` | `spp=64` |
|---|---|---|---|
| house (`examples/roblox`) | 2.7 | 3.6 * | |
| metal knob, three lamps | 2.8 | 3.0 * | |
| crate (`examples/roblox`) | 2.4 | 2.6 | |
| stair tower (`examples/roblox`) | 2.0 | 2.2 | |
| a room | 1.9 | | 2.2 |
| things that glow | 1.5 | 1.7 | |
| still life | 1.3 | | 1.5 |
| a cup, much glass | 1.0 | 1.4 | 1.4 |
| a room with the sun in the window | 1.0 | 1.0 | 1.15 |
| glass and water | 0.9 | 1.2 | |

\* reckoned on from the longest evenly spread picture, 96 or 128 samples.

The mean brightness stays within 0.1 of 255 of what it was, but for the things that glow (0.2 darker with 16 samples) and the room with the sun
(0.2 darker with 48): where noise is left, the denoiser takes the brightest specks away. Nothing of this has run on another card.

# The shape of a pixel

Samples are spread evenly over a pixel. Blender spreads them like a Blackman-Harris filter 1.5 pixels wide. We tried that by drawing
the place of each sample from it, which costs nothing: it is narrower than an even pixel, not wider. Textures and edges get 4 to 8 %
harder, but thin bright lines turn into beads, edges of bright things have fewer tones in between, and the denoiser is further off
at edges (thin lines 3.54 of 255 in place of 2.83, 64 samples). So it stays even.
