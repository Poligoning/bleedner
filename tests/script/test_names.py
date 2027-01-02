#!/usr/bin/env python3
"""Other names for arguments, where only one thing can be meant: run with BLEEDNER=binary."""
import os, subprocess, unittest
BLEEDNER = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"


def run(text):
    r = subprocess.run([BLEEDNER, "eval", "-"], input=text + "\n", capture_output=True, text=True, timeout=60)
    return r.returncode == 0, r.stderr + r.stdout


class Names(unittest.TestCase):
    def test_same_part(s):
        part = lambda t: [l for l in t.splitlines() if l.startswith("- a:")]
        for other, usual in (("rot(z=45)", "rot(0,0,45)"), ("rot(x=10, y=20, origin=(1,0,0))", "rot(10,20,0,origin=(1,0,0))"), ("array(3, x=2)", "array(3,(2,0,0))"), ("array(n=3, y=2, z=1)", "array(3,(0,2,1))")):
            (ok, t), (_, u) = run("a = box(1,2,3) | " + other), run("a = box(1,2,3) | " + usual); s.assertTrue(ok, t); s.assertEqual(part(t), part(u)); s.assertTrue(part(t))

    def test_own_function_by_a_new_name(s):
        for name in ("strand", "strands", "branches", "tips", "blend", "hull", "symmetrize", "shrinkwrap", "loopcut", "weight", "shade", "collide"):
            parts = lambda f: [l.split(":")[0] for l in run(f"def {f}(x) = x | move(3,0,0)\na = box(1)\nb = {f}(a)\nc = a | {f}()")[1].splitlines() if l.startswith("- ")]
            s.assertEqual(parts(name), parts("mine"), name); s.assertTrue(parts(name))

    def test_not_both(s):
        for bad in ("rot(rx=10, z=45)", "rot(10, z=45, x=3)", "array(3, (1,0,0), x=2)", "array(3, step=(1,0,0), x=2)"):
            s.assertFalse(run("a = box(1,2,3) | " + bad)[0], bad)


if __name__ == "__main__":
    unittest.main()
