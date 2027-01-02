#!/usr/bin/env python3
import json, os, re, shutil, struct, subprocess, sys, tempfile, unittest, zlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "mcp"))
import test_mcp
PROGRAM = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"
BLUE, RED = (48, 96, 192), (192, 48, 48)
MODEL = 'body = box(2,1,4,z0=0) | mat("plain",color="#3060c0")\nhat = box(1,1,1,z0=4) | mat("plain",color="#c03030")\n'


def png(path, w, h, at, channels=3):
    rows = b"".join(b"\0" + b"".join(bytes(at(x, y)) for x in range(w)) for y in range(h))
    chunk = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2 if channels == 3 else 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def figure(x, y):
    if 110 <= x < 190 and 50 <= y < 210: return BLUE
    if 130 <= x < 170 and 10 <= y < 50: return RED


class Reference(unittest.TestCase):
    def setUp(s):
        s.d = tempfile.mkdtemp(); s.addCleanup(shutil.rmtree, s.d)

    def draw(s, script=MODEL, *args, reference="r.png", size="240x240", ok=True):
        with open(s.d + "/a.pipe", "w") as f: f.write(script)
        r = subprocess.run([PROGRAM, "render", "--fast", "--view", "front", "--size", size, "--reference", reference, "--out", "o.png", *args, "a.pipe"], cwd=s.d, capture_output=True, text=True, timeout=60)
        text = r.stdout + r.stderr; s.assertEqual(r.returncode == 0, ok, text); return text

    def overlap(s, text): return int(re.search(r"overlap by (\d+)%", text)[1])

    def size(s):
        with open(s.d + "/o.png", "rb") as f: return struct.unpack(">II", f.read(24)[16:])

    def test_same_shape(s):
        png(s.d + "/r.png", 300, 220, lambda x, y: figure(x, y) or (240, 240, 240))
        t = s.draw(); s.assertGreaterEqual(s.overlap(t), 97, t); s.assertNotIn("most off", t); s.assertEqual(s.size(), (720, 240))
        s.assertRegex(t, r"main colours #3060c0 8\d%, #c03030 1\d%"); told = lambda x: [l for l in x.split("\n") if l.startswith("reference")]; s.assertEqual(told(t), told(s.draw()))

    def test_says_where_and_how_much(s):
        png(s.d + "/r.png", 300, 220, lambda x, y: figure(x, y) or (240, 240, 240))
        t = s.draw(MODEL.replace("box(1,1,1,z0=4)", "box(1.6,1,1,z0=4)")); (wide, due) = map(float, re.search(r"80 to 100% up: ([\d.]+) wide, should be ([\d.]+)", t).groups())
        s.assertAlmostEqual(wide, 1.6, delta=0.08); s.assertAlmostEqual(due, 1, delta=0.06); s.assertEqual(t.count("% up:"), 1)
        t = s.draw(MODEL.replace("z0=4)", "z0=4) | move(0.5,0,0)")); s.assertRegex(t, r"80 to 100% up: .*left edge 0\.\d+ too far in, right edge 0\.\d+ too far out")

    def test_backgrounds(s):
        grounds = {"gradient": lambda x, y: (150 + y // 3, 150 + y // 3, 160 + y // 3), "black": lambda x, y: (0, 0, 0), "noise": lambda x, y: (200 + (x * 7 + y * 13) % 9, 200, 205)}
        for name, g in grounds.items():
            png(s.d + "/r.png", 300, 220, lambda x, y: figure(x, y) or g(x, y)); s.assertGreaterEqual(s.overlap(s.draw()), 96, name)
        png(s.d + "/r.png", 300, 220, lambda x, y: (225, 232, 240) if 110 <= x < 125 and 50 <= y < 210 else figure(x, y) or (244, 241, 234)); s.assertGreaterEqual(s.overlap(s.draw()), 97)
        soft = lambda x, y, a=(225, 232, 240), b=(244, 241, 234): tuple(p + (q - p) * (110 - x) // 5 for p, q in zip(a, b)) if 105 < x < 110 and 50 <= y < 210 else a if 110 <= x < 125 and 50 <= y < 210 else figure(x, y) or b
        png(s.d + "/r.png", 300, 220, soft); s.assertGreaterEqual(s.overlap(s.draw()), 95)
        shadow = lambda x, y: (lambda k: (240 * k // 100, 236 * k // 100, 230 * k // 100))(min(100, 60 + int(((x - 150) ** 2 / 50 + (y - 205) ** 2 / 2) ** 0.5)))
        png(s.d + "/r.png", 300, 220, lambda x, y: figure(x, y) or shadow(x, y)); s.assertGreaterEqual(s.overlap(s.draw()), 95)
        png(s.d + "/r.png", 300, 220, lambda x, y: (*(figure(x, y) or (9, 200, 9)), 255 if figure(x, y) else 0), 4); s.assertGreaterEqual(s.overlap(s.draw()), 96)
        png(s.d + "/r.png", 300, 220, lambda x, y: ((x * 37 + y * 91) % 256, (x * 11) % 256, (y * 53) % 256)); t = s.draw()
        s.assertIn("background is not plain", t); s.assertIn("the background among them", t); s.assertNotIn("overlap", t); s.assertEqual(s.size(), (480, 240))

    def test_crop(s):
        png(s.d + "/r.png", 600, 220, lambda x, y: figure(x, y) or ((20, 160, 20) if 400 <= x < 560 and y > 100 else (240, 240, 240)))
        s.assertLess(s.overlap(s.draw()), 80); s.assertGreaterEqual(s.overlap(s.draw(MODEL, "--crop", "0,0,0.5,1")), 97)
        for c in ("0,0,1", "0.5,0,0.5,1", "0,0,2,1", "a,b,c,d", "nan,0,1,1", "0,-1,0,1,1", "0,0,1,1,x"): s.assertIn("--crop needs", s.draw(MODEL, "--crop", c, ok=False))
        s.assertIn("less than 8 pixels", s.draw(MODEL, "--crop", "0,0,0.001,1", ok=False))

    def test_model_wider_than_the_picture(s):
        png(s.d + "/r.png", 240, 240, lambda x, y: (200, 30, 30) if 2 <= x < 238 and 2 <= y < 238 else (255, 255, 255)); t = s.draw("a = box(20,1,2)\n")
        s.assertLess(s.overlap(t), 15, t); s.assertRegex(t, r"up: (19|2\d)(\.\d+)? wide, should be 2"); s.assertGreaterEqual(s.overlap(s.draw("a = box(2,1,2)\n")), 98)

    def test_holes_of_a_clear_picture(s):
        ring = lambda x, y: (200, 30, 30, 255) if 30 <= x < 210 and 30 <= y < 210 and not (70 <= x < 170 and 70 <= y < 170) else (0, 250, 0, 0)
        png(s.d + "/r.png", 240, 240, ring, 4); t = s.draw("a = box(1)\n"); s.assertLess(s.overlap(t), 75, t); s.assertIn("holes and gaps", t); s.assertRegex(t, r"main colours #c81e1e 100%")
        s.assertGreaterEqual(s.overlap(s.draw("a = box(1.8,0.05,1.8) - box(1,3,1)\n")), 97)

    def test_bad_input(s):
        with open(s.d + "/r.png", "wb") as f: f.write(b"\x89PNG\r\n\x1a\n" + b"\0" * 50)
        s.assertIn("can't read", s.draw(ok=False)); s.assertIn("No such file", s.draw(reference="no.png", ok=False))
        png(s.d + "/r.png", 300, 220, lambda x, y: (240, 240, 240)); s.assertIn("not plain", s.draw())
        png(s.d + "/r.png", 300, 220, lambda x, y: figure(x, y) or (240, 240, 240))
        s.assertIn("nothing of the model", s.draw("b = box(0.001,0.001,0.001)\nc = box(0.001,0.001,0.001) | move(0,0,900)\n"))

    def test_by_mcp(s):
        png(s.d + "/r.png", 300, 220, lambda x, y: figure(x, y) or (240, 240, 240)); v = test_mcp.Server(s.d); s.addCleanup(v.p.communicate)
        def call(**a):
            r = v.ask("tools/call", {"name": "render", "arguments": a})["result"]; return r["isError"], r["content"][0]["text"], len(r["content"]) - 1
        bad, t, n = call(script=MODEL, view="front", reference="r.png"); s.assertFalse(bad, t); s.assertEqual(n, 1); s.assertIn("overlap by", t); s.assertIn("main colours", t)
        s.assertFalse(call(script=MODEL, view="front", reference="r.png", crop=[0, 0, 1, 1])[0])
        for a in ({"reference": "../r.png"}, {"reference": "/etc/passwd"}, {"reference": "a.pipe"}, {"reference": "r.png", "crop": [0, 1]}, {"reference": "r.png", "crop": [0, -1, 0, 1, 1]}, {"crop": [0, 0, 1, 1]}, {"reference": "r.png", "views": ["front", "back"]}, {"reference": 3}): s.assertTrue(call(script=MODEL, **a)[0], a)


if __name__ == "__main__":
    unittest.main()
