#!/usr/bin/env python3
import collections, itertools, json, math, os, random, struct, subprocess, tempfile, unittest, zlib
BLEEDNER = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"
SIZES = {5121: ("B", 1), 5123: ("H", 2), 5125: ("I", 4), 5126: ("f", 4)}
SHAPES = ("box(1)", "icosphere(0.5,2)", "cyl(0.4,1)", "pipe(0.5,0.3,1)", "torus(0.5,0.15)", "(box(1) | cut(cyl(0.15,2), at=(0.2,0,0.3)))", "(box(1) | bevel(all,0.1,segs=2))",
          "tube([(0,0,0),(0,0,1),(1,0,1)],r=0.1)", "(extrude2d([(0,0),(1,0),(1,0.2),(0.2,0.2),(0.2,1),(0,1)],0.3) | move(-0.1,-0.1,-0.1))", "gear(12,0.5,0.1)")
HEAD = """_h = sphere(1, segs=40) | scale(0.98,0.95,1.0) | stretch(at=(0,0,-1.0), r=1.0, by=(0.74,0.92,1.10), soft=0.6) | pull(at=(0,-0.6,-0.95), r=0.5, by=(0,-0.06,-0.07))
_h = _h | flatten(at=(0,-0.95,-0.1), r=0.75, by=0.35) | pull(at=(0,-0.94,-0.33), r=0.14, by=(0,-0.13,0.02), soft=0.4) | smooth(80)
"""
SKELETON = 'rig = skeleton([("low",(0,0,-0.5),(0,0,0),0),("top",0,(0,0,0.5),"low")])\n'


def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def normal(points, face):
    n = (0, 0, 0)
    for b, c in zip(face[1:], face[2:]):
        m = cross(sub(points[b], points[face[0]]), sub(points[c], points[face[0]])); n = (n[0] + m[0], n[1] + m[1], n[2] + m[2])
    l = math.sqrt(dot(n, n)); return (n[0] / l, n[1] / l, n[2] / l)


def distance(p, t):
    a, b, c = t; n = cross(sub(b, a), sub(c, a)); nn = dot(n, n)
    if nn > 0 and all(dot(cross(sub(v, u), sub(p, u)), n) >= 0 for u, v in ((a, b), (b, c), (c, a))): return abs(dot(sub(p, a), n)) / math.sqrt(nn)
    best = math.inf
    for u, v in ((a, b), (b, c), (c, a)):
        e = sub(v, u); k = max(0, min(1, dot(sub(p, u), e) / (dot(e, e) or 1))); best = min(best, math.dist(p, tuple(x + y * k for x, y in zip(u, e))))
    return best


def ellipse(cx, cz, a, b, n, p):
    bow = lambda x: math.copysign(abs(x) ** p, x); return [(cx + a * bow(math.cos(2 * math.pi * i / n)), cz + b * bow(math.sin(2 * math.pi * i / n))) for i in range(n)]


def brute_volume(points):
    middle = tuple(sum(p[k] for p in points) / len(points) for k in range(3)); total = 0
    for a, b, c in itertools.combinations(points, 3):
        n = cross(sub(b, a), sub(c, a)); sides = [dot(n, sub(p, a)) for p in points if p not in (a, b, c)]
        if all(x < 0 for x in sides) or all(x > 0 for x in sides): total += abs(dot(n, sub(middle, a))) / 6
    return total


class Forms(unittest.TestCase):
    def setUp(s):
        s.tmp = tempfile.TemporaryDirectory(); s.addCleanup(s.tmp.cleanup)

    def run_it(s, script, *args, ok=True):
        r = subprocess.run([BLEEDNER, "eval", "--json", *args, "-"], input=script + "\n", cwd=s.tmp.name, capture_output=True, text=True, timeout=60)
        s.assertEqual(r.returncode == 0, ok, script[:300] + r.stdout + r.stderr); return json.loads(r.stdout or r.stderr)

    def parts(s, script):
        r = subprocess.run([BLEEDNER, "eval", "-"], input=script + "\n", cwd=s.tmp.name, capture_output=True, text=True, timeout=60)
        s.assertEqual(r.returncode, 0, r.stdout + r.stderr); out = {}
        for line in r.stdout.splitlines():
            if line.startswith("- "):
                name, rest = line[2:].split(": ", 1); out[name] = dict(w.split("=", 1) for w in rest.split() if "=" in w)
        return out

    def error(s, call):
        return s.run_it("a = " + call, ok=False)["error"]

    def mesh(s, part, before=""):
        s.run_it(before + "a = " + part, "--out", "a.obj"); points, faces = [], []
        with open(os.path.join(s.tmp.name, "a.obj")) as f:
            for w in map(str.split, f):
                if w and w[0] == "v": points.append(tuple(map(float, w[1:4])))
                if w and w[0] == "f": faces.append([int(x.split("/")[0]) - 1 for x in w[1:]])
        return points, faces

    def glb(s, script):
        s.run_it(script, "--out", "a.glb")
        with open(os.path.join(s.tmp.name, "a.glb"), "rb") as f: d = f.read()
        n = struct.unpack("<I", d[12:16])[0]; j = json.loads(d[20:20 + n]); data = d[28 + n:]; out = {}
        for k, i in j["meshes"][0]["primitives"][0]["attributes"].items():
            a = j["accessors"][i]; v = j["bufferViews"][a["bufferView"]]; kind, size = SIZES[a["componentType"]]; w = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
            at = v.get("byteOffset", 0) + a.get("byteOffset", 0); step = v.get("byteStride", w * size)
            out[k] = [struct.unpack_from("<" + kind * w, data, at + i * step) for i in range(a["count"])]
        return out, j["materials"][0]

    def closed(s, faces):
        sides = collections.Counter((a, b) for f in faces for a, b in zip(f, f[1:] + f[:1]))
        for (a, b), n in sides.items(): s.assertEqual((n, sides[b, a]), (1, 1))

    def same_shape(s, was, now):
        s.assertEqual(now["WT"], was["WT"]); s.assertEqual(now["bbox"], was["bbox"]); s.assertEqual(now.get("g"), was.get("g")); s.assertAlmostEqual(float(now["vol"]), float(was["vol"]), delta=2e-3 * abs(float(was["vol"])))

    def test_symmetrize_mirrors_and_closes(s):
        for axis in "xyz":
            script = "".join(f"a{i} = {shape} | rot(7,12,19) | move(0.03,0.05,0.02) | symmetrize({side})\n" for i, (shape, side) in enumerate(itertools.product(SHAPES, (axis, f'"-{axis}"'))))
            got = s.parts(script); s.assertEqual(len(got), 2 * len(SHAPES))
            for name, part in got.items(): s.assertEqual(part["WT"], "ok", (axis, name))

    def test_symmetrize_is_exact(s):
        for k, axis in enumerate("xyz"):
            points, faces = s.mesh(f"icosphere(0.5,3) | rot(7,12,19) | move(0.03,0.05,0.02) | symmetrize({axis})"); s.closed(faces); have = set(points); self_mirrored = 0
            for p in points:
                q = list(p); q[k] = -q[k]; s.assertIn(tuple(q), have); self_mirrored += p[k] == 0
            s.assertGreater(self_mirrored, 20)

    def test_symmetrize_sides(s):
        got = s.parts('a = box(1) | move(0.2,0,0) | symmetrize(x)\nb = box(1) | move(0.2,0,0) | symmetrize("-x")\nc = box(1) | move(2,0,0) | symmetrize(x)\nd = box(1) | symmetrize(z)')
        s.assertEqual([float(got[k]["vol"]) for k in "abcd"], [1.4, 0.6, 2, 1]); s.assertEqual({got[k]["WT"] for k in "abcd"}, {"ok"})
        s.assertIn('symmetrize("-x")', s.error("box(1) | move(-2,0,0) | symmetrize(x)")); s.assertIn("symmetrize(x) keeps", s.error("box(1) | symmetrize()")); s.assertIn("symmetrize(x) keeps", s.error("box(1) | symmetrize(w)"))

    def test_symmetrize_on_the_plane(s):
        got = s.parts("a = box(1) | move(0.5,0,0) | symmetrize(x)\nb = box(1) | rot(0,0,45) | move(sqrt(0.5),0,0) | symmetrize(x)\nc = (box(1) + (box(1) | move(3,0,0))) | symmetrize(x)")
        s.assertEqual([(got[k]["WT"], float(got[k]["vol"])) for k in "abc"], [("ok", 2), ("ok", 2), ("ok", 3)])

    def test_hull_against_brute_force(s):
        for seed in range(4):
            r = random.Random(seed); cloud = [tuple(round(r.uniform(-1, 1), 4) for _ in range(3)) for _ in range(28)]
            faces = [[i, (i + 1) % 28, (i + 2) % 28] for i in range(28)]
            points, sides = s.mesh(f"mesh({cloud}, {faces}) | hull()"); s.closed(sides)
            for p in points: s.assertLess(min(math.dist(p, q) for q in cloud), 1e-6)
            volume = 0
            for f in sides:
                n = normal(points, f); volume += sum(dot(points[f[0]], cross(points[b], points[c])) for b, c in zip(f[1:], f[2:])) / 6
                for q in cloud: s.assertLess(dot(n, sub(q, points[f[0]])), 1e-5)
            s.assertAlmostEqual(volume, brute_volume(cloud), delta=1e-5)

    def test_hull_merges_flat_faces(s):
        for turn in ("", " | rot(13,27,41)", " | scale(1000) | move(5000,0,0)", " | scale(0.001)"):
            points, faces = s.mesh("box(1) | loopcut(x,n=5) | loopcut(y,n=2) | loopcut(z,n=3)" + turn + " | hull()"); s.assertEqual((len(points), sorted(map(len, faces))), (8, [4] * 6), turn); s.closed(faces)

    def test_hull_of_shapes(s):
        got = s.parts("".join(f"a{i} = {shape} | rot(5,6,7) | hull()\n" for i, shape in enumerate(SHAPES)) + "l = [box(1), box(1), box(1) | move(1,0,0), sphere(0.2) | move(0,0,2)] | hull()\nbig = icosphere(1,6) | hull()\n")
        for name, part in got.items(): s.assertEqual((part["WT"], part.get("g"), part.get("pieces")), ("ok", None, None), name)
        s.assertGreater(float(got["big"]["vol"]), 4.17)

    def test_loopcut_keeps_the_shape(s):
        cuts = [f"loopcut({a},n={n})" for a in "xyz" for n in (3, 4)]; script = "".join(f"w{i} = {shape}\n" + "".join(f"c{i}_{k} = {shape} | {cut}\n" for k, cut in enumerate(cuts)) for i, shape in enumerate(SHAPES)); got = s.parts(script)
        for i in range(len(SHAPES)):
            for k, cut in enumerate(cuts):
                with s.subTest(shape=SHAPES[i], cut=cut):
                    s.same_shape(got[f"w{i}"], got[f"c{i}_{k}"]); now, was = int(got[f"c{i}_{k}"]["F"]), int(got[f"w{i}"]["F"]); s.assertGreaterEqual(now, was)
                    if "n=4" in cut: s.assertGreater(now, was)

    def test_loopcut_one_ring(s):
        got = s.parts("".join(f"w{i} = {shape} | rot(5,6,7)\n" + "".join(f"c{i}{a} = {shape} | rot(5,6,7) | loopcut({a},n=1)\n" for a in "xyz") for i, shape in enumerate(SHAPES)))
        for i in range(len(SHAPES)):
            for a in "xyz": s.same_shape(got[f"w{i}"], got[f"c{i}{a}"]); s.assertGreater(int(got[f"c{i}{a}"]["F"]), int(got[f"w{i}"]["F"]))

    def warnings(s, script):
        r = subprocess.run([BLEEDNER, "eval", "-"], input=script + "\n", cwd=s.tmp.name, capture_output=True, text=True, timeout=60)
        s.assertEqual(r.returncode, 0, r.stdout + r.stderr); return [x for x in (r.stderr + r.stdout).splitlines() if x.startswith("warning")]

    def test_loopcut_thin(s):
        for cut, faces in (("loopcut(z,n=3)", 18), ("loopcut(edges(along=z),n=3)", 18), ("loopcut(edges(along=x),n=3)", 18), ("loopcut(z,n=200)", 806)):
            with s.subTest(cut=cut):
                got = s.parts("a = box(1) | scale(1,1,0.000002) | " + cut)["a"]; s.assertEqual((int(got["F"]), got["WT"]), (faces, "ok"))

    def test_loopcut_says_what_is_missing(s):
        said = s.warnings("a = box(1) | loopcut(z) | loopcut(z,n=3)"); s.assertEqual(len(said), 1); s.assertIn("2 of 3 rings", said[0]); s.assertIn("points already", said[0])
        said = s.warnings("a = join(box(1), box(1) | move(0,0,3)) | loopcut(z,n=7)"); s.assertEqual(len(said), 1); s.assertIn("nothing of it", said[0])
        s.assertIn("0 of 1 rings", s.error("box(1) | loopcut(z) | loopcut(z)")); s.assertIn("0 of 1 rings", s.error("torus(0.5,0.15) | loopcut(z)"))
        for call in ("loopcut(z,n=3)", "loopcut(edges(along=z),n=3)"): s.assertEqual(s.warnings("a = box(1) | " + call), [])

    def test_hull_keeps_uvs(s):
        for part in ("box(1) | unwrap()", "box(1) | loopcut(x,n=3) | unwrap()", "icosphere(0.5,2) | unwrap()", "cyl(0.4,1) | unwrap()"):
            with s.subTest(part=part):
                s.assertEqual(s.warnings(f"a = {part} | hull()"), []); now, _ = s.glb(f"a = {part} | hull()"); was, _ = s.glb("a = " + part); s.assertIn("TEXCOORD_0", now)
                pairs = {(tuple(round(c, 4) for c in p), tuple(round(c, 3) for c in t)) for p, t in zip(was["POSITION"], was["TEXCOORD_0"])}
                for p, t in zip(now["POSITION"], now["TEXCOORD_0"]): s.assertTrue(any(math.dist(p, q) < 2e-4 and math.dist(t, u) < 2e-3 for q, u in pairs), (p, t))

    def test_hull_keeps_uvs_and_bones(s):
        now, _ = s.glb(SKELETON + "a = box(0.3,0.3,1) | unwrap() | bind(rig) | hull()"); s.assertIn("TEXCOORD_0", now); s.assertIn("WEIGHTS_0", now)
        now, _ = s.glb(SKELETON + "a = (box(1) | cut(box(0.5), at=(0.5,0.5,0.5))) | unwrap() | bind(rig) | hull()"); s.assertNotIn("TEXCOORD_0", now); s.assertIn("WEIGHTS_0", now)

    def test_hull_keeps_the_picture(s):
        row = lambda y: b"\0" + bytes(c for x in range(8) for c in (x * 32, y * 32, 90)); chunk = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
        with open(os.path.join(s.tmp.name, "p.png"), "wb") as f: f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 8, 8, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(b"".join(map(row, range(8))))) + chunk(b"IEND", b""))
        _, look = s.glb('a = box(1) | unwrap() | mat(texture="p.png",uv=true) | hull()'); s.assertIn("baseColorTexture", look["pbrMetallicRoughness"])

    def test_hull_says_when_uvs_go(s):
        said = s.warnings("a = (box(1) | cut(box(0.5), at=(0.5,0.5,0.5))) | unwrap() | hull()"); s.assertEqual(len(said), 1); s.assertIn("hull() | unwrap()", said[0])
        s.assertEqual(s.warnings("a = (box(1) | cut(box(0.5), at=(0.5,0.5,0.5))) | hull() | unwrap()"), [])

    def test_hull_of_points(s):
        got = s.parts("""a = hull([(0,0,0),(1,0,0),(0,1,0),(0,0,1)])
b = [(x,y,z) for x in (0,1) for y in (0,1) for z in (0,1)] | hull() | mat("stone")
c = [(rand(i),rand(i+50),rand(i+90)) for i in range(40)] | hull()
_points = [(0,0,0),(1,0,0),(1,1,0),(0,1,0),(0.5,0.5,1)]
d = hull(_points)""")
        s.assertEqual([got[k]["WT"] for k in "abcd"], ["ok"] * 4); s.assertEqual([int(got[k]["F"]) for k in "abd"], [4, 6, 5]); s.assertAlmostEqual(float(got["a"]["vol"]), 1 / 6, 3); s.assertEqual(float(got["b"]["vol"]), 1)
        for points, words in (("[(0,0,0),(1,0,0),(0,1,0)]", "4 points or more"), ("[]", "4 points or more"), ("[(0,0,0),(1,0,0),(0,1,0),(1,1,0)]", "one plane"), ("[(1,1,1),(1,1,1),(1,1,1),(1,1,1)]", "one plane"), ("[(0,0,0),(1,0,0),(0,1,0),box(1)]", "list of points"), ('["a","b"]', "list of points"), ("3", "list of points")):
            with s.subTest(points=points): s.assertIn(words, s.error(f"hull({points})"))

    def test_loopcut_rings(s):
        for cut in ("loopcut(z,n=3)", "loopcut(edges(near=(0.5,-0.5,0)),n=3)", "loopcut(edges=edges(along=z),n=3)"):
            points, faces = s.mesh("box(1) | " + cut); s.closed(faces); s.assertEqual((len(faces), {len(f) for f in faces}), (18, {4}), cut); s.assertEqual(sorted({p[2] for p in points}), [-0.5, -0.25, 0, 0.25, 0.5])
        points, faces = s.mesh("box(1) | loopcut(edges(along=z)) | loopcut(edges(along=x))"); s.closed(faces); s.assertEqual(len(faces), 16)

    def test_loopcut_bends(s):
        got = s.parts("a = box(0.2,0.2,1.2) | loopcut(z,n=12) | deform(bend,z,90)\nb = box(0.2,0.2,1.2) | loopcut(edges(along=z),n=12) | deform(bend,z,90)"); s.assertEqual(got["a"], got["b"]); s.assertEqual(got["a"]["WT"], "ok"); s.assertAlmostEqual(float(got["a"]["vol"]), 0.048, 4)

    def test_loopcut_shares_bones(s):
        now, _ = s.glb(SKELETON + "a = box(0.3,0.3,1) | bind(rig) | loopcut(z,n=3)")
        shares = collections.defaultdict(set)
        for p, j, w in zip(now["POSITION"], now["JOINTS_0"], now["WEIGHTS_0"]):
            low, top = (sum(x for b, x in zip(j, w) if b == k) / sum(w) for k in (0, 1)); shares[round(p[1], 3)].add(round(low / (low + top), 2))
        s.assertEqual(shares, {-0.5: {1}, -0.25: {0.75}, 0: {0.5}, 0.25: {0.25}, 0.5: {0}})

    def test_uv_material_and_bind_stay(s):
        was, look = s.glb('a = box(1) | unwrap() | mat("gold")'); span = lambda a: [(min(p[k] for p in a), max(p[k] for p in a)) for k in range(2)]
        for cut in ("loopcut(z,n=3)", "loopcut(edges(along=z),n=3)", "symmetrize(x)"):
            now, same = s.glb(f'a = box(1) | unwrap() | mat("gold") | {cut}'); s.assertEqual(same, look); s.assertGreater(len(now["POSITION"]), len(was["POSITION"]))
            for (a, b), (c, d) in zip(span(was["TEXCOORD_0"]), span(now["TEXCOORD_0"])): s.assertAlmostEqual(a, c, 5); s.assertAlmostEqual(b, d, 5)
        for op in ("loopcut(z,n=3)", "loopcut(edges(along=z),n=3)", "hull()", "shrinkwrap(sphere(2) | move(0,2.2,0), offset=0.1)"):
            now, _ = s.glb(SKELETON + f"a = box(0.3,0.3,1) | bind(rig) | {op}"); s.assertIn("WEIGHTS_0", now, op)
            for w in now["WEIGHTS_0"]: s.assertAlmostEqual(sum(w) / (1 if sum(w) < 2 else 255), 1, 2)

    def test_shrinkwrap_follows(s):
        for part, offset in (("box(0.6,0.05,0.6)", 0.01), ("plane(0.6,0.6) | rot(90,0,0)", 0.02), ("box(0.1,0.03,0.8) | rot(0,35,0)", 0)):
            points, faces = s.mesh(f"{part} | move(0,-0.6,0) | shrinkwrap(icosphere(0.5,4), offset={offset})"); s.closed(faces); thick = 0.05 if "0.05" in part else 0.03 if "0.03" in part else 0.01
            far = [math.hypot(*p) for p in points]; s.assertGreater(min(far), 0.498 + offset); s.assertLess(max(far), 0.503 + offset + thick)
            for f in faces:
                for a, b in zip(f, f[1:] + f[:1]): s.assertGreater(math.hypot(*[(x + y) / 2 for x, y in zip(points[a], points[b])]), 0.49 + offset)
            s.assertLess(len(faces), 2000)

    def test_shrinkwrap_on_corners(s):
        points, faces = s.mesh("box(0.4,0.05,0.4) | move(0.5,-0.7,0) | shrinkwrap(box(1), offset=0.02)"); s.closed(faces)
        for x, y, z in points: s.assertGreaterEqual(max(abs(x), abs(y), abs(z)), 0.5 + 0.02 * 0.7 - 1e-6)
        points, faces = s.mesh("box(0.4,0.05,0.4) | move(0,-0.7,0) | shrinkwrap(box(1), offset=0.02)"); s.closed(faces); s.assertEqual(len(faces), 6); s.assertEqual({round(y, 5) for _, y, _ in points}, {-0.52, -0.57})

    def test_shrinkwrap_belt(s):
        got = s.parts("a = pipe(0.6,0.55,0.1) | shrinkwrap(cyl(0.4,1,segs=48), offset=0.01)")["a"]; s.assertEqual((got["WT"], got["g"]), ("ok", "1"))

    def on_head(s, outline, offset):
        return f"extrude2d({outline}, 0.012) | rot(90,0,0) | move(0,-1.25,0) | shrinkwrap(_h, {offset})"

    def test_shrinkwrap_on_a_sculpted_head(s):
        head, body = s.mesh("_h", HEAD); tris = [[head[f[0]], head[b], head[c]] for f in body for b, c in zip(f[1:], f[2:])]
        boxes = [(min(p[0] for p in t) - 0.06, max(p[0] for p in t) + 0.06, min(p[2] for p in t) - 0.06, max(p[2] for p in t) + 0.06, t) for t in tris if min(p[1] for p in t) < -0.4]
        for outline, offset, wide, most in ((ellipse(0.4, -0.08, 0.235, 0.245, 20, 0.85), 0.004, (0.165, 0.635), 400), (ellipse(0.385, -0.1, 0.07, 0.105, 14, 1), 0.028, (0.315, 0.455), 400),
                                            ([(-0.15,-0.545),(-0.06,-0.575),(0.06,-0.575),(0.16,-0.535),(0.07,-0.603),(0,-0.611),(-0.07,-0.6)], 0.006, (-0.15, 0.16), 400)):
            with s.subTest(offset=offset):
                points, faces = s.mesh(s.on_head(outline, offset), HEAD); s.closed(faces); s.assertLess(len(faces), most)
                s.assertAlmostEqual(min(p[0] for p in points), wide[0], 4); s.assertAlmostEqual(max(p[0] for p in points), wide[1], 4)
                far = [min(distance(p, t) for a, b, c, d, t in boxes if a < p[0] < b and c < p[2] < d) for p in points]
                s.assertGreater(min(far), offset * 0.95 - 1e-4); s.assertLess(max(far), offset + 0.016)
                half = offset + 0.006; low, top = [x < half - 0.001 for x in far], [x > half + 0.001 for x in far]; area = lambda f: sum(points[a][0] * points[b][2] - points[b][0] * points[a][2] for a, b in zip(f, f[1:] + f[:1])) / 2
                for f in faces:
                    if all(low[v] for v in f): s.assertLess(area(f), 1e-9)
                    if all(top[v] for v in f): s.assertGreater(area(f), -1e-9)

    def test_shrinkwrap_follows_inside_the_faces(s):
        for segs in (8, 32):
            points, faces = s.mesh(f"cyl(0.2,0.012,segs={segs}) | rot(90,0,0) | move(0.3,-1.25,0) | shrinkwrap(icosphere(1,5), 0.01)"); s.closed(faces); s.assertLess(len(faces), 400)
            for f in faces:
                s.assertGreater(math.hypot(*[sum(points[v][k] for v in f) / len(f) for k in range(3)]), 1.007)
            for p in points: s.assertGreater(math.hypot(*p), 1.009); s.assertLess(math.hypot(*p), 1.023)

    def test_shrinkwrap_flowers(s):
        flower = [(0.05*math.cos(a)*(1+0.35*math.cos(5*a)), 0.05*math.sin(a)*(1+0.35*math.cos(5*a))) for a in (2*math.pi*i/15 for i in range(15))]
        before = f"_crown = join([sphere(0.16,segs=16) | move(cos(2*pi*i/10)*0.5,sin(2*pi*i/10)*0.5,0) for i in range(10)])\n_f = extrude2d({flower},0.01) | rot(90,0,0) | move(0,-0.75,0)\n"
        got = s.parts(before + "".join(f"f{k} = _f | move(0,0,{(k%3-1)*0.05}) | rot(0,0,{6*k}) | shrinkwrap(_crown,0.005)\n" for k in range(0, 60, 5)) + "all = join([_f | move(0,0,(k%3-1)*0.05) | rot(0,0,6*k) for k in range(60)]) | shrinkwrap(_crown,0.005)")
        s.assertEqual({p["WT"] for p in got.values()}, {"ok"}); s.assertLess(max(int(p["F"]) for k, p in got.items() if k != "all"), 400); s.assertLess(int(got["all"]["F"]), 12000)
        for k, p in got.items():
            if k != "all": s.assertGreater(float(p["vol"]), 6e-5); s.assertLess(float(p["vol"]), 2.5e-4)

    def test_bad_input(s):
        for call, words in (("mesh([(0,0,0),(1,0,0),(1,1,0),(0,1,0)],[[0,1,2,3]]) | hull()", "one plane"), ("mesh([(0,0,0),(1,0,0),(2,0,0)],[[0,1,2]]) | hull()", ""), ("box(1) | loopcut(z,n=0)", "from 1 to 200"), ("box(1) | loopcut(z,n=2.5)", "from 1 to 200"), ("box(1) | loopcut(z,n=1e9)", "from 1 to 200"), ("box(1) | loopcut()", "loopcut(z, n=3)"),
                            ("box(1) | loopcut(faces(facing=up))", "loopcut(z, n=3)"), ("mesh([(0,0,0),(1,0,0),(1,1,0),(0,1,0)],[[0,1,2,3]]) | loopcut(z)", "flat along z"), ("box(1) | shrinkwrap()", "onto"), ("box(1) | shrinkwrap(3)", "onto"), ("box(1) | shrinkwrap(sphere(1), offset=1e9)", "larger than the parts"),
                            ("box(1) | hull(3)", "positional"), ("box(1) | symmetrize(x, keep=2)", "unknown keyword"), ("box(1) | scale(1e13) | hull()", "scale()"), ("box(1) | paint(at=(0,-0.5,0), size=0.1, color=(1,0,0)) | symmetrize(x)", "paint("),
                            ("box(1) | paint(at=(0,-0.5,0), size=0.1, color=(1,0,0)) | hull()", "paint("), ("box(1) | loopcut(x,n=200) | loopcut(y,n=200) | loopcut(edges(along=z),n=200) | loopcut(edges(along=z),n=200)", "smaller n=")):
            with s.subTest(call=call): s.assertIn(words, s.error(call))

    def test_sizes(s):
        for k in ("1e-6", "1e9"):
            got = s.parts(f"a = box(1) | scale({k}) | hull()\nb = box(1) | scale({k}) | loopcut(z,n=3)\nc = box(1) | scale({k}) | symmetrize(x)\nd = box(0.6,0.05,0.6) | move(0,-0.6,0) | scale({k}) | shrinkwrap(icosphere(0.5,3) | scale({k}))")
            s.assertEqual({p["WT"] for p in got.values()}, {"ok"}, k)

    def test_others_stay(s):
        points, faces = s.mesh("box(1) | mirror(x)"); s.assertEqual((len(points), len(faces)), (8, 6))


if __name__ == "__main__":
    unittest.main()
