#!/usr/bin/env python3
"""drape(): a cloth at rest. Run with BLEEDNER=binary."""
import json, math, os, subprocess, tempfile, unittest
BLEEDNER = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"


class Drape(unittest.TestCase):
    def setUp(s):
        s.tmp = tempfile.TemporaryDirectory(); s.addCleanup(s.tmp.cleanup)

    def run_it(s, script, *args, ok=True):
        r = subprocess.run([BLEEDNER, "eval", "--json", *args, "-"], input=script + "\n", cwd=s.tmp.name, capture_output=True, text=True, timeout=60)
        s.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr); return json.loads(r.stdout or r.stderr)

    def file(s, name):
        with open(os.path.join(s.tmp.name, name), "rb") as f: return f.read()

    def points(s, script):
        s.run_it(script, "--out", "c.obj")
        return [tuple(map(float, l.split()[1:4])) for l in s.file("c.obj").decode().split("\n") if l.startswith("v ")]

    def test_cloth(s):
        for k, unit in ((1, "m"), (1000, "mm")):
            p = s.points(f'units("{unit}")\n_t = box({0.8 * k},{0.8 * k},{0.5 * k},z0=0)\nc = drape(_t, {1.4 * k}, res=48, t=0)')
            s.assertEqual(len(p), 49 * 49)
            inside = [q for q in p if abs(q[0]) < 0.4 * k and abs(q[1]) < 0.4 * k and q[2] < 0.5 * k]; s.assertEqual(inside, [])
            s.assertGreater(min(q[2] for q in p), 0); s.assertLess(min(q[2] for q in p), 0.25 * k)
            # It has kept its size: no thread is much longer than it was.
            g = 1.4 * k / 48; l = [math.dist(p[j * 49 + i], p[j * 49 + i + 1]) / g for j in range(49) for i in range(48)]
            s.assertLess(sum(l) / len(l), 1.05); s.assertGreater(sum(l) / len(l), 0.9); s.assertLess(sorted(l)[len(l) * 99 // 100], 1.25)
        a = s.file("c.obj"); s.points('units("mm")\n_t = box(800,800,500,z0=0)\nc = drape(_t, 1400.0, res=48, t=0)'); s.assertEqual(a, s.file("c.obj"))

    def test_pins(s):
        p = s.points("_p = box(0.1,0.1,0.1,z0=0)\nc = drape(_p, 1, 0.5, at=(0,0,2), res=32, t=0, pins=[(-0.5,0.25,0),(0.5,0.25,0)])")
        s.assertAlmostEqual(max(q[2] for q in p), 2, delta=0.02); s.assertLess(min(q[2] for q in p), 1.6)
        j = s.run_it("a = drape(box(1), 2)"); s.assertTrue(j["parts"]["a"]["watertight"])
        for call, word in (("drape(box(1), 0)", "drape"), ("drape(box(1), 1, res=999)", "res="), ("drape(box(1), 1, pins=3)", "pins=")): s.assertIn(word, s.run_it("a = " + call, ok=False)["error"])


if __name__ == "__main__":
    unittest.main()
