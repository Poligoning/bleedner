#!/usr/bin/env python3
"""bevel(all) of plates with many holes or bosses: closed, of the volume that can be calculated, and in a time that grows with them;
and a warning where an edge stays sharp.
Run: BLEEDNER=path/to/bleedner python3 tests/model/test_bevel.py"""
import collections, json, os, struct, subprocess, sys, tempfile, time
from pathlib import Path

PROGRAM = os.path.realpath(os.environ.get("BLEEDNER", "bleedner"))
ENV = {k: v for k, v in os.environ.items() if not k.startswith("BLEEDNER")}
ROOM = tempfile.TemporaryDirectory(prefix="bleedner-bevel-")
DIR = Path(ROOM.name)
BOSS = "(cyl({},1,segs={}) | move(0,0,0.5))"
HOLES = {"round": "cyl(0.3,9,segs=64)", "slot": "extrude2d(slot2d(0.8,0.4),-4,4)", "square": "box(0.5,0.5,9)"}


def shape(script):
    """The volume, how many edges do not pair, the seconds, and the warnings."""
    (DIR / "p.pipe").write_text(script)
    start = time.perf_counter()
    r = subprocess.run([PROGRAM, "eval", "--out", "p.glb", "p.pipe"], cwd=DIR, env=ENV, capture_output=True, text=True, timeout=120)
    took = time.perf_counter() - start
    assert r.returncode == 0, r.stdout + r.stderr
    data = (DIR / "p.glb").read_bytes()
    n = struct.unpack("<I", data[12:16])[0]
    doc, body = json.loads(data[20:20 + n]), data[28 + n:]

    def read(i):
        a = doc["accessors"][i]
        v = doc["bufferViews"][a["bufferView"]]
        kind = {5126: "f", 5125: "I", 5123: "H", 5121: "B"}[a["componentType"]] * {"SCALAR": 1, "VEC3": 3}[a["type"]]
        at, step = v.get("byteOffset", 0) + a.get("byteOffset", 0), v.get("byteStride", struct.calcsize(kind))
        return [struct.unpack_from("<" + kind, body, at + k * step) for k in range(a["count"])]

    volume, edges = 0.0, collections.Counter()
    for mesh in doc["meshes"]:
        for p in mesh["primitives"]:
            points, ids = read(p["attributes"]["POSITION"]), [i for i, in read(p["indices"])]
            for k in range(0, len(ids), 3):
                a, b, c = (points[i] for i in ids[k:k + 3])
                volume += (a[0] * (b[1] * c[2] - b[2] * c[1]) + a[1] * (b[2] * c[0] - b[0] * c[2]) + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6
                edges.update(((a, b), (b, c), (c, a)))
    return volume, sum(k != edges[b, a] for (a, b), k in list(edges.items())), took, [w for w in (r.stdout + r.stderr).splitlines() if w.startswith("warning")]


def plate(nx, ny, hole, turn="", op="cut"):
    at = [(2 * i - nx + 1, 2 * j - ny + 1, 0) for i in range(nx) for j in range(ny)]
    cut = f" | {op}({hole}, at={at})" if hole else ""
    return shape(f"p = box({2 * nx + 1},{2 * ny + 1},1){cut}{turn} | bevel(all,0.03,segs=2)")


failed = 0
for name, hole in HOLES.items():
    # What one hole takes away: all of them are alike.
    one = plate(1, 1, "")[0] - plate(1, 1, hole)[0]
    for nx, ny, turn in ((3, 3, ""), (4, 4, ""), (6, 6, ""), (5, 6, " | rotate(20,35,10)"), (10, 10, "")):
        volume, unpaired, took, _ = plate(nx, ny, hole, turn)
        off = volume - (plate(nx, ny, "")[0] - nx * ny * one)
        good = abs(off) < 5e-5 and unpaired == 0 and took < 20
        failed += not good
        print(f"{'ok  ' if good else 'FAIL'} {nx * ny:3} {name} holes{' turned' if turn else ''}: volume off by {off:+.1e}, {unpaired} edges unpaired, {took:.2f} s")
for r, segs in ((0.2, 64), (0.3, 32)):
    boss = BOSS.format(r, segs)
    one = plate(1, 1, boss, "", "add")[0] - plate(1, 1, "")[0]
    for nx, ny, turn in ((1, 2, ""), (4, 2, ""), (5, 7, " | rotate(20,35,10)")):
        volume, unpaired, took, said = plate(nx, ny, boss, turn, "add")
        off = volume - (plate(nx, ny, "")[0] + nx * ny * one)
        good = abs(off) < 5e-5 and unpaired == 0 and took < 20 and not said
        failed += not good
        print(f"{'ok  ' if good else 'FAIL'} {nx * ny:3} bosses of {segs}{' turned' if turn else ''}: volume off by {off:+.1e}, {unpaired} edges unpaired, {len(said)} warnings, {took:.2f} s")
# A hole just inside an edge: with the edge cut it would lie open.
said = shape("p = box(4,4,4) | cut(cyl(0.1,9,segs=16) | rotate(90,0,0) | move(1.85,0,1.85)) | bevel(all,0.4)")[3]
good = len(said) == 1 and "line 1: bevel: the edge at (2, 0, 2) stays sharp" in said[0]
failed += not good
print(f"{'ok  ' if good else 'FAIL'} an edge that cannot be cut: {said}")
# Degenerate extrude2d outlines (0 or 1 point) must not emit empty faces that trap downstream ops.
for outline in ("[]", "[(0,0)]"):
    for op in ("bevel(all,0.1)", "subsurf(1)", "shell(0.1)", "offset(0.1)", "inset(all,0.1)", 'deform("bend",angle=45)'):
        r = subprocess.run([PROGRAM, "eval", "--full", "-"], input=f"a = extrude2d({outline}, 1) | {op}\n", text=True, capture_output=True)
        good = r.returncode in (0, 1) and "blood trap" not in (r.stdout + r.stderr)
        failed += not good
        print(f"{'ok  ' if good else 'FAIL'} extrude2d({outline},1) | {op}: rc={r.returncode}")
sys.exit(failed != 0)
