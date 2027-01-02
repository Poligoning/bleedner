#!/usr/bin/env python3
"""scale(origin=), revolve(angle=) and text3d(wrap=): run with BLEEDNER=binary."""
import json, os, subprocess, unittest
BLEEDNER = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"


def run(text, *more):
    r = subprocess.run([BLEEDNER, "eval", *more, "-"], input=text, capture_output=True, text=True, timeout=60)
    return r.returncode, r.stdout, r.stderr


class Small(unittest.TestCase):
    def part(s, text, *names):
        code, out, err = run(text + "\n", "--json"); s.assertEqual(code, 0, out)
        p = json.loads(out)["parts"]; return p[names[0]] if names else p

    def test_scale_about_a_point(s):
        p = s.part("a = box(1,1,1,at=(5,0,0)) | scale(2, origin=(5,0,-0.5))", "a"); s.assertEqual((p["bbox_min"], p["bbox_max"]), ([4, -1, -0.5], [6, 1, 1.5]))

    def test_revolve_a_part_of_the_way(s):
        ring = "[(0.3,0),(1,0),(1,0.5),(0.6,0.3),(0.3,0.5),(0.3,0)]"
        for prof in (ring, "[(0,0),(0.6,0),(0.2,0.6),(0.5,1),(0,1)]", "[(0.5,0),(0.7,1)]"):
            whole = s.part(f"a = revolve({prof}, segs=360)", "a")
            for deg in (30, 180, 270):
                p = s.part(f"a = revolve({prof}, segs={deg}, angle={deg})", "a"); s.assertTrue(p["watertight"], (prof, deg)); s.assertAlmostEqual(p["volume"] / whole["volume"], deg / 360, places=3)
        a, b = (run(f"a = revolve({ring}{x})\n", "--json")[1].split('"parts"')[1] for x in ("", ", angle=360")); s.assertEqual(a, b)
        s.assertEqual(run(f"a = revolve({ring}, angle=0)\n")[0], 1)

    def test_text_round_a_cylinder(s):
        p = s.part('a = text3d("FFFF", size=0.5, depth=0.02, wrap=1)', "a"); lo, hi = p["bbox_min"], p["bbox_max"]
        # At the front, upright, its back on the cylinder.
        s.assertTrue(p["watertight"]); s.assertAlmostEqual(lo[1], -1.02, delta=0.005); s.assertAlmostEqual(lo[0], -hi[0], delta=0.01); s.assertAlmostEqual(hi[2] - lo[2], 0.5, delta=0.01); s.assertAlmostEqual(hi[2], -lo[2], delta=0.01)
        code, out, err = run('a = text3d("A LONG TEXT", wrap=0.1)\n'); s.assertEqual(code, 1); s.assertIn("more than once round", err)

    def test_a_parameter_goes_by_its_own_name(s):
        """r= stands for a width elsewhere, but a function that has an r of its own means that one."""
        p = s.part("def bb(w, r=0.05) = box(w) | bevel(all, r)\na = bb(1, r=0.1)\nb = bb(1, 0.1)"); s.assertEqual(p["a"], p["b"])
        code, out, err = run("def f(h, w=2, r=3, d=4) = h*1000 + w*100 + r*10 + d\ndef g(w) = w\nprint(f(1, r=5), f(1, r=5, w=6), f(r=1, h=2), g(r=3))\na = box(1)\n"); s.assertIn("1254 1654 2214 3", out + err)


if __name__ == "__main__":
    unittest.main()
