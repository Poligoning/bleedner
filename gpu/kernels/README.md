# The kernels for graphics cards

`gpu/kernels.cpp` is the file to compile, as HIP or as CUDA. The folders:

| Here | What |
|---|---|
| `gpu/kernels.cpp`, `gpu/fur.h`, `gpu/air.h`, `gpu/fall.h`, `gpu/include/` | the kernels, fur and weather, and the words of the Metal language for clang |
| `metal/shaders/` | the path tracer |
| `metal/kernels.metal`, `metal/strands.h` | its entries for Apple's chips, what `gpu/kernels.cpp` is for the others, and the walk through the strands of fur there |
| `stream/` | the path tracer in pieces, for the queues |
| `draw/draw.cpp` | `--fast` of `src/draw.blood` for cards, with the shaders above |
| `gpu/optix.h`, `gpu/include/optix_words.h` | the same path tracer as programs for OptiX, NVIDIA's ray hardware |

MIT License, see [LICENSE](../../LICENSE). The trees and much of the way to walk them (`gpu/include/metal_raytracing`) come from
Benjamin Hornung's renderer for ROCm.

## Compiling

As upstream's `tools/gpu/build.py` does it: the flags `FLAGS`, `CARD` and `NVIDIA` there, and three sets,
`kernels` (none), `fur` (`-DBLEEDNER_FUR`) and `air` (`-DBLEEDNER_FUR -DBLEEDNER_AIR`). The include folder is `gpu/include`.

For a Mac `gpu/build.py` joins `metal/kernels.metal` and what it includes to one text, as macOS compiles it on the spot and finds no
files. What is in `metal/shaders` has to stay within Metal's language, and so has `gpu/fur.h`, so a lambda needs `#ifndef __METAL_VERSION__` around it,
and every pointer `device`, `thread` or `constant`. `Job` there has the layout of that in `gpu/kernels.cpp`.
Apple's hardware only says which triangle a ray meets. How far off it is `tree_hit` counts as the other cards do: on a plain of 20 km
the hardware was so far off that the plain shaded itself (`tests/gpu/scenes/wide.pipe`, 17.5 dB from the CPU's picture, now 57).

## Changes

- **Ray hardware** (`-DBLEEDNER_RAYS`, in `gpu/include/metal_raytracing`; without it the code is upstream's to the byte).
  AMD cards from RDNA 2 on test a ray against four boxes in one instruction. The leaves are tested as before, so the
  hits are the same. The kernels then need both trees, of the triangles and of the strands, as `WideNode`s, 128 bytes
  each. `bleedner_stopped`, a number in the module, counts walks given up at `WALK_LIMIT` steps: it has to be 0.
  The lanes of a wave vote at each step whether to test boxes or leaves (`WALK_VOTE`), so that none waits for the
  longest way through the tree. Made for `-funroll-loops` in place of `-fno-unroll-loops`.

  Run on gfx1100 only. Time on the card at 1920x1080, 32 samples (fur 64, one run), slices of 50 ms, RX 7900 GRE,
  best of 2, in ms:

  | Scene | upstream's program | same kernels, ROCm's clang 24 | with BLEEDNER_RAYS |
  |---|---|---|---|
  | fur | 16067 | 14990 | 9764 |
  | snow | 1319 | 1239 | 883 |
  | water | 1243 | 945 | 929 |
  | room | 1100 | 888 | 673 |
  | house | 1008 | 876 | 677 |
  | still | 360 | 270 | 257 |

  **Pictures** can differ from those of the plain kernels in a few pixels (`house`, `snow`, `fur` and, at some sizes,
  `lamp`), as the boxes are met in another order. Where two surfaces are equally far, another one may count, and the
  factors of light that passes strands are multiplied in another order. That this is all was tested on the stand-in:
  with a test version of both kernels that takes hits by distance and number, and multiplies by number, all 15 scenes
  of upstream's check are the same in every pixel (320x180, 16 samples; `lamp` also at 192x108). On the card, 6.8
  million walks in 17 scenes were repeated with wider boxes and no cut at the best hit: none had missed a hit.

  Tried and left out: waves of 64 lanes (fur 1.5 times as long); two to four boxes for each piece of fur (4 to 8 %
  faster, for up to 12 times the nodes); more samples a launch (slower); lanes that take new rays and pixels as soon
  as theirs are done (fur 6 % faster, the others 20 to 60 % slower, as they shade in small numbers).

- **The same instruction for triangles** (1.3.0; `triangle_walk` in `gpu/include/metal_raytracing`, `WideTriangle`, 64 bytes each, in the layout of HIPRT). Boxes and
  triangles are one step now, so the lanes need not vote. The card only says which triangles a ray misses; what it meets is worked out as before. Its
  arithmetic is coarse: between two triangles of a plain of 20 km there was a gap as wide as the coin that lay there, and the picture was 33 dB from the right
  one. So triangles that are a thousand times as long as the small ones of the scene are tested as before (`long_side` in `src/gpu_tree.blood`, bit 30 of a
  leaf). Nothing leaks: in closed rooms and balls under a sky of 20000 no pixel of 2 million has any light after 256 samples.

  And the trees are better, for the plain walk and CUDA too: a node of up to 8192 triangles is cut along whichever axis is best, in 8 bins each, in
  place of the longest in 16; a leaf has one or two triangles, not up to four; a cut counts leaves; and of the four children of a wide node those are taken
  that cost least, in trees of more than 64 nodes. Strands keep leaves of four.

  RX 7900 GRE, 1920x1080, ROCm's clang 24, ms a sample, in turns: see docs/GPU.md. With the plain walk on the same card, by the trees alone: `house` 16 % less, `crate`
  18, `stair_tower` 18, 900 balls 4.

  In 900 balls the walks took 65 % of a wave's time before, in the house 37: a ray there has 14 boxes and 6.5 triangles to pass in place of 5 and 2.6.
  A step took about as long in both, so it is the steps and the lanes (8 of 32 at work), not the memory.

  Tried and left out, all at 1920x1080 (house; 900 balls): the first 8 to 32 entries of the stack in the memory of the group (9 to 12 % longer; 14 to 20 %); a lane that
  begins the next sample as soon as its path has ended (8 %; 3 %); the way to a light and the next ray in one loop (14 to 19 %; 13 %), as both rays
  do not fit in the registers; the queues of `stream/` without strands (3 times as long; twice): even with full waves the walks were no quicker, and shading
  took three times as long; children sorted by size or not at all for shadow rays (2 to 4 % longer); both triangles of a leaf in one turn (4 to 5 %); leaves of one
  triangle (3 to 4 %) or three; 16 or 32 bins (the same); the top of the stack in a register (the same); 168 registers (900 balls 2 % quicker, `wide` 3 % slower
  than before). To go on with the distance that the card gives and work it out only for the last one: no quicker, and wrong where surfaces touch (`room` 30 dB).

  What is slower: an empty closed box of 24 triangles, seen from inside, by 1 to 3 %, and by 6 if it is turned. Clang 23 makes a slower walk of it than ROCm's 24: 10 % in 900 balls.

- **Which cards have the ray instruction.** What LLVM's compiler takes, and what AMD's HIPRT and Mesa do with it:

  | Kind | Instruction | Nodes and descriptor | `BLEEDNER_RAYS` |
  |---|---|---|---|
  | gfx1100 | `image_bvh64_intersect_ray` | as here | run and checked |
  | gfx1101 | the same | the same (HIPRT: 2.0) | not run; the same instructions as gfx1100, 172 of 44,812 lines in another order or register |
  | gfx1102, gfx1103 | the same | the same (2.0) | not run; half of the lines differ, as these have fewer registers |
  | gfx1150 to gfx1153 | the same | the same (2.0) | not run; other instructions around it |
  | gfx1030 to gfx1036 | the same, other encoding | the same in HIPRT (1.1) | not run |
  | gfx1200, gfx1201 | the same is still there, other encoding | HIPRT uses new ones (3.1), and these only with old compilers | not run, in doubt |
  | gfx1013 | the same | HIPRT does not use it | leave off |
  | all others | none | | cannot |

- **Shadow rays stop at the first opaque surface** (with `BLEEDNER_RAYS`, in `metal/shaders/Intersect.metal`). With any glass or
  cutout in a scene upstream looks for the nearest surface, then the next: what is opaque blocks the light wherever it lies.
  Same pictures on the stand-in, all 15 scenes. `room` 309 to 293 ms, `house` 306 to 292 (1280x720, 32 samples), other scenes
  0 to 3 % faster. Not in the plain walk: there clang 24 made `room` 8 % faster by it and clang 23, which most kinds are compiled
  with, 9 % slower, by how the registers fall.

- **NVIDIA's ray hardware** (`-DBLEEDNER_OPTIX`, in `gpu/optix.h` and `gpu/include/optix_words.h`): the same path tracer as programs
  for OptiX, which has the trees and the walks. Everything else still runs by CUDA, from the set `last`. Nothing is from NVIDIA's
  headers: what OptiX takes is written as words, by our own code, here and in `src/gpu_optix.blood`. There are no programs for frosted glass
  (`-DBLEEDNER_FROST`), so scenes with it stay with CUDA. The stand-in of the tests runs these programs on the CPU (`tests/gpu/standin/optix_driver.h`).

  Time of tracing at 1920x1080 and 64 samples, in ms, on an RTX 4070 Ti that did nothing else, the middle of three runs (of the last three
  scenes: two). The grids are of clay balls with one of glass, the large scene has pictures and is 1800x1200:

  | Scene | Triangles | CUDA in 1.1.0 | CUDA | OptiX |
  |---|---|---|---|---|
  | house | 1,320 | 402 | 364 | 724 |
  | crate | 988 | 416 | 366 | 1246 |
  | stair_tower | 1,112 | 379 | 325 | 720 |
  | grid of 10 by 10 | 96,972 | 351 | 338 | 558 |
  | grid of 30 by 30 | 864,972 | 1118 | 1097 | 903 |
  | large scene | 2,228,167 | 4885 | 4006 | 3118 |
  | grid of 60 by 60 | 3,456,972 | 1348 | 1316 | 969 |

  So for a path tracer in one piece Bleedner takes OptiX from 400,000 triangles on, somewhere between the second grid and the third. In small trees a walk costs next to
  nothing (to walk every near ray twice took 2 % longer), and the time goes to lanes that wait for each other.

  The card says which triangle a ray meets; how far off it is `tree_true` counts as the other cards do, as for Apple's: on a plain of 20 km
  (`tests/gpu/scenes/wide.pipe`) the plain shaded itself before, 15 dB from the CPU's picture, now 58. It also made the grids 8 % faster.

  Not for fur and weather. At 1920x1080 and 32 samples (the last 64), in ms, one run each:

  | Scene of `tests/gpu/scenes` | CUDA | CUDA with queues | OptiX |
  |---|---|---|---|
  | furnoise | 1312 | 821 | 868 |
  | furfar | 2505 | 1456 | 1813 |
  | furclear, 16 moments | 753 | 716 | 495 |
  | furrain | 888 | 822 | 998 |
  | fogair | 482 | 514 | 926 |
  | the grid of 60 by 60 with a furry ball | | 1489 | 1838 |

  And the driver takes about 10 s to compile the programs for fur and 45 s for those for weather, once, against 6 to 9 s for the
  others. `BLEEDNER_GPU_RAYS=1` uses them all the same.

  Tried and left out: the step of a path copied into the loop (1.6 to 2 times as long: the lanes never meet again), more functions that
  are called (the same within 7 %), rays sorted before they are shaded (`optixReorder`; 2.5 times as long in the house, 1.2 in the large scene).

- **In pieces without strands** (`-DBLEEDNER_SPLIT`, sets `split` and `around`, for NVIDIA only): the queues below for scenes without fur. OptiX only walks
  (`__raygen__near`, `__raygen__dark`) and CUDA shades, whose lanes then wait neither for walks nor for each other's materials. Materials with
  light below their surface or with dirt look around them while they are shaded, for which CUDA has no tree then: for those OptiX shades as well
  (`__raygen__shade`, the set `around`). In the second pass of `gpu/uneven.h` each place takes the next portion of samples when it is done with
  one. On the stand-in every pixel is the same as in one piece. At 1920x1080 and 64 samples, in ms, the middle of two runs:

  | Scene | Triangles | CUDA | OptiX | OptiX walks, in pieces |
  |---|---|---|---|---|
  | house | 1,320 | 368 | 726 | 469 |
  | grid of 10 by 10 | 96,972 | 339 | 557 | 458 |
  | grid of 14 by 14 | 189,132 | 483 | 641 | 496 |
  | grid of 20 by 20 | 384,972 | 775 | 783 | 558 |
  | grid of 30 by 30 | 864,972 | 1095 | 904 | 623 |
  | grid of 60 by 60 | 3,456,972 | 1320 | 971 | 663 |
  | large scene, with the denoiser | 2,228,167 | 4012 | 3125 | 1395 |

  With the better trees of 1.3.0 for CUDA, at 256 samples on the same card, in ms (one piece by CUDA, in pieces by OptiX, one piece by OptiX): house 1117, 1860, 2184; crate 1259, 1969, 2660;
  stair tower 1440, 2110, 2734; a grid of 10 by 10 balls (97,000 triangles) 3838, 3726, 5460; one of 14 by 14 (189,000) 3794, 3015, 4230.

  So it is used from 120,000 triangles on, if the picture has 900,000 pixels. With walks by CUDA the pieces were 18 to 39 % slower than one piece in
  small scenes and the same in the grids, so there they have to be asked for with `BLEEDNER_GPU_QUEUES=1`.

- **NVIDIA's instructions for curves** (`gpu/include/metal_stdlib`): 2^x, log2, sin and cos are instructions there, and the series that the other
  cards evaluate took longer: with the instructions the three small scenes take 5 to 13 % less. NVIDIA documents them to 2 units in the last place for
  2^x, 2^-22 for log2 and 2^-20.4 for sin and cos within a turn, so an angle is brought there first. A shadow ray in the set `inline`, which is for
  scenes without glass, no longer carries the arithmetic of glass: with it that set was 2 % slower than with the walk from surface to surface.

- **Queues** (`-DBLEEDNER_STREAM`, with `-DBLEEDNER_RAYS` or without; `stream/`): the path tracer in pieces, for scenes with strands. One kernel walks
  all rays of a round, one shades what they met, one walks the ways to lights, and between them the paths lie in memory. In fur
  the lanes of `bleedner_trace` wait for each other (3 to 6 of 32 at work, 91 % of the time in walks); a kernel that only walks starts
  with full waves and needs few registers. What is computed for a pixel is the same, in the same order: on the stand-in all 15
  scenes equal `bleedner_trace` in every pixel. On the card a picture is the same to the byte in 1, 2 or 4 parts (fur), but not the
  same as that of `bleedner_trace`, as the compiler rounds elsewhere; `check.py` passes. Without the flag all sets have the same
  bytes as before. No program uses these kernels yet.

  Time on the card, RX 7900 GRE, ROCm's clang 24, against BLEEDNER_RAYS alone, best of 2, in ms:

  | Scene | BLEEDNER_RAYS | with queues |
  |---|---|---|
  | fur, 1920x1080, 64 samples | 9429 | 4754 |
  | snow, 1920x1080, 32 samples | 911 (one run) | 706 |
  | fur, 1280x720, 32 samples | 1932 | 1122 |
  | room, 1280x720, 32 samples | 298 | 415 |
  | house, 1280x720, 32 samples | 301 | 341 |
  | still, 1280x720, 32 samples | 112 | 237 |

  Without ray hardware, with upstream's walk and trees, on the same card against the plain `bleedner_trace`, best of 2, in ms:

  | Scene | plain | plain with queues |
  |---|---|---|
  | fur, 1920x1080, 32 samples | 7390 | 3348 |
  | snow, 1920x1080, 32 samples | 1262 | 915 |
  | room, 1280x720, 32 samples | 393 | 454 |
  | house, 1280x720, 32 samples | 391 | 391 |
  | still, 1280x720, 32 samples | 119 | 232 |

  `check.py` passes with them too, and on the stand-in fur, snow and rain equal `bleedner_trace` in every pixel. The queues compile
  for every kind of AMD card in the list of `build.py`, in waves of 32 or 64 lanes, and as PTX for sm_52, where a group shares
  out room in a list by a barrier and its own memory. They have run on gfx1100 and on an RTX 4070 Ti, on no other AMD card.

  **Waves of 64 lanes**, which Vega and Instinct cards (gfx9) have, were tested on RDNA 3, not on such a card: the plain kernels
  with queues, compiled with `-mwavefrontsize64`, ran on gfx1100. Fur and snow at 1920x1080 are the same to the byte as in waves
  of 32, with as many rays, and fur, snow and rain pass `check.py`. The code for gfx900, gfx906, gfx90a and gfx942 counts lanes with
  both halves of the mask. Only the voting in the walk with `BLEEDNER_RAYS` needs waves of 32, and no gfx9 kind has that.

  They pay for large pictures: at 1920x1080 and 16 samples 1.97 times as fast in fur, 1.27 in snow, 1.33 in a room with a furry
  rug and 1.01 with one small furry ball, but 0.68 to 0.87 at 480x270 (measured by the driver's agent through Bleedner). So Bleedner uses
  them from 900,000 pixels on. Since `bleedner_trace` has fewer registers it is quicker, and they pay less: 1.53 in fur, 0.92 in snow, 0.95 and 0.88 in
  such rooms. With weather and `BLEEDNER_RAYS` Bleedner does not use them any more.

  So only for scenes with strands: elsewhere shading takes most of the time, walks and shading no longer overlap, and moving
  the paths in and out of memory costs about a third of the shading.

  How to run them. A module has them if it has `bleedner_stream_start` (`bleedner_stream_start_fur`, `_air` in those sets, as with
  `bleedner_trace`); then also `_near`, `_shade` and `_dark`. For a part of the picture of N pixels, whole rows and a multiple of
  8 of them but at the end, `Job` is as for `bleedner_trace` but for
  `size` = width, rows; `batch` = E, samples of the picture, 0, first row; `knobs` = round k, side; and four blocks:

  | Block | Bytes | What |
  |---|---|---|
  | `images[0]` | 284 N | 64 N what a path needs every round, 64 N what it needs seldom, 156 N ways that glass left for later |
  | `images[1]` | 1024 + 64 N | 256 counters, then two lists of N rays, 32 bytes each: side 0 reads the first and writes the second |
  | `images[2]` | 16 N | what each ray met |
  | `images[3]` | 64 N E | N E ways to lights of 32 bytes, then their light, twice N E of 16 bytes |

  E, the lights a surface asks at most: 2 if there are more than 4 lamps, else their number, and 1 each for a picture of the
  sky and for things that glow (`counts.y`, `world.image.x`, `counts.z` of `Config`); at least 1. Counter k is the number of
  pixels at work in round k, counter 128 + k that of ways to lights. Set all to 0 and launch `start` over one group for each 8 by
  8 pixels, in one row of groups (y = 1), with knobs 0, 0. Then up to 64 rounds without a stop, side changing with each round:
  `near` and `shade` over n / 64 groups, `dark` over n E / 64, rounded up. n is N at first. Then read counter k of the next round:
  the new n, which never grows. Until it is 0, set the counters to 0, counter 0 to n, and go on with k = 0; the side goes on
  changing. Rounds and parts do not change the picture. Fur took 1560 rounds for 64 samples.

  Smaller parts need less memory and more time, fur at 1920x1080 with 16 samples: 1 part 1020 MB, 1142 ms; 2 parts 514 MB,
  1252 ms; 4 parts 257 MB, 1446 ms.

  Tried and left out: two or four parts of the picture at once on queues of their own (fur 1.1 and 1.5 times as long);
  fewer registers for the shading kernel (no faster); lanes that take new rays in the walking kernel (slower than one ray
  a lane); a kernel that finishes the last pixels in place (fur 2 to 8 % faster, but it rounds in its own way, so that the
  picture depended on where it began, by 1 in 4 of 6.2 million values).

- **Lamps of triangles light what is near them** (`metal/shaders/Trace.metal`, `stream/Trace.metal`). A way to a light starts a little
  above the surface, and upstream aims it from the surface itself. So one to a glowing thing that is near ends inside it, the
  lamp stands in its own light, and dark rings lie about it. Now it is aimed from where it starts, and ends a little earlier
  where the numbers are so large that single precision gets coarse. Two ways to find the light must agree, points picked on
  the lamp and rays that happen to hit it (mean of 255, linear, one lamp and a wall):

  | | upstream | now | hits alone |
  |---|---|---|---|
  | lamp 0.6 from the wall | 4.638 | 8.933 | 8.912 |
  | 0.2 from it | 2.212 | 3.053 | 3.052 |
  | touching it | 2.239 | 2.759 | 2.758 |
  | all 100 times smaller | 3.071 | 8.924 | 8.901 |
  | all 1000 times larger | 7.788 | 8.935 | 8.914 |
  | 583 from the origin | 3.143 | 8.949 | 8.929 |

  Where the wall is nearly white the hits are 0.2 % low, as their noise is cut off there. Nothing comes through a wall 0.001
  thick, nor past a cover as thin on the lamp. Costs 0 to 4 % of the time.

- **Light through clear glass** (`metal/shaders/Intersect.metal`, `Trace.metal` in both folders, `stream/stream.h`). A way to a light goes
  straight on through glass. Upstream loses light there twice. Where the way leaves the glass, it takes the angle for that
  inside, so nothing comes through a pane at more than 42 degrees (its water has this right). And it gives the light only its share
  against the paths that come upon it by themselves, but drops what those find behind glass. Now the angle is that outside on both sides,
  and paths keep their density through glass, so what they find there has its share too. Through a pane that is right, as a path
  goes on there in the direction in which it came; the distance to a lamp is that from the last surface that scattered the path. With
  `BLEEDNER_BETTER` the share against the sky goes by the direction before the glass too, whichever is likelier to be picked: what a room has
  learnt of its window changes abruptly, and frosted glass would count light twice.

  The right value is from kernels in which paths alone find the light behind glass (mean of 255, linear, `clamp=0`, 4096 samples or
  more, 32 bounces, those with a star 10):

  | | upstream | now | right |
  |---|---|---|---|
  | room with a glazed window, picture of a sky | 2.11 | 5.37 | 5.40 |
  | the same, blue glass | 0.92 | 2.54 | 2.55 |
  | the same, frosted glass | 3.21 | 6.31 | 6.29 |
  | the same, three panes | 1.71 | 4.31 | 4.37 |
  | pane before a lamp * | 9.56 | 15.47 | 15.52 |
  | three panes before a lamp | 8.70 | 13.00 | 13.41 |
  | frosted pane before a lamp * | 9.85 | 15.65 | 14.77 |
  | pane with alpha 0.5 before a lamp | 14.24 | 17.98 | 17.18 |
  | window with a pane half clear, half matt | 0.61 | 2.71 | 2.61 |
  | leaf with a cutout, no glass * | 1.65 | 1.65 | 1.65 |
  | glass on the floor, sky | 43.72 | 49.25 | 48.57 |
  | pool, sky | 25.79 | 41.62 | 42.19 |
  | pool, lamp above * | 10.39 | 10.41 | 11.86 |
  | lamp in a glass ball with a thin wall | 15.93 | 16.02 | 16.96 |

  The mean is not enough to judge by. A first try gave picked light its whole weight behind glass. Its means were as good, but what a
  floor mirrors of the window was bright grain. Of a glazed window mirrored in a floor, 64 samples, how far off the pixels
  are on average (of 255):

  | | upstream | first try | now | now, `--better` |
  |---|---|---|---|---|
  | varnish | 86.6 | 45.1 | 14.9 | 9.8 |
  | polished metal | 142.3 | 110.6 | 17.9 | 14.3 |

  What is still not right: **solid balls and lenses do not gather light**, so there is no bright spot behind them, and the rim of a solid ball's
  shadow is a little too light now. Water does not draw a lamp nearer. A bulb inside a solid piece of glass lights
  what is around it too much, as before. Lamps lose what is thrown back and forth between panes, or inside
  a glass shade. A frosted pane before a small lamp lets 6 % too much through. A pane made as a single sheet, with no thickness, is the
  surface of a solid piece to a path: what is seen through it is bent. Give panes a thickness.

  Time at 1920x1080, 48 samples, best of 6, in ms: a furnished room without glass 1688 to 1677, `crate` 325 to 322, `lamp_post` 130 to 127,
  `house` of examples/roblox, with glass, 287 to 288. Upstream's scenes, all with glass, at 1280x720 and 32 samples, best of 5: `room` 292 to 292, `house` 297 to 302, `still` 112 to 113, `glass` 84 to 85. With the plain walk, all with glass, best of 3:
  `room` 369 to 364, `house` 358 to 379, `still` 113 to 115, `glass` 86 to 90.

  Tried and left out for its time: **light that glass turns**. A shadow ray adds up the push of each surface along its normal, by Snell's
  law `n * (ior * cosine inside - cosine outside)`; a pane's two sides cancel, and light turned by 60 degrees or more does not
  come. That gives solid balls their shadow back. With glass it cost 1 to 2 %, but scenes without glass paid too: `crate` 1.8 %, `snow`
  2.8 %, a furnished room 1.5 % (1920x1080, 20 rounds, on kernels with a single walk for shadow rays). Kernels of their own for scenes
  with glass would spare the others; that was not built.

- **Frosted glass** (`-DBLEEDNER_FROST`, sets `frost` and `frostair`). It spreads light: each light is asked twice, the second time by `bent_way` and
  `veil` (`metal/shaders/Intersect.metal`). As a branch in the usual sets this made every scene 6 to 12 % slower, so scenes with such glass have sets
  of their own; `frostair` also knows fur and weather. `Config::options.z` says if there is some and how rough it is. In the queues `Way::o.w` has the lamp's direction.
- **Materials for built places** (`metal/shaders/Built.metal`, in the same sets as the next): `src/built.blood` on the CPU. One function with a table: a new one of the kind is a row in both tables.
- **Patterns with a relief and layers** (`-DBLEEDNER_LOOKS`, sets `looks`, `looksair` and, for `--fast`, `drawlook`; `metal/shaders/Rich.metal`). What `src/rich.blood` does on
  the CPU. In sets of their own, as the plain path tracer has no registers left: the other sets have no word of it. `looksair` also knows fur, weather and frosted glass.
  `RawMat` has 272 bytes there in place of 224, and word 3 of `images` also says how many layers lie over a material (bits 8 to 11) and how far behind it they begin (from bit 12 on).
- **Better sampling** (`-DBLEEDNER_BETTER`, for `--better`). As in `src/render.blood`: even pairs of numbers for each bounce, the sky picked by
  row and column with the weights of its blended pixels, and in rooms the first samples teach the others where light comes
  from. Without the flag every word of the kernels is as before. Variance times time on the card at 1280x720 and 128 samples,
  how much less than without: `balls2` (sun) 4.4 times, `int2` 2.8, `interior` 1.7, `cup` 1.2, `still` 1.2 to 1.3, `emissive_lights` 1.1, fur alone
  0.95, a room with fur under a sky 2.0. With thousands of samples and `clamp=0` the mean is that of the kernels without it, to
  0.01 % in `still`, `interior`, `int2` and `cup`; in `balls2` it is 0.01 % lower, and in `room2` the learning gives 0.04 % more.

  What the host does. `World::room.w` (word 63 of `Config`) is 1, 2 or 3. The sky's pixels have in w the rising share within their row,
  1 at its end, of the pixel's weight (`env_mean` times the row's sine, plus 1e-9). Behind the sky's w h pixels, in the same buffer:

  | Bytes | What |
  |---|---|
  | 16 h | for each row in x the rising share of the rows, 1 at the end |
  | 64 h | only for a sky of at least 16 by 8, as all below: 16 strips of h floats, the rising share of all that is in the strip, row by row |
  | 8 * 8192 * 258 | counters of 64 bits: for each region 128 tiles of the sky, 128 of all directions, how many told of either |
  | 4 * 8192 * 258 | floats: rising shares of both groups, 1 at the end, and for each 1 if it is learnt, else 0 |

  With such a sky and at least 16 samples: set the counters to 0 and render the first max(4, min(32, samples / 8)) samples with
  `bleedner_trace` and room.w 2. Read the counters. If `hidden` is above 2.4, write the floats (`learnt`) and go on with room.w 3, else with 1.
  Else all samples with 1. Reading, working out and writing took 3 to 5 ms. The queues can begin at a sample: `batch.z`, 0 without
  the flag.

- **The file is half as large** (1.3.0, `gpu/build.py`). A code is packed by LZMA beside a near one, of the same set for a near kind of card or of a near set for
  the same kind, and in four parts that are unpacked side by side. 39.3 MB became 19.2. Of all codes together, in MB:

  | How they are packed | |
  |---|---|
  | as before: runs of differences for some kinds, then zlib | 39.3 |
  | the same with the best near code for each, up to two before it | 29.6 |
  | zstd 19 beside the best near code | 20.0 |
  | LZMA, each code alone | 31.4 |
  | LZMA beside the best near code, in one part, in four | 16.9, 18.5 |
  | LZMA by the plain rule in `NEAR` and `NEARSET`, in four parts: what is used | 19.2 |

  Unpacking takes three to six times as long as by zlib, 5 ms for the plain set on one thread. So the picture does it on all threads while the driver makes its
  queue, and the start takes as long as before or up to 9 ms less.

  Tried and left out: one set for frosted glass and patterns (frosted scenes 35 to 37 % longer, patterns 16 %, fur behind frosted glass 8 %); `drawlook` for all of `--fast` (0 to 10 %
  more time on the card, for 2.4 MB); stripping symbols (0.03 MB); other settings of LZMA for PTX (0.06 MB). LLVM's generic kinds, as gfx11-generic, need code objects of
  version 6 and a ROCm of 6.4 or so, where these codes of version 4 load from ROCm 4.5 on, and would save little: gfx1101 costs 2 KB a set beside gfx1100.

- **No calls in the plain path tracer, and fewer registers** (`gpu/kernels.cpp`, AMD's cards, sets `kernels` and `better`). At a call
  all that is live has to be in memory, on every way through the kernel. `eval_material`, `mat_fbm` and the step of a path are now
  part of `bleedner_trace`; so `material_at` asks `eval_material` in one place, and the loops of the patterns stay loops. On kinds with
  1536 registers a lane `bleedner_trace` may use 192 of 256 (`amdgpu_num_vgpr`), so that 8 waves share the card's units in place of 5.
  Ways that glass left for later go to their place at once. In the sets with strands `bleedner_trace` has the limit too, not
  `bleedner_stream_shade` (fur 16 % longer).
  Kinds with 1024 registers a lane and waves of 32 (gfx10, gfx1102, 1103, 1150, 1152, 1153) get 128, so that there too 8 waves share the units,
  in place of 4. That was only imitated on gfx1100, by the number of waves, with the plain walk. gfx9 has no limit: its waves have 64
  lanes, and `better` would use 2048 bytes a lane on five of its kinds, a size that `spread` in `build.py` is there to avoid.

  What does not fit into fewer registers goes to scratch memory. Bytes a lane of `bleedner_trace`, before and now:

  | Kinds | Limit | Set | Before | Now |
  |---|---|---|---|---|
  | gfx1100, gfx1101 | 192 | `fur`, `air` | 1696 | 1968 |
  | gfx1151, gfx1200, gfx1201 | 192 | `fur` | 1504 | 1760 |
  | gfx1010 to gfx1013 | 128 | `kernels`, `better` | 1696, 1840 | 1936, 2080 |
  | gfx1030 to gfx1036 | 128 | `kernels`, `better` | 1680, 1824 | 1936, 2096 |
  | gfx1102, gfx1103 | 128 | `kernels`, `better` | 1680, 1824 | 1968, 2080 |
  | gfx1150, gfx1152, gfx1153 | 128 | `kernels`, `better` | 1520, 1648 | 1808, 1936 |

  No other kernel uses more. It pays on gfx1100: at 1920x1080 and 16 samples fur without queues 2277 to 1738 ms, snow 440 to 326, rain at 32 samples
  155 to 134. A card has room for all its waves, so with 2560 of them (RX 7900 GRE) 1968 bytes are 161 MB in place of 139. AMD's
  runtime gives out more than 140 MB anew for each launch (`HSA_SCRATCH_SINGLE_LIMIT`); with that limit higher or lower rain and snow took the
  same time within 2 %, as a launch takes tens of ms.

  The copied functions make the file of kernels larger: 11.9 MB in place of 10.1, and nearly all of that is this change.
- **One walk for a shadow ray** (`metal/shaders/Intersect.metal`, not in the sets with strands). Upstream walks to the nearest surface, and from
  the root again after each that lets light through. `intersector::all` gives everything on the way in any order: what is opaque ends
  the walk, the rest multiplies. Two surfaces at the same distance both count now.
- **Two passes** (`gpu/uneven.h`, sets without strands): samples where the noise is, for pictures with the denoiser. `docs/SAMPLING.md` says what
  for. Four kernels work on the whole picture: `need` and `soften` find what each pixel needs and count it in bins, `deal` notes where the portions
  of each tile of 8 by 8 pixels begin, `gather` adds them up. `bleedner_trace` traces portions if `Job::a` is set: every lane takes
  one of 4 samples, finds its pixel by two searches, and leaves a sum of its own. All that lanes share are sums of whole numbers
  (64 bits, relaxed), and the portions of a pixel are added in order, so the bytes are the same every time.
  Lists of pixels that got their samples one after the other held up the card: 576 pixels with 256 samples each took a second.

  The kernels for Macs do not have it yet: `trace_pixels` gets no place for a portion there. What a port has to know: an atomic addition of 64 bits (without one, two counters of 32 bits do for `bins`, and `all`
  and `noise` can be summed for each tile first); `as_type` of floats for the bins; `Job::a` to `c` are lists in the kernels of this pass,
  not images; word 2 of `batch` is the number of first samples; lanes past the last portion return at once.
- **The denoiser works by groups** (`gpu/filter.h`). 8 by 8 pixels work out the distances between their neighbourhoods once,
  in the memory of the group: 30 to 12 ms at 1920x1080. In the two wide passes the pixels of a neighbourhood are as far apart as the taps, so are those of a group, and
  launches are in whole squares of groups (`Work.run`); the corner taps are left out, as on the CPU: 14 ms. About ten pixels in a million differ, by 1 of 255.

  Time of tracing on the RX 7900 GRE, 1920x1080, ROCm's clang 24, median of 2, in ms:

  | Scene | before | now |
  |---|---|---|
  | house.pipe, 24 samples | 146.9 | 108.6 |
  | crate, 24 | 157.0 | 120.5 |
  | stair_tower, 24 | 145.4 | 96.8 |
  | table_lamp, 16 | 251.5 | 142.9 |
  | buildings, 8 | 296.3 | 182.6 |
  | interior_table, 8 | 316.3 | 232.0 |
  | room, 16 | 333.7 | 246.2 |

  With the plain walk on the same card, clang 23: 17 to 36 % less in each of them, and without any limit 2 to 24 % less in ten scenes. Nothing of this has run on another kind of card.

  Tried and left out: calling what few surfaces need (scattering under the skin, dirt): 14 % longer than before all this, 60 % with
  128 registers; at most 216 registers (the same), 240 (19 % longer), 168 (8 %), 144 and 120 (more); `amdgpu_waves_per_eu(8)`,
  which means the same 192 (6 % longer, as clang 23 schedules otherwise); another `WALK_VOTE` (2 or 10: the same); following faint ways to
  lights only now and then (2 %, with other noise); one walk for shadow rays with strands (snow 4 % longer).
