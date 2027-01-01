# A stand-in for the driver of a graphics card

One library with the calls of CUDA and of HIP that Bleedner makes. It runs the kernels of `gpu/kernels` as ordinary C++ on
the CPU, so `bleedner render --gpu` can be tested without a card, and the CUDA side without one from NVIDIA. It shows that
the kernels are right and that the calls fit together, not that a card's compiler and driver agree. It never touches a
card. 

```sh
python3 tests/gpu/standin/build.py standin.so      # clang, about a second. --kernels DIR for other kernels
BLEEDNER_GPU_LIB=$PWD/standin.so BLEEDNER_GPU_API=hip bleedner render --gpu --out a.png a.pipe     # or BLEEDNER_GPU_API=cuda
BLEEDNER=path/to/bleedner python3 tests/gpu/test_faults.py
```

For the Windows program in Wine it is made as a DLL, with llvm-mingw:

```sh
CLANG=llvm-mingw/bin/x86_64-w64-mingw32-clang++ python3 tests/gpu/standin/build.py standin.dll --windows
```

Build it again when the kernels change. A mistake in `BLEEDNER_STANDIN_FAULT` or `_WITHOUT` ends the program with code 99.

| Variable | What it does |
|---|---|
| `BLEEDNER_STANDIN_CARDS=0` | how many cards there are (1) |
| `BLEEDNER_STANDIN_UNITS=1,8` | how many units each has, which makes one the faster (1) |
| `BLEEDNER_STANDIN_MB=20` | their memory (8192) |
| `BLEEDNER_STANDIN_KIND=gfx1030` | AMD's name for the kind (gfx1100) |
| `BLEEDNER_STANDIN_VERSION=N` | the version of the driver, as its own call gives it |
| `BLEEDNER_STANDIN_WITHOUT=hipMalloc,...` | functions the library lacks, as an old one does |
| `BLEEDNER_STANDIN_OPTIX=works` | the library has OptiX: it reads what it is handed by NVIDIA's documentation, builds trees and runs `gpu/optix.h` on the CPU |
| `BLEEDNER_STANDIN_OPTIX=units` | the same for a card without ray hardware; `refuse`: one that takes no programs; else one too old |
| `BLEEDNER_STANDIN_FAIL=702` | the error of every wait, as upstream has it |
| `BLEEDNER_STANDIN_FAULT=...` | the faults below, with commas between |
| `BLEEDNER_STANDIN_GUARD=1` | stops with code 98 and the kernel's name if one leaves a block by its end |
| `BLEEDNER_STANDIN_LOG=FILE` | adds a line for every allocation, free, launch and error, with the process and the bytes in use |
| `BLEEDNER_STANDIN_THREADS=N` | how many threads the kernels get |

A fault is `CALL@N=WHAT`: the Nth call of this kind in the process, `@N+` that and all later ones, without `@` every one.
`CALL` is init, count, name, memory, attribute, version, kind, select, load, function, global, host (memory of the driver's own), alloc, free, upload, download,
launch, wait, query, or exit for the cleanup of the library at the end. `WHAT` is an error number, `hang` for a call that never returns, or `slowMS` for one that takes
MS milliseconds longer. `lost@N=709`: launch N is taken but not done, and from then on every call gives this error.
`stopped@N=COUNT`: the Nth launch that walks rays adds this to `bleedner_stopped`, the count of walks given up, which only code with ray
instructions has.
`counts@N=COUNT`: the Nth time that the program reads the counters of the queues (`bleedner_stream_*`), every number is this;
`ways@N=COUNT`: only those of the ways to lights.
For a drawing (`draw_*`) `counts` is what it reads of how many triangles and tiles its lists had to hold.
The kernels still see the right ones.

    BLEEDNER_STANDIN_FAULT=alloc@5=2          no memory for the fifth block
    BLEEDNER_STANDIN_FAULT=wait@3=702         the system stopped the card
    BLEEDNER_STANDIN_FAULT=launch@2=hang      a launch that never ends: it is taken, a query says 600, and
                                         wait, free and copies never return
    BLEEDNER_STANDIN_FAULT=lost@20=709        the card is gone in the middle of a film
    BLEEDNER_STANDIN_FAULT=load=218           a driver that does not take the kernels

The library has those that draw `--fast` (`draw.cpp`) if `gpu/kernels/draw` is there. It has the others twice, plain and with `BLEEDNER_RAYS`, and runs those that fit the code it is handed: AMD code with
`bleedner_stopped` in it reads trees with 4 children. The box test of the ray hardware is done in C++ there.

The kernels for `--better` have the names of the plain ones. Which set a code is, the library finds by its CRC in the list of
`BLEEDNER_GPU_KERNELS`, or of the file beside the program; the log names the set at each load.

Differences from a card: `bleedner_stopped` is one number for all sets of kernels; copies from `hipHostMalloc`'s memory to the card are done as late as a driver may, when something waits for them;
a launch is over when its call returns, though its error may come with the next call; memory is
filled with 0xc5, not with what was there; the numbers of the attributes are all 1 but for the units.
