#!/usr/bin/env python3
"""splats(): Gaussian splats from a PLY file, alone and among parts. All of them are made up here.
Run: BLEEDNER=path/to/bleedner python3 tests/render/test_splats.py"""
import math, os, random, struct, subprocess, sys, tempfile, time, zlib
from pathlib import Path

PROGRAM = os.path.realpath(os.environ.get("BLEEDNER", "bleedner"))
ENV = {k: v for k, v in os.environ.items() if not k.startswith("BLEEDNER")}
ROOM = tempfile.TemporaryDirectory(prefix="bleedner-splats-")
DIR = Path(ROOM.name)
W, H = 120, 80
C0 = 0.28209479177387814
FRONT = "camera((0,-4,0),(0,0,0),fov=40,aperture=0)\n"
PLAIN = "render(ground=false, tonemap=none, exposure=0, bloom=0%s)\n"


def splat(at, color, size=0.1, cover=0.999, turn=(1, 0, 0, 0), rest=()):
    """The numbers of one as its file has them. `size` is one number or one for each axis, `rest` the higher harmonics."""
    size = size if isinstance(size, tuple) else (size,) * 3
    return (*at, 0, 0, 0, *((c - 0.5) / C0 for c in color), *rest, math.log(cover / (1 - cover)), *(math.log(s) for s in size), *turn)


def ply(name, splats, kind="binary_little_endian", leave=""):
    rest = len(splats[0]) - 17
    names = "x y z nx ny nz f_dc_0 f_dc_1 f_dc_2".split() + [f"f_rest_{i}" for i in range(rest)] + "opacity scale_0 scale_1 scale_2 rot_0 rot_1 rot_2 rot_3".split()
    head = f"ply\nformat {kind} 1.0\ncomment made up\nelement vertex {len(splats)}\n" + "".join(f"property float {n}\n" for n in names if n != leave) + "end_header\n"
    keep = [i for i, n in enumerate(names) if n != leave]
    rows = [[struct.unpack("<f", struct.pack("<f", s[i]))[0] for i in keep] for s in splats]
    if kind == "ascii":
        body = "".join(" ".join(map(repr, r)) + "\n" for r in rows).encode()
    else:
        body = b"".join(struct.pack("<>"[kind == "binary_big_endian"] + f"{len(r)}f", *r) for r in rows)
    (DIR / name).write_bytes(head.encode() + body)


def run(name, script, *how):
    pipe, png = DIR / f"{name}.pipe", DIR / f"{name}.png"
    pipe.write_text(script)
    png.unlink(missing_ok=True)
    return subprocess.run([PROGRAM, "render", *how, "--size", f"{W}x{H}", "--out", png, pipe], cwd=DIR, env=ENV, capture_output=True, text=True, timeout=120)


def picture(name, script, *how):
    r = run(name, script, *how)
    assert r.returncode == 0, r.stdout + r.stderr
    return (DIR / f"{name}.png").read_bytes()


def pixels(png):
    """Rows of pixels, each a tuple of 3 or 4 numbers."""
    at, data = 8, b""
    while at < len(png):
        n, kind = struct.unpack(">I4s", png[at:at + 8])
        if kind == b"IHDR":
            w, h, bits, colours = struct.unpack(">IIBB", png[at + 8:at + 18])
            assert bits == 8 and colours in (2, 6)
        if kind == b"IDAT":
            data += png[at + 8:at + 8 + n]
        at += n + 12
    m = 3 if colours == 2 else 4
    raw, out, row = zlib.decompress(data), [], [0] * (w * m)
    for y in range(h):
        k, line, new = raw[y * (w * m + 1)], raw[y * (w * m + 1) + 1:(y + 1) * (w * m + 1)], []
        for i, v in enumerate(line):
            a, b, c = new[i - m] if i >= m else 0, row[i], row[i - m] if i >= m else 0
            p = a + b - c
            near = min((abs(p - a), 0, a), (abs(p - b), 1, b), (abs(p - c), 2, c))[2]
            new.append((v + (0, a, b, (a + b) // 2, near)[k]) & 255)
        out.append([tuple(new[i:i + m]) for i in range(0, w * m, m)])
        row = new
    return out


def most_apart(a, b):
    return max(abs(x - y) for r, s in zip(pixels(a), pixels(b)) for p, q in zip(r, s) for x, y in zip(p, q))


def near(p, color, by=6):
    return all(abs(x - 255 * c) <= by for x, c in zip(p, color))


def cloud(n, rest=0, seed=1):
    r = random.Random(seed)
    return [splat([r.gauss(0, 0.6) for _ in range(3)], [r.random() for _ in range(3)], tuple(math.exp(r.uniform(-5, -2)) for _ in range(3)),
                  r.uniform(0.1, 0.95), [r.gauss(0, 1) for _ in range(4)], [r.gauss(0, 0.15) for _ in range(rest)]) for _ in range(n)]


def test_place_and_colour():
    ply("one.ply", [splat((0.5, 0, 0.4), (0.9, 0.5, 0.2), 0.12)])
    for how in ((), ("--fast",)):
        p = pixels(picture("one", 'splats("one.ply")\n' + FRONT + PLAIN % "", *how))
        k = H / 2 / (4 * math.tan(math.radians(20)))
        x, y = int(W / 2 + 0.5 * k), int(H / 2 - 0.4 * k)
        assert near(p[y][x], (0.9, 0.5, 0.2)), (how, p[y][x])
        assert p[H - 5][5] == (0, 0, 0), "what nothing covers is not black"
        # One spread away from the middle it covers exp(-1/2) of what it does there.
        one = p[y][x + round(0.12 * k)][0] / 255 / 0.9
        assert 0.5 < one < 0.72, one


def test_among_parts():
    ply("mid.ply", [splat((0, 0, 0), (1, 0, 0), 0.35, 0.6)])
    script = '%ssplats("mid.ply")\nlight("point", at=(0,-4,1), power=400)\n' + FRONT + PLAIN % ""
    middle = lambda part, *how: pixels(picture("among", script % part, *how))[H // 2][W // 2]
    for how in ((), ("--fast",)):
        alone = middle("", *how)
        front, behind = (middle(f"a = box(0.5,0.1,0.5,at=(0,{y},0)) | mat(color=(0.8,0.8,0.8))\n", *how) for y in (-1, 1))
        assert near(alone, (0.6, 0, 0)), alone
        assert min(front) > 60 and max(front) - min(front) < 25, ("a part in front does not hide it", front)
        assert near((behind[0] - behind[1],), (0.6,)) and behind[1] > 20, ("a part behind it does not show through", behind)


def test_kinds_of_files():
    some = cloud(300, 45)
    shots = set()
    for kind in ("ascii", "binary_little_endian", "binary_big_endian"):
        ply("same.ply", some, kind)
        shots.add(picture("kind", 'splats("same.ply")\n' + FRONT))
    assert len(shots) == 1, "one cloud in three kinds of files gives other pictures"


def test_threads():
    ply("many.ply", cloud(20000, 9))
    script = 'splats("many.ply")\na = sphere(0.5)\n' + FRONT + "render(spp=4, threads=%d)\n"
    assert len({picture("t", script % n) for n in (1, 3, 16)}) == 1, "threads change the picture"


def test_turned():
    """Splats and camera turned together look the same, also in their harmonics."""
    for rest in (9, 24, 45):
        ply("turn.ply", cloud(400, rest, rest))
        a = picture("still", 'splats("turn.ply")\n' + FRONT)
        b = picture("turned", 'splats("turn.ply", rot=(0,0,90), at=(1,2,3))\ncamera((5,2,3),(1,2,3),fov=40,aperture=0)\n')
        c = picture("large", 'splats("turn.ply", scale=3)\ncamera((0,-12,0),(0,0,0),fov=40,aperture=0)\n')
        assert most_apart(a, b) <= 1 and most_apart(a, c) <= 1, (rest, most_apart(a, b), most_apart(a, c))
        d = picture("side", 'splats("turn.ply")\ncamera((4,0,0),(0,0,0),fov=40,aperture=0)\n')
        assert most_apart(a, d) > 20
    ply("up.ply", [splat((0, 0.8, 0), (1, 1, 1))])
    p = pixels(picture("up", 'splats("up.ply", yup=true)\n' + FRONT))
    assert p[int(H / 2 - 0.8 * H / 2 / (4 * math.tan(math.radians(20))))][W // 2][0] > 200, "yup does not turn it up"


def test_harmonics():
    """The first three: red to +x, green to +y, blue to +z, each of them seen from both sides."""
    k = 0.3 / 0.4886025119029199
    rest = [0, 0, -k] + [-k, 0, 0] + [0, k, 0]
    ply("sides.ply", [splat((0, 0, 0), (0.5, 0.5, 0.5), 0.3, rest=rest)])
    for axis in range(3):
        for side in (-1, 1):
            eye = [0, 0, 0]
            eye[axis] = 4 * side
            p = pixels(picture("sides", f'splats("sides.ply")\ncamera({tuple(eye)},(0,0,0),fov=40,aperture=0)\n'))[H // 2][W // 2]
            # What a colour goes by is the way one looks, which is away from the eye.
            assert near(p, [0.5 - 0.3 * side * (i == axis) for i in range(3)], 8), (axis, side, p)


def test_beside_the_camera():
    """One that is hardly in front and far to the side does not come out as wide as the picture."""
    ply("beside.ply", [splat((9, -3.95, 0), (1, 1, 1), 0.3), splat((-9, -3.93, 2), (1, 1, 1), (0.01, 0.5, 0.2))])
    p = pixels(picture("beside", 'splats("beside.ply")\n' + FRONT))
    assert max(max(q) for r in p for q in r) == 0, "it is smeared over the picture"


def test_parts_stay():
    """Splats out of sight leave the parts as they are without any, drawn and traced, in films and with fur."""
    ply("gone.ply", [splat((0, -9, 0), (1, 1, 1))])
    parts = 'a = box(0.5, at=(t-0.5,0,0)) | mat("clay")\nb = sphere(0.4, at=(0.6,0,0)) | mat("fur")\nc = box(1,1,0.1,at=(0,0,-0.5))\n' + FRONT
    for more in ("", ", frames=2, fps=1"):
        for how in ((), ("--fast",)):
            shots = []
            for s in ("", 'splats("gone.ply")\n'):
                for old in DIR.glob("stay*.png"):
                    old.unlink()
                r = run("stay", s + parts + PLAIN % (", transparent=true, spp=8" + more), *how)
                assert r.returncode == 0, r.stdout + r.stderr
                shots.append([p.read_bytes() for p in sorted(DIR.glob("stay*.png"))])
            assert len(shots[0]) == (2 if more else 1) and len(shots[1]) == len(shots[0])
            assert max(map(most_apart, *shots)) <= 1, (more, how)


def test_edges_of_parts():
    """In front of a wall of splats a part has the edge that it has in front of any other backdrop, also out of focus."""
    ply("wall.ply", [splat((x * 0.12, 1.5, z * 0.12), (0.5, 0.5, 0.5), 0.12) for x in range(-25, 26) for z in range(-18, 19)])
    for part, lens in (("a = sphere(0.7) | mat(color=(0.9,0.2,0.1))\n", "0"), ("a = sphere(0.5, at=(0,-1.5,0)) | mat(color=(0.9,0.2,0.1))\n", "0.3, focus=5")):
        view = f"camera((0,-4,0),(0,0,0),fov=40,aperture={lens})\n"
        for how in ((), ("--fast",)):
            both, wall = (pixels(picture("edge", p + 'splats("wall.ply")\n' + view + PLAIN % ", spp=64", *how)) for p in (part, ""))
            alone = pixels(picture("edge", part + view + PLAIN % ", spp=64, transparent=true", *how))
            off = [max(abs(p[k] - (m[k] * m[3] + g[k] * (255 - m[3])) / 255) for k in range(3))
                   for r, s, t in zip(both, alone, wall) for p, m, g in zip(r, s, t) if 0 < m[3] < 255]
            assert len(off) > 50 and max(off) < 12, (lens, how, len(off), max(off))


def test_orthographic():
    """All is seen along one direction there, so a splat has the same colour wherever it is."""
    k = 0.4 / 0.4886025119029199
    ply("flat.ply", [splat((x, 0, 0), (0.5, 0.5, 0.5), 0.1, rest=[0, 0, -k] * 3) for x in (-1, -1, 0, 1, 1)])
    row = pixels(picture("flat", 'splats("flat.ply")\ncamera((0,-2,0),(0,0,0),ortho=true,aperture=0)\n'))[H // 2]
    lit = [p[0] for p in row if p[0] > 100]
    assert lit and max(row[W // 2]) <= 129 and max(lit) <= 129, (max(lit), row[W // 2])


def test_many_on_top():
    """Large splats on top of each other, far more than can be seen, take little longer than out of sight, and look the same as
    the first of them alone."""
    few = [splat((0, 0.001 * i, 0), (0.2, 0.6, 0.9), 50, 0.9) for i in range(12)]
    ply("few.ply", few)
    ply("heap.ply", few + [splat((0, 1, 0), (1, 0, 0), 50, 0.9)] * 200000)
    a = picture("few", 'splats("few.ply")\n' + FRONT)
    took = []
    for look in (FRONT, "camera((0,4,0),(0,8,0),fov=40,aperture=0)\n"):
        start = time.perf_counter()
        b = picture("heap", 'splats("heap.ply")\n' + look)
        took.append(time.perf_counter() - start)
        assert took[1:] or most_apart(a, b) <= 1, most_apart(a, b)
    assert took[0] < 3 * took[1] + 1, took


def test_said():
    ply("said.ply", cloud(20))
    (DIR / "said.pipe").write_text('a = box(1)\nsplats("said.ply")\n')
    r = subprocess.run([PROGRAM, "eval", "--out", DIR / "said.glb", DIR / "said.pipe"], cwd=DIR, env=ENV, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and "splats() shows in pictures only" in r.stdout + r.stderr, r.stdout + r.stderr


def test_open():
    ply("open.ply", [splat((0, 0, 0), (0.2, 0.8, 0.4), 0.2, 0.9)])
    for part in ("", "a = box(0.3, at=(0.9,0,0))\n"):
        p = pixels(picture("open", part + 'splats("open.ply")\n' + FRONT + PLAIN % ", transparent=true"))
        assert p[3][3][3] == 0 and abs(p[H // 2][W // 2][3] - 0.9 * 255) < 8, (p[3][3], p[H // 2][W // 2])
        # Its colour is the same all over, however little it covers.
        thin = [q for r in p for q in r[:W // 2] if 40 < q[3] < 120]
        assert thin and all(near(q, (0.2, 0.8, 0.4), 12) for q in thin), thin[:3]


def test_films():
    ply("move.ply", [splat((0, 0, 0), (1, 1, 1), 0.15)])
    film = 'a = box(0.3, at=(0,0,-0.8))\nsplats("move.ply", at=(%s,0,0))\n' + FRONT + "render(spp=4%s)\n"
    for how in ((), ("--fast",)):
        (DIR / "f.pipe").write_text(film % ("t", ", frames=3, fps=2"))
        r = subprocess.run([PROGRAM, "render", *how, "--size", f"{W}x{H}", "--out", DIR / "f.png", DIR / "f.pipe"], cwd=DIR, env=ENV, capture_output=True, text=True, timeout=120)
        assert r.returncode == 0, r.stdout + r.stderr
        shots = [(DIR / f"f_{k:04d}.png").read_bytes() for k in range(3)]
        for k, shot in enumerate(shots):
            assert pixels(shot)[H // 2] == pixels(picture("alone", film % (k / 2, ""), *how))[H // 2], f"picture {k} of the film is another one than alone"
        assert len(set(shots)) == 3, "what moves stands still"


def test_wrong_files():
    def says(script, *words):
        r = run("wrong", script, "--fast")
        told = r.stdout + r.stderr
        assert r.returncode == 1 and all(w in told for w in words), (script, r.returncode, told)
    ply("good.ply", cloud(50, 9))
    data = (DIR / "good.ply").read_bytes()
    (DIR / "cut.ply").write_bytes(data[:-7])
    says('splats("cut.ply")\n', "cut.ply", "cut short")
    for cut in range(0, 700, 23):
        (DIR / "cut.ply").write_bytes(data[:cut])
        says('splats("cut.ply")\n', "cut.ply")
    (DIR / "more.ply").write_bytes(data.replace(b"element vertex 50", b"element vertex 4000000000000000000"))
    says('splats("more.ply")\n', "more.ply", "cut short")
    ply("less.ply", cloud(50), leave="rot_2")
    says('splats("less.ply")\n', "less.ply", "not a PLY file of splats")
    ply("rest.ply", cloud(5, 7))
    says('splats("rest.ply")\n', "rest.ply", "not a PLY file of splats")
    says('a = load("good.ply")\n', "use splats()")
    says('load("good.ply", parts=true)\n', "use splats()")
    (DIR / "mesh.ply").write_text("ply\nformat ascii 1.0\nelement vertex 3\nproperty float x\nproperty float y\nproperty float z\nelement face 1\nproperty list uchar int vertex_indices\nend_header\n0 0 0\n1 0 0\n0 1 0\n3 0 1 2\n")
    says('splats("mesh.ply")\n', "use load()")
    says("splats()\n", "splats: missing path")
    says('splats("good.ply", scale=0)\n', "scale=")
    # Splats with numbers that are too large to draw are left out.
    bad = [splat((0, 0, 0), (1, 1, 1))]
    for i in range(17):
        for x in (3e38, -3e38):
            one = list(splat((0.1, 0, 0), (1, 1, 1)))
            one[i] = x
            bad.append(one)
    ply("odd.ply", bad)
    picture("odd", 'splats("odd.ply")\n' + FRONT, "--fast")


if __name__ == "__main__":
    bad = 0
    for name, test in list(globals().items()):
        if name.startswith("test_") and (len(sys.argv) < 2 or name in sys.argv[1:]):
            try:
                test()
                print("ok  ", name)
            except AssertionError as e:
                bad += 1
                print("FAIL", name, str(e)[:600])
    sys.exit(bad > 0)
