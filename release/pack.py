#!/usr/bin/env python3
"""The packages of a release, from programs that are built already.

    python3 release/pack.py --out DIR --linux PROGRAM --macos PROGRAM --windows PROGRAM.exe --kernels FILE --mingw DIR
    python3 release/pack.py --tag v1.2.3      is this the tag of the version in src/cli.blood?

Makes bleedner-VERSION-SYSTEM.tar.gz or .zip for each program that is named, SHA256SUMS and notes.md, the text of the release.
--kernels is the file for AMD and NVIDIA; that for Macs is made here. Without it a package is for tests only. --mingw is the unpacked llvm-mingw that the Windows program was linked with: its
license has to go along. The same files at the same SOURCE_DATE_EPOCH (or the time of the last commit) give the same packages,
if Python and its zlib are the same."""
import argparse
import gzip
import hashlib
import io
import os
import re
import runpy
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# How each kind of program starts: a package with the wrong one in it would be found out only by those who download it.
SYSTEMS = {"linux": ("linux-x86_64", b"\x7fELF\x02\x01"), "macos": ("macos-arm64", b"\xcf\xfa\xed\xfe\x0c\x00\x00\x01"), "windows": ("windows-x86_64", b"MZ")}


def version():
    found = re.search(r'^pub const VERSION: str = "(\d+\.\d+\.\d+)"$', (ROOT / "src/cli.blood").read_text(encoding="utf-8"), re.M)
    if not found:
        sys.exit("release/pack.py: src/cli.blood has no VERSION")
    return found[1]


def moment():
    at = os.environ.get("SOURCE_DATE_EPOCH") or subprocess.run(["git", "log", "-1", "--format=%ct"], cwd=ROOT, check=True, capture_output=True, text=True).stdout
    return int(at)


def for_macs():
    """The kernels of a Mac are text, which Python alone makes anywhere."""
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "bleedner-gpu.kernels"
        subprocess.run([sys.executable, ROOT / "gpu/build.py", "--arch", "apple", "-o", out], check=True, stdout=subprocess.DEVNULL)
        return out.read_bytes()


def contents(name, program, kernels, mingw):
    """What a package has: each file's name, bytes, and whether it is a program."""
    windows = name == "windows"
    system, magic = SYSTEMS[name]
    code = program.read_bytes()
    if not code.startswith(magic):
        sys.exit(f"release/pack.py: {program} is no program for {system}")
    text = lambda path: (ROOT / path).read_bytes()
    lines = (lambda b: b.replace(b"\n", b"\r\n")) if windows else (lambda b: b)
    others = text("THIRD-PARTY.md")
    if windows:
        others += b"\n" + (mingw / "x86_64-w64-mingw32/share/mingw32/COPYING.MinGW-w64-runtime.txt").read_bytes()
    end = ".txt" if windows else ""
    files = [("bleedner.exe" if windows else "bleedner", code, True),
             ("START.txt", lines(text(f"release/start/{system}.txt").replace(b"VERSION", version().encode())), False),
             (f"LICENSE{end}", lines(text("LICENSE")), False),
             ("THIRD-PARTY.txt" if windows else "THIRD-PARTY.md", others, False),
             ("MCP.md", text("docs/MCP.md"), False), ("SYNC.md", text("docs/SYNC.md"), False),
             ("Bleedner.rbxmx", runpy.run_path(str(ROOT / "studio/build.py"))["plugin"]().encode(), False)]
    if kernels:
        files.append(("bleedner-gpu.kernels", for_macs() if name == "macos" else kernels.read_bytes(), False))
    files += [(f"examples/{p.name}", p.read_bytes(), False) for p in (ROOT / "examples/roblox").glob("*.pipe")]
    return sorted(files)


def tarred(top, files, at):
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.USTAR_FORMAT) as t:
        for name, data, program in [(top, None, True), (f"{top}/examples", None, True), *((f"{top}/{n}", d, p) for n, d, p in files)]:
            i = tarfile.TarInfo(name)
            i.mtime, i.mode = at, 0o755 if program else 0o644
            if data is None:
                i.type = tarfile.DIRTYPE
                t.addfile(i)
            else:
                i.size = len(data)
                t.addfile(i, io.BytesIO(data))
    return gzip.compress(raw.getvalue(), 9, mtime=at)


def zipped(top, files, at):
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, data, program in files:
            i = zipfile.ZipInfo(f"{top}/{name}", time.gmtime(at)[:6])
            i.create_system, i.external_attr, i.compress_type = 3, (0o100755 if program else 0o100644) << 16, zipfile.ZIP_DEFLATED
            z.writestr(i, data)
    return raw.getvalue()


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--tag")
    for name in ("out", *SYSTEMS, "kernels", "mingw"):
        a.add_argument(f"--{name}", type=Path)
    o = a.parse_args()
    if o.tag is not None and o.tag != f"v{version()}":
        sys.exit(f"release/pack.py: the tag is {o.tag}, but src/cli.blood says {version()}")
    named = [s for s in SYSTEMS if getattr(o, s)]
    if not named:
        if o.tag is None:
            a.error("no program")
        return
    if not o.out or (o.windows and not o.mingw):
        a.error("--out is missing, or --mingw for the Windows program")
    if not o.kernels:
        print("release/pack.py: packages without bleedner-gpu.kernels, NOT for a release", file=sys.stderr)
    o.out.mkdir(parents=True, exist_ok=True)
    at, sums = moment(), ""
    for name in named:
        top = f"bleedner-{version()}-{SYSTEMS[name][0]}"
        files = contents(name, getattr(o, name), o.kernels, o.mingw)
        file, data = (f"{top}.zip", zipped(top, files, at)) if name == "windows" else (f"{top}.tar.gz", tarred(top, files, at))
        (o.out / file).write_bytes(data)
        sums += f"{hashlib.sha256(data).hexdigest()}  {file}\n"
        print(f"{file}: {len(data)} bytes, {len(files)} files")
    (o.out / "SHA256SUMS").write_bytes(sums.encode())
    (o.out / "notes.md").write_bytes((ROOT / "release/notes.md").read_bytes().replace(b"VERSION", version().encode()))


if __name__ == "__main__":
    main()
