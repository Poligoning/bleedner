#!/usr/bin/env python3
"""strand, strands, branches, tips, blend. Run with BLEEDNER=binary."""
import json, os, struct, subprocess, tempfile, unittest, zlib
from concurrent.futures import ThreadPoolExecutor
BLEEDNER = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"
FORMS = "lock horn blade leaf petal scale feather".split()


def sub(a, b): return a[0] - b[0], a[1] - b[1], a[2] - b[2]
def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def cross(a, b): return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def crossings(tris):
    """Edges that go right through a triangle, by a clear margin."""
    span = [max(p[k] for t in tris for p in t) - min(p[k] for t in tris for p in t) for k in range(3)]
    size = max(span) / 24; cells = {}
    def around(ps): return [(x, y, z) for x in range(*ends(ps, 0)) for y in range(*ends(ps, 1)) for z in range(*ends(ps, 2))]
    def ends(ps, k): return int(min(p[k] for p in ps) // size), int(max(p[k] for p in ps) // size) + 1
    for i, t in enumerate(tris):
        for c in around(t): cells.setdefault(c, []).append(i)
    edges = {(a, b) for t in tris for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])) if a < b}; n = 0
    for p, q in edges:
        for i in {i for c in around((p, q)) for i in cells.get(c, ())}:
            x, y, z = tris[i]
            if p in tris[i] or q in tris[i]: continue
            e, f, d = sub(y, x), sub(z, x), sub(q, p); h = cross(d, f); det = dot(e, h)
            if abs(det) < 1e-12: continue
            s = sub(p, x); u = dot(s, h) / det; g = cross(s, e); v = dot(d, g) / det; w = dot(f, g) / det
            n += min(u, v, 1 - u - v, w, 1 - w) > 1e-4
    return n


class Strands(unittest.TestCase):
    def setUp(s):
        s.tmp = tempfile.TemporaryDirectory(); s.addCleanup(s.tmp.cleanup)

    def run_it(s, script, *args, ok=True):
        r = subprocess.run([BLEEDNER, "eval", *args, "-"], input=script + "\n", cwd=s.tmp.name, capture_output=True, text=True, timeout=60, env={**os.environ, "BLEEDNER_CACHE": "off"})
        s.assertEqual(r.returncode, 0 if ok else 1, script + "\n" + r.stdout[-800:] + r.stderr[-800:]); return r.stdout + r.stderr

    def parts(s, script):
        s.run_it(script, "--scene", "--out", "a.glb")
        with open(os.path.join(s.tmp.name, "a.glb"), "rb") as f: d = f.read()
        n = struct.unpack("<I", d[12:16])[0]; j = json.loads(d[20:20 + n]); out = {}
        for m in j["meshes"]:
            out[m["name"]] = sum(j["accessors"][p["indices"]]["count"] // 3 for p in m["primitives"])
        return out, d

    def shapes(s, script, name="a.glb"):
        s.run_it(script, "--scene", "--out", name)
        with open(os.path.join(s.tmp.name, name), "rb") as f: d = f.read()
        n = struct.unpack("<I", d[12:16])[0]; j = json.loads(d[20:20 + n]); b = d[28 + n:]
        def read(i):
            c = j["accessors"][i]; v = j["bufferViews"][c["bufferView"]]; w = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}[c["type"]]
            x = struct.unpack_from("<%d%s" % (c["count"] * w, {5123: "H", 5125: "I", 5126: "f"}[c["componentType"]]), b, v.get("byteOffset", 0) + c.get("byteOffset", 0))
            return x if w == 1 else [x[k:k + w] for k in range(0, len(x), w)]
        out = {}
        for m in j["meshes"]:
            p = m["primitives"][0]; i = read(p["indices"]); at = read(p["attributes"]["POSITION"]); uv = read(p["attributes"]["TEXCOORD_0"]) if "TEXCOORD_0" in p["attributes"] else None
            out[m["name"]] = [tuple((at[v], uv and uv[v]) for v in i[k:k + 3]) for k in range(0, len(i), 3)]
        return out

    def test_branches_never_cross(s):
        grid = [f"10, seed={k}{more}" for k in range(3) for more in ("", ", roots=6", ", spread=15, roots=9", ", segs=4, bend=1", ", split=2, levels=5", ", spread=80", ", split=6, levels=2, spread=100",
            ", split=4, levels=4, spread=60", ", r=1.3, roots=6, spread=60", ", bend=1, levels=4", ", bend=0, segs=16")] + ["[(0,0,0),(1,0,3),(0,0,6)], roots=5", "[(0,0,0),(0.4,0,1),(0,0,2),(0.3,0,3)], r=0.1, split=2, bend=0.8"]
        def one(i):
            return grid[i], crossings([tuple(p for p, _ in t) for t in s.shapes(f"a = branches({grid[i]})", f"{i}.glb")["a"]])
        with ThreadPoolExecutor(4) as pool: found = [x for x in pool.map(one, range(len(grid))) if x[1]]
        s.assertEqual(found, [])

    def test_crossings_are_seen(s):
        s.assertGreater(crossings([tuple(p for p, _ in t) for t in s.shapes("a = join(box(1,1,1), box(0.5,0.5,2) | rot(10,20,30))")["a"]]), 4)

    def test_a_small_where_has_room(s):
        out = s.run_it('a = strands(box(1), shape="blade", count=500, where=box(0.04,0.04,0.2,at=(0,0,0.5)))'); s.assertIn("pieces=500 ", out)

    def test_blend_keeps_uvs(s):
        for a, b in (("box(1) | unwrap()", "box(0.5,0.5,1,z0=0)"), ("box(1) | unwrap()", "box(0.5,0.5,1,z0=0) | unwrap()"), ("box(1)", "sphere(0.4,at=(0,0,0.5)) | unwrap()")):
            tris = s.shapes(f"_b = {b}\na = {a} | blend(_b, r=0.1)")["a"]; flat = wild = 0
            for t in tris:
                (p, u), (q, v), (o, w) = t; n = cross(sub(q, p), sub(o, p)); area = dot(n, n) ** 0.5
                there = abs((v[0] - u[0]) * (w[1] - u[1]) - (w[0] - u[0]) * (v[1] - u[1]))
                if area > 1e-6: flat += there < area * 0.01; wild += there > area * 4
            s.assertEqual((flat, wild), (0, 0), (a, b))

    def test_blend_never_crosses(s):
        joins = [f"{a} | blend({b}, r={r})" for a, b in (("sphere(1.1,segs=24)", "tube([(0.8,0,0.2),(1.6,0,0.1),(2,-0.2,-0.9)],[0.28,0.2,0.14],segs=10)"),
            ("sphere(1,segs=24)", "[cyl(0.25,1.2,at=(0.35,0,-1.2)),cyl(0.25,1.2,at=(-0.35,0,-1.2))]"), ("icosphere(1,3)", "icosphere(0.18,2,at=(0,-1,0))"),
            ("icosphere(1,3)", 'strand([(0,-0.8,0.25),(0,-1.25,-0.05)],shape="horn",width=0.3)'), ("cyl(0.5,1.2)", "torus(0.35,0.08) | rot(90,0,0) | move(0.5,0,0)"), ("box(1)", "cyl(0.15,1.5,z0=0)"),
            ("box(1)", "box(1,at=(0.98,0.98,0.3))"), ("sphere(1)", "sphere(0.5,at=(1.49,0,0))")) for r in (0.06, 0.1, 0.25, 0.4)]
        def one(i): return joins[i], crossings([tuple(p for p, _ in t) for t in s.shapes("a = " + joins[i], f"{i}.glb")["a"]])
        with ThreadPoolExecutor(4) as pool: found = [x for x in pool.map(one, range(len(joins))) if x[1]]
        s.assertEqual(found, [])

    def test_blend_uvs_do_not_lie_over_each_other(s):
        for a, b in (("box(1) | unwrap()", "box(0.5,0.5,1,z0=0) | unwrap()"), ("sphere(0.5) | unwrap()", "cyl(0.2,1,z0=0) | unwrap()")):
            tris = [[u for _, u in t] for t in s.shapes(f"_b = {b}\na = {a} | blend(_b, r=0.1)")["a"]]; over = 0
            def side(p, q, o): return (q[0] - p[0]) * (o[1] - p[1]) - (q[1] - p[1]) * (o[0] - p[0])
            for i, t in enumerate(tris):
                m = [sum(p[k] for p in t) / 3 for k in (0, 1)]
                for j, (x, y, z) in enumerate(tris):
                    if i != j and min(x[0], y[0], z[0]) < m[0] < max(x[0], y[0], z[0]):
                        d = (side(x, y, m), side(y, z, m), side(z, x, m)); over += min(d) > 1e-7 or max(d) < -1e-7
            s.assertEqual(over, 0, (a, b))

    def test_blend_keeps_a_picture_where_it_was(s):
        raw = b"".join(b"\0" + bytes([255, 0, 0] * 4) for _ in range(4))
        def part(kind, data): return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        with open(os.path.join(s.tmp.name, "p.png"), "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress(raw)) + part(b"IEND", b""))
        box = 'box(1) | unwrap() | mat("m", texture="p.png")'
        def top(script): return {p: u for t in s.shapes(script)["a"] for p, u in t if p[1] == -0.5 or p[2] == -0.5}
        one, two = top("a = " + box), top(f"a = {box} | blend(box(0.5,0.5,1,z0=0) | unwrap(), r=0.1)")
        same = [p for p in one if p in two and max(abs(x - y) for x, y in zip(one[p], two[p])) < 1e-4]; s.assertGreater(len(same), 3)
        s.assertIn("| unwrap()", s.run_it(f"a = {box} | blend(box(0.5,0.5,1,z0=0), r=0.1)", ok=False))

    def test_a_tiny_where_is_found_with_any_seed(s):
        for seed in (0, 4, 8):
            for more in ("box(0.0037,0.0037,0.1,at=(0,0,0.5))", "box(0.0005,0.0005,0.1,at=(0.1,0.2,0.5))", "box(0.003,0.003,0.1) | rot(0,0,30) | move(0.2,0,0.5)", "sphere(0.002,at=(0.5,0.1,0))"):
                s.assertIn("pieces=5 ", s.run_it(f"a = strands(box(1), count=5, seed={seed}, where={more})"), more)
        s.assertIn("nothing of the part", s.run_it("a = strands(box(1), count=5, where=box(0.01,0.01,0.01))", ok=False))

    def test_strand_is_closed_and_low(s):
        for form in FORMS:
            line = f'a = strand([(0,0,0),(0,-0.25,0.7),(0,-0.9,1)], shape="{form}")'
            s.assertIn("WT=ok", s.run_it(line)); n = s.parts(line)[0]["a"]; s.assertTrue(20 <= n <= 120, (form, n))

    def test_strand_ends_at_its_point(s):
        s.run_it("a = strand([(0,0,0),(0,0,1)], width=0.2)\nt = tips(a)\nassert(len(t) == 1)\nassert(abs(t[0][2]-1) < 0.000001)\nassert(abs(size_x(a)-0.2) < 0.03)")

    def test_cover_hides_the_part(s):
        for form in ("lock", "leaf", "petal", "scale", "feather"):
            out = s.run_it(f'b = sphere(1, segs=24)\na = strands(b, shape="{form}")'); s.assertEqual(out.count("WT=ok"), 2, out)
            n = int(out.split("- a:")[1].split("pieces=")[1].split()[0]); s.assertGreater(n, 30)

    def test_count_where_and_the_part_stays(s):
        out = s.run_it('b = sphere(1, segs=24)\na = strands(b, where=box(3,3,1,at=(0,0,1)), count=17, length=0.3, lift=20)\nassert(bbox(a)[0][2] > 0)')
        s.assertIn("pieces=17", out); s.assertIn("- b:", out)
        s.assertIn("pieces=9 ", s.run_it('a = strands(plane(2,2), shape="blade", where="top", count=9)'))

    def test_a_thin_plate_is_not_overgrown(s):
        out = s.run_it('a = strands(box(2,0.05,1), shape="feather", dir=(0,0,-1), length=0.6, width=0.3)'); s.assertLess(int(out.split("pieces=")[1].split()[0]), 200)

    def test_same_every_time_and_seeded(s):
        line = 'a = strands(sphere(1, segs=24), seed={0})\nb = branches(5, roots=4, seed={0}) | move(5,0,0)\nc = blend(sphere(1, segs=16), cyl(0.3, 2, z0=0.5), 0.15) | move(-5,0,0)'
        one = s.parts(line.format(1))[1]; s.assertEqual(one, s.parts(line.format(1))[1]); s.assertNotEqual(one, s.parts(line.format(2))[1])

    def test_branches_are_one_closed_mesh(s):
        for seed in range(6):
            for more in ("", ", roots=5", ", split=2, levels=5", ", spread=80", ", split=6, levels=2, spread=100", ", spread=15, roots=9", ", segs=4, bend=1"):
                out = s.run_it(f"a = branches(10, seed={seed}{more})"); s.assertIn("WT=ok", out, more); s.assertNotIn("pieces=", out, more)

    def test_branches_height_and_tips(s):
        s.run_it("a = branches(10, roots=6, split=3, levels=3)\nt = tips(a)\nassert(len(t) == 9)\nassert(min([p[2] for p in t]) > 3)\nassert(abs(bbox(a)[1][2] - 10) < 0.1)")

    def test_blend_keeps_the_parts(s):
        two = "_a = sphere(1, segs=24)\n_b = cyl(0.3, 2, z0=0.5)\n"
        n = s.parts(two + "a = blend(_a, _b, r=0.15)\nb = smooth_add(_a, _b, 0.15) | move(4,0,0)\nc = _a + _b | move(8,0,0)")[0]
        s.assertLess(n["a"], n["b"] / 2); s.assertGreater(n["a"], n["c"])
        out = s.run_it(two + "a = blend(_a, _b, r=0.15)\nassert(abs(bbox(a)[0][2] + 1) < 0.000001)\nassert(abs(bbox(a)[1][2] - 2.5) < 0.000001)\nassert(volume(a) > volume(_a + _b) + 0.01)"); s.assertIn("WT=ok", out)

    def test_wrong_input_says_what_to_write(s):
        for line, word in (
            ("strand([(0,0,0)])", "two to 1000 points"), ("strand(5)", "two to 1000 points"), ("strand()", "missing points="), ("strand([(0,0,0),(0,0,1)], width=-1)", "above 0"),
            ('strand([(0,0,0),(0,0,1)], shape="hair")', "not one of"), ("strand([(0,0,0),(0,0,1e12)])", "two to 1000 points"), ("strand([(0,0,0),(0,0,1)], segs=2)", "from 4 to 32"),
            ("strands(sphere(1), count=0)", "from 1 to"), ("strands(sphere(1), length=0.001)", "larger length="), ("strands(sphere(1), lift=200)", "from 0 to 90"),
            ("strands(sphere(1), where=box(1,1,1,at=(9,0,0)))", "nothing of the part"), ('strands(sphere(1), where="nose")', "one of"), ("strands(sphere(1), dir=(0,0,0))", "dir="),
            ("branches()", "missing its height"), ("branches(-1)", "height"), ("branches(5, levels=7, split=6)", "smaller levels="), ("branches(5, r=4)", "r="), ("branches(5, roots=20)", "from 0 to 9"),
            ("blend(sphere(1), sphere(1, at=(5,0,0)))", "do not meet"), ("blend(sphere(1), sphere(1, at=(1,0,0)), r=0.00001)", "too small"), ("strands(sphere(1), colour=1)", "colour"),
            ("strands(box(1,1e-9,1e-9), count=1)", "thinner than a line"), ("blend(box(1), box(1,1e-9,1e-9), 0.05)", "blend:"),
            ("blend(box(1), box(1,at=(1,1,0)), 0.05)", "only touch along an edge"), ("box(1) | blend(box(1,at=(1,1,0.3)), r=0.1)", "only touch along an edge"), ("branches([(0,0,0),(0,0,1),(0,0,0)])", "turn less sharply"),
            ("blend(icosphere(1, 6), sphere(1, at=(1,0,0)), r=0.1)", "60000 faces"),
        ):
            s.assertIn(word, s.run_it("a = " + line, ok=False), line)

    def test_own_functions_of_these_names_stay(s):
        s.run_it("def strand(k) = k*2\ndef branches(n) = n+1\ntips = 3\nassert(strand(4) == 8)\nassert(branches(1) == 2)\nassert(tips == 3)\na = box(1)")


if __name__ == "__main__": unittest.main()
