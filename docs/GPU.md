# Pictures on a graphics card

```sh
bleedner devices                                  # the cards that Bleedner can use, or why there is none
bleedner render --gpu --out house.png house.pipe  # on the fastest card
bleedner render --device 1 --out a.png a.pipe     # on that card of the list
BLEEDNER_GPU=1 bleedner render --out a.png a.pipe      # on a card if there is one, else on the CPU, with a note
```

The options work with `eval` too. Without them, and without `BLEEDNER_GPU=1`, the CPU renders as ever, and nothing of a
card is looked for. `--cpu` takes back an earlier `--gpu`.

## Is my card right?

```sh
bleedner devices --check      # the fastest card
bleedner devices --check 1    # that card of the list
```

This renders six small scenes on the card and on the CPU, and draws one with `--fast`, compares them, and says PASSED or what is wrong. It took 3 seconds
on an RX 7900 GRE. **If your card is not in the table below as one that has run, please put what it prints into an issue,
passed or not.** The text has the names of the card and the processor, the system and its version, and no names of you or
your folders.

## What it needs

- An AMD card and ROCm's HIP library, version 5 or later (`libamdhip64.so`). On Arch: `hip-runtime-amd`. On Ubuntu:
  `amdgpu-install --usecase=hip`.
- `bleedner-gpu.kernels`, the compiled kernels, in the folder of the program. `BLEEDNER_GPU_KERNELS=FILE` names another place.
  `python3 gpu/build.py` makes it; that needs Python, clang and lld, but no card and no ROCm.

The program is not linked with anything of AMD or NVIDIA. It loads the driver when a picture asks for it, so it starts
and renders on machines that have neither.

- An NVIDIA card and its driver. Cards with ray hardware (RTX) use it through OptiX, which comes with the driver from version
  535 on, as `libnvoptix.so.1`. Some systems have that in a package of its own: on Ubuntu `libnvidia-gl-535` and later. Without it, and
  on cards without ray hardware, the same path tracer goes through CUDA and looks for what a ray meets in software.

## What is different from the CPU

The kernels are in `gpu/kernels`. On the RX 7700 to 7900 (gfx1100,
gfx1101) the card's ray hardware tests the boxes, which changes a few pixels where two hits are equally near
(`gpu/kernels/README.md`). They count in single precision, so a picture is not the same byte for byte, but the same within
the noise. Scenes with holes in their pictures, with pictures of loaded models, and with parts that single precision would
flatten to a line go to the CPU, with a note.

`--better` ([SAMPLING.md](SAMPLING.md)) works on the card too, with a set of kernels of its own. Under a sky picture of at least
16 by 8 pixels, and from 16 samples on, the first samples teach the others where light comes from, as on the CPU. That takes
25 MB more on the card. Scenes with fur or weather are rendered there without `--better`, and a note says so.

## `--fast` on a card

`--fast --gpu` draws the picture on the card as `--fast` draws it on the CPU, with kernels of its own
(`gpu/kernels/draw`). There is no noise, so the pictures are far closer than traced ones: in 30 scenes at 640x480 the worst
was 51.7 dB from the CPU's, with 0.01 % of the pixels off by more than 16 of 255. `tests/gpu/test_draw.py` compares them.
Pictures put on without UVs look coarse, as they do on the CPU.

The first version could lose a triangle of a `--fast` picture on the CPU. The card never did, and the CPU no longer does:
see [`DIFFERENCES.md`](DIFFERENCES.md).

Fur, wet things, pictures with holes and those of loaded models are drawn on the CPU, with a note.

Starting HIP costs a program about 33 ms, so a small single picture is done sooner on the CPU. With `BLEEDNER_GPU=1` it
stays there below 1280x720 pixels; `--gpu` always takes the card. Measured on an RX 7900 GRE, against 16 threads of a
Ryzen 9950X:

| 1920x1080, in ms | CPU | card |
|---|---|---|
| one picture, whole program: studio_product | 277 | 94 |
| v8_engine | 145 | 81 |
| interior_table | 163 | 85 |
| alpine_valley, 182,304 triangles | 248 | 165 |
| a film of 24 frames: studio_product | 5232 | 458 |
| v8_engine | 2761 | 409 |

From the finished scene to its pixels a frame takes 14 to 17.5 ms in the first three, and 28.5 in the valley.

**Of AMD's cards these kernels have only run on that one** (gfx1100). For the other kinds they are only compiled. What is not known there:

- gfx1101, gfx1151, gfx1200 and gfx1201 have the path tracer as it is on gfx1100, with 192 of a card's registers for each path. Nobody has timed it.
- gfx1010 to gfx1013, gfx1030 to gfx1036, gfx1102, gfx1103, gfx1150, gfx1152 and gfx1153 have fewer registers to share, so a path gets 128. That was only
  tried on gfx1100, held to as many paths side by side as those cards have, not with their caches and memory. Whether it gains anything is
  not measured. It takes 20 to 30 MB more memory on a large card.
- gfx9 (Vega and most Instinct cards) works with 64 lanes at once in place of 32, about which gfx1100 says least. It has no such limit.
- Of NVIDIA's cards an RTX 4070 Ti has run it all, with `bleedner devices --check` and `tests/gpu/check.py`. Nobody has tried one without ray
  hardware, or an older one.

If you have one of these cards, please put what `bleedner devices --check` prints into an issue, **passed or not**.

A known gap: on gfx1100 the queues became 1.7 times as slow when a kernel used a multiple of 64 bytes of scratch memory a lane, so
`spread` in `gpu/build.py` keeps every kernel off such sizes. It leaves out gfx9 (Vega and most Instinct cards), whose waves have
64 lanes in place of 32. There are 28 such cases there, counting each kernel on each kind, and nobody has measured whether it costs anything.

## NVIDIA's cards

Scenes of 400,000 triangles and more are traced with the card's ray hardware, through OptiX. In smaller ones, and with fur or weather, the
kernels for CUDA were quicker, so they are used there (`gpu/kernels/README.md` has the times). The pictures are the same within the noise, and
`BLEEDNER_GPU_RAYS=0` or `1` decides it for all scenes.

- **The first large scene takes 6 to 9 seconds longer**, as the driver compiles the programs for OptiX. It keeps them, and from then on that takes
  about 0.1 s.
- **If no screen and no other program uses the card, every start takes about 1.5 s longer**, as the driver wakes the card each time. On such a machine let
  `nvidia-persistenced` run, or `sudo nvidia-smi -pm 1` until the next restart: a small picture then took 0.26 in place of 1.73 s.

Measured on an RTX 4070 Ti at 1920x1080 and 256 samples, without the denoiser, against Blender 5.3.1 (Cycles with OptiX) on the same card. Blender got
the same triangles with the same camera, sun and number of bounces, but its own sky, and plain colours where Bleedner draws wood and brick. In
seconds, from the finished scene to the picture; Blender's has the writing of the file in it. One run each:

| Scene | Triangles | Bleedner | Blender |
|---|---|---|---|
| `examples/roblox/house` | 1,320 | 1.5 | 3.1 |
| `examples/roblox/crate` | 988 | 1.7 | 3.0 |
| `examples/roblox/stair_tower` | 1,112 | 1.6 | 3.1 |
| 900 clay balls and one of glass | 864,972 | 3.8 | 3.6 |
| 3,600 of them | 3,456,972 | 4.2 | 3.9 |

So Bleedner is about twice as quick in small scenes and a little slower in large ones.

## When something is wrong

With `--gpu` or `--device N` a card that fails is an error. With `BLEEDNER_GPU=1` the CPU makes this picture and the rest,
with a note.

| Message | What to do |
|---|---|
| no libamdhip64.so on this machine | install HIP, see above |
| the kernels for the card are missing | put `bleedner-gpu.kernels` beside the program |
| this kind of AMD card has no kernels | build them for it: `gpu/build.py --arch gfx1100` |
| no ray hardware, because ... (with `BLEEDNER_GPU_TIMES=1`) | nothing is wrong with the picture, it only takes longer. Often `libnvoptix.so.1` is missing, see above |
| the card is full of other pictures | a smaller picture; with several lanes this one could not wait any longer |
| the card has no room for ... | a smaller picture, or close what else uses the card |
| the card has not answered for 60 s | the card hangs; Bleedner asks nothing more of it and ends |

Every card gets its work in pieces of at most about 0.1 seconds, so that a screen that it also draws stays alive. After
the first pass over the picture they are cut by how long their rows took before. On an RX 7900 GRE at 1920x1080 and 64
samples the longest took 66 ms in 14 of the 15 test scenes (3 runs each). In dense fur single
pieces once took up to 456 ms: when a computer is short of memory, Linux moves pages about, and if one of them is tied to the
card, AMD's driver takes all work of the program off it for 20 to 60 ms. AMD's runtime ties what it copies in large pieces.
So Bleedner copies through a buffer of the driver's own, which stays where it is (`tests/gpu/test_memory.py` provokes it).
`BLEEDNER_GPU_SLICE=50` makes the pieces shorter. For a card that draws no screen,
`BLEEDNER_GPU_SLICE=400` makes them longer. That saved 0.3 to 3.7 % of the time on `still`,
`rain`, `room` and `snow`, and 13 % on dense fur without the queues below (one run).

Scenes with fur are traced in another way from 900,000 pixels on, if the file of kernels has it for the card: rays wait in
queues on the card, so that its lanes do not wait for each other. Measured on an RX 7900 GRE, how many times as fast as
without (tracing alone, median of 2; 16 samples at 1920x1080, else 32):

| Scene | 640x360 | 960x540 | 1280x720 | 1920x1080 |
|---|---|---|---|---|
| dense fur | 0.89 | 1.02 | 1.19 | 1.53 |
| a room with a furry rug | 0.80 | 0.80 | 0.84 | 0.95 |
| a room with one small furry thing | 0.86 | 0.76 | 0.80 | 0.88 |
| a coat in falling snow | 0.78 | 0.73 | 0.81 | 0.92 |

So they pay for large pictures full of fur. With fur and weather a card with ray hardware goes the usual way at every size. In rooms with little
fur the queues are still used from 900,000 pixels on, though they are a little slower there.

Without the card's ray hardware it gained as much as with it, before the usual way became quicker: with the plain kernels on the same
card, fur at 1920x1080 and 16 samples took 1.6 in place of 3.3 seconds. They take up to 1 GB more of the card's memory at 1920x1080 with one or two lights, and works in smaller parts, or goes back
to the usual way, if there is less. `BLEEDNER_GPU_QUEUES=0` turns it off, `1` turns it on for every size.

For looking closer: `BLEEDNER_GPU_TIMES=1` says how long each kernel ran,
`BLEEDNER_GPU_RAYS=0` leaves an NVIDIA card's ray hardware alone and `1` uses it for every scene, `BLEEDNER_GPU_PATIENCE=10` gives up on a card after 10 seconds. `BLEEDNER_GPU_LIB=FILE` with `BLEEDNER_GPU_API=hip` or `cuda` loads
another library in place of the driver, for the tests.

## Cards

`bleedner devices` says of which kind a card is. All of these have code in `bleedner-gpu.kernels`. Two have run it so far.

| Kind | Cards, among others | Ray hardware | What is known |
|---|---|---|---|
| gfx900 | Radeon RX Vega 56, Vega 64, Vega Frontier Edition; Instinct MI25 | no | only compiled |
| gfx902 | graphics of Ryzen 3 2200G, Ryzen 5 2400G | no | only compiled |
| gfx904, gfx909 | not named in either list | no | only compiled |
| gfx906 | Radeon VII, Radeon Pro VII; Instinct MI50, MI60 | no | only compiled |
| gfx908 | Instinct MI100 | no | only compiled |
| gfx90a | Instinct MI210, MI250, MI250X | no | only compiled |
| gfx90c | graphics of Ryzen 4000G, as Ryzen 7 4700G | no | only compiled |
| gfx942 | Instinct MI300A, MI300X, MI325X | no | only compiled |
| gfx1010 | Radeon RX 5700, RX 5700 XT, RX 5600M, Pro 5600 XT | no | only compiled |
| gfx1011 | Radeon Pro V520, Pro 5600M | no | only compiled |
| gfx1012 | Radeon RX 5500, RX 5500 XT | no | only compiled |
| gfx1013 | not named in either list | no | only compiled |
| gfx1030 | Radeon RX 6800, RX 6800 XT, RX 6900 XT, PRO W6800, PRO V620 | testers | only compiled |
| gfx1031 | Radeon RX 6700 XT | testers | only compiled |
| gfx1032 to gfx1036 | not named in either list | testers | only compiled |
| gfx1100 | Radeon RX 7900 XTX, RX 7900 XT, RX 7900 GRE, PRO W7900, PRO W7800 | yes | **run**: RX 7900 GRE, Linux, HIP 7.17 |
| gfx1101 | Radeon RX 7800 XT, RX 7700 XT, RX 7700, PRO W7700, PRO V710 | yes | only compiled |
| gfx1102 | Radeon RX 7600, RX 7600 XT | testers | only compiled |
| gfx1103 | Radeon 780M, 760M, 740M | testers | only compiled |
| gfx1150 | Radeon 890M, 880M | testers | only compiled |
| gfx1151 | Radeon 8065S, 8060S, 8050S, 8040S | testers | only compiled |
| gfx1152 | Radeon 860M, 840M, 820M | testers | only compiled |
| gfx1153 | not named in either list | testers | only compiled |
| gfx1200 | Radeon RX 9060, RX 9060 XT, RX 9050 | no | only compiled |
| gfx1201 | Radeon RX 9070, RX 9070 XT, RX 9070 GRE, AI PRO R9700 | no | only compiled |
| NVIDIA | from Maxwell (2014) on; with ray hardware from RTX 20 on | yes, by OptiX | **run**: RTX 4070 Ti, Linux, driver 580 |

"testers" is explained below. The names are from LLVM's table of AMDGPU processors (https://llvm.org/docs/AMDGPUUsage.html) and AMD's GPU hardware
specifications (https://rocm.docs.amd.com/en/latest/reference/gpu-arch-specs.html), read on 2026-12-31. ROCm itself does not
support all of these cards.

## Trying the ray hardware of your card

RX 7000 cards of the kinds gfx1100 and gfx1101 use their ray hardware by themselves. RX 6000 cards, the RX 7600 and the
graphics in Ryzen 7040, 8040 and AI processors ("testers" in the table) have the same instruction, by what AMD's and
LLVM's sources say, but nobody has run Bleedner's code for it there. If you own one you can find out. On an RX 7900 GRE it made
tracing up to 1.5 times as fast.

**It may freeze your screen or restart the graphics driver.** Save your work first, and do not try it on a machine that
others need. Wrong pictures are possible too. Nothing on the card is changed for good: without the variable below Bleedner works
as before.

```sh
python3 gpu/build.py --testers                                             # needs clang and lld, no card
bleedner devices --check                                                        # first as it is, to compare
BLEEDNER_GPU_KERNELS=$PWD/bleedner-gpu-testers.kernels bleedner devices --check           # then with the ray hardware
BLEEDNER_GPU_KERNELS=$PWD/bleedner-gpu-testers.kernels bleedner render --gpu --size 1920x1080 --out a.png a.pipe
```

Try the last line with a script of yours, best one with fur(), as large pictures with fur take another way through the
card. Then open an issue, **passed or not**, with what both checks printed, whether the screen froze, and the times with and
without the variable. After a freeze, `journalctl -k | grep amdgpu` has what the driver said. One good report is not enough
to turn it on for everybody, but it is what is missing.

## How it is made

| File | What it does |
|---|---|
| `src/gpu.blood` | finds the driver, the cards and the kernels, and runs a picture. With the next one the only file with addresses in it |
| `src/gpu_optix.blood` | NVIDIA's ray hardware: finds OptiX, hands it the programs, has the card build the trees |
| `src/gpu_check.blood` | `bleedner devices --check` |
| `src/gpu_pack.blood` | the scene as the lists that the kernels read |
| `src/gpu_tree.blood` | the trees over triangles and strands |
| `src/gpu_film.blood` | films and batches: several scenes are made while the card works |
| `gpu/kernels`, `gpu/build.py` | the kernels, and how they become `bleedner-gpu.kernels` |
| `tests/gpu` | pictures against the CPU's, times, and a stand-in driver that fails on demand |
