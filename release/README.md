# The release build

GitHub builds all three packages by itself: [GITHUB.md](GITHUB.md). This is the part for Linux.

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

`bleedner render --gpu` also needs `bleedner-gpu.kernels` beside the program: `python3 gpu/build.py`. That for a Mac is another
one, of 105 KB: `python3 gpu/build.py --arch apple`.

The program stays linked to the C library of the system. Linked statically it starts a little faster still, but then it
cannot load the driver of a graphics card.

# The Windows program

```sh
release/windows.sh path/to/llvm-mingw                  # makes ./bleedner.exe, on Linux or a Mac
release/windows.sh path/to/llvm-mingw DIR/bleedner.exe    # or another file
```

It needs Blood, and [llvm-mingw](https://github.com/mstorsjo/llvm-mingw/releases) for this machine with the `ucrt` libraries, unpacked anywhere.
Blood asks for Microsoft's libraries by name; the script gives it those of llvm-mingw under these names. `windows.s` has the four names that
llvm-mingw lacks. There is no C: what the program wants of Windows is in `src/windows.blood`. This is the plain build, without the
profile.

On Windows, with Microsoft's build tools, `blood build --release bleedner.main -o bleedner.exe` should do without the script.
Nobody has tried that yet.

Put `bleedner-gpu.kernels` beside the program for graphics cards (the same file as for Linux) and `SDL3.dll` for `bleedner view`.
`tests/windows/test_windows.py` tries the program in Wine.
