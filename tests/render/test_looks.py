#!/usr/bin/env python3
"""Patterns with a relief (cracks to bark), materials over others, pictures round round parts, and metal brushed round.
Run: BLEEDNER=path/to/bleedner python3 tests/render/test_looks.py. Needs no packages. About half a minute."""
import json, os, struct, subprocess, tempfile, unittest, zlib
from pathlib import Path

PROGRAM = os.path.realpath(os.environ.get("BLEEDNER", "bleedner"))
ENV = {**{k: v for k, v in os.environ.items() if not k.startswith("BLEEDNER")}, "BLEEDNER_CACHE": "off"}
ROOM = tempfile.TemporaryDirectory(prefix="bleedner-looks-")
DIR = Path(ROOM.name)
KINDS = "cracks rust timber veins bricks cobbles tiles shingles bark".split()
END = "\ncamera((0,-4,1.2), (0,0,0.5), fov=28)\nrender(size=(96,96), spp=8)\n"
SET = 'texture="c.png", normal_tex="n.png"'


def png(path, w, h, at):
    rows = b"".join(b"\0" + bytes(v for x in range(w) for v in at(x, y)) for y in range(h))
    part = lambda k, b: struct.pack(">I", len(b)) + k + b + struct.pack(">I", zlib.crc32(k + b))
    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress(rows)) + part(b"IEND", b""))


png(DIR / "c.png", 32, 32, lambda x, y: (200, 60, 40) if (x // 8 + y // 8) % 2 else (40, 60, 200))
png(DIR / "n.png", 32, 32, lambda x, y: (128 + (40 if x % 8 < 2 else -40 if x % 8 > 5 else 0), 128, 245))


def run(*args, ok=True):
    r = subprocess.run([PROGRAM, *args], cwd=DIR, env=ENV, capture_output=True, text=True)
    assert not ok or r.returncode == 0, r.stdout + r.stderr
    return r


def picture(script, *args):
    """Width, and the brightness of the pixels."""
    (DIR / "a.pipe").write_text(script)
    run("render", "--cpu", "--out", "a.png", *args, "a.pipe")
    raw, at, data = (DIR / "a.png").read_bytes(), 8, b""
    while at < len(raw):
        n, kind = struct.unpack(">I4s", raw[at:at + 8])
        if kind == b"IHDR":
            w, h = struct.unpack(">II", raw[at + 8:at + 16])
        if kind == b"IDAT":
            data += raw[at + 8:at + 8 + n]
        at += n + 12
    data, out, row = zlib.decompress(data), [], [0] * (w * 3)
    for y in range(h):
        k, line, new = data[y * (w * 3 + 1)], data[y * (w * 3 + 1) + 1:(y + 1) * (w * 3 + 1)], []
        for i, v in enumerate(line):
            a, b, c = new[i - 3] if i > 2 else 0, row[i], row[i - 3] if i > 2 else 0
            p = a + b - c
            new.append((v + (0, a, b, (a + b) // 2, min((abs(p - a), 0, a), (abs(p - b), 1, b), (abs(p - c), 2, c))[2])[k]) & 255)
        out += [sum(new[i:i + 3]) / 3 for i in range(0, w * 3, 3)]
        row = new
    return w, out


def model(script, *args):
    """The JSON of the GLB, and the UVs of its first mesh."""
    (DIR / "a.pipe").write_text(script)
    r = run("eval", "--out", "a.glb", *args, "a.pipe")
    raw = (DIR / "a.glb").read_bytes()
    n = struct.unpack_from("<I", raw, 12)[0]
    j, body = json.loads(raw[20:20 + n]), raw[28 + n:]
    at = j["meshes"][0]["primitives"][0]
    def read(i, form, k):
        a = j["accessors"][i]
        v = j["bufferViews"][a["bufferView"]]
        return list(struct.iter_unpack(f"<{k}{form}", body[v.get("byteOffset", 0) + a.get("byteOffset", 0):][:a["count"] * k * struct.calcsize(form)]))
    uv = read(at["attributes"]["TEXCOORD_0"], "f", 2) if "TEXCOORD_0" in at["attributes"] else None
    short = j["accessors"][at["indices"]]["componentType"] == 5123
    ix = [i for i, in read(at["indices"], "H" if short else "I", 1)]
    return j, uv, read(at["attributes"]["POSITION"], "f", 3), [ix[i:i + 3] for i in range(0, len(ix), 3)], r.stdout + r.stderr


class Looks(unittest.TestCase):
    def test_each_pattern_shows(self):
        plain = picture('a = sphere(0.5,at=(0,0,0.5)) | mat(color="#808080")' + END)[1]
        seen = {}
        for k in KINDS:
            for more in ([], ["--fast"]):
                w, p = picture(f'a = sphere(0.5,at=(0,0,0.5)) | mat("x", shader="{k}")' + END, *more)
                self.assertGreater(sum(abs(a - b) for a, b in zip(p, plain)) / len(p), 1, k)
                if not more:
                    seen[k] = p
        self.assertEqual(len({tuple(p) for p in seen.values()}), len(KINDS))

    def test_on_what_has_no_flat_sides(self):
        for k in KINDS:
            w, p = picture(f'a = icosphere(0.5,3,at=(0,0,0.5)) | deform("noise", amount=0.15, scale=2) | mat("x", shader="{k}")' + END)
            mid = [p[y * w + x] for y in range(38, 58) for x in range(38, 58)]
            self.assertGreater(max(mid) - min(mid), 3, k)

    def test_the_same_all_round(self):
        # Turned by a third the rows of a column still close: no gap or seam where they begin.
        for k in ("cobbles", "bark", "cracks"):
            light = [sum(picture(f'a = cyl(0.4,1,segs=96,at=(0,0,0.5)) | mat("x", shader="{k}")\nworld(color=(1,1,1), strength=1)\ncamera(({x},{y},0.5), (0,0,0.5), fov=14)\nrender(size=(64,64), spp=8, ground=false, studio=false)\n')[1]) / 4096
                     for x, y in ((0, -4), (-4, 0.01), (0, 4), (4, 0))]
            self.assertLess(max(light) - min(light), 0.25 * max(light), k)

    def test_dark_marble(self):
        end = '\nworld(color=(1,1,1), strength=1)\ncamera((0,-4,0.5), (0,0,0.5), fov=12)\nrender(size=(64,64), spp=16, ground=false)\n'
        for a, b in (("#f0efe9", "#303640"), ("#101214", "#e0dccf")):
            p = sorted(picture(f'a = box(1,1,1,at=(0,0,0.5)) | mat("x", shader="veins", color="{a}", color2="{b}")' + end)[1])
            self.assertGreater(abs(p[-20] - p[20]), 25)  # both ground and veins are there

    def test_any_number_of_threads(self):
        s = "".join(f'a{i} = box(0.3,0.3,0.3,at=({i}*0.35-1.4,0,0.5)) | mat("x", shader="{k}") | over("moss", color="#506030", where="{w}")\n'
                    for i, (k, w) in enumerate(zip(KINDS, "patches edges gaps up top bottom patches edges gaps".split()))) + END
        for n in (1, 5):
            (DIR / "t.pipe").write_text(s.replace("spp=8", f"spp=8, threads={n}"))
            run("render", "--cpu", "--out", f"t{n}.png", "t.pipe")
        self.assertEqual((DIR / "t1.png").read_bytes(), (DIR / "t5.png").read_bytes())

    def test_cracks_glow(self):
        s = 'a = box(1,1,1,at=(0,0,0.5)) | mat("x", shader="cracks"%s)\nworld(color=(0,0,0), strength=0)' + END
        self.assertLess(max(picture(s % "")[1]), 40)
        self.assertGreater(max(picture(s % ", emission=8")[1]), 120)

    def test_layers(self):
        box = 'a = box(1,1,1,at=(0,0,0.5)) | mat(color="#f0f0f0")%s' + END
        black = ' | over("x", color="#000000", where="%s", much=%s)'
        none = sum(picture(box % "")[1])
        for where in ("patches", "top", "bottom"):
            some, all_ = (none - sum(picture(box % (black % (where, much)))[1]) for much in (0.5, 1))
            self.assertGreater(some, 0, where)
            self.assertGreater(all_, some, where)
        r = lambda s: ((DIR / "a.pipe").write_text(s), run("eval", "--out", "a.glb", "a.pipe", ok=False))[1]
        for bad in ('over("x", where="left")', 'over("x", much=2)', 'over("x", texture="c.png")', 'over("rust") | over("rust") | over("rust") | over("rust")'):
            self.assertNotEqual(r(f"a = box(1,1,1) | mat(color=(1,0,0)) | {bad}\n").returncode, 0, bad)

    def test_pictures_go_round(self):
        for part in ("sphere(0.5)", "cyl(0.4,1)", "cone(0.5,0.1,1)", "torus(0.5,0.15)", "revolve([(0,0),(0.4,0),(0.3,0.5),(0.4,1),(0,1)])",
                     "tube([(0,0,0),(0,0,1),(1,0,1.5)], r=0.2)", "sphere(0.5) | rot(40,20,0)", "sphere(0.5) | scale(1,0.8,0.7)"):
            _, uv, pos, tris, _ = model(f"a = {part} | mat({SET})\n")
            self.assertIsNotNone(uv, part)
            # Points that are there twice, as a seam has them, have the same place in a tile.
            at, whole = {}, 0
            for t in tris:
                a, b, c = (uv[i] for i in t)
                for p, q in ((a, b), (b, c), (c, a)):
                    self.assertLess(abs(p[0] - q[0]), 1, part)  # no triangle goes back over the whole picture
            for p, q in zip(pos, uv):
                at.setdefault(tuple(round(x, 5) for x in p), []).append(q)
            for l in at.values():
                whole += any(abs(l[0][0] - q[0]) > 0.5 and abs((l[0][0] - q[0]) - round(l[0][0] - q[0])) < 1e-3 and abs(l[0][1] - q[1]) < 1e-3 for q in l)
            self.assertGreater(whole, 1, part)

    def test_what_asks_for_nothing_new_has_none(self):
        self.assertIsNone(model('a = sphere(0.5) | mat(texture="c.png")\n')[1])
        self.assertIsNone(model('a = sphere(0.5) | mat(texture="c.png", tscale=0.3)\n')[1])
        self.assertIsNotNone(model('a = sphere(0.5) | mat(texture="c.png", uv=true)\n')[1])
        (DIR / "a.pipe").write_text('a = box(1,2,1) | mat(texture="c.png", uv=true)\n')
        r = run("eval", "--out", "a.glb", "a.pipe", ok=False)
        self.assertIn("unwrap()", r.stdout + r.stderr)

    def test_roblox_gets_pictures(self):
        for k in KINDS:
            j = model(f'a = cyl(0.4,1) | mat("x", shader="{k}")\n', "--roblox")[0]
            self.assertIn("baseColorTexture", j["materials"][0]["pbrMetallicRoughness"], k)
            self.assertEqual("normalTexture" in j["materials"][0], k != "veins", k)  # marble is flat
        for s in (f"a = sphere(0.5) | mat({SET}, tscale=0.4)", f"a = box(1,1,1) | mat({SET})", 'a = box(1,1,1) | mat("steel") | over("rust", shader="rust", where="edges")'):
            j, uv, _, _, said = model(s + "\n", "--roblox")
            self.assertIn("baseColorTexture", j["materials"][0]["pbrMetallicRoughness"], s)
            self.assertNotIn("outside 0 to 1", said)
            self.assertTrue(all(-1e-4 <= v <= 1.0001 for q in uv for v in q), s)

    def test_few_pieces(self):
        count = lambda s: len(model(f"a = icosphere(0.5,3) | {s} | mat(texture=\"c.png\")\n")[2])
        self.assertLess(count("unwrap(few=true)"), count("unwrap()"))

    def test_grooves_show_near_and_not_from_afar(self):
        ball = 'a = sphere(0.5,segs=96,rings=48,at=(0,0,0.5)) | mat("brushed_steel", aniso=0.9%s)\ncamera((0,-4,0.5), (0,0,0.5), fov=%s)\nrender(size=(160,160), spp=48, denoise=false)\n'
        for brush in ("", ', brush="spun"', ', brush="sunburst"'):
            off = lambda fov: (lambda a, b: sum(abs(x - y) for x, y in zip(a, b)) / len(a))(picture(ball % (brush, fov))[1], picture(ball % (brush + ", grooves=0", fov))[1])
            self.assertGreater(off(8), 1.5, brush)
            self.assertLess(off(150), 0.1, brush)

    def test_each_piece_has_its_own_axis(self):
        end = ' | mat("brushed_steel", aniso=0.9, brush="spun")\ncamera((0,-4,0.5), (0,0,0.5), fov=8)\nworld(color=(0.5,0.6,0.7), strength=1)\nlight("area", at=(-2,-3,4), look=(0,0,0), power=300, size=1)\nrender(size=(64,64), spp=64, ground=false)\n'
        alone = picture("a = sphere(0.5, segs=64, rings=32, at=(0,0,0.5))" + end)[1]
        beside = picture("a = join(sphere(0.5, segs=64, rings=32, at=(0,0,0.5)), sphere(0.5, segs=64, rings=32, at=(40,0,0.5)))" + end)[1]
        self.assertLess(sum(abs(a - b) for a, b in zip(alone, beside)) / len(alone), 3)

    def test_tilted_plate(self):
        # Level in its own axes but for rounding: no root of less than nothing.
        for brush in ("spun", "sunburst"):
            p = picture(f'a = cyl(0.5,0.05,segs=64) | rot(65,0,0) | move(0,0,0.5) | mat("steel", aniso=0.9, brush="{brush}")\ncamera((0,-4,0.5), (0,0,0.5), fov=8)\nrender(size=(80,80), spp=32)\n')[1]
            self.assertGreater(min(p), 25, brush)

    def test_files_have_grooves_only_if_told(self):
        said = lambda s: "baseColorTexture" in model(f'a = cyl(0.4,1) | mat("brushed_steel"{s})\n', "--roblox")[0]["materials"][0]["pbrMetallicRoughness"]
        self.assertFalse(said(""))
        self.assertTrue(said(", grooves=1"))

    def test_no_line_round_brushed_metal(self):
        s = 'a = sphere(0.5,segs=64,rings=32,at=(0,0,0.5)) | mat("brushed_steel", aniso=0.9, brush="spun", grooves=0)\ncamera((0,-4,0.5), (0,0,0.5), fov=17)\nrender(size=(120,120), spp=64)\n'
        w, p = picture(s)
        row = lambda y: sum(p[y * w + 35:y * w + 85]) / 50
        for y in range(48, 72):
            self.assertLess(abs(row(y) - (row(y - 2) + row(y + 2)) / 2), 6, y)


if __name__ == "__main__":
    unittest.main()
