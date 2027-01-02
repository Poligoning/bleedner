#!/usr/bin/env python3
"""split(), take() and clean() on messy meshes: run with BLEEDNER=binary."""
import json, math, os, random, struct, subprocess, tempfile, time, unittest, zlib

PROGRAM = os.path.realpath(os.environ.get("BLEEDNER", "bleedner"))
os.environ.setdefault("BLEEDNER_CACHE", "off")
STUD = 0.28


def box(at, size, n=1, uv=(0, 0, 1, 1)):
    out = []
    for axis in range(3):
        for side in (0, 1):
            for i in range(n):
                for j in range(n):
                    quad = []
                    for a, b in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)):
                        p = [0, 0, 0]
                        p[axis], p[(axis + 1) % 3], p[(axis + 2) % 3] = side, a / n, b / n
                        quad.append((tuple(at[k] + (p[k] - 0.5) * size[k] for k in range(3)),
                                     (uv[0] + (uv[2] - uv[0]) * a / n, uv[1] + (uv[3] - uv[1]) * b / n)))
                    if not side:
                        quad.reverse()
                    out += [(quad[0], quad[1], quad[2]), (quad[0], quad[2], quad[3])]
    return out


def ball(at, r, n=12, uv=(0, 0, 1, 1)):
    def corner(i, j):
        t, f = math.pi * i / n, 2 * math.pi * (j % (2 * n)) / (2 * n)
        s = 0 if i in (0, n) else math.sin(t)
        return ((at[0] + r * s * math.cos(f), at[1] + r * s * math.sin(f), at[2] + r * math.cos(t)),
                (uv[0] + (uv[2] - uv[0]) * j / (2 * n), uv[1] + (uv[3] - uv[1]) * i / n))
    out = []
    for i in range(n):
        for j in range(2 * n):
            a, b, c, d = corner(i, j), corner(i + 1, j), corner(i + 1, j + 1), corner(i, j + 1)
            if i < n - 1:
                out.append((a, b, c))
            if i:
                out.append((a, c, d))
    return out


def turned(t):
    return (t[0], t[2], t[1])


def png():
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    rows = b"".join(b"\0" + bytes((40, x * 16, y * 16)[c] for x in range(16) for c in range(3)) for y in range(16))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 16, 16, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def write_glb(path, tris, picture=True):
    """One mesh of loose triangles. Y is up in the file, so that load() gives the places as they are here."""
    at = b"".join(struct.pack("<3f", p[0], p[2], -p[1]) for t in tris for p, _ in t)
    uv = b"".join(struct.pack("<2f", *q) for t in tris for _, q in t)
    image = png() if picture else b""
    data = at + uv + image + b"\0" * (-len(image) % 4)
    n = len(tris) * 3
    j = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0, "name": "blob"}],
         "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "material": 0}]}],
         "materials": [{"name": "skin", "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}} if picture else {"baseColorFactor": [0.5, 0.5, 0.5, 1]}}],
         "accessors": [{"bufferView": 0, "componentType": 5126, "count": n, "type": "VEC3"}, {"bufferView": 1, "componentType": 5126, "count": n, "type": "VEC2"}],
         "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(at)}, {"buffer": 0, "byteOffset": len(at), "byteLength": len(uv)}],
         "buffers": [{"byteLength": len(data)}]}
    if picture:
        j["bufferViews"].append({"buffer": 0, "byteOffset": len(at) + len(uv), "byteLength": len(image)})
        j["images"], j["textures"] = [{"mimeType": "image/png", "bufferView": 2}], [{"source": 0}]
    text = json.dumps(j).encode()
    text += b" " * (-len(text) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(data)) + struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(data), b"BIN\0") + data)


class Glb:
    def __init__(s, path):
        with open(path, "rb") as f:
            d = f.read()
        n = struct.unpack_from("<I", d, 12)[0]
        s.j, s.bin = json.loads(d[20:20 + n]), d[28 + n:]

    def rows(s, i):
        a = s.j["accessors"][i]
        k = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        kind, size = {5121: ("B", 1), 5123: ("H", 2), 5125: ("I", 4), 5126: ("f", 4)}[a["componentType"]]
        v = s.j["bufferViews"][a["bufferView"]]
        from_, step = v.get("byteOffset", 0) + a.get("byteOffset", 0), v.get("byteStride", k * size)
        return [struct.unpack_from("<%d%s" % (k, kind), s.bin, from_ + i * step) for i in range(a["count"])]

    def parts(s):
        return {n["name"]: (n, s.j["meshes"][n["mesh"]]["primitives"]) for n in s.j["nodes"] if "mesh" in n}


class Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.d = cls.folder.name

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def script(self, text, *more, ok=True):
        r = subprocess.run([PROGRAM, "eval", "--json", *more, "-"], input=text, capture_output=True, text=True, cwd=self.d, timeout=100)
        self.assertIn(r.returncode, (0, 1), r.stdout + r.stderr)
        got = json.loads(r.stdout)
        self.assertEqual(got["ok"], ok, got)
        return got if ok else got["error"]

    def parts(self, text, *more):
        return self.script(text, *more)["parts"]

    def same_picture(self, path, want, scale=1.0, new=0):
        """Every corner has the UVs that one of the triangles `want` has at that place. `new`: so many corners are in none of them."""
        known = {}
        for t in want:
            for p, q in t:
                known.setdefault(tuple(round(x, 3) for x in p), set()).add(tuple(round(x, 3) for x in q))
        seen = 0
        for node, prims in Glb(path).parts().values():
            by = node.get("translation", [0, 0, 0])
            for p in prims:
                if "TEXCOORD_0" not in p["attributes"]:
                    continue
                g = Glb(path)
                for at, uv in zip(g.rows(p["attributes"]["POSITION"]), g.rows(p["attributes"]["TEXCOORD_0"])):
                    x, y, z = ((a + b) * scale for a, b in zip(at, by))
                    near = [q for d in range(27) for q in known.get((round(x + (d % 3 - 1) * 0.001, 3), round(-z + (d // 3 % 3 - 1) * 0.001, 3), round(y + (d // 9 - 1) * 0.001, 3)), ())]
                    if not near and new:
                        new -= 1
                        continue
                    self.assertTrue(any(abs(q[0] - uv[0]) < 0.003 and abs(q[1] - uv[1]) < 0.003 for q in near), (x, -z, y, uv, near))
                    seen += 1
        return seen


BODY = box((0, 0, 1), (1, 0.6, 2), 4, (0, 0, 0.5, 0.5))
HAT = ball((0, 0, 2.6), 0.4, 12, (0.55, 0.05, 0.95, 0.45))
SWORD = box((1.2, 0, 1), (0.1, 0.1, 1.5), 2, (0.1, 0.6, 0.4, 0.9))


class Split(Case):
    def setUp(self):
        self.all = BODY + HAT + SWORD
        random.Random(3).shuffle(self.all)
        write_glb(self.d + "/x.glb", self.all)

    def test_loose_pieces_come_largest_first(self):
        p = self.parts('_p = split(load("x.glb"))\nbody = _p[0]\nhat = _p[1]\nsword = _p[2]\nassert len(_p) == 3')
        self.assertTrue(all(q["watertight"] for q in p.values()), p)
        self.assertEqual([q["faces"] for q in p.values()], [len(BODY), len(HAT), len(SWORD)])
        self.assertAlmostEqual(p["body"]["volume"], 1.2, 3)

    def test_one_piece_gets_another_look_and_goes_to_roblox(self):
        self.script('_p = split(load("x.glb"))\nbody = _p[0]\nhat = _p[1] | mat("gold")\nsword = _p[2]', "--roblox", "--out", self.d + "/o.glb")
        g = Glb(self.d + "/o.glb")
        pictured = {n for n, (_, prims) in g.parts().items() if "baseColorTexture" in g.j["materials"][prims[0]["material"]].get("pbrMetallicRoughness", {})}
        self.assertEqual(set(g.parts()), {"body", "hat", "sword"})
        self.assertIn("body", pictured)
        self.assertIn("sword", pictured)
        self.assertNotIn("hat", pictured)
        self.assertGreater(self.same_picture(self.d + "/o.glb", self.all, STUD), 100)

    def test_boxes_that_stand_on_each_other_stay_apart_and_closed(self):
        write_glb(self.d + "/stack.glb", box((0, 0, 0.5), (1, 1, 1)) + box((0, 0, 1.5), (1, 1, 1)) + box((1, 0, 2.5), (1, 1, 1)))
        p = self.parts('_p = split(load("stack.glb"))\na = _p[0]\nb = _p[1]\nc = _p[2]\nassert len(_p) == 3')
        for q in p.values():
            self.assertTrue(q["watertight"])
            self.assertAlmostEqual(q["volume"], 1, 4)

    def test_sharp_creases_and_picture_areas(self):
        p = self.parts('_p = split(cyl(1, 2, segs=32), by="sharp")\nside = _p[0]\ntop = _p[1]\nassert len(_p) == 3\nassert len(split(box(1), "sharp")) == 6\nassert len(split(box(1), "sharp", angle=90)) == 1')
        self.assertEqual(p["side"]["faces"], 32)
        self.script('assert len(split(load("x.glb"), by="picture")) == 3')
        two = box((0, 0, 0), (1, 1, 1), 1, (0.1, 0.1, 0.2, 0.2)) + box((1, 0, 0), (1, 1, 1), 1, (0.6, 0.6, 0.7, 0.7)) + box((5, 0, 0), (1, 1, 1), 1, (0.6, 0.6, 0.7, 0.7))
        write_glb(self.d + "/two.glb", two)
        p = self.parts('_p = split(load("two.glb"), by="picture")\na = _p[0]\nassert len(_p) == 2')
        self.assertEqual(p["a"]["faces"], 24)

    def test_crumbs_join_the_nearest_piece(self):
        bits = [t for k in range(20) for t in box((0.7, 0, 0.1 + k * 0.04), (0.01, 0.01, 0.01))] + box((0, 0.42, 2.6), (0.01, 0.01, 0.01))
        write_glb(self.d + "/bits.glb", bits + self.all)
        p = self.parts('_p = split(load("bits.glb"), crumbs=0.01)\nbody = _p[0]\nhat = _p[1]\nassert len(_p) == 3\nassert len(split(load("bits.glb"))) == 24')
        self.assertEqual(p["body"]["faces"], len(BODY) + 240)
        self.assertEqual(p["hat"]["faces"], len(HAT) + 12)

    def test_weights_stay(self):
        script = 'rig = skeleton("biped", 1.8)\np = pose(rig, arm_l=40)\n'
        make = '_b = join(box(0.3, 0.2, 1, z0=0.5), box(0.2, 0.2, 0.25, z0=1.55)) | remesh(0.03) | bind(p)\n'
        whole = self.parts(script + make + "a = _b")["a"]
        p = self.parts(script + make + "_p = split(_b)\na = _p[0]\nb = _p[1]\nassert len(_p) == 2")
        self.assertEqual(p["a"]["faces"] + p["b"]["faces"], whole["faces"])
        for k, name in (("a", "min"), ("b", "max")):
            self.assertEqual(p[k]["bbox_" + name][2], whole["bbox_" + name][2])
        self.script(script + make + "_p = split(_b)\na = _p[0]\nb = clean(_p[1])", "--out", self.d + "/w.glb", "--scene")
        g = Glb(self.d + "/w.glb")
        for name, (_, prims) in g.parts().items():
            if name in "ab":
                self.assertIn("WEIGHTS_0", prims[0]["attributes"], name)

    def test_what_is_wrong_is_said(self):
        for call, word in (('split(box(1), by="material")', "parts=true"), ('split(box(1), by="picture")', "UVs"), ('split(box(1), by="colour")', "sharp"),
                           ("split(box(1), angle=20)", "by="), ('split(box(1), "sharp", angle=200)', "180"), ("split(box(1), crumbs=2)", "crumbs"),
                           ("split(3)", "mesh"), ("split(box(1), size=2)", "crumbs"), ("split(join())", "")):
            self.assertIn(word, self.script("_p = " + call, ok=False), call)

    def test_largest_first_counts_the_crumbs(self):
        p = self.parts("_p = split(join(box(1), box(0.99, at=(3,0,0)), box(0.4, at=(4,0,0))), crumbs=0.1)\na = _p[0]\nb = _p[1]\nassert len(_p) == 2")
        self.assertEqual((p["a"]["faces"], p["b"]["faces"]), (12, 6))


class Take(Case):
    def test_a_base_plate_goes(self):
        write_glb(self.d + "/plate.glb", BODY + box((0, 0, -0.06), (3, 3, 0.1)))
        for which in ("box=((-2,-2,-0.2),(2,2,-0.001))", "near=(1.4,1.4,0)", "ball=((0,0,-0.06),1.6), box=((-9,-9,-9),(9,9,-0.0001))"):
            p = self.parts('a = load("plate.glb") | take(%s, invert=true)' % which)["a"]
            self.assertEqual(p["bbox_max"][:2], [0.5, 0.3], which)
        p = self.parts('a = load("plate.glb") | take(near=(1.4,1.4,0))')["a"]
        self.assertEqual((p["faces"], p["watertight"]), (12, True))

    def test_facing_and_closing(self):
        p = self.parts('a = take(box(1), facing=up)\nb = take(box(1), facing="up", invert=true)\nc = take(box(1), facing=(0,0,1), invert=true, close=true)')
        self.assertEqual([p[k]["faces"] for k in "abc"], [1, 5, 6])
        self.assertFalse(p["b"]["watertight"])
        self.assertTrue(p["c"]["watertight"])
        self.assertAlmostEqual(p["c"]["volume"], 1, 6)

    def test_a_ring_is_closed_as_a_ring(self):
        p = self.parts("a = pipe(1, 0.5, 1, segs=24) | take(facing=down, invert=true, close=true)\nb = pipe(1, 0.5, 1, segs=24)")
        self.assertTrue(p["a"]["watertight"])
        self.assertAlmostEqual(p["a"]["volume"], p["b"]["volume"], 5)

    def test_closing_leaves_old_holes_and_keeps_the_picture(self):
        open_top = [t for t in box((0, 0, 0.5), (1, 1, 1), 4) if not all(p[2] > 0.999 for p, _ in t)]
        write_glb(self.d + "/cup.glb", open_top)
        a = self.script('a = load("cup.glb") | take(facing=down, invert=true, close=true)', "--out", self.d + "/c.glb")["parts"]["a"]
        self.assertEqual(a["boundary_edges"], 16)
        self.assertGreater(self.same_picture(self.d + "/c.glb", [t for t in open_top if not all(p[2] < 0.001 for p, _ in t)], new=32), 50)

    def test_what_is_wrong_is_said(self):
        for call, word in (("", "box="), ("box=(1,2,3)", "corners"), ("ball=((0,0,0),-1)", "radius"), ("near=5", "point"), ("facing=sideways", "up"),
                           ("box=((8,8,8),(9,9,9))", "goes from"), ("box=((-8,-8,-8),(9,9,9)), invert=true", "nothing is left"), ("near=(0,0,0), angle=4", "facing=")):
            self.assertIn(word, self.script("a = box(1) | take(%s)" % call, ok=False), call)

    def test_near_a_notch_is_not_on_the_sheet(self):
        p = self.parts("a = mesh([(2,0,0),(1,1,0),(2,2,0),(0,2,0),(0,0,0)],[(0,1,2,3,4)])\n_j = join(a, box(0.2, at=(1.8,1,0.2)))\nb = take(_j, near=(1.8,1,0))\nc = take(_j, near=(0.5,1,0))")
        self.assertEqual((p["b"]["faces"], p["c"]["faces"]), (6, 1))


class Clean(Case):
    def test_a_messy_mesh_is_mended(self):
        r = random.Random(5)
        hat = HAT[:]
        hole = hat.pop(40)
        tris = [turned(t) if r.random() < 0.3 else t for t in BODY + hat] + [turned(t) for t in SWORD]
        tris += [BODY[3], BODY[60], turned(BODY[7]), (BODY[0][0], BODY[0][0], BODY[0][1])] + box((0, 0, 1), (0.2, 0.2, 0.2))
        tris = [tuple((tuple(x + r.uniform(-1e-5, 1e-5) for x in p), q) for p, q in t) for t in tris]
        r.shuffle(tris)
        write_glb(self.d + "/m.glb", tris)
        got = self.script('_c = clean(load("m.glb"))\nall = _c\n_p = split(_c)\nbody = _p[0]\nhat = _p[1]\nsword = _p[2]\nassert len(_p) == 3', "--out", self.d + "/m2.glb", "--scene")
        p = got["parts"]
        self.assertTrue(all(q["watertight"] for q in p.values()), p)
        self.assertEqual(p["all"]["faces"], len(BODY) + len(HAT) + len(SWORD))
        for name, volume in (("body", 1.2), ("sword", 0.015)):
            self.assertAlmostEqual(p[name]["volume"], volume, 3)
        self.assertGreater(p["hat"]["volume"], 0.2)
        self.assertGreater(self.same_picture(self.d + "/m2.glb", BODY + HAT + SWORD + [hole]), 500)

    def test_it_says_what_it_did(self):
        write_glb(self.d + "/n.glb", BODY + [BODY[0], turned(BODY[9])] + box((0, 0, 1), (0.2, 0.2, 0.2)))
        w = " ".join(self.script('a = clean(load("n.glb"))').get("warnings", []))
        self.assertIn("dropped 2 doubled faces", w)
        self.assertIn("dropped 1 piece hidden inside (12 faces)", w)
        self.assertIn("nothing to mend", " ".join(self.script("a = clean(box(1))").get("warnings", [])))

    def test_what_is_right_stays(self):
        p = self.parts('a = clean(box(1))\nb = box(1)\nc = plane(2, 2) | clean()\nd = join(box(1), box(1, at=(0,0,1))) | clean()\ne = sphere(1) | clean(holes=0)')
        self.assertEqual((p["a"]["faces"], p["a"]["volume"]), (6, 1))
        self.assertEqual(p["d"]["faces"], 12)
        self.assertTrue(p["e"]["watertight"])
        bowl = [t for t in ball((0, 0, 0), 1) if sum(p[2] for p, _ in t) < 0.001]
        write_glb(self.d + "/bowl.glb", bowl)
        p = self.parts('a = clean(load("bowl.glb"))\nb = clean(load("bowl.glb"), holes=1)')
        self.assertEqual(p["a"]["faces"], len(bowl))
        self.assertTrue(p["b"]["watertight"])

    def test_sheets_stay_as_they_are(self):
        sheet = [t for t in box((0, 0, 0), (1, 1, 1), 3) if all(p[2] > 0.499 for p, _ in t)]
        write_glb(self.d + "/one.glb", sheet)
        write_glb(self.d + "/both.glb", sheet + [turned(t) for t in sheet])
        p = self.parts('a = clean(load("one.glb"), holes=1)\nb = clean(load("both.glb"))')
        self.assertEqual((p["a"]["faces"], p["b"]["faces"]), (18, 36))

    def test_glass_keeps_what_is_inside(self):
        p = self.parts('_g = join(box(1), box(0.5)) | mat("glass")\na = clean(_g)\nb = clean(join(box(1), box(0.5)))')
        self.assertEqual((p["a"]["faces"], p["b"]["faces"]), (12, 6))

    def test_what_is_wrong_is_said(self):
        for call, word in (("weld=-1", "distance"), ("weld=5", "tenth"), ("holes=3", "share"), ("fill=1", "holes")):
            self.assertIn(word, self.script("a = box(1) | clean(%s)" % call, ok=False), call)

    def test_a_bar_seen_through_a_slot_stays(self):
        p = self.parts("""a = clean(join(box(6) - box(0.6,1,7,at=(1.5,0,0)), box(5,0.2,0.2)))
b = clean(join(box(6) - box(0.6,1,7,at=(1.5,0,0)), box(1,0.2,0.2,at=(-1,0,0))))
c = box(6) - box(0.6,1,7,at=(1.5,0,0))
d = clean(join(box(6) - box(0.6,1,7,at=(1.5,0,0)), box(1,0.2,0.2,at=(0.7,0,0))))""")
        self.assertEqual([p[k]["faces"] - p["c"]["faces"] for k in "abd"], [6, 0, 6])

    def test_a_shell_with_a_wall_across_it_is_left_alone(self):
        rooms = box((0, 0, 0), (1, 1, 1)) + [t for t in box((1, 0, 0), (1, 1, 1)) if not all(p[0] < 0.6 for p, _ in t)]
        write_glb(self.d + "/rooms.glb", rooms + box((0, 0, 0), (0.2, 0.2, 0.2)))
        self.assertEqual(self.parts('a = clean(load("rooms.glb"))')["a"]["faces"], len(rooms) + 12)

    def test_sealed_cavities_stay(self):
        self.script("a = box(6) - box(4)", "--out", self.d + "/hollow.glb")
        p = self.parts("""a = clean(box(6) - box(4))
b = load("hollow.glb") | clean()
c = load("hollow.glb") | scale(-1,1,1) | clean()
d = box(6) - box(4) | flip() | clean()
e = clean(join(box(6) - box(4), box(1)))
f = clean(join(box(6), box(3) - box(2)))
g = clean(join(box(9), box(6) - box(4) | move(20,0,0)))""")
        for k, volume in zip("abcdefg", (152, 152, 152, 152, 152, 216, 729 + 152)):
            self.assertAlmostEqual(p[k]["volume"], volume, 3, k)

    def test_shallow_solids_are_closed_and_sheets_are_not(self):
        got = self.script('a = box(1,1,0.001) | take(facing=up, invert=true) | clean(holes=1)\nb = plane(1,1) | take(facing=up) | rot(20,30,0) | clean(holes=1)\nc = clean(join(box(1,1,0.001) | take(facing=up, invert=true), box(1, at=(100,0,0))), holes=1, weld=0)')
        self.assertEqual((got["parts"]["a"]["faces"], got["parts"]["a"]["watertight"], got["parts"]["b"]["faces"]), (6, True, 1))
        self.assertEqual((got["parts"]["c"]["faces"], got["parts"]["c"]["watertight"]), (12, True))
        self.assertIn("closed 1 hole", " ".join(got["warnings"]))

    def test_holes_up_to_the_given_share_are_closed(self):
        p = self.parts("\n".join('%s = box(1) | take(facing=up, invert=true) | clean(%s)' % x for x in (("a", "holes=0.9"), ("b", "holes=0.82"), ("c", "holes=0.8"), ("d", ""))))
        self.assertEqual([p[k]["watertight"] for k in "abcd"], [True, True, False, False])


class Large(Case):
    def test_200000_triangles_take_seconds(self):
        tris = ball((0, 0, 1), 1, 200, (0, 0, 0.5, 0.5)) + ball((0, 0, 2.4), 0.3, 100, (0.5, 0.5, 1, 1)) + box((2, 0, 1), (0.2, 0.2, 2), 20, (0, 0.5, 0.5, 1))
        r = random.Random(1)
        tris = [turned(t) if r.random() < 0.1 else t for t in tris] + tris[:500]
        write_glb(self.d + "/big.glb", tris)
        self.assertGreater(len(tris), 200000)
        start = time.time()
        load = self.parts('a = load("big.glb")')
        loaded = time.time() - start
        start = time.time()
        p = self.parts('_p = split(clean(load("big.glb")))\na = _p[0]\nb = _p[1]\nc = _p[2]\nd = load("big.glb") | take(near=(2,0,1), invert=true)\nassert len(_p) == 3')
        took = time.time() - start
        self.assertTrue(all(p[k]["watertight"] for k in "abc"), p)
        self.assertGreater(load["a"]["faces"], 200000)
        print("load %.1f s, with clean, split and take %.1f s" % (loaded, took))
        self.assertLess(took, 60)

    def test_fine_detail_is_not_welded_away(self):
        fine = ball((0, 0, 0), 2, 200)
        write_glb(self.d + "/fine.glb", fine)
        p = self.parts('a = clean(load("fine.glb"))')["a"]
        self.assertEqual((p["faces"], p["watertight"]), (len(fine), True))


if __name__ == "__main__":
    unittest.main()
