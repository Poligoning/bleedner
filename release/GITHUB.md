# What GitHub builds

[`.github/workflows/blood.yml`](../.github/workflows/blood.yml) runs on each push and pull request:

| Job | Machine | |
|---|---|---|
| `linux` | `ubuntu-24.04` | `blood check`, `blood test`, [`build.sh`](README.md), the tests without a card, and the files that the others are compared with |
| `macos` | `macos-15` | the plain build and its tests |
| `windows` | `ubuntu-24.04` | `bleedner.exe`, made on Linux by `windows.sh` |
| `kernels` | `ubuntu-24.04` | `bleedner-gpu.kernels`: for a tag or by hand only |
| `pack` | `ubuntu-24.04` | the three packages, `SHA256SUMS` and the text of the release, by `pack.py` |
| `try` | Linux, macOS 15 and 26, Windows Server 2022 and 2025 | unpacks the package and runs `tests/package/test_package.py` on it |
| `draft` | `ubuntu-24.04` | the draft of a release: for a tag only |

`try` starts the program, makes models and pictures and compares each with Linux's to the byte, uses paths with spaces, backslashes
and letters beyond ASCII, talks to `bleedner mcp`, and looks at what `--gpu` says without a card. Windows 10 and 11 are not among GitHub's
free machines for x86-64; the two Servers are their nearest relatives.

## A release

1. Set `VERSION` in `src/cli.blood`, and look through `start/*.txt` and `notes.md`, whose `VERSION` is filled in.
2. By hand, *Actions*, *blood*, *Run workflow*: everything but the draft. Take `packages` from its page and try it.
3. Push the tag, `v` and the version. If the two differ, nothing is built.
4. Look at the draft under *Releases*. On a machine with a card, unpack it and run `bleedner devices --check`: no machine at GitHub has one.
5. Write what is new, and publish. Until then only those who may write to the repository see it.

If something fails, delete the draft and the tag, and begin at 3. A second run for the same tag stops if there is a draft.

## The kernels

They are compiled with the clang of LLVM's own release, 23.1.7, without ROCm. That clang made those of 1.0.0 too, but for gfx1100 and gfx1101,
the kinds with ray instructions: there ROCm's clang 24 was taken, which makes fur 5 % faster and water 7 % slower. To have those from a PC,
build them there with `CLANG_RAYS` ([`gpu/build.py`](../gpu/build.py)), make the packages with `pack.py --kernels`, and put them into the draft with the new `SHA256SUMS`.

## Tools, and who may do what

- `fetch.sh` takes Blood, LLVM and llvm-mingw from their makers' releases, and stops if a checksum is not the one in it. What the machines have by
  themselves (Python, git, Apple's Clang) is GitHub's.
- Actions of others are named by the commit, with the version behind it. To take a newer one, look up the commit of its tag.
- A pull request gets no secrets and may only read. `draft` alone may write; it runs for tags and takes no code from the repository.
- All machines are free for public repositories. Names that end in `-xlarge` or `-large` cost money there too.
