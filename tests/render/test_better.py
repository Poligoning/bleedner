#!/usr/bin/env python3
"""--better: off by default, the same bytes each time and for any number of threads, and less noise in a room.
Run: BLEEDNER=path/to/bleedner python3 tests/render/test_better.py"""
import math, os, struct, subprocess, sys, tempfile, zlib
from pathlib import Path

BLEEDNER = os.path.realpath(os.environ.get("BLEEDNER", "bleedner"))
ENV = {k: v for k, v in os.environ.items() if not k.startswith("BLEEDNER")}
ROOM = tempfile.TemporaryDirectory(prefix="bleedner-better-")
DIR = Path(ROOM.name)
# A room with one window, under a sky that is dim but for a small sun, and as much light from below the horizon.
SCENE = """
walls = box(4,5,3, z0=0) | cut(box(3.8,4.8,2.8, z0=0.1)) | cut(box(0.6,1.4,1.2, at=(-2,0.4,1.6))) | mat(color=(0.8,0.78,0.72), roughness=0.9)
table = box(1,0.8,0.7, at=(0.3,0.9,0.45)) | mat("ceramic")
world(hdri="sky.hdr")
camera((1.4,-2,1.5), (-0.4,0.9,0.9), fov=70)
render(size=(96,64), spp=64, bounces=5, ground=false, tonemap="none", exposure=0, denoise=false%s)
"""
W, H = 64, 32


def sky():
    out = bytearray(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y %d +X %d\n" % (H, W))
    for y in range(H):
        for x in range(W):
            out += bytes((200, 210, 230, 139) if (x, y) == (34, 11) else (120, 140, 180, 129))
    (DIR / "sky.hdr").write_bytes(out)


def bleedner(more="", *args, name="a"):
    pipe, png = DIR / f"{name}.pipe", DIR / f"{name}.png"
    pipe.write_text(SCENE % more)
    png.unlink(missing_ok=True)
    r = subprocess.run([BLEEDNER, "render", *args, "--out", png, pipe], cwd=DIR, env=ENV, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    return png.read_bytes(), r.stdout + r.stderr


def pixels(png):
    """The numbers of an RGB picture of 8 bits."""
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
        k, line = raw[y * (w * 3 + 1)], raw[y * (w * 3 + 1) + 1:(y + 1) * (w * 3 + 1)]
        new = []
        for i, v in enumerate(line):
            a, b, c = new[i - 3] if i > 2 else 0, row[i], row[i - 3] if i > 2 else 0
            p = a + b - c
            near = min((abs(p - a), 0, a), (abs(p - b), 1, b), (abs(p - c), 2, c))[2]
            new.append((v + (0, a, b, (a + b) // 2, near)[k]) & 255)
        out += new
        row = new
    return out


def noise(*args):
    """How far apart pictures with different seeds are, of 255, and how bright they are."""
    p = [pixels(bleedner(f", seed={s}", *args)[0]) for s in range(1, 5)]
    n, sq, sum_ = len(p), 0.0, 0.0
    for v in zip(*p):
        m = sum(v) / n
        sq += sum((x - m) ** 2 for x in v) / (n - 1)
        sum_ += m
    return math.sqrt(sq / len(p[0])), sum_ / len(p[0])


def test_off_by_default():
    plain = bleedner()[0]
    assert plain == bleedner(", better=false")[0], "better=false is not what is done without it"
    assert plain != bleedner("", "--better")[0], "--better does nothing"


def test_option_and_script_say_the_same():
    assert bleedner("", "--better")[0] == bleedner(", better=true")[0]


def test_same_bytes():
    for extra in ("", ", clamp=0"):
        a = bleedner(extra, "--better")[0]
        assert a == bleedner(extra, "--better")[0], "two runs differ"
        for n in (1, 3, 16):
            assert a == bleedner(f"{extra}, threads={n}", "--better")[0], f"{n} threads give another picture"


def test_same_bytes_with_the_denoiser():
    text = SCENE.replace("denoise=false", "denoise=true")
    got = []
    for n in (1, 5):
        (DIR / "d.pipe").write_text(text % f", threads={n}")
        r = subprocess.run([BLEEDNER, "render", "--better", "--out", DIR / "d.png", DIR / "d.pipe"], cwd=DIR, env=ENV, capture_output=True, text=True, timeout=120)
        assert r.returncode == 0, r.stdout + r.stderr
        got.append((DIR / "d.png").read_bytes())
    assert got[0] == got[1]


def test_less_noise_in_a_room():
    (a, bright), (b, better) = noise(), noise("--better")
    print(f"  noise {a:.2f} -> {b:.2f} of 255, mean {bright:.2f} -> {better:.2f}")
    assert b < 0.85 * a, "not much less noise"
    assert abs(better - bright) < 0.05 * bright, "another brightness"


def test_snow():
    """What falls keeps the usual sampling: all its flakes must not get the same numbers."""
    text = 'b = box(1) | mat("clay")\nsnow(1)\nrender(size=(96,64), spp=32, tonemap="none", exposure=0, denoise=false%s)\n'
    mean = {}
    for how in ("", "--better"):
        got = []
        for n in (1, 4):
            (DIR / "s.pipe").write_text(text % f", threads={n}")
            r = subprocess.run([BLEEDNER, "render", *how.split(), "--out", DIR / "s.png", DIR / "s.pipe"], cwd=DIR, env=ENV, capture_output=True, text=True, timeout=120)
            assert r.returncode == 0, r.stdout + r.stderr
            got.append((DIR / "s.png").read_bytes())
        assert got[0] == got[1], "threads change it"
        v = pixels(got[0])
        mean[how] = sum(v) / len(v)
    assert abs(mean["--better"] - mean[""]) < 0.01 * mean[""], mean


def test_says_where_it_does_nothing():
    said = bleedner("", "--better", "--fast")[1]
    assert "--better changes nothing with --fast" in said, said
    assert "--better" not in bleedner("", "--fast")[1]


if __name__ == "__main__":
    sky()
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
