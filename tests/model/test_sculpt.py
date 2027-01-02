#!/usr/bin/env python3
import collections, json, math, os, struct, subprocess, tempfile, unittest
BLEEDNER = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"
SIX = ("pull(at=(0,-0.5,0), r=0.4, by=(0,-0.2,0))", "inflate(at=(0,-0.5,0), r=0.4, by=0.1)", "pinch(at=(0,-0.5,0), r=0.4)",
       "flatten(at=(0,-0.5,0), r=0.4)", "relax(at=(0,-0.5,0), r=0.4)", "stretch(at=(0,-0.5,0), r=0.4, by=(0.8,1,1))")
SIZES = {5121: ("B", 1), 5123: ("H", 2), 5125: ("I", 4), 5126: ("f", 4)}


def accessor(j, data, i):
    a = j["accessors"][i]; v = j["bufferViews"][a["bufferView"]]; kind, size = SIZES[a["componentType"]]
    n = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]; at = v.get("byteOffset", 0) + a.get("byteOffset", 0); step = v.get("byteStride", n * size)
    return [struct.unpack_from("<" + kind * n, data, at + k * step) for k in range(a["count"])]


class Sculpt(unittest.TestCase):
    def setUp(s):
        s.tmp = tempfile.TemporaryDirectory(); s.addCleanup(s.tmp.cleanup)

    def run_it(s, script, *args, ok=True):
        r = subprocess.run([BLEEDNER, "eval", "--json", *args, "-"], input=script + "\n", cwd=s.tmp.name, capture_output=True, text=True, timeout=60)
        s.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr); return json.loads(r.stdout or r.stderr)

    def error(s, call):
        return s.run_it("a = " + call, ok=False)["error"]

    def mesh(s, part):
        s.run_it("a = " + part, "--out", "a.obj"); points, faces = [], []
        with open(os.path.join(s.tmp.name, "a.obj")) as f:
            for w in map(str.split, f):
                if w and w[0] == "v": points.append(tuple(map(float, w[1:4])))
                if w and w[0] == "f": faces.append([int(x.split("/")[0]) - 1 for x in w[1:]])
        return points, faces

    def glb(s, script):
        s.run_it(script, "--out", "a.glb")
        with open(os.path.join(s.tmp.name, "a.glb"), "rb") as f: d = f.read()
        n = struct.unpack("<I", d[12:16])[0]; j = json.loads(d[20:20 + n]); p = j["meshes"][0]["primitives"][0]
        return {k: accessor(j, d[28 + n:], i) for k, i in p["attributes"].items()}

    def material(s, script):
        s.glb(script)
        with open(os.path.join(s.tmp.name, "a.glb"), "rb") as f: d = f.read()
        return json.loads(d[20:20 + struct.unpack("<I", d[12:16])[0]])["materials"][0]

    def closed(s, points, faces):
        sides = collections.Counter()
        for f in faces:
            for a, b in zip(f, f[1:] + f[:1]): sides[points[a], points[b]] += 1
        for (a, b), n in sides.items(): s.assertEqual(sides[b, a], n)

    def apart(s, points, faces, deep=0.01):
        sub = lambda a, b: (a[0] - b[0], a[1] - b[1], a[2] - b[2]); dot = lambda a, b: a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
        cross = lambda a, b: (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
        size, cells, walls = 0.1, collections.defaultdict(list), []
        for f in faces:
            for b, c in zip(f[1:], f[2:]):
                t = [points[f[0]], points[b], points[c]]; n = cross(sub(t[1], t[0]), sub(t[2], t[0])); l = math.sqrt(dot(n, n))
                if l == 0: continue
                box = [(min(p[k] for p in t), max(p[k] for p in t)) for k in range(3)]; at = [range(math.floor(a / size), math.floor(b / size) + 1) for a, b in box]
                for x in at[0]:
                    for y in at[1]:
                        for z in at[2]: cells[x, y, z].append(len(walls))
                walls.append((t, tuple(c / l for c in n), box))
        for p, q in {tuple(sorted((points[a], points[b]))) for f in faces for a, b in zip(f, f[1:] + f[:1])}:
            box = [(min(a, b), max(a, b)) for a, b in zip(p, q)]; at = [range(math.floor(a / size), math.floor(b / size) + 1) for a, b in box]
            for i in {i for x in at[0] for y in at[1] for z in at[2] for i in cells.get((x, y, z), ())}:
                t, n, wall = walls[i]
                if p in t or q in t or any(a[1] < b[0] or b[1] < a[0] for a, b in zip(box, wall)): continue
                u, v = dot(sub(p, t[0]), n), dot(sub(q, t[0]), n)
                if u * v < 0 and min(abs(u), abs(v)) > deep:
                    x = tuple(a + (b - a) * u / (u - v) for a, b in zip(p, q))
                    if all(dot(cross(sub(t[(k + 1) % 3], t[k]), sub(x, t[k])), n) >= 0 for k in range(3)): s.fail(f"{p} to {q} goes through {t}")

    def volume(s, points, faces):
        sum = 0
        for f in faces:
            for b, c in zip(f[1:], f[2:]):
                (x, y, z), (u, v, w), (p, q, r) = points[f[0]], points[b], points[c]; sum += x * (v * r - w * q) + y * (w * p - u * r) + z * (u * q - v * p)
        return sum / 6

    def twins(s, points):
        have = {tuple(round(c, 6) + 0.0 for c in p) for p in points}
        near = lambda p: any((round(p[0] + i * 1e-6, 6) + 0.0, round(p[1] + j * 1e-6, 6) + 0.0, round(p[2] + k * 1e-6, 6) + 0.0) in have for i in (0, -1, 1) for j in (0, -1, 1) for k in (0, -1, 1))
        for x, y, z in points: s.assertTrue(near((-x, y, z)), (x, y, z))

    def test_closed(s):
        for shape in ("box(1)", "icosphere(0.5,2)", "(box(1) | cut(cyl(0.15,2), at=(0.2,0,0.3)))", "(box(1) | bevel(vertical,0.1))"):
            for op in SIX:
                with s.subTest(shape=shape, op=op):
                    p, f = s.mesh(shape + " | " + op); s.closed(p, f); s.apart(p, f); s.assertGreater(s.volume(p, f), 0.3)

    def test_what_each_does(s):
        top = lambda p: -min(y for _, y, _ in p)
        s.assertAlmostEqual(top(s.mesh("box(1) | " + SIX[0])[0]), 0.7, delta=0.002)
        s.assertAlmostEqual(top(s.mesh("box(1) | pull(at=(0,-0.5,0), r=0.4, by=0.2)")[0]), 0.7, delta=0.002)
        s.assertGreater(top(s.mesh("box(1) | " + SIX[1])[0]), 0.58)
        ball = "icosphere(0.5,4) | "; near = lambda p: sum(1 for x, y, z in p if y < 0 and math.hypot(x, z) < 0.1)
        s.assertGreater(near(s.mesh(ball + SIX[2].replace("r=0.4", "r=0.4, split=false"))[0]), near(s.mesh(ball[:-3])[0]) * 2)
        s.assertLess(top(s.mesh(ball + SIX[3])[0]), 0.48)
        s.assertLess(max(x + z - y for x, y, z in s.mesh("box(1) | relax(at=(0.5,-0.5,0.5), r=0.4, by=1)")[0]), 1.42)
        size = lambda text: abs(json.loads(subprocess.run([BLEEDNER, "eval", "--json", "-"], input="a = " + text, capture_output=True, text=True, timeout=60).stdout)["parts"]["a"]["volume"])
        for text in ("box(1) | relax(at=(0,0,0),r=3,by=1,split=false)", "box(1) | relax(at=(0,0,0),r=6,by=1)", "box(1) | flip() | relax(at=(0,0,0),r=3,by=1)"): s.assertGreater(size(text), 0.84, text)
        for by in (0.5, 1): s.assertGreater(-min(z for _, _, z in s.mesh(f"icosphere(0.5,4) | relax(at=(0,0,0.5), r=3, by={by})")[0]), 0.46)
        wide = lambda p: max(x for x, y, z in p if abs(y) < 0.02 and abs(z) < 0.02)
        s.assertAlmostEqual(wide(s.mesh("icosphere(0.5,4) | stretch(at=(0,0,0), r=3, by=(0.8,1,1))")[0]), 0.4, delta=0.005)

    def test_only_there(s):
        p, _ = s.mesh("box(1) | " + SIX[0]); s.assertTrue({(x, 0.5, z) for x in (-0.5, 0.5) for z in (-0.5, 0.5)} <= set(p))
        for x, y, z in p:
            if math.hypot(x, z) > 0.401 and y < -0.5: s.fail((x, y, z))
        s.assertFalse([q for q in p if abs(q[1] - 0.5) < 1e-6 and max(abs(q[0]), abs(q[2])) < 0.3])

    def test_topology_stays(s):
        p, f = s.mesh("icosphere(0.5,3)"); q, g = s.mesh("icosphere(0.5,3) | pull(at=(0,-0.5,0), r=0.3, by=0.1, split=false)")
        s.assertEqual(f, g); s.assertEqual(len(p), len(q)); s.assertNotEqual(p, q)
        s.assertIn("split=", s.error("box(1) | pull(at=(0,-0.5,0), r=0.3, by=0.1, split=false)"))

    def test_mirror(s):
        for op in ("pull(at=(0.2,-0.45,0.1), r=0.25, by=(0.05,-0.1,0.02), mirror=true)", "pull(at=(0.05,-0.5,0), r=0.3, by=0.1, mirror=x)", "inflate(at=(0.3,-0.4,0), r=0.3, by=0.05, mirror=true)",
                   "pinch(at=(0.2,-0.45,0), r=0.3, mirror=true)", "flatten(at=(0.3,-0.4,0), r=0.3, mirror=true)", "relax(at=(0.5,0,0), r=0.3, mirror=true)", "stretch(at=(0.3,0,0), r=0.4, by=(1,1.3,1), mirror=true)"):
            for shape in ("box(1)", "icosphere(0.5,3)"):
                with s.subTest(op=op, shape=shape): p, f = s.mesh(shape + " | " + op); s.twins(p); s.closed(p, f)
        p, f = s.mesh("icosphere(0.5,4) | scale(0.92,0.96,0.94) | stretch(at=(0,-0.05,-0.42), r=0.62, by=(0.8,0.92,1)) | pull(at=(0,-0.3,-0.35), r=0.34, by=(0,-0.1,-0.07)) | flatten(at=(0,-0.46,-0.1), r=0.42, by=0.6)"
                      " | inflate(at=(0.25,-0.33,-0.2), r=0.2, by=0.03, mirror=true) | pull(at=(0.19,-0.42,-0.02), r=0.17, by=(0,0.065,0), mirror=true) | pinch(at=(0,-0.4,-0.47), r=0.16, by=0.3) | relax(at=(0,-0.42,-0.2), r=0.4, by=0.3)"
                      " | pull(at=(0,-0.42,-0.16), r=0.1, by=(0,-0.02,0)) | pull(at=(0,-0.44,-0.19), r=0.05, by=(0,-0.025,0.004))"); s.twins(p); s.closed(p, f)
        one = min(y for _, y, _ in s.mesh("box(1) | pull(at=(0,-0.5,0), r=0.3, by=0.1)")[0]); two = min(y for _, y, _ in s.mesh("box(1) | pull(at=(0,-0.5,0), r=0.3, by=0.1, mirror=true)")[0])
        s.assertAlmostEqual(one, two, places=5)
        p, _ = s.mesh("box(1) | pull(at=(0,-0.5,0.3), r=0.15, by=0.1, mirror=z)"); s.assertTrue(any(y < -0.58 and z < -0.2 for _, y, z in p))

    def test_finds_the_surface(s):
        a = s.mesh("box(1) | pull(at=(0,-0.5,0), r=0.3, by=0.1)"); s.assertEqual(a, s.mesh("box(1) | pull(at=(0,-0.6,0), r=0.3, by=0.1)"))
        s.assertEqual(a, s.mesh("box(1) | pull((0,-0.5,0), 0.3, 0.1)")); s.assertIn("nearest point is at=(0, -0.5, 0)", s.error("box(1) | pull(at=(0,-3,0), r=0.3, by=0.1)"))

    def test_uv_stays(s):
        before = s.glb('a = box(1) | unwrap()'); front = [(p, t) for p, t, n in zip(before["POSITION"], before["TEXCOORD_0"], before["NORMAL"]) if n[2] > 0.9]
        (o, a), (i, b) = front[0], next(q for q in front if abs(q[0][0] - front[0][0][0]) > 0.5 and abs(q[0][1] - front[0][0][1]) < 1e-4)
        k, c = next(q for q in front if abs(q[0][1] - o[1]) > 0.5 and abs(q[0][0] - o[0]) < 1e-4)
        after = s.glb('a = box(1) | unwrap() | pull(at=(0,-0.5,0), r=0.4, by=(0,-0.2,0))'); seen = 0
        for p, t in zip(after["POSITION"], after["TEXCOORD_0"]):
            if p[2] > 0.51:
                x, y = (p[0] - o[0]) / (i[0] - o[0]), (p[1] - o[1]) / (k[1] - o[1]); seen += 1
                for d in (0, 1): s.assertAlmostEqual(t[d], a[d] + (b[d] - a[d]) * x + (c[d] - a[d]) * y, delta=0.004)
        s.assertGreater(seen, 50)

    def test_look_stays(s):
        red = s.material('a = box(1) | mat("plain", color="#ff0000", roughness=0.3)'); s.assertGreater(red["pbrMetallicRoughness"]["baseColorFactor"][0], 0.9)
        for op in SIX: s.assertEqual(red, s.material('a = box(1) | mat("plain", color="#ff0000", roughness=0.3) | ' + op))

    def test_weights_stay(s):
        rig = 'rig = skeleton([("low",(0,0,-0.5),(0,0,0),0),("high",0,(0,0,0.5),"low")])\np = pose(rig)\nrender(frames=2)\n'
        bound = s.glb(rig + "a = box(0.4,0.4,1) | subsurf(2) | bind(p) | pull(at=(0,-0.2,0.1), r=0.2, by=(0,-0.1,0))")
        s.assertIn("WEIGHTS_0", bound); blend = set()
        for p, w in zip(bound["POSITION"], bound["WEIGHTS_0"]): s.assertAlmostEqual(sum(w), 1, delta=0.01); blend.add(round(w[0], 2))
        s.assertGreater(max(p[2] for p in bound["POSITION"]), 0.25); s.assertGreater(len(blend), 2)
        s.assertIn("at rest", s.run_it(rig + "a = box(0.4,0.4,1) | bind(pose(rig,high=(40,0,0))) | pull(at=(0,-0.2,-0.3), r=0.2, by=0.05)", ok=False)["error"])
        s.assertIn("morph", s.error('box(1) | morph("up", [((0,0,0.5),(0,0,0.1),0.9)], 0) | pull(at=(0,0,0.5), r=0.3, by=0.1)'))

    def test_extremes(s):
        for op in ("pull(at=(0,-0.5,0), r=0.4, by=(0,-4,0))", "pull(at=(0,-0.5,0), r=0.3, by=(0,0.6,0))", "inflate(at=(0,-0.5,0), r=0.4, by=-0.8)", "inflate(at=(0,-0.5,0), r=3, by=-0.5)",
                   "pinch(at=(0,-0.5,0), r=0.4, by=0.9)", "stretch(at=(0,0,0), r=2, by=8)", "stretch(at=(0,0,0), r=2, by=0.1)"):
            with s.subTest(op=op): p, f = s.mesh("box(1) | " + op); s.closed(p, f); s.apart(p, f); s.assertGreater(s.volume(p, f), 0); s.assertLess(len(f), 9000)
        s.assertEqual(s.run_it("a = (box(1) - box(2)) | pull(at=(0,0,0), r=1, by=1)")["parts"]["a"]["faces"], 0)

    def test_through_the_far_side(s):
        flat = ([(0, 0, 0), (1, 0, 0), (0, 1, 0), (0.2, 0.2, -1), (0.2, 0.2, 1), (3, 3, 1)], [[0, 1, 2], [3, 4, 5]])
        with s.assertRaises(AssertionError): s.apart(*flat)
        corner = "box(1) | pull(at=(0.5,0.5,0.5), r=0.2, by=(%s), split=false)"; told = s.error(corner % "-0.3,-0.3,-1.2"); s.assertIn("far side", told)
        most = float(told.split("at most ")[1].split()[0]); long = math.sqrt(0.09 * 2 + 1.44); s.assertGreater(most, 0.5)
        p, f = s.mesh(corner % ",".join(str(c * most / long) for c in (-0.3, -0.3, -1.2))); s.assertEqual((len(p), len(f)), (8, 6)); s.closed(p, f); s.apart(p, f)
        s.error("box(2,2,0.001) | pull(at=(0,0,0.0005), r=0.5, by=(0,0,-0.75))"); s.mesh("box(2,2,0.001) | pull(at=(0,0,0.0005), r=0.5, by=(0,0,0.3))")
        s.mesh('text3d("AB",size=1,depth=0.2) | inflate(at=(0,0,0.1), r=0.4, by=0.02)')
        s.mesh("join(box(1), box(1) | move(0.5,0.3,0.2)) | pull(at=(0.5,-0.5,-0.5), r=0.3, by=(-0.1,0.1,0.1))")

    def test_middle_of_a_plate(s):
        for shape, at, far in (("box(2,0.1,2)", 1, 0.06), ("box(0.1,2,2)", 0, 0.06), ("box(2,2,0.1)", 2, 0.06), ("box(2,0.001,2)", 1, 0.0105)):
            points = s.mesh(shape + " | pull(at=(0,0,0), r=0.04, by=0.01)")[0]; s.assertAlmostEqual(max(abs(p[at]) for p in points), far, places=4); s.assertAlmostEqual(min(max(q[at] for q in points), -min(q[at] for q in points)), far - 0.01, places=4)

    def test_split_false_keeps_a_straight_corner(s):
        part = "mesh([(0,0,0),(1,0,0),(2,0,0),(2,1,0),(0,1,0)],[(0,1,2,3,4)]) | unwrap()"; pull = " | pull(at=(1,0,0), r=0.3, by=(0,0,0.1), split=false)"
        p, f = s.mesh(part + pull); s.assertEqual((len(p), f), (5, s.mesh(part)[1])); s.assertAlmostEqual(max(z for _, _, z in p), 0.1, places=5)
        flat, up = s.glb("a = " + part), s.glb("a = " + part + pull); place = {(round(q[0], 4), round(q[2], 4)): t for q, t in zip(flat["POSITION"], flat["TEXCOORD_0"])}; seen = 0
        for q, t in zip(up["POSITION"], up["TEXCOORD_0"]):
            k = (round(q[0], 4), round(q[2], 4))
            if k in place: seen += 1; [s.assertAlmostEqual(x, y, delta=1e-3) for x, y in zip(t, place[k])]
        s.assertGreaterEqual(seen, 5)

    def test_errors(s):
        for call, word in (("pull(r=1, by=1)", "missing at="), ("pinch(at=(0,0,0.5))", "missing r="), ("pull(at=(0,0,0.5), r=1)", "missing by="), ("pull(at=(0,0,0.5), r=1, amount=1)", "unknown keyword 'amount'"),
                           ("pull(at=(0,0,0.5), r=0, by=1)", "above 0"), ("pull(at=(0,0,0.5), r=1e308*10, by=1)", "finite"), ("pull(at=(0,0,0.5), r=1, by=(1e308*10-1e308*10,0,0))", "by= must be finite"),
                           ("pull(at=(0,0,0.5), r=0.1, by=5)", "write r=0.5"), ("inflate(at=(0,0,0.5), r=0.1, by=(1,0,0))", "a number"), ("flatten(at=(0,0,0.5), r=0.1, by=2)", "0 to 1"),
                           ("stretch(at=(0,0,0.5), r=0.3, by=0)", "0.1 to 8"), ("pinch(at=(0,0,0.5), r=0.3, by=1)", "0.9"), ("relax(at=(0,0,0.5), r=0.3, soft=3)", "soft="), ("pull(at=(0,0,0.5), r=1, by=0.1, mirror=w)", "mirror="),
                           ("pull(at=[(0,0,1),(1,0,0)], r=1, by=0.1)", "one point"), ("pull(at=(0,0,0.5), r=0.0001, by=0.0001)", "too small")):
            with s.subTest(call=call): s.assertIn(word, s.error("box(1) | " + call))

    def test_twice(s):
        script = "a = box(1) | unwrap() | " + " | ".join(SIX)
        for name in "ab": s.run_it(script, "--out", name + ".glb")
        with open(os.path.join(s.tmp.name, "a.glb"), "rb") as a, open(os.path.join(s.tmp.name, "b.glb"), "rb") as b: s.assertEqual(a.read(), b.read())


if __name__ == "__main__":
    unittest.main()
