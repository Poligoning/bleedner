#!/usr/bin/env python3
"""The light of --fast pictures: it changes smoothly, and never by triangle.

    BLEEDNER=path/to/bleedner python3 tests/draw/test_light.py [--gpu] [--spp N] [--work DIR] [SCENE ...]

The first version could leave out a triangle with a side that lies exactly level in the picture: one half of a wall is missing and its
dark back is seen. The scenes here have such sides on purpose, in the picture and in the maps of the lamps. Each is drawn
and compared
  moved   with the same after the camera, and then the lamp, has moved by a tenth of a millimetre: hardly any change
  traced  with a full render: squares of 20 pixels are about as bright (see LESS)
  card    with --fast --gpu, if --gpu is given and there is a card
Prints the worst square of each. Pictures of what fails are in the work folder. Needs numpy."""
import argparse, os, struct, subprocess, sys, tempfile, zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np

SQUARE, MOVED, TRACED, CARD = 20, 6.0, 30.0, 6.0
AREA = 'light("area", at=({x},-2.5,2.5), look=(0,0,0.4), size=0.5, power=150)\n'
CAMERA = "camera(({c},-3.6,1.2), (0,0,0.5), fov=36)\n"
WALL = "wall = box(3,0.1,2, at=(0,0.9,1)) | mat(color=(0.55,0.2,0.12))\n"
# Where --fast is further from a full render by its nature, smoothly: how much light comes back from the ground is a guess, and
# glass casts no shadow.
LESS = {"behind": 45.0, "spot": 45.0, "pane": None}
# {c} and {x} are where the camera and the lamp are across: the camera at 0 sees the level sides.
SCENES = {
    # A lamp near a large face, of each kind.
    "wall": (AREA + CAMERA + WALL, 0, -1.5),
    "point": ('light("point", at=({x},-1,1.8), power=60)\n' + CAMERA + WALL, 0, -0.5),
    "spot": ('light("spot", at=({x},-2.5,2.5), look=(0,0.9,0.8), power=300)\n' + CAMERA + WALL, 0, -0.5),
    "sun": ("world(physical=1, sun=(-0.4,-0.7,0.6))\n" + CAMERA + WALL + "# {x}\n", 0, 0),
    # Long thin triangles, all level.
    "slats": (AREA + CAMERA + "slats = box(3,0.06,0.09, at=(0,0.9,0.06)) | array(12, (0,0,0.13)) | mat(color=(0.3,0.5,0.7))\n", 0, -1.2),
    # A lamp behind the edge of a wall, whose map has level sides too.
    "behind": ('light("area", at=({x},2.4,2.6), look=(0,0,0), size=0.4, power=200)\n' + CAMERA + "wall = box(1.6,0.1,1, at=(0,0.6,0.5)) | mat(color=(0.55,0.2,0.12))\n", 0, 0),
    # A board over the ground, right below a lamp that looks straight at it.
    "shadow": ('light("spot", at=({x},-2.6,1.6), look=({x},0,0.4), power=250)\n' + CAMERA + "board = box(1,0.05,0.7, at=(0,0,0.4)) | mat(color=(0.6,0.6,0.6))\n", 0.4, 0),
    # Seen through a pane of glass with level sides.
    "pane": (AREA + CAMERA + WALL + 'pane = box(2,0.03,1.4, at=(0,0.1,0.9)) | mat("glass")\n', 0, -1.5),
    # Nothing gets smaller with distance.
    "flat": (AREA + "camera(({c},-3.6,1.2), (0,0,0.5), fov=36, ortho=true)\n" + WALL, 0, -1.5),
}


def picture(path):
    """A PNG of 8 bits without alpha, as height x width x 3."""
    d, i, z = path.read_bytes(), 8, b""
    while i < len(d):
        n, kind = struct.unpack(">I4s", d[i:i + 8])
        body, i = d[i + 8:i + 8 + n], i + 12 + n
        if kind == b"IHDR":
            w, h, bits, colour = struct.unpack(">IIBB", body[:10])
        elif kind == b"IDAT":
            z += body
    assert (bits, colour) == (8, 2), "not RGB of 8 bits"
    raw = np.frombuffer(zlib.decompress(z), np.uint8).reshape(h, 1 + w * 3)
    out = np.zeros((h + 1, w + 1, 3), int)
    for y in range(h):
        kind, line, up, row = raw[y, 0], raw[y, 1:].reshape(w, 3).astype(int), out[y], out[y + 1]
        if kind < 2 or kind == 2:
            line = line + (up[1:] if kind == 2 else 0)
            row[1:] = (np.cumsum(line, axis=0) if kind == 1 else line) & 255
            continue
        for x in range(w):
            a, b, c = row[x], up[x + 1], up[x]
            if kind == 3:
                p = (a + b) // 2
            else:
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                p = np.where((pa <= pb) & (pa <= pc), a, np.where(pb <= pc, b, c))
            row[x + 1] = (line[x] + p) & 255
    return out[1:, 1:]


def worst(a, b):
    """How far the square of a that is least like b is from it, on average of its pixels."""
    h, w = (n // SQUARE * SQUARE for n in a.shape[:2])
    d = (a - b)[:h, :w].reshape(h // SQUARE, SQUARE, w // SQUARE, SQUARE, 3).mean(axis=(1, 3))
    return np.abs(d).max()


def save(path, pictures):
    a = np.concatenate(pictures, axis=1).astype(np.uint8)
    part = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
    head = struct.pack(">IIBBBBB", a.shape[1], a.shape[0], 8, 2, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + part(b"IHDR", head) + part(b"IDAT", zlib.compress(b"".join(b"\0" + r.tobytes() for r in a))) + part(b"IEND", b""))


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--gpu", action="store_true")
    a.add_argument("--spp", default="64")
    a.add_argument("--work", type=Path)
    a.add_argument("scenes", nargs="*")
    o = a.parse_args()
    bleedner = os.environ.get("BLEEDNER") or sys.exit("BLEEDNER: the program to test")
    work = o.work or Path(tempfile.mkdtemp(prefix="bleedner-light-"))
    work.mkdir(parents=True, exist_ok=True)
    if missing := set(o.scenes) - set(SCENES):
        sys.exit(f"no scenes {' '.join(sorted(missing))}")

    def make(name, kind, c, x, *how):
        script, out = work / f"{name}-{kind}.pipe", work / f"{name}-{kind}.png"
        script.write_text(SCENES[name][0].replace("{c}", f"{c:.4f}").replace("{x}", f"{x:.4f}") + "render(size=(320,180))\n")
        r = subprocess.run([bleedner, "render", *how, "--out", str(out), str(script)], capture_output=True, text=True, timeout=300)
        if r.returncode or kind == "card" and "backend=gpu" not in r.stdout + r.stderr:
            raise RuntimeError(f"{name} {kind}: {(r.stdout + r.stderr).strip()[-300:]}")
        return picture(out)

    def test(name):
        _, c, x = SCENES[name]
        fast = make(name, "fast", c, x, "--fast")
        said, sheet = [], [fast]
        others = [("camera", MOVED, c + 1e-4, x, "--fast"), ("lamp", MOVED, c, x + 1e-4, "--fast"), ("traced", LESS.get(name, TRACED), c, x, "--spp", o.spp)]
        if o.gpu:
            others.append(("card", CARD, c, x, "--fast", "--gpu"))
        ok = True
        for kind, most, c1, x1, *how in others:
            if most is None:
                continue
            other = make(name, kind, c1, x1, *how)
            far = worst(fast, other)
            ok = ok and far <= most
            said.append(f"{kind} {far:5.1f}{'' if far <= most else ' !'}")
            sheet.append(other)
        if not ok:
            save(work / f"{name}-wrong.png", sheet)
        return ok, "  ".join(said)

    names = o.scenes or list(SCENES)
    bad = 0
    with ThreadPoolExecutor(2) as pool:
        for name, (ok, what) in zip(names, pool.map(test, names)):
            bad += not ok
            print(f"{'ok  ' if ok else 'FAIL'} {name:8} {what}", flush=True)
    print(f"{len(names) - bad} of {len(names)} have the light they should" + (f"; pictures in {work}" if bad else ""))
    return bad > 0


if __name__ == "__main__":
    sys.exit(main())
