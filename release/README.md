# The release build

```sh
release/build.sh            # makes ./bleedner
release/build.sh DIR/bleedner    # or another file
```

The same program as the plain build of the main README, with the same output, but faster to start and to run:

- **Profile (PGO).** A first build counts what runs often while it does the jobs in `build.sh`: models, cuts, falling
  bodies, large files, pictures traced and drawn, textures and `--roblox`. The compiler then favours that code.
- **Order of functions.** The functions that small jobs need lie side by side, so that fewer pages of the program are
  read at every start. `order.c` lists them by running such jobs one instruction at a time.

Both are made afresh each time, so nothing here has to be updated after a change of the sources. A new kind of work
deserves a line in `train()` in `build.sh`; its scripts are in `train/`. Two builds are not the same to the byte, as
the counts depend on how the threads take turns.

It needs Linux on x86-64, Blood, and Clang 16 or later with `ld.lld`, `llvm-profdata` and `llvm-nm` of the same version,
and a few minutes. `ptrace` has to be allowed, which some containers forbid. `KEEP=DIR` keeps the profile, the order and
the logs. `BLOOD`, `CLANG` and `LLD` name other tools.

`bleedner render --gpu` also needs `bleedner-gpu.kernels` beside the program: `python3 gpu/build.py`.

The program stays linked to the C library of the system. Linked statically it starts a little faster still, but then it
cannot load the driver of a graphics card.
