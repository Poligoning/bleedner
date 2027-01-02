#!/usr/bin/env python3
"""shade(), and detail(look=true): what they put into pictures, read back from files. Run with BLEEDNER=binary. Half a minute."""
import json, os, struct, subprocess, tempfile, unittest, zlib
BLEEDNER = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"
ENV = {**os.environ, "BLEEDNER_CACHE": "off"}
LIFT = 'a = box(2,2,0.2,z0=-0.2) | mat("plain", color="#ffffff") | shade(0.8)\n'
POST = 'b = box(0.5,0.5,1,z0=0) | mat("plain", color="#ffffff")\n'


def unpng(raw):
    at, data = 8, b""
    while at < len(raw):
        n, kind = struct.unpack(">I4s", raw[at:at + 8])
        if kind == b"IHDR": w, h, _, form = struct.unpack(">IIBB", raw[at + 8:at + 18])
        if kind == b"IDAT": data += raw[at + 8:at + 8 + n]
        at += n + 12
    c = {2: 3, 6: 4}[form]
    raw, rows, old = zlib.decompress(data), [], bytearray(w * c)
    for y in range(h):
        how, row = raw[y * (w * c + 1)], bytearray(raw[y * (w * c + 1) + 1:(y + 1) * (w * c + 1)])
        for i in range(w * c if how else 0):
            a, b, d = row[i - c] if i >= c else 0, old[i], old[i - c] if i >= c else 0
            if how == 4: p = a + b - d; q = min((abs(p - a), 0, a), (abs(p - b), 1, b), (abs(p - d), 2, d))[2]
            else: q = (0, a, b, (a + b) // 2)[how]
            row[i] = (row[i] + q) & 255
        rows.append(row); old = row
    return w, h, lambda x, y: tuple(rows[y][x * c:x * c + 3])


class File:
    def __init__(s, data):
        n = struct.unpack_from("<I", data, 12)[0]
        s.json, body = json.loads(data[20:20 + n]), data[28 + n:]
        view = lambda i: body[s.json["bufferViews"][i].get("byteOffset", 0):][:s.json["bufferViews"][i]["byteLength"]]
        def read(i):
            a = s.json["accessors"][i]; k = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}[a["type"]]
            form = "<%d%s" % (k, {5126: "f", 5125: "I", 5123: "H"}[a["componentType"]])
            return list(struct.iter_unpack(form, view(a["bufferView"])[a.get("byteOffset", 0):][:a["count"] * struct.calcsize(form)]))
        p = s.json["meshes"][0]["primitives"][0]
        s.at, s.uv, ix = read(p["attributes"]["POSITION"]), read(p["attributes"]["TEXCOORD_0"]), [i for i, in read(p["indices"])]
        s.tris = [ix[i:i + 3] for i in range(0, len(ix), 3)]
        s.mat = s.json["materials"][p["material"]]
        s.pic = lambda t: unpng(view(s.json["images"][s.json["textures"][t["index"]]["source"]]["bufferView"]))
        s.base = s.pic(s.mat["pbrMetallicRoughness"]["baseColorTexture"])

    def top(s, x, z):
        """The colour where a line down at (x, z), each 0 to 1 of the part, meets it first."""
        lo, hi = ([f(p[k] for p in s.at) for k in range(3)] for f in (min, max))
        x, z, best = lo[0] + x * (hi[0] - lo[0]), lo[2] + z * (hi[2] - lo[2]), None
        for t in s.tris:
            a, b, c = (s.at[i] for i in t)
            d = (b[0] - a[0]) * (c[2] - a[2]) - (c[0] - a[0]) * (b[2] - a[2])
            if abs(d) < 1e-12: continue
            u, v = ((x - a[0]) * (c[2] - a[2]) - (c[0] - a[0]) * (z - a[2])) / d, ((b[0] - a[0]) * (z - a[2]) - (x - a[0]) * (b[2] - a[2])) / d
            if min(u, v, 1 - u - v) < -1e-6: continue
            y = a[1] + u * (b[1] - a[1]) + v * (c[1] - a[1])
            if best is None or y > best[0]: best = (y, [s.uv[t[0]][k] + u * (s.uv[t[1]][k] - s.uv[t[0]][k]) + v * (s.uv[t[2]][k] - s.uv[t[0]][k]) for k in (0, 1)])
        w, h, px = s.base
        return px(min(int(best[1][0] * w), w - 1), min(int(best[1][1] * h), h - 1))


class Bakes(unittest.TestCase):
    def setUp(s):
        s.tmp = tempfile.TemporaryDirectory(); s.addCleanup(s.tmp.cleanup)

    def run_it(s, script, *args, ok=True):
        r = subprocess.run([BLEEDNER, *args, "-"], input=script + "\n", cwd=s.tmp.name, env=ENV, capture_output=True, text=True, timeout=60)
        s.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr); return r.stdout + r.stderr

    def file(s, name):
        with open(os.path.join(s.tmp.name, name), "rb") as f: return f.read()

    def glb(s, script, *args):
        s.run_it(script, "eval", "--scene", "--out", "a.glb", *args); return File(s.file("a.glb"))

    def test_where_parts_meet(s):
        for args in ((), ("--roblox",)):
            f = s.glb(LIFT + POST, *args)
            near, far = f.top(0.5, 0.645)[1], f.top(0.06, 0.06)[1]
            s.assertLess(near, 200); s.assertGreater(far, 250)
            row = [f.top(0.5, 0.64 + 0.012 * i)[1] for i in range(30)]
            for a, b in zip(row, row[1:]): s.assertLess(abs(a - b), 36); s.assertGreater(b, a - 4)

    def test_alone(s):
        f = s.glb('a = box(1,1,0.4,z0=0) | cut(box(0.5,0.5,0.6,z0=0.1)) | mat("plain", color="#ffffff") | shade(0.8)')
        s.assertLess(f.top(0.27, 0.27)[1], 190); s.assertGreater(f.top(0.5, 0.5)[1], f.top(0.27, 0.27)[1] + 40); s.assertGreater(f.top(0.1, 0.1)[1], 250)
        s.assertLess(f.base[0], 1024)

    def test_no_specks(s):
        s.run_it('a = icosphere(0.5,4) | mat("plain", color="#ffffff") | shade(1)', "eval", "--out", "a.glb"); d = s.file("a.glb")
        m = json.loads(d[20:20 + struct.unpack_from("<I", d, 12)[0]])["materials"][0]["pbrMetallicRoughness"]
        s.assertNotIn("baseColorTexture", m); s.assertGreater(min(m["baseColorFactor"]), 0.97)
        w, h, px = s.glb(LIFT + POST).base; s.assertGreater(min(px(x, y)[1] for x in range(w) for y in range(h)), 90)

    def test_same_bytes(s):
        script = LIFT + POST + '_f = icosphere(0.4,4) | mat("rock", shader="cobbles") | shade(0.5) | move(0.6,0.6,0.5)\nc = _f | decimate(faces=200) | detail(_f, size=128, look=true)'
        for name, n in (("a", "1"), ("b", "5"), ("c", "16")): s.run_it(f"render(threads={n})\n" + script, "eval", "--scene", "--out", name + ".glb")
        s.assertEqual(s.file("a.glb"), s.file("b.glb")); s.assertEqual(s.file("a.glb"), s.file("c.glb"))

    def test_in_pictures(s):
        for how in ("--fast", "--cpu"):
            look = "camera((0,-0.01,6), (0,0,0), fov=28)\nrender(size=(120,120), spp=16)\n"
            got = []
            for shade in (LIFT, LIFT.replace(" | shade(0.8)", "")):
                s.run_it(look + shade + POST, "render", how, "--out", "a.png"); got.append(unpng(s.file("a.png"))[2])
            s.assertLess(got[0](60, 46)[1], got[1](60, 46)[1] - 8, how); s.assertAlmostEqual(got[0](26, 26)[1], got[1](26, 26)[1], delta=4)

    def test_bound(s):
        rig = '_r = skeleton([("hip",(0,0,0),(0,0,0.5)),("top",(0,0,0.5),(0,0,1),"hip")])\n'
        part = 'a = box(0.3,0.3,1,z0=0) | add(box(0.8,0.8,0.1,z0=0.45)) | mat("plain", color="#ffffff") | shade(0.8)'
        still = s.glb(part)
        s.run_it(rig + part + " | bind(_r | pose(top=(0,60,0)))", "eval", "--scene", "--out", "b.glb"); bent = File(s.file("b.glb"))
        s.assertEqual(still.base[0], bent.base[0])
        for b in range(0, still.base[0], 7):
            for x in range(0, still.base[0], 7): s.assertLess(abs(still.base[2](x, b)[1] - bent.base[2](x, b)[1]), 12)

    def test_look(s):
        fine = '_f = plane(1,1,t=0) | mat("m", shader="checker", color="#ff0000", color2="#0000ff", scale=2, roughness=0.3) | paint(color="#00ff00", at=(0,0,0), size=0.3)\n'
        f = s.glb(fine + 'a = plane(1,1,t=0) | detail(_f, look=true, size=128)')
        s.assertEqual(f.base[0], 128); s.assertEqual(f.top(0.5, 0.5), (0, 255, 0))
        seen = {f.top(x, z) for x in (0.1, 0.35, 0.65, 0.9) for z in (0.1, 0.9)}
        s.assertTrue(seen <= {(255, 0, 0), (0, 0, 255)}, seen); s.assertEqual(len(seen), 2)
        s.assertAlmostEqual(f.mat["pbrMetallicRoughness"]["roughnessFactor"], 0.3, delta=0.02)

    def test_metal_and_glow(s):
        f = s.glb('_f = box(0.6) | mat("hot", shader="cracks", emission=8)\na = box(0.6) | unwrap() | detail(_f, look=true, size=64)')
        s.assertIn("emissiveTexture", f.mat); s.assertIn("normalTexture", f.mat)
        f = s.glb('_f = plane(1,1,t=0) | mat("gold") | over("dirt", color="#443322", where="patches", much=0.5)\na = plane(1,1,t=0) | detail(_f, look=true, size=64)')
        w, h, px = f.pic(f.mat["pbrMetallicRoughness"]["metallicRoughnessTexture"]); blue = [px(x, y)[2] for x in range(w) for y in range(h)]
        s.assertLess(min(blue), 20); s.assertGreater(max(blue), 235)

    def test_without_look(s):
        f = '_f = icosphere(0.5,4) | deform(noise,amount=0.1,scale=5) | mat("plain", color="#ff0000")\na = _f | decimate(faces=100) | mat("plain", color="#0000ff") | detail(_f, size=64'
        for end, color in ((")", [0, 0, 1, 1]), (", look=true)", [1, 0, 0, 1])):
            s.run_it(f + end, "eval", "--out", "a.glb"); d = s.file("a.glb"); m = json.loads(d[20:20 + struct.unpack_from("<I", d, 12)[0]])["materials"][0]
            for a, b in zip(m["pbrMetallicRoughness"]["baseColorFactor"], color): s.assertAlmostEqual(a, b, delta=0.01)
            s.assertNotIn("baseColorTexture", m["pbrMetallicRoughness"])

    def test_film(s):
        s.run_it("render(frames=3, size=(48,32), spp=1)\n" + LIFT + POST + '_f = icosphere(0.2,3) | mat("rock", shader="cobbles")\nc = _f | decimate(faces=60) | detail(_f, size=32, look=true) | move(0.8*t,0,0.5)', "eval", "--render", "f.png", "--fast")
        s.assertTrue(s.file("f_0002.png"))

    def test_kept_for_more_parts(s):
        f = s.glb('_s = shade(0.8)\na = box(2,2,0.2,z0=-0.2) | mat("plain", color="#ffffff") | _s\n' + POST); s.assertLess(f.top(0.5, 0.645)[1], 200)

    def test_goes_with_the_part(s):
        part = 'a = box(0.4,1,1,at=(0.5,0,0)) | mat("plain", color="#ffffff") | shade(0.5) | mirror(x)'
        s.assertNotIn("paint()", s.run_it(part, "eval")); s.assertIn("paint()", s.run_it(part.replace("shade(0.5)", 'paint(color="#ff0000", at=(0.5,-0.5,0), size=0.1)'), "eval"))

    def test_any_scale(s):
        for k in ("1e-48", "1e-20", "1e30"):
            s.run_it(f'a = box(1) | shade(1) | scale({k})', "eval", "--out", "a.glb")
        for k in ("0.00001", "100000"):
            f = s.glb(f'a = box(1,1,0.4,z0=0) | cut(box(0.5,0.5,0.6,z0=0.1)) | scale({k}) | mat("plain", color="#ffffff") | shade(0.8)')
            s.assertLess(f.top(0.27, 0.27)[1], 190, k); s.assertGreater(f.top(0.1, 0.1)[1], 250, k)

    def test_copies_by_inst(s):
        part = '_a = box(2,2,0.2,z0=-0.2) | mat("plain", color="#ffffff") | shade(0.8)\n' + POST
        s.run_it(part + 'inst(_a, at=[(0,0,0),(3,0,0)], name="a")', "eval", "--scene", "--out", "a.glb"); d = s.file("a.glb")
        j = json.loads(d[20:20 + struct.unpack_from("<I", d, 12)[0]]); by = {n["name"]: j["meshes"][n["mesh"]]["primitives"][0]["material"] for n in j["nodes"] if "mesh" in n}
        s.assertIn("baseColorTexture", j["materials"][by["a_0"]]["pbrMetallicRoughness"]); s.assertNotIn("baseColorTexture", j["materials"][by["a_1"]]["pbrMetallicRoughness"])
        s.run_it(part.replace(" | shade(0.8)", "") + 'inst(_a, at=[(0,0,0),(3,0,0)], name="a")', "eval", "--scene", "--out", "a.glb"); d = s.file("a.glb")
        j = json.loads(d[20:20 + struct.unpack_from("<I", d, 12)[0]]); s.assertEqual(len({n["mesh"] for n in j["nodes"] if n.get("name", "").startswith("a_")}), 1)

    def plain(s, script):
        s.run_it(script, "eval", "--scene", "--out", "a.glb"); d = s.file("a.glb")
        return [m["pbrMetallicRoughness"] for m in json.loads(d[20:20 + struct.unpack_from("<I", d, 12)[0]])["materials"]]

    def test_look_of_a_look(s):
        first = '_b = box(1) | mat("plain", color="#ff6600", roughness=0.2, metallic=0.9)\n_a = box(1) | detail(_b, look=true, size=32)\n'
        for script in (first + "a = box(1) | detail(_a, look=true, size=32)", first + "_c = box(1) | detail(_a, look=true, size=32)\na = box(1) | detail(_c, look=true, size=32)", first + 'inst(_a, at=[(0,0,0),(3,0,0)], name="a")'):
            for m in s.plain(script):
                s.assertAlmostEqual(m["metallicFactor"], 0.9, delta=0.01); s.assertAlmostEqual(m["roughnessFactor"], 0.2, delta=0.01); s.assertAlmostEqual(m["baseColorFactor"][0], 1, delta=0.01)

    def test_turned_over_after_the_right_way(s):
        s.assertIn("within reach=", s.run_it('_f = box(1) | mat("gold")\n_g = _f | flip()\na = box(1) | detail(_f, look=true, size=32)\nb = box(1) | detail(_g, look=true, size=32) | move(2,0,0)', "eval", ok=False))

    def test_turned_over(s):
        fine = '_f = plane(1,1,t=0) | mat("plain", color="#ff8800")'
        s.assertIn("within reach=", s.run_it(fine + ' | rot(180,0,0)\na = plane(1,1,t=0) | detail(_f, look=true, size=16)', "eval", ok=False))
        s.assertAlmostEqual(s.plain(fine + '\na = plane(1,1,t=0) | detail(_f, look=true, size=16)')[0]["baseColorFactor"][0], 1, delta=0.01)
        small = '_f = box(0.1,0.1,0.02,at=(0.4,0.1,0)) | mat("plain", color="#ff8800")\na = plane(1,1,t=0) | detail(_f, look=true, size=64)'
        s.assertAlmostEqual(s.plain(small)[0]["baseColorFactor"][0], 1, delta=0.01)

    def test_smooth_skin(s):
        f = s.glb('a = torus(0.4,0.15,segs=20) | smooth(80) | mat("plain", color="#ffffff") | shade(1)')
        w, h, px = f.base; ring = []
        for t in f.tris:
            at, uv = ([sum(c[i][k] for i in t) / 3 for k in range(n)] for c, n in ((f.at, 3), (f.uv, 2)))
            if (at[0] ** 2 + at[2] ** 2) ** 0.5 < 0.27: ring.append(px(int(uv[0] * w), int(uv[1] * h))[1])
        s.assertGreater(len(ring), 30); s.assertLess(max(ring) - min(ring), 10)

    def test_shape_after_shade(s):
        cut = 'a = box(1,1,0.4,z0=0) | mat("plain", color="#ffffff")%s | inflate(at=(0,0,0.4),r=0.3,by=-0.2) | symmetrize(x)%s'
        for ends in ((" | shade(0.8)", ""), ("", " | shade(0.8)")): s.run_it(cut % ends, "eval", "--out", ("a" if ends[0] else "b") + ".glb")
        s.assertEqual(s.file("a.glb"), s.file("b.glb")); s.assertIn("paint()", s.run_it(cut % (' | paint(color="#ff0000", at=(0,0,0.4), size=0.1)', ""), "eval", ok=False))

    def test_look_of_a_look_in_a_film(s):
        s.run_it('render(frames=2, size=(32,32), ground=false)\ncamera((0,-3,0),(0,0,0),fov=10)\n_f = box(1) | mat("plain", color=(t*30,0,1-t*30))\n_g = box(1) | detail(_f, look=true, size=16)\na = box(1) | detail(_g, look=true, size=16)', "eval", "--render", "f.png", "--fast")
        got = [unpng(s.file(n))[2](16, 16) for n in ("f_0000.png", "f_0001.png")]; s.assertGreater(got[0][2], got[0][0] + 50); s.assertGreater(got[1][0], got[0][0] + 50)

    def test_errors(s):
        for call, word in (("box(1) | shade(2)", "0 to 1"), ("box(1) | shade(0.5, 3)", "shade"), ("box(1) | detail(box(1) | move(9,0,0), look=true)", "within reach="), ("box(1) | detail(box(1), size=8, look=true)", "16 to 4096")):
            s.assertIn(word, s.run_it("a = " + call, "eval", "--json", ok=False))


if __name__ == "__main__":
    unittest.main()
