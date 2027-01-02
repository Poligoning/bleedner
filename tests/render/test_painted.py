#!/usr/bin/env python3
"""Pictures as if painted by hand, render(painted=): run with BLEEDNER=binary."""
import os, subprocess, tempfile, unittest
from test_views import rows
BLEEDNER = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"
SCENE = """a = box(1,1,1,at=(-0.7,0,0.5)) | mat("wall", shader="bricks")
b = sphere(0.5,at=(0.6,0,0.5)) | mat("clay", color=(0.7,0.3,0.2), shader="noise")
c = sphere(0.12,at=(0,-0.8,0.9)) | mat("lamp", emissive=(1,0.6,0.2), emission=4)
camera((0.5,-4,1.8),(0,0,0.5),fov=35)
"""


class Painted(unittest.TestCase):
    def setUp(s):
        t = tempfile.TemporaryDirectory(); s.addCleanup(t.cleanup); s.d = t.name

    def run_(s, text, *a, ok=True, how="eval"):
        r = subprocess.run([BLEEDNER, how, *a, "-"], input=text, cwd=s.d, capture_output=True, text=True, timeout=120)
        s.assertEqual(r.returncode == 0, ok, r.stderr); return r.stderr + r.stdout

    def data(s, name):
        with open(os.path.join(s.d, name), "rb") as f: return f.read()

    def shot(s, text, *a, size="240x160"):
        s.run_(text, "--cpu", "--size", size, "--render", "p.png", *a); return s.data("p.png")

    def test_off_is_as_before(s):
        for how in (["--fast"], ["--spp", "4"]):
            plain = s.shot(SCENE, *how)
            s.assertEqual(plain, s.shot(SCENE + "render(painted=0)\n", *how)); s.assertEqual(plain, s.shot(SCENE + "render(painted=0.7)\n", "--painted", "0", *how))
            s.assertNotEqual(plain, s.shot(SCENE, "--painted", *how)); s.assertEqual(s.shot(SCENE, "--painted", *how), s.shot(SCENE + "render(painted=0.7)\n", *how))

    def test_any_number_of_threads(s):
        for more in ("", "render(transparent=true)\n"):
            one = s.shot(SCENE + more + "render(threads=1)\n", "--fast", "--painted", "1", size="330x250")
            for n in (2, 7): s.assertEqual(one, s.shot(SCENE + more + f"render(threads={n})\n", "--fast", "--painted", "1", size="330x250"))

    def test_what_it_takes(s):
        for bad in ("2", "-1"): s.assertIn("--painted expects", s.run_(SCENE, "--painted", bad, ok=False))
        s.assertIn("painted", s.run_(SCENE + "render(painted=3)\n", ok=False))

    def test_models_stay(s):
        s.run_(SCENE, "--out", "a.glb"); a = s.data("a.glb"); s.run_(SCENE + "render(painted=1)\n", "--out", "a.glb"); s.assertEqual(a, s.data("a.glb"))

    def test_coverage_stays(s):
        got = []
        for k in ("0", "1"):
            s.shot(SCENE + "render(transparent=true)\n", "--fast", "--painted", k); r, c = rows(os.path.join(s.d, "p.png")); s.assertEqual(c, 4); got.append([x[3::4] for x in r])
        s.assertEqual(*got)

    def test_sizes(s):
        for size in ("8x8", "9x200", "200x9", "65x33"): s.shot(SCENE, "--fast", "--painted", "1", size=size)
        # Large and small alike: the large one's mean in each square beside the small one.
        small, c = (s.shot(SCENE, "--fast", "--painted", size="160x100"), rows(os.path.join(s.d, "p.png")))[1]
        large, _ = (s.shot(SCENE, "--fast", "--painted", size="640x400"), rows(os.path.join(s.d, "p.png")))[1]
        off = [abs(sum(large[y * 4 + j][(x * 4 + i) * 3 + 1] for i in range(4) for j in range(4)) / 16 - small[y][x * 3 + 1]) for y in range(100) for x in range(160)]
        s.assertLess(sum(off) / len(off), 6)

    def test_a_film_keeps_its_strokes(s):
        # Each step is 4 pixels; what was seen before is the same there, strokes and all.
        scene = SCENE.split("camera")[0] + "render(frames=3, size=(320,180), ground=false)\nx = frame*0.1\ncamera((x,-10,1),(x,0,0.5),fov=FOV,ortho=true)\n"
        import math
        scene = scene.replace("FOV", repr(math.degrees(2 * math.atan(4.5 / 2 / math.hypot(10, 0.5)))))
        off = {}
        for k in ("0", "1"):
            s.run_(scene, "--cpu", "--fast", "--painted", k, "--render", "f.png")
            v = [rows(os.path.join(s.d, f"f_000{i}.png" if os.path.exists(os.path.join(s.d, "f_0000.png")) else f"f_{i}.png"))[0] for i in range(3)]
            best = min(sum(abs(a - b) for p, q in zip(v[0][20:160], v[1][20:160]) for a, b in zip(p[dx * 3:900], q[:900 - dx * 3])) / (140 * (900 - dx * 3)) for dx in range(1, 9))
            off[k] = best
        print(f"  from frame to frame, moved back: {off['0']:.3f} plain, {off['1']:.3f} painted"); s.assertLess(off["1"], off["0"] + 0.4)

    def test_views(s):
        s.run_(SCENE, "--fast", "--painted", "--size", "96x72", "--views", "front,iso", "--out", "v.png", how="render"); s.assertEqual(len(rows(os.path.join(s.d, "v.png"))[0][0]), 96 * 2 * 3)


if __name__ == "__main__":
    unittest.main()
