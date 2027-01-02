#!/usr/bin/env python3
"""paint(): marks by place on one part, in pictures and read back from the pictures in a GLB and in the file for Roblox.
Run: BLEEDNER=path/to/bleedner python3 tests/render/test_paint.py. Needs no packages. About a minute."""
import json, os, struct, subprocess, tempfile, unittest, zlib
from itertools import accumulate
from pathlib import Path

PROGRAM = os.path.realpath(os.environ.get("BLEEDNER", "bleedner"))
ENV = {**{k: v for k, v in os.environ.items() if not k.startswith("BLEEDNER")}, "BLEEDNER_CACHE": "off"}
ROOM = tempfile.TemporaryDirectory(prefix="bleedner-paint-")
DIR = Path(ROOM.name)
WHITE = 'a = sphere(0.5, segs=32, at=(0,0,0.5)) | smooth(60) | mat(color="#ffffff", roughness=0.9)'
CUBE = 'a = box(1,1,1,at=(0,0,0.5)) | mat(color="#ffffff")'
LOOK = "\ncamera((%s), (0,0,0.5), fov=28)\nrender(size=(160,160), spp=16)\n"
FRONT, BACK = LOOK % "0,-4,0.5", LOOK % "0,4,0.5"
RED, BLUE, CLEAR = (255, 0, 0, 255), (0, 0, 255, 255), (0, 255, 0, 0)


def png(path, w, h, at):
    rows = b"".join(b"\0" + bytes(v for x in range(w) for v in at(x, y)) for y in range(h))
    part = lambda k, b: struct.pack(">I", len(b)) + k + b + struct.pack(">I", zlib.crc32(k + b))
    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + part(b"IDAT", zlib.compress(rows)) + part(b"IEND", b""))


png(DIR / "c.png", 32, 32, lambda x, y: (200, 60, 40, 255) if (x // 8 + y // 8) % 2 else (40, 60, 200, 255))
# Left half red, right half blue, nothing in the middle and in the top quarter.
png(DIR / "eye.png", 64, 64, lambda x, y: CLEAR if y < 16 or 24 <= x < 40 else RED if x < 32 else BLUE)


def unpng(raw):
    at, data = 8, b""
    while at < len(raw):
        n, kind = struct.unpack(">I4s", raw[at:at + 8])
        if kind == b"IHDR":
            w, h, _, form = struct.unpack(">IIBB", raw[at + 8:at + 18])
        if kind == b"IDAT":
            data += raw[at + 8:at + 8 + n]
        at += n + 12
    c = {2: 3, 6: 4}[form]
    data, out = zlib.decompress(data), []
    def rows(y):
        while len(out) <= y:
            at, row = len(out) * (w * c + 1), out[-1] if out else bytes(w * c)
            k, line = data[at], data[at + 1:at + 1 + w * c]
            if k == 0:
                new = line
            elif k == 2:
                new = bytes((v + b) & 255 for v, b in zip(line, row))
            elif k == 1:
                new = bytearray(w * c)
                for i in range(c):
                    new[i::c] = bytes(accumulate(line[i::c], lambda a, v: (a + v) & 255))
            else:
                new = bytearray(w * c)
                for i, v in enumerate(line):
                    a, b, d = new[i - c] if i >= c else 0, row[i], row[i - c] if i >= c else 0
                    p = a + b - d
                    new[i] = (v + ((a + b) // 2 if k == 3 else min((abs(p - a), 0, a), (abs(p - b), 1, b), (abs(p - d), 2, d))[2])) & 255
            out.append(new)
        return out[y]
    return w, h, lambda x, y: tuple(rows(y)[x * c:x * c + c])


def run(script, *args, ok=True):
    (DIR / "a.pipe").write_text(script)
    r = subprocess.run([PROGRAM, *args, "a.pipe"], cwd=DIR, env=ENV, capture_output=True, text=True)
    assert not ok or r.returncode == 0, r.stdout + r.stderr
    return r


def picture(script, *args):
    run(script, "render", "--cpu", "--out", "a.png", *args)
    return unpng((DIR / "a.png").read_bytes())[2]


def sub(a, b): return [x - y for x, y in zip(a, b)]
def dot(a, b): return sum(x * y for x, y in zip(a, b))
def cross(a, b): return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


class File:
    """A GLB, asked for the colour of its picture where a ray from outside meets the mesh."""
    def __init__(self, script, *args, file="a.glb", clear=False):
        self.said = run(script, "eval", "--out", file, *args)
        self.said = self.said.stdout + self.said.stderr
        raw = (DIR / file).read_bytes()
        n = struct.unpack_from("<I", raw, 12)[0]
        j, body = json.loads(raw[20:20 + n]), raw[28 + n:]
        view = lambda i: body[j["bufferViews"][i].get("byteOffset", 0):][:j["bufferViews"][i]["byteLength"]]
        def read(i, form, k):
            a = j["accessors"][i]
            return list(struct.iter_unpack(f"<{k}{form}", view(a["bufferView"])[a.get("byteOffset", 0):][:a["count"] * k * struct.calcsize(form)]))
        self.json, self.size, self.tris, seen = j, 0, [], {}
        for mesh in j["meshes"]:
            for p in mesh["primitives"]:
                m = j["materials"][p["material"]]["pbrMetallicRoughness"]
                pos, ix = read(p["attributes"]["POSITION"], "f", 3), [i for i, in read(p["indices"], "H" if j["accessors"][p["indices"]]["componentType"] == 5123 else "I", 1)]
                pos = [(x, -z, y) for x, y, z in pos]
                uv, im = None, None
                if clear:
                    m = j["materials"][p["material"]]["extensions"]["KHR_materials_transmission"]
                name = "transmissionTexture" if clear else "baseColorTexture"
                if name in m:
                    i = j["textures"][m[name]["index"]]["source"]
                    if i not in seen:
                        seen[i] = unpng(view(j["images"][i]["bufferView"]))
                    im, uv = seen[i], read(p["attributes"]["TEXCOORD_0"], "f", 2)
                    self.size = im[0]
                self.tris += [([pos[k] for k in ix[i:i + 3]], [uv[k] for k in ix[i:i + 3]] if uv else None, im) for i in range(0, len(ix), 3)]
        ps = [p for t in self.tris for p in t[0]]
        self.lo, self.hi = ([f(p[k] for p in ps) for k in range(3)] for f in (min, max))

    def at(self, x, z, side=-1):
        """The colour at (x, z) of the part's box, each 0 to 1, seen from y = side."""
        o = [self.lo[0] + x * (self.hi[0] - self.lo[0]), side * 1e3, self.lo[2] + z * (self.hi[2] - self.lo[2])]
        best = None
        for p, uv, im in self.tris:
            e, f = sub(p[1], p[0]), sub(p[2], p[0])
            h = cross([0, -side, 0], f)
            d = dot(e, h)
            if abs(d) < 1e-12:
                continue
            s = sub(o, p[0])
            u, q = dot(s, h) / d, cross(s, e)
            v, t = dot([0, -side, 0], q) / d, dot(f, q) / d
            if u >= -1e-6 and v >= -1e-6 and u + v <= 1 + 1e-6 and (best is None or t < best[0]):
                best = (t, u, v, uv, im)
        _, u, v, uv, im = best
        if im is None:
            return None
        a, b = (uv[0][k] * (1 - u - v) + uv[1][k] * u + uv[2][k] * v for k in (0, 1))
        return im[2](min(int(a * im[0]), im[0] - 1), min(int(b * im[1]), im[1] - 1))


def near(a, b, by=40): return all(abs(x - y) <= by for x, y in zip(a, b))


PLACES = [(a / 20 + 0.013, b / 20 + 0.011) for a in range(1, 19) for b in range(1, 19)]
W, R = (255, 255, 255), (255, 0, 0)
WALL = 'a = box(1,0.1,1,at=(0,0,0.5)) | mat(color="#ffffff", roughness=0.9)'
SPOT = ' | paint(color="#ff0000", at=(0.25,-0.43,0.5), size=0.2)'
EYE = ' | paint("eye.png", at=(0.2,0,0.5), size=0.24, side=front)'


class Paint(unittest.TestCase):
    def test_a_spot_is_in_its_place_in_all_three(self):
        for more in (["--fast"], []):
            p = picture(WHITE + SPOT + FRONT, *more)
            r, g, b = p(80 + 22, 80)
            self.assertGreater(r, g * 2 + 20, more)
            for x in (80, 58):
                r, g, b = p(x, 80)
                self.assertLess(abs(r - g), 12, more)
            r, g, b = picture(WHITE + SPOT + BACK, *more)(58, 80)
            self.assertLess(abs(r - g), 12, more)
        for more in ([], ["--roblox"]):
            f = File(WHITE + SPOT + "\n", *more)
            self.assertTrue(near(f.at(0.75, 0.5), (255, 0, 0)), more)
            for x, z, side in ((0.5, 0.5, -1), (0.25, 0.5, -1), (0.75, 0.8, -1), (0.75, 0.5, 1)):
                self.assertTrue(near(f.at(x, z, side), (255, 255, 255)), (more, x, z, side))

    def test_a_picture_keeps_its_way_up_and_its_holes(self):
        for more in ([], ["--roblox"]):
            f = File(WHITE + EYE + "\n", *more)
            self.assertTrue(near(f.at(0.7 - 0.08, 0.5), (255, 0, 0)), more)
            self.assertTrue(near(f.at(0.7 + 0.08, 0.5), (0, 0, 255)), more)
            self.assertTrue(near(f.at(0.7, 0.5), (255, 255, 255)), more)
            self.assertTrue(near(f.at(0.7 - 0.08, 0.5 + 0.1), (255, 255, 255)), more)
            self.assertTrue(near(f.at(0.7 - 0.08, 0.5, 1), (255, 255, 255)), more)

    def test_mirror_turns_the_picture_round(self):
        for more in ([], ["--roblox"]):
            f = File(WHITE + EYE[:-1] + ", mirror=x)\n", *more)
            self.assertTrue(near(f.at(0.3 + 0.08, 0.5), (255, 0, 0)), more)
            self.assertTrue(near(f.at(0.3 - 0.08, 0.5), (0, 0, 255)), more)
            self.assertTrue(near(f.at(0.7 - 0.08, 0.5), (255, 0, 0)), more)

    def test_edges_are_crisp(self):
        for more in ([], ["--roblox"]):
            f = File(CUBE + ' | paint(color="#000000", shape=[(-0.2,-0.2),(0.2,-0.2),(0.2,0.2),(-0.2,0.2)], at=(0,-0.5,0.5))\n', *more)
            self.assertEqual(f.size, 1024)
            line = [f.at(0.3 + (i - 60) / 2000, 0.5)[0] for i in range(120)]
            self.assertGreater(line[0], 240)
            self.assertLess(line[-1], 15)
            self.assertLess(sum(15 < v < 240 for v in line) / 2000 * 1024, 30)
            self.assertLess(len({v for v in line if 15 < v < 240}), 4, more)

    def test_a_gradient_runs_from_one_height_to_the_other(self):
        for more in ([], ["--roblox"]):
            f = File(CUBE + ' | paint(color="#000000", from=0.8, to=0.2)\n', *more)
            top, high, mid, low, foot = (f.at(0.5, z)[0] for z in (0.9, 0.7, 0.5, 0.3, 0.1))
            self.assertGreater(top, 250)
            self.assertLess(foot, 5)
            self.assertTrue(top > high > mid > low > foot)
            self.assertAlmostEqual(mid, 188, delta=6)
            self.assertTrue(near(f.at(0.5, 0.5, 1), f.at(0.5, 0.5), 3))

    def test_a_line_follows_the_surface(self):
        f = File(WHITE + ' | paint(color="#000000", line=[(-0.4,-0.3,0.5),(0.4,-0.3,0.5)], size=0.04)\n')
        for x in (0.15, 0.3, 0.5, 0.7, 0.85):
            self.assertLess(f.at(x, 0.5)[0], 40, x)
            self.assertGreater(f.at(x, 0.56)[0], 240, x)
        self.assertGreater(f.at(0.5, 0.5, 1)[0], 240)

    def test_a_hollow_part_is_painted_outside(self):
        f = File('a = sphere(0.5, segs=32, at=(0,0,0.5)) | shell(0.03) | smooth(60) | mat(color="#ffffff")' + EYE + "\n")
        self.assertTrue(near(f.at(0.62, 0.5), (255, 0, 0)))
        self.assertTrue(near(f.at(0.62, 0.5, 1), (255, 255, 255)))

    def test_large_and_tiny_parts(self):
        for k in (0.001, 200):
            for spot in (f'paint(color="#ff0000", at=({0.25 * k},{-0.5 * k},{0.5 * k}), size={0.2 * k})', f'paint(color="#ff0000", at=({0.25 * k},0,{0.5 * k}), size={0.2 * k}, side=front)'):
                f = File(f'a = box({k},{k},{k},at=(0,0,{k / 2})) | mat(color="#ffffff") | {spot}\n')
                self.assertTrue(near(f.at(0.75, 0.5), (255, 0, 0)), spot)
                self.assertTrue(near(f.at(0.4, 0.5), (255, 255, 255)), spot)

    def test_the_last_lies_on_top(self):
        two = ' | paint(color="#00ff00", at=(0,-0.5,0.5), size=%s) | paint(color="#0000ff", at=(0,-0.5,0.5), size=%s)\n'
        f = File(WHITE + two % (0.3, 0.1))
        self.assertTrue(near(f.at(0.5, 0.5), (0, 0, 255)))
        self.assertTrue(near(f.at(0.6, 0.5), (0, 255, 0)))
        self.assertTrue(near(File(WHITE + two % (0.1, 0.3)).at(0.5, 0.5), (0, 0, 255)))

    def test_soft_and_alpha(self):
        f = File(WHITE + ' | paint(color="#000000", at=(0,-0.5,0.5), size=0.4, soft=1)\n')
        a, b, c = (f.at(x, 0.5)[0] for x in (0.5, 0.6, 0.68))
        self.assertTrue(a < 20 < b < 240 <= c + 10)
        self.assertAlmostEqual(File(WHITE + ' | paint(color="#000000", at=(0,-0.5,0.5), size=0.4, alpha=0.5)\n').at(0.5, 0.5)[0], 188, delta=6)

    def test_it_goes_along_when_the_part_moves(self):
        for move, x, z in (("move(3,1,2)", 0.75, 0.5), ("scale(2,2,2)", 0.75, 0.5), ("rot(0,90,0)", 0.5, 0.25), ("scale(-1,1,1)", 0.25, 0.5), ("rot(0,90,0) | scale(2,2,2) | move(1,1,1)", 0.5, 0.25)):
            f = File(WHITE + SPOT + f" | {move}\n")
            self.assertTrue(near(f.at(x, z), (255, 0, 0)), move)
            self.assertTrue(near(f.at(1 - x, 1 - z), (255, 255, 255)), move)

    def test_copies_share_a_picture_and_each_has_its_own_paint(self):
        s = "\n".join(f'{n} = {WHITE[4:]}{SPOT} | move({i * 2},0,0)' for i, n in enumerate("abc")) + "\n"
        self.assertEqual(len(File(s, "--roblox").json["images"]), 1)
        self.assertEqual(len(File(s.replace("size=0.2", "size=0.3", 1), "--roblox").json["images"]), 2)

    def test_over_a_pattern_and_over_a_picture(self):
        for under in ('mat("x", shader="bricks")', 'mat("gold")', 'unwrap() | mat(texture="c.png")', 'mat(texture="c.png", tscale=0.5)'):
            f = File(WHITE.split(" | mat")[0] + f" | {under}" + SPOT.replace("#ff0000", "#00ff00") + "\n")
            self.assertTrue(near(f.at(0.75, 0.5), (0, 255, 0)), under)
            self.assertFalse(near(f.at(0.5, 0.5), (0, 255, 0)), under)

    def test_a_picture_on_uvs_stays_where_it_was(self):
        box = 'a = box(1,1,1,at=(0,0,0.5)) | unwrap() | mat(texture="c.png")'
        plain, f = File(box + "\n"), File(box + ' | paint(color="#00ff00", at=(0,-0.5,0.5), size=0.1)\n')
        at = [(x / 20, z / 20) for x in range(2, 19, 2) for z in range(2, 7)]
        self.assertGreater(sum(near(plain.at(*p), f.at(*p)) for p in at), len(at) * 0.85)
        self.assertIn("holes", File(box.replace("c.png", "eye.png") + ' | paint(color="#00ff00", at=(0,-0.5,0.5), size=0.1)\n', "--roblox").said)
        self.assertIn("holes", File(box.replace("c.png", "eye.png") + ' | paint(color="#00ff00", at=(0,-0.5,0.5), size=0.1)\n').said)

    def test_bent_with_a_skeleton(self):
        s = '_s = skeleton([("root",(0,0,0),(0,0,0.5)),("tip",(0,0,0.5),(0,0,1),"root")])\n'
        s += WHITE + SPOT + ' | bind(pose(_s, tip=(0,40,0)))'
        said = run(s + FRONT, "render", "--cpu", "--fast", "--out", "a.png", ok=False)
        self.assertEqual(said.returncode, 0, said.stdout + said.stderr)
        p = unpng((DIR / "a.png").read_bytes())[2]
        red = [(x, y) for x in range(160) for y in range(160) if p(x, y)[0] > p(x, y)[1] * 2 + 20]
        self.assertGreater(len(red), 100)
        for more in ([], ["--roblox"]):
            f = File(s.replace("tip=(0,40,0)", "tip=(0,40*t,0)") + "\nrender(frames=3)\n", *more)
            self.assertEqual(len(f.json["skins"]), 1)
            self.assertTrue(near(f.at(0.75, 0.5), (255, 0, 0)), more)
            self.assertTrue(near(f.at(0.25, 0.5), (255, 255, 255)), more)

    def test_paint_on_a_part_with_a_shape(self):
        s = 'a = box(1,1,1) | morph("lift", to=box(1,1,1,at=(0,0,2)), by=1) | mat(color="#ffffff") | paint(color="#ff0000", at=(0,-0.5,2), size=0.3)\n'
        for more in ([], ["--roblox"]):
            f = File(s, *more)
            self.assertTrue(near(f.at(0.5, 0.5), (255, 0, 0)), more)
            self.assertTrue(near(f.at(0.5, 0.8), (255, 255, 255)), more)
            self.assertTrue(near(f.at(0.5, 0.5, 1), (255, 255, 255)), more)
        f = File(s)
        self.assertEqual(len(f.json["meshes"][0]["primitives"][0]["targets"]), 1)
        self.assertAlmostEqual(f.hi[2], 0.5, places=5)

    def test_mirror_is_a_true_reflection(self):
        box = 'a = box(1,1,1) | mat(color="#ffffff")'
        f = File(box + ' | paint(color="#ff0000", shape=[(0,0),(0.15,0),(0.15,0.15),(0,0.15)], at=(0,0,0.25), side=front, mirror=z)\n')
        for x, z, red in ((0.57, 0.82, 1), (0.57, 0.18, 1), (0.43, 0.18, 0), (0.57, 0.32, 0), (0.57, 0.68, 0)):
            self.assertTrue(near(f.at(x, z), (255, 0, 0) if red else (255, 255, 255)), (x, z))
        for mark in ('"eye.png", at=(0.2,-0.2,0.25), size=0.24', 'color="#ff0000", shape=[(0,0),(0.2,0),(0,0.2)], at=(0.2,-0.2,0.25)'):
            for side, turn, turned in (("front", "", "xyz"), ("top", " | rot(90,0,0)", "xzy"), ("right", " | rot(0,0,-90)", "yxz"), ("(0.2,-1,-0.3)", "", "xyz")):
                once = File(f"{box} | paint({mark}, side={side}){turn}\n")
                seen = {(a, b, face): once.at(a, b, face) for a, b in PLACES for face in (-1, 1)}
                seen = {(a, b, face): p for (a, b, face), p in seen.items() if p[1] < 30
                        and all(near(p, once.at(a + x, b + z, face), 5) for x in (-0.004, 0.004) for z in (-0.004, 0.004))}
                self.assertGreater(len(seen), 3, (mark, side))
                for name, axis in zip("xyz", turned):
                    both = File(f"{box} | paint({mark}, side={side}, mirror={name}){turn}\n")
                    for (a, b, face), p in seen.items():
                        q = both.at(1 - a if axis == "x" else a, 1 - b if axis == "z" else b, -face if axis == "y" else face)
                        self.assertTrue(near(p, q, 60), (mark, side, name, a, b, p, q))

    def test_it_covers_glass(self):
        s = 'a = box(1,1,1) | mat("glass") | paint(color="#ff0000", at=(0,0,0), size=0.4, side=front)\n'
        f = File(s, clear=True)
        self.assertLess(f.at(0.5, 0.5)[0], 5)
        self.assertGreater(f.at(0.5, 0.9)[0], 250)
        self.assertGreater(f.at(0.5, 0.5, 1)[0], 250)
        self.assertTrue(near(File(s).at(0.5, 0.5), (255, 0, 0)))
        f = File(s, "--roblox")
        self.assertEqual(f.json["materials"][0]["alphaMode"], "BLEND")
        self.assertIn("AlphaMode", f.said)
        self.assertEqual(f.json["materials"][0]["pbrMetallicRoughness"]["baseColorFactor"][3], 1)
        self.assertEqual(f.at(0.5, 0.5)[3], 255)
        self.assertAlmostEqual(f.at(0.5, 0.9)[3], 77, delta=2)
        bare = File('a = box(1,1,1) | mat("glass")\n', "--roblox").json["materials"][0]
        self.assertAlmostEqual(bare["pbrMetallicRoughness"]["baseColorFactor"][3], 0.3, places=3)

    def test_a_key_colour_is_clear(self):
        part = lambda k, b: struct.pack(">I", len(b)) + k + b + struct.pack(">I", zlib.crc32(k + b))
        for bits, kind, key, pixel in ((8, 2, (0, 255, 0), lambda on: (0, 255, 0) if on else (255, 0, 0)), (16, 2, (0, 258, 0), lambda on: (0, 258, 0) if on else (65535, 259, 0)), (8, 0, (9,), lambda on: (9,) if on else (0,))):
            form = ">" + ("B" if bits == 8 else "H") * len(key)
            rows = b"".join(b"\0" + b"".join(struct.pack(form, *pixel(x < 16)) for x in range(33)) for _ in range(33))
            (DIR / "key.png").write_bytes(b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", 33, 33, bits, kind, 0, 0, 0))
                                          + part(b"tRNS", struct.pack(">" + "H" * len(key), *key)) + part(b"IDAT", zlib.compress(rows)) + part(b"IEND", b""))
            for more in ([], ["--roblox"]):
                f = File(CUBE + ' | paint("key.png", at=(0,-0.5,0.5), size=0.4)\n', *more)
                self.assertTrue(near(f.at(0.4, 0.5), (255, 255, 255)), (bits, kind, more))
                self.assertTrue(near(f.at(0.6, 0.5), (255, 0, 0) if kind else (0, 0, 0)), (bits, kind, more))

    def test_join_says_that_paint_is_lost(self):
        one, two = 'box(1,1,1,at=(-1,0,0))', 'box(1,1,1,at=(1,0,0))'
        dot = ' | paint(color="#ff0000", at=(%s,-0.5,0), size=0.4)'
        for s, warns in ((f"join({one}, {two}{dot % 1})", True), (f"join([{one}, {two}{dot % 1}])", True), (f"join({one}{dot % -1}, {two})", False), (f"join({one}, {two}){dot % 1}", False)):
            self.assertEqual("paint() after join()" in File(f"a = {s}\n").said, warns, s)

    def raw(self, script):
        run(script + "\n", "eval", "--out", "a.glb")
        return (DIR / "a.glb").read_bytes()

    def sees(self, marks, places, wall=WALL, *more):
        f = File(wall + marks + "\n", *more)
        for (x, z), c in places.items():
            self.assertTrue(near(f.at(x, z), c), (marks, x, z, f.at(x, z), c))

    def test_a_list_of_lines(self):
        for side in ("", ", side=front"):
            three = ' | paint(color="#ff0000", line=[[(x,-0.05,0.2),(x,-0.05,0.8)] for x in (-0.3,0,0.3)], size=%s' + side + ")"
            self.sees(three % "0.1", {(0.2, 0.5): R, (0.5, 0.5): R, (0.8, 0.5): R, (0.35, 0.5): W, (0.5, 0.9): W})
            self.sees(three % "[0.02,0.1,0.2]", {(0.16, 0.5): W, (0.46, 0.5): R, (0.42, 0.5): W, (0.72, 0.5): R})
        self.sees(' | paint(color="#ff0000", line=[[(-0.4,-0.05,z),(-0.1,-0.05,z)] for z in (0.3,0.7)], size=0.1, mirror=x, alpha=[1,0])', {(0.25, 0.3): R, (0.75, 0.3): R, (0.5, 0.3): W, (0.25, 0.7): W})
        one = ' | paint(color="#ff0000", line=[(-0.3,-0.05,0.5),(0.3,-0.05,0.5)], size=0.1)'
        self.assertEqual(*(self.raw(WALL + s) for s in (one, one.replace("line=[", "line=[[").replace("], size", "]], size"))))
        self.sees(' | paint(color="#ff0000", line=[(0.4*cos(i/100),-0.05,0.5+0.4*sin(i/100)) for i in range(629)], size=0.06)', {(0.5, 0.9): R, (0.1, 0.5): R, (0.5, 0.5): W, (0.785, 0.785): R})
        for bad in ("[[(0,0,0)],[(0,0,1),(1,0,1)]]", "[[],[]]", "3", "[[1,2],[(0,0,0),(0,0,1)]]"):
            self.assertIn("line= is a list of 2 points", run(f'{WALL} | paint(color="#f00", line={bad}, size=0.1)', "eval", ok=False).stderr, bad)
        self.assertIn("2 numbers for 3 places", run(WALL + three % "[1,2]", "eval", ok=False).stderr)

    def test_turned_wide_and_square_marks(self):
        at = ' | paint(color="#ff0000", at=(0,-0.05,0.5), '
        for more in ([], ["--roblox"]):
            self.sees(at + "size=(0.8,0.2))", {(0.85, 0.5): R, (0.5, 0.57): R, (0.8, 0.57): W, (0.5, 0.65): W}, WALL, *more)
            self.sees(at + "size=(0.8,0.2), form=box)", {(0.85, 0.5): R, (0.85, 0.57): R, (0.5, 0.65): W}, WALL, *more)
            self.sees(at + "size=(0.8,0.2), form=box, rot=45, side=front)", {(0.75, 0.75): R, (0.25, 0.25): R, (0.25, 0.75): W, (0.85, 0.5): W}, WALL, *more)
            self.sees(at + "shape=[(-0.1,-0.1),(0.1,-0.1),(0,0.1)], size=3, rot=180, side=front)", {(0.3, 0.75): R, (0.3, 0.25): W, (0.5, 0.3): R}, WALL, *more)
        self.sees(' | paint(color="#ff0000", at=[(-0.3,-0.05,0.5),(0.3,-0.05,0.5)], size=[0.1,(0.1,0.6)], rot=[0,90], alpha=[1,1], form=box)', {(0.2, 0.5): R, (0.2, 0.6): W, (0.95, 0.5): R, (0.8, 0.6): W})
        self.sees(at + "size=0.4, rot=30)", {(0.5, 0.65): R, (0.5, 0.75): W})
        soft = File(WALL + at + "size=(0.8,0.79), soft=1)")
        self.assertTrue(near(soft.at(0.5, 0.5), R) and 60 < soft.at(0.7, 0.5)[1] < 245)
        eye = ' | paint("eye.png", at=(0,-0.05,0.5), size=%s, side=front%s)'
        self.sees(eye % ("(0.8,0.2)", ""), {(0.15, 0.5): R, (0.85, 0.5): (0, 0, 255), (0.15, 0.65): W})
        self.sees(eye % ("0.8", ", rot=90"), {(0.5, 0.15): R, (0.5, 0.85): (0, 0, 255)})
        self.assertEqual(*(self.raw(WALL + eye % ("0.4", s)) for s in ("", ", rot=0")))

    def test_letters_on_a_part(self):
        for side in ("", ", side=front"):
            self.sees(f' | paint(color="#ff0000", text="L", at=(0,-0.05,0.5), size=0.7{side})', {(0.3, 0.5): R, (0.7, 0.2): R, (0.22, 0.8): W, (0.3, 0.9): W, (0.6, 0.5): W, (0.5, 0.8): W})
        self.sees(' | paint(color="#ff0000", text="I", at=[(-0.3,-0.05,0.5),(0.2,-0.05,0.5)], size=[0.4,0.6], rot=[0,90])', {(0.2, 0.5): R, (0.8, 0.5): R, (0.7, 0.7): W})
        self.assertIn("one thing at a time", run(WALL + ' | paint(color="#f00", text="A", at=(0,0,0), size=1, shape=[(0,0),(1,0),(0,1)])', "eval", ok=False).stderr)
        self.assertIn("how high its capitals", run(WALL + ' | paint(color="#f00", text="A", at=(0,0,0))', "eval", ok=False).stderr)

    def test_a_mark_whose_middle_lies_beside_the_part(self):
        ring = "a = (cyl(0.5,0.1) | cut(cyl(0.2,1)) | rot(90,0,0) | move(0,0,0.5) | mat(color=\"#ffffff\"))"
        mark = ' | paint(color="#ff0000", at=(0,0,0.5), size=(0.7,0.7001), form=box, side=front)'
        self.sees(mark, {(0.5, 0.8): R, (0.2, 0.5): R, (0.5, 0.95): W}, ring)
        self.assertIn("has nothing at", run(ring + mark.replace("0.7", "0.2"), "eval", ok=False).stderr)

    def test_any_number_of_threads(self):
        s = WHITE + SPOT + EYE + FRONT
        files = []
        for n in (1, 5):
            t = s.replace("spp=16", f"spp=16, threads={n}")
            run(t, "render", "--cpu", "--out", "t.png")
            run(t, "eval", "--roblox", "--out", "t.glb")
            files.append(((DIR / "t.png").read_bytes(), (DIR / "t.glb").read_bytes()))
        self.assertEqual(*files)

    def test_what_has_no_paint_has_no_picture(self):
        f = File(WHITE + '\nb = box(1,1,1,at=(3,0,0.5)) | mat("x", shader="bricks")\n', "--scene")
        self.assertNotIn("images", f.json)
        self.assertEqual(len(File(WHITE + SPOT + "\nb = box(1,1,1,at=(3,0,0.5)) | color(1,0,0)\n", "--scene").json["images"]), 1)

    def test_says_what_to_write(self):
        for bad, word in (('paint()', "at="), ('paint(at=(0,-0.5,0.5), size=0.1)', "color="), ('paint(color="#ff0000", at=(0,-0.5,0.5))', "size"),
                          ('paint(color="#ff0000", at=(0,-0.5,0.5), size=-1)', "above 0"), ('paint(color="#ff0000", at=(0,-0.5,0.5), size=1, soft=2)', "soft="),
                          ('paint(color="#ff0000", at=(0,-0.5,0.5), size=1, alpha=3)', "alpha="), ('paint(color="#ff0000", from=1)', "to="),
                          ('paint(color="#ff0000", from=1, to=1)', "differ"), ('paint("eye.png", at=(5,0,0), size=0.1, side=front)', "has nothing at"),
                          ('paint("eye.png", at=(0,0,0.5), size=0.1, side=north)', "front"), ('paint("#ff0000", at=(0,0,0.5), size=0.1)', "color="),
                          ('paint("eye.png", at=(0,0,0.5), size=0.1, mirror=w)', "mirror="), ('paint(color="#ff0000", shape=[(0,0),(1,0)], at=(0,0,0))', "3 points"),
                          ('paint(color="#ff0000", line=[(0,0,0)], size=0.1)', "line="), ('paint("eye.png", shape=[(0,0),(1,0),(1,1)], at=(0,0,0))', "one thing"),
                          ('paint("none.png", at=(0,0,0.5), size=0.1)', "none.png"), ('paint(color="#ff0000", at=(0,-0.5,0.5), size=0.1, colour=1)', "colour")):
            r = run(f"{WHITE} | {bad}\n", "eval", "--out", "b.glb", ok=False)
            self.assertEqual(r.returncode, 1, (bad, r.stdout + r.stderr))
            self.assertIn(word, r.stdout + r.stderr, bad)
        said = lambda s: (lambda r: r.stdout + r.stderr)(run(WHITE + s + "\n", "eval", "--out", "b.glb"))
        self.assertIn("not on the part", said(' | paint(color="#ff0000", at=(0,-2,0.5), size=0.1)'))
        self.assertIn("first copy", said(SPOT + " | array(3, (2,0,0))"))
        self.assertNotIn("warning", said(SPOT))


if __name__ == "__main__":
    unittest.main()
