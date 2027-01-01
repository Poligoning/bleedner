#!/usr/bin/env python3
"""detail(): the normal map of a finer shape. Run with BLEEDNER=binary."""
import json, math, os, struct, subprocess, tempfile, unittest, zlib
BLEEDNER = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"


def pixels(png):
    """Width and rows of the RGB pixels of a PNG of 8 bits."""
    at, data = 8, b""
    while at < len(png):
        n, kind = struct.unpack(">I4s", png[at:at + 8])
        if kind == b"IHDR": w, h = struct.unpack(">II", png[at + 8:at + 16])
        if kind == b"IDAT": data += png[at + 8:at + 8 + n]
        at += n + 12
    raw, rows, old = zlib.decompress(data), [], bytearray(w * 3)
    for y in range(h):
        how, row = raw[y * (w * 3 + 1)], bytearray(raw[y * (w * 3 + 1) + 1:(y + 1) * (w * 3 + 1)])
        for i in range(w * 3):
            a, b, c = row[i - 3] if i > 2 else 0, old[i], old[i - 3] if i > 2 else 0
            if how == 4: p = a + b - c; q = min((abs(p - a), 0, a), (abs(p - b), 1, b), (abs(p - c), 2, c))[2]
            else: q = (0, a, b, (a + b) // 2)[how]
            row[i] = (row[i] + q) & 255
        rows.append(row); old = row
    return w, rows


def glb(data):
    n = struct.unpack("<I", data[12:16])[0]; return json.loads(data[20:20 + n]), data[28 + n:]


class Detail(unittest.TestCase):
    def setUp(s):
        s.tmp = tempfile.TemporaryDirectory(); s.addCleanup(s.tmp.cleanup)

    def run_it(s, script, *args, ok=True):
        r = subprocess.run([BLEEDNER, "eval", "--json", *args, "-"], input=script + "\n", cwd=s.tmp.name, capture_output=True, text=True, timeout=60)
        s.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr); return json.loads(r.stdout or r.stderr)

    def file(s, name):
        with open(os.path.join(s.tmp.name, name), "rb") as f: return f.read()

    def test_slope(s):
        # A plane under a roof: each half leans by 20 degrees about y, and the map says so along u.
        s.run_it('_up = tan(radians(20))*0.5\n_roof = mesh([(-0.5,-0.5,0),(0,-0.5,_up),(0.5,-0.5,0),(-0.5,0.5,0),(0,0.5,_up),(0.5,0.5,0)], [(0,1,4,3),(1,2,5,4)]) | flat()\n'
                 'a = plane(1,1,t=0) | mat("plain", color="#808080") | detail(_roof, size=64, reach=0.3)', "--out", "a.glb")
        j, b = glb(s.file("a.glb")); m = j["materials"][0]["normalTexture"]; s.assertEqual(m["scale"], 1)
        v = j["bufferViews"][j["images"][j["textures"][m["index"]]["source"]]["bufferView"]]; w, rows = pixels(b[v["byteOffset"]:v["byteOffset"] + v["byteLength"]]); s.assertEqual(w, 64)
        for x, side in ((10, -1), (50, 1)):
            for y in (5, 30, 60):
                for c, want in zip(rows[y][x * 3:x * 3 + 3], (side * math.sin(math.radians(20)), 0, math.cos(math.radians(20)))): s.assertAlmostEqual(c / 127.5 - 1, want, delta=0.02)

    def test_twice(s):
        script = '_f = icosphere(0.5,4) | deform(noise,amount=0.1,scale=5)\na = _f | decimate(faces=100) | smooth(180) | mat("clay") | detail(_f, size=128)'
        for name in "ab": s.run_it(script, "--out", name + ".glb")
        s.assertEqual(s.file("a.glb"), s.file("b.glb")); s.run_it(script, "--roblox", "--out", "r.glb"); s.assertIn("normalTexture", glb(s.file("r.glb"))[0]["materials"][0])
        # In a film, and in a picture after that.
        s.run_it("render(frames=3, size=(48,32), spp=1)\n" + script + " | rot(0,0,90*t)", "--render", "f.png"); s.assertTrue(s.file("f_0002.png"))

    def test_errors(s):
        for call, word in (("box(1) | detail(box(1), size=8)", "16 to 4096"), ("box(1) | detail(box(1), reach=-1)", "reach="), ("box(1) | detail()", "detail")):
            s.assertIn(word, s.run_it("a = " + call, ok=False)["error"])


if __name__ == "__main__":
    unittest.main()
