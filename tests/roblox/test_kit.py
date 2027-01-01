#!/usr/bin/env python3
"""Building pieces and collision boxes. Run: BLEEDNER=path/to/bleedner python3 tests/roblox/test_kit.py"""
import os, random, re, struct, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

BLEEDNER = os.environ.get("BLEEDNER", "bleedner")
os.environ.setdefault('BLEEDNER_CACHE', 'off')  # Else the tests fill the folder of who runs them; test_cache.py is for that.
HERE = os.path.dirname(os.path.abspath(__file__))
EXAMPLES = os.path.join(HERE, "..", "..", "examples", "roblox")
UNIT = 'units("stud")\n'


def bleedner(src, *args):
    r = subprocess.run([BLEEDNER, "eval", *args, "-"], input=src, capture_output=True, text=True, timeout=60)
    return r.returncode, r.stdout + r.stderr


def triangles(src):
    """The last part of the script, as triangles."""
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "x.stl")
        code, out = bleedner(src, "--out", f)
        assert code == 0, out
        data = open(f, "rb").read()
    n = struct.unpack_from("<I", data, 80)[0]
    ts = []
    for i in range(n):
        v = struct.unpack_from("<9f", data, 84 + 50 * i + 12)
        ts.append((v[0:3], v[3:6], v[6:9]))
    return ts


def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def inside(ts, p):
    d, n = (0.0123, 0.0071, 1.0), 0
    for a, b, c in ts:
        e, f = sub(b, a), sub(c, a)
        h = cross(d, f)
        det = dot(e, h)
        if abs(det) < 1e-12:
            continue
        s = sub(p, a)
        u = dot(s, h) / det
        q = cross(s, e)
        v = dot(d, q) / det
        if u >= 0 and v >= 0 and u + v <= 1 and dot(f, q) / det > 0:
            n += 1 if det < 0 else -1
    return n != 0


def in_boxes(boxes, p):
    return any(inside(b, p) for b in boxes)


def cover(part, most=16, more="", points=2500):
    """How many boxes, the share of the part they cover, and the open space they block, as a share of the part."""
    solid = triangles(UNIT + f"p = {part}\n")
    c = triangles(UNIT + f"_p = {part}\nc = collision(_p, {most}{more})\n")
    boxes = [c[i:i + 12] for i in range(0, len(c), 12)]
    ps = [v for t in solid + c for v in t]
    lo = [min(p[k] for p in ps) for k in range(3)]
    hi = [max(p[k] for p in ps) for k in range(3)]
    r = random.Random(1)
    a = both = extra = 0
    for _ in range(points):
        p = tuple(lo[k] + (hi[k] - lo[k]) * r.random() for k in range(3))
        s, b = inside(solid, p), in_boxes(boxes, p)
        a += s
        both += s and b
        extra += b and not s
    return boxes, both / a, extra / a


def test_exact():
    for part, n in [("box(4, 4, 4)", 1), ("box(4, 2, 6, rot=(20, 30, 40))", 1), ("wall()", 1), ("wall(door=0)", 3),
                    ("wall(20, door=0, window=[-6.5, 6.5])", 9), ("wall(10, door=0, rot=(0, 0, 30))", 3),
                    ("slab(20, 20, hole=(5, 0, 5, 15))", 4), ("stairs()", 11), ("door_frame()", 3), ("pillar()", 3), ("fence(20)", 6)]:
        boxes, covered, blocked = cover(part)
        assert len(boxes) == n and covered > 0.999 and blocked < 0.001, (part, len(boxes), covered, blocked)


def test_openings_stay_free():
    table = "box(6, 4, 0.3, z0=3) | add(cyl(0.2, 3, z0=0), at=[(x, y, 0) for x in (-2.6, 2.6) for y in (-1.6, 1.6)])"
    for most in (4, 8, 16):
        for part, lo, hi in [("wall(20, door=0, window=[-6.5, 6.5])", (-2.95, -0.5, 0), (2.95, 0.5, 7.95)),
                             ("wall(20, door=0, window=[-6.5, 6.5])", (4.55, -0.5, 3.05), (8.45, 0.5, 6.95)),
                             ("door_frame()", (-2.45, -0.7, 0), (2.45, 0.7, 7.45)),
                             (table, (-2.2, -1.9, 0), (2.2, 1.9, 2.95)),
                             ("slab(20, 20, hole=(5, 0, 5, 15))", (2.55, -7.45, -1), (7.45, 7.45, 0)),
                             ("box(10, 1, 10, z0=0) | cut(box(4, 3, 10, z0=-5)) | cut(cyl(2, 3, axis=y, at=(0, 0, 5)))", (-1.6, -0.5, 0), (1.6, 0.5, 5))]:
            c = triangles(UNIT + f"_p = {part}\nc = collision(_p, {most})\n")
            boxes = [c[i:i + 12] for i in range(0, len(c), 12)]
            assert len(boxes) <= most, (part, most)
            r = random.Random(2)
            for _ in range(200):
                p = tuple(lo[k] + (hi[k] - lo[k]) * r.random() for k in range(3))
                assert not in_boxes(boxes, p), (part, most, p)


def test_slopes():
    # The top of a ramp, and of a stair as a ramp, is one smooth slope without a step.
    c = triangles(UNIT + "_p = ramp()\nc = collision(_p)\n")
    s = triangles(UNIT + "_p = stairs()\nc = collision(_p, 16, ramps=true)\n")
    few = triangles(UNIT + "_p = stairs()\nc = collision(_p, 6)\n")
    for ts, y0, y1, h in [(c, -11, 11, 11), (s, -7.5, 7.5 - 15 / 11, 11), (few, -7.5, 7.5 - 15 / 11, 11)]:
        boxes = [ts[i:i + 12] for i in range(0, len(ts), 12)]
        for i in range(1, 40):
            t = i / 40
            y, z = y0 + (y1 - y0) * t, h * t
            assert in_boxes(boxes, (0.01, y, z - 0.03)), (y, z)
            assert not in_boxes(boxes, (0.01, y, z + 0.1)), (y, z)


def test_metres():
    # The same wall in metres and in studs gets the same boxes.
    a = triangles(UNIT + "_p = wall(20, door=0, window=[-6.5, 6.5])\nc = collision(_p, 16)\n")
    k = 0.28
    b = triangles(f"_p = wall(20, door=0, window=[-6.5, 6.5]) | scale({k})\nc = collision(_p, 16)\n")
    assert len(a) == len(b), (len(a), len(b))


def volume(src):
    code, out = bleedner(UNIT + src)
    assert code == 0, out
    m = re.search(r"- p: .*?WT=ok.*? vol=([\d.]+)", out)
    assert m, out
    return float(m.group(1))


def test_pieces_are_closed_and_fit():
    for piece in ["wall()", "wall(20, door=0, window=[-6.5, 6.5], miter=both)", "wall(miter=left)", "slab(20, 20, hole=[(5, 0, 5, 15), (-5, 0, 2, 2)])",
                  "stairs()", "stairs(solid=false)", "stairs(4, 3, 4, 0.5)", "ramp()", "roof()", "roof(over=0)", "roof(30, 16, 9, gable=false)",
                  "pillar()", "pillar(round=true)", "pillar(base=0)", "fence()", "fence(12, 5, 3, end=true)", "door_frame()", "window()",
                  "window(8, 3, bars=0)", "pane()", "wall() | cut(box(2, 3, 2, z0=2)) | bevel(vertical, 0.1) | mat(\"brick\")"]:
        assert volume(f"p = {piece}\n") > 0, piece
    # Four mitred walls fill the ring round a room once: nothing missing, nothing twice.
    ring = "p = " + " + ".join(f"wall({w}, miter=both, rot=(0, 0, {r}), at={at})" for w, r, at in
                               [(20, 0, (0, -7.5, 0)), (16, 90, (9.5, 0, 0)), (20, 180, (0, 7.5, 0)), (16, 270, (-9.5, 0, 0))])
    assert abs(volume(ring + "\n") - (20 * 16 - 18 * 14) * 10) < 0.5
    # The same for a flight in the hole of the floor above, and for two fences in a row.
    a = volume("p = stairs() + slab(20, 20, hole=(0, 0, 5, 15), at=(0, 0, 11))\n")
    assert abs(a - volume("p = stairs()\n") - (400 - 75)) < 0.5, a
    f = volume("p = fence()\n")
    assert abs(volume("p = fence() + fence(at=(10, 0, 0))\n") - 2 * f) < 0.02
    w = volume("p = wall(window=0)\n") + volume("p = window(t=1)\n")
    assert volume("p = wall(window=0) + window(at=(0, 0, 3))\n") <= w + 0.02


def test_errors():
    for src, want in [("p = wall(0)", "w must be more than 0"), ("p = wall(5, door=0)", "does not fit"), ("p = wall(20, door=0, window=1)", "meet"),
                      ("p = wall(door=\"x\")", "door must be"), ("p = wall(door_size=3, door=0)", "door_size must be"), ("p = wall(dor=0)", "unknown keyword"),
                      ("p = slab(hole=(1, 2))", "hole must be"), ("p = slab(hole=(50, 0, 2, 2))", "beside the slab"), ("p = stairs(step=0)", "step must be"),
                      ("p = roof(4, 1)", "twice the wall"), ("p = window(bars=99)", "bars"), ("p = pane(frame=3)", "no glass"), ("p = collision(3)", "mesh")]:
        code, out = bleedner(UNIT + src + "\n")
        assert code != 0 and want in out, (src, out)


def test_old_names():
    # As variables and as functions of a script the new names mean what the script says.
    names = "wall slab stairs ramp roof pillar fence door_frame window pane collision".split()
    code, out = bleedner("".join(f"{n} = box({i + 1}, 1, 1)\n" for i, n in enumerate(names)))
    assert code == 0 and "parts=11" in out, out
    code, out = bleedner("def wall(a) = box(a, a, a)\np = wall(3)\nq = floor(2.7)\nr = box(q, 1, 1)\n")
    assert code == 0 and "vol=27" in out and "vol=2 " in out, out


def test_warnings():
    # Only where core's option is in: a wall with too many windows is named, a stair that became a slope is not.
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "x.glb")
        code, out = bleedner(UNIT + "p = wall(120, window=[i*6 - 57 for i in range(20)])\n", "--roblox", "--out", f)
        if "unknown option" in out:
            return
        assert code == 0 and "without collision" in out, out
        code, out = bleedner(UNIT + "p = stairs(solid=false)\n", "--roblox", "--out", f)
        assert code == 0 and "without collision" not in out, out


def test_help_and_examples():
    r = subprocess.run([BLEEDNER, "spec", "kit"], capture_output=True, text=True)
    assert r.returncode == 0 and "door_frame(" in r.stdout
    for f in sorted(os.listdir(EXAMPLES)):
        if f.endswith(".pipe"):
            r = subprocess.run([BLEEDNER, "eval", "--strict", os.path.join(EXAMPLES, f)], capture_output=True, text=True)
            assert r.returncode == 0 and "WT=NO" not in r.stdout and "warn" not in r.stdout.lower(), (f, r.stdout + r.stderr)


if __name__ == "__main__":
    tests = [(k, v) for k, v in list(globals().items()) if k.startswith("test_") and k in (sys.argv[1:] or [k])]
    bad = 0
    with ThreadPoolExecutor(6) as ex:
        for (k, _), f in [((k, v), ex.submit(v)) for k, v in tests]:
            try:
                f.result()
                print("ok  ", k)
            except AssertionError as e:
                bad += 1
                print("FAIL", k, str(e)[:600])
    sys.exit(bad > 0)
