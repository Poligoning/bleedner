#!/usr/bin/env python3
"""Our own denoiser: no patches and no black specks on even walls, no dots around small glints, the same bytes for any number of threads.
Run: BLEEDNER=path/to/bleedner python3 tests/render/test_own_denoiser.py"""
import os, subprocess, sys, tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from test_better import pixels

BLEEDNER = os.path.realpath(os.environ.get("BLEEDNER", "bleedner"))
ENV = {k: v for k, v in os.environ.items() if not k.startswith("BLEEDNER")}
ROOM = tempfile.TemporaryDirectory(prefix="bleedner-own-")
DIR = Path(ROOM.name)
W, H = 240, 160
# A dark room with one small opening: most paths find no light.
DARK = """
room = box(4,4,3, z0=0) | cut(box(3.8,3.8,2.8, z0=0.1)) | cut(box(1,1,1, at=(-2,0.6,1.8))) | mat(color=(0.8,0.78,0.74), roughness=0.9)
world(color=(6,7,9), strength=1)
camera((1.5,-1.6,1.5), (-0.6,1.9,1.4), fov=60)
render(size=(240,160), ground=false, tonemap="none", bloom=0, exposure=1.5%s)
"""
# A lamp that a chrome ball mirrors as one small bright point.
GLINT = """
wall = box(3,0.1,2, at=(0,0.9,1)) | mat(shader="brick", color=(0.55,0.2,0.12), color2=(0.7,0.68,0.62), scale=6)
ball = sphere(0.4, segs=64, at=(0.5,0,0.4)) | mat("chrome")
light("area", at=(-1.5,-2.5,2.5), look=(0,0,0.4), size=0.5, power=150)
camera((0.2,-3.0,1.2), (0.3,0,0.5), fov=22)
render(size=(240,160)%s)
"""


def picture(scene, more, *args):
    pipe, png = DIR / "a.pipe", DIR / "a.png"
    pipe.write_text(scene % more)
    png.unlink(missing_ok=True)
    r = subprocess.run([BLEEDNER, "render", *args, "--out", png, pipe], cwd=DIR, env=ENV, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    return png.read_bytes()


def grey(png):
    p = pixels(png)
    p = list(p[2]) if isinstance(p, tuple) else list(p)
    if p and not isinstance(p[0], (int, float)):
        p = [v for q in p for v in q]
    n = len(p) // (W * H)
    return [sum(p[i * n:i * n + 3]) / 3 for i in range(W * H)]


def means(g, r):
    """Of each pixel at least r from the border the mean of the square of 2 r + 1 pixels around it."""
    s = [[0.0] * (W + 1) for _ in range(H + 1)]
    for y in range(H):
        row = 0.0
        for x in range(W):
            row += g[y * W + x]
            s[y + 1][x + 1] = s[y][x + 1] + row
    n = (2 * r + 1) ** 2
    return {(x, y): (s[y + r + 1][x + r + 1] - s[y - r][x + r + 1] - s[y + r + 1][x - r] + s[y - r][x - r]) / n for y in range(r, H - r) for x in range(r, W - r)}


def test_any_number_of_threads():
    for scene in (DARK, GLINT):
        for more in (", spp=6", ", spp=16, transparent=true"):
            a = picture(scene, more + ", threads=1")
            assert a == picture(scene, more + ", threads=1")
            for n in (2, 5, 16):
                assert a == picture(scene, f"{more}, threads={n}"), f"{n} threads give another picture{more}"


def test_small_pictures():
    for size in ("(1,1)", "(1,40)", "(40,1)", "(9,9)", "(17,33)"):
        picture(DARK.replace("(240,160)", size), ", spp=4")


def test_even_walls():
    truth = grey(picture(DARK, ", spp=3000, denoise=false"))
    got = grey(picture(DARK, ", spp=64"))
    off = [a - b for a, b in zip(got, truth)]
    fine, wide = means(off, 2), means(off, 12)
    patches = (sum((fine[k] - v) ** 2 for k, v in wide.items()) / len(wide)) ** 0.5
    near = means(got, 2)
    holes = sum(1 for (x, y), v in near.items() if got[y * W + x] < v * 0.6 - 2 and truth[y * W + x] > v * 0.8)
    print(f"  patches {patches:.3f}, holes {holes}")
    assert holes == 0, f"{holes} black specks"
    assert patches < LIMIT, f"patches of {patches:.2f} of 255"


def test_no_dots_around_glints():
    truth = grey(picture(GLINT, ", spp=1000, denoise=false"))
    got = grey(picture(GLINT, ", spp=16"))
    dots = sum(1 for a, b in zip(got, truth) if a > b + 40)
    print(f"  dots {dots}")
    assert dots <= LEAST, f"{dots} pixels are far too bright"


LEAST = 0
LIMIT = 4.2  # 1.1.0 had 5.0, and 100 specks
if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_") and callable(f):
            f()
            print("ok", name)
