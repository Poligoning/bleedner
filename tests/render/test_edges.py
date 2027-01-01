#!/usr/bin/env python3
"""Edges that shade as if rounded: how a face is cut into triangles must not show, and other things stay as they were.
Run: BLEEDNER=path/to/bleedner python3 tests/render/test_edges.py"""
import math, os, struct, subprocess, sys, tempfile, zlib
from pathlib import Path

PROGRAM = os.path.realpath(os.environ.get("BLEEDNER", "bleedner"))
ENV = {k: v for k, v in os.environ.items() if not k.startswith("BLEEDNER")}
ROOM = tempfile.TemporaryDirectory(prefix="bleedner-edges-")
DIR = Path(ROOM.name)
LOOK = 'mat(color=(0.5,0.55,0.62), roughness=0.25, metallic=1, round=%s)'


def stl(name, quads, turn):
    """Four-sided pieces as triangles, cut along one diagonal, along the other, or by turns."""
    out = []
    for i, (a, b, c, d) in enumerate(quads):
        if turn == 1 or turn == 2 and i % 2:
            a, b, c, d = b, c, d, a
        out += [(a, b, c), (a, c, d)]
    (DIR / name).write_bytes(bytes(80) + struct.pack("<I", len(out)) + b"".join(struct.pack("<12fH", 0, 0, 0, *a, *b, *c, 0) for a, b, c in out))


def box(x, y, z):
    p = [(x * (i & 1), y * (i >> 1 & 1), z * (i >> 2)) for i in range(8)]
    return [[p[i] for i in q] for q in ((0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5))]


def spun(profile, n):
    """A closed profile of (r, z) turned round the axis."""
    at = lambda k, i: (profile[k][0] * math.cos(2 * math.pi * (i % n) / n), profile[k][0] * math.sin(2 * math.pi * (i % n) / n), profile[k][1])
    m = len(profile)
    return [[at(k, i), at(k, i + 1), at((k + 1) % m, i + 1), at((k + 1) % m, i)] for k in range(m) for i in range(n)]


def picture(name, script, *how, size="480x320"):
    pipe, png = DIR / f"{name}.pipe", DIR / f"{name}.png"
    pipe.write_text(script)
    png.unlink(missing_ok=True)
    r = subprocess.run([PROGRAM, "render", *how, "--size", size, "--out", png, pipe], cwd=DIR, env=ENV, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    return png.read_bytes()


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


def apart(a, b):
    """How many numbers of two pictures are more than 8 of 255 apart, in a thousand."""
    a, b = pixels(a), pixels(b)
    return 1000 * sum(abs(x - y) > 8 for x, y in zip(a, b)) / len(a)


def cuts(name, quads, look, camera):
    """How far apart the pictures of one shape cut in three ways are, and how far that is from one without rounding."""
    p = []
    for turn in range(3):
        stl(f"{name}{turn}.stl", quads, turn)
        p.append(picture(f"{name}{turn}", f's = load("{name}{turn}.stl") | {look}\n{camera}\n', "--fast"))
    sharp = picture(name, f's = load("{name}0.stl") | {LOOK % 0}\n{camera}\n', "--fast")
    return max(apart(p[0], p[1]), apart(p[0], p[2])), apart(p[0], sharp)


def same_however_cut(name, quads, radius, camera):
    differ, bent = cuts(name, quads, LOOK % radius, camera)
    print(f"  {name}: {differ:.2f} of 1000 numbers differ between the cuts, {bent:.1f} from sharp edges")
    assert bent > 10, "the edges are not rounded, so this shows nothing"
    assert differ < bent / 50, "the triangles show"


def test_box():
    same_however_cut("box", box(1, 1, 0.6), 0.08, "camera((2.0,-1.6,1.9),(0.5,0.5,0.35),fov=28)")


def test_strip_narrower_than_the_rounding():
    same_however_cut("strip", box(1, 0.06, 0.05), 0.2, "camera((0.75,-0.35,0.35),(0.5,0.03,0.03),fov=36)")


def test_rim_of_a_saucer():
    rim = [(0.30, 0.0), (0.65, 0.08), (0.70, 0.12), (0.68, 0.13), (0.62, 0.10), (0.30, 0.05)]
    same_however_cut("saucer", spun(rim, 96), 0.03, "camera((0.2,-1.6,0.75),(0.12,-0.55,0.08),fov=18)")


def test_corner_that_turns_inwards():
    def ell(z):
        return [(0, 0, z), (1, 0, z), (1, 0.4, z), (0.4, 0.4, z), (0.4, 1, z), (0, 1, z)]
    a, b = ell(0), ell(0.3)
    quads = [[a[i], a[(i + 1) % 6], b[(i + 1) % 6], b[i]] for i in range(6)]
    quads += [[b[0], b[1], b[2], b[3]], [b[0], b[3], b[4], b[5]], [a[3], a[2], a[1], a[0]], [a[5], a[4], a[3], a[0]]]
    same_however_cut("ell", quads, 0.07, "camera((1.7,-1.2,1.9),(0.42,0.38,0.25),fov=24)")


def test_many_edges_at_one_triangle():
    # The middle of the star lies in few triangles, with 80 edges round them.
    n = 80
    p = [((1 if i % 2 else 0.9) * math.cos(2 * math.pi * i / n), (1 if i % 2 else 0.9) * math.sin(2 * math.pi * i / n)) for i in range(n)]
    tris = [(0, i, i + 1) for i in range(1, n - 1)]
    out = [((*p[a], 0.3), (*p[b], 0.3), (*p[c], 0.3)) for a, b, c in tris] + [((*p[c], 0), (*p[b], 0), (*p[a], 0)) for a, b, c in tris]
    for i in range(n):
        a, b = p[i], p[(i + 1) % n]
        out += [((*a, 0), (*b, 0), (*b, 0.3)), ((*a, 0), (*b, 0.3), (*a, 0.3))]
    (DIR / "star.stl").write_bytes(bytes(80) + struct.pack("<I", len(out)) + b"".join(struct.pack("<12fH", 0, 0, 0, *a, *b, *c, 0) for a, b, c in out))
    picture("star", f's = load("star.stl") | {LOOK % 0.4}\n', "--fast")


def test_threads_and_films():
    script = 's = gear(16,module=0.1,h=0.3,bore=0.4) | mat("steel")\nrender(spp=8, threads=%d)\n'
    assert len({picture("g", script % n, size="120x80") for n in (1, 3, 16)}) == 1, "threads change the picture"
    # What stands still is kept from one picture of a film to the next, with its edges.
    film = 's = gear(16,module=0.1,h=0.3,bore=0.4) | mat("steel")\nb = box(0.2, at=(0,0,1+t)) | mat("clay")\nlight("area", at=(2,-2,4), look=(0,0,0), size=1, power=300)\ncamera((1.5,-2.5,2.5),(0,0,0.5),fov=50)\nrender(size=(96,64), exposure=0, tonemap="none"%s)\n'
    (DIR / "f.pipe").write_text(film % ", frames=3, fps=2")
    r = subprocess.run([PROGRAM, "render", "--fast", "--out", DIR / "f.png", DIR / "f.pipe"], cwd=DIR, env=ENV, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    shots = sorted(p for p in DIR.glob("f*.png"))
    assert len(shots) == 3, shots
    alone = picture("alone", (film % "").replace("1+t", "2.0"), "--fast", size="96x64")
    assert apart(shots[-1].read_bytes(), alone) < 1, "a part that stands still changes in a film"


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
