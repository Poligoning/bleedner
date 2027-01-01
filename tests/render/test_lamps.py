#!/usr/bin/env python3
"""Light of things that glow and of lamps close to a surface, against what can be calculated, however they are sampled.
Run: BLEEDNER=path/to/bleedner python3 tests/render/test_lamps.py"""
import os, struct, subprocess, sys, tempfile, zlib
from pathlib import Path

PROGRAM = os.path.realpath(os.environ.get("BLEEDNER", "bleedner"))
ENV = {k: v for k, v in os.environ.items() if not k.startswith("BLEEDNER")}
ROOM = tempfile.TemporaryDirectory(prefix="bleedner-lamps-")
DIR = Path(ROOM.name)
DULL = "mat(color=(0.7,0.7,0.7), roughness=1)"
END = 'world(color=(0,0,0), strength=0)\nrender(size=(32,32), spp=512, bounces=1, ground=false, tonemap="none", exposure=0, denoise=false, clamp=0, bloom=0)\n'


def pixels(png):
    at, data = 8, b""
    while at < len(png):
        n, kind = struct.unpack(">I4s", png[at:at + 8])
        if kind == b"IHDR":
            w, h, bits, colours = struct.unpack(">IIBB", png[at + 8:at + 18])
            assert (bits, colours) == (8, 2)
        if kind == b"IDAT":
            data += png[at + 8:at + 8 + n]
        at += n + 12
    raw, out, row = zlib.decompress(data), [], [0] * (w * 3)
    for y in range(h):
        k, line, new = raw[y * (w * 3 + 1)], raw[y * (w * 3 + 1) + 1:(y + 1) * (w * 3 + 1)], []
        for i, v in enumerate(line):
            a, b, c = new[i - 3] if i > 2 else 0, row[i], row[i - 3] if i > 2 else 0
            p = a + b - c
            near = min((abs(p - a), 0, a), (abs(p - b), 1, b), (abs(p - c), 2, c))[2]
            new.append((v + (0, a, b, (a + b) // 2, near)[k]) & 255)
        out += new
        row = new
    return out


def linear(v):
    v /= 255
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def light(script, *how):
    """The mean light in a small picture, 0 to 1."""
    pipe, png = DIR / "a.pipe", DIR / "a.png"
    pipe.write_text(script + END)
    png.unlink(missing_ok=True)
    r = subprocess.run([PROGRAM, "render", *how, "--out", png, pipe], cwd=DIR, env=ENV, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    v = pixels(png.read_bytes())
    return sum(linear(x) for x in v) / len(v)


def under_a_ball(d, r, *how):
    """What a dull plate shows under a ball of radius r that glows evenly, d above it, over what is right: L (r / d)^2 of its colour."""
    glow = 0.4 / (r / d) ** 2
    got = light(f"p = box({4 * d},{4 * d},0.01,z0=-0.01) | {DULL}\n"
                f"b = sphere({r},segs=96,rings=48,at=(0,0,{d})) | mat(color=(0,0,0), emissive=(1,1,1), emission={glow})\n"
                f"camera(({0.9 * d},0,{0.35 * d}),(0,0,0),fov=1)\n", *how)
    return got / (0.4 * linear(0.7 * 255))


def test_things_that_glow():
    for how in ((), ("--better",)):
        # Far off nearly all of the light is found by picking a point of the ball, near by much by ways that hit it: both must agree.
        for d, r in ((3, 0.5), (0.6, 0.14), (0.6, 0.07), (0.25, 0.07), (0.05, 0.01), (0.3, 0.25)):
            got = under_a_ball(d, r, *how)
            print(f"  {' '.join(how) or 'usual':8} ball of {r} m, {d} m above: {got:.3f} of what is right")
            assert 0.96 < got < 1.04, "too much or too little light"


def test_lamp_flush_on_a_ceiling():
    def room(z, how=()):
        return light(f"f = box(4,4,0.1,z0=-0.1) | {DULL}\nc = box(4,4,0.1,z0=2.5) | {DULL}\n"
                     f'light("area", at=(0,0,{z}), look=(0,0,0), size=0.6, power=60)\ncamera((1.2,-1.5,1.4),(0,0,0),fov=30)\n', *how)
    for how in ((), ("--better",)):
        flush, below = room(2.5, how), room(2.499, how)
        print(f"  {' '.join(how) or 'usual':8} flush {flush:.4f}, 1 mm lower {below:.4f}")
        assert abs(flush / below - 1) < 0.01, "a lamp flush on a ceiling lights less"


def test_a_cover_still_stops_the_light():
    # A thin sheet right under the ball: no light may get past it.
    dark = light(f"p = box(2,2,0.01,z0=-0.01) | {DULL}\ns = box(1.9,1.9,0.0002,z0=0.3998) | mat(color=(0,0,0))\n"
                 "b = sphere(0.1,segs=48,rings=24,at=(0,0,0.5003)) | mat(color=(0,0,0), emissive=(1,1,1), emission=20)\n"
                 "camera((0.2,0,0.15),(0,0,0),fov=2)\n")
    assert dark < 1e-4, dark


if __name__ == "__main__":
    bad = 0
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            try:
                test()
                print("ok  ", name)
            except AssertionError as e:
                bad += 1
                print("FAIL", name, str(e)[:600])
    sys.exit(bad > 0)
