#!/usr/bin/env python3
"""Errors that say what to write instead: run with BLEEDNER=binary."""
import os, subprocess, unittest
BLEEDNER = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"


def run(text):
    r = subprocess.run([BLEEDNER, "eval", "-"], input=text + "\n", capture_output=True, text=True, timeout=60)
    return r.returncode == 0, r.stderr + r.stdout


class Errors(unittest.TestCase):
    def test_what_to_write(s):
        for line, word in (
            ("a = box(1,1,1) | deform(noise, 0.3)", "name the others: deform("),
            ("a = loft([[(0,0),(1,0),(1,1)], [(0,0),(1,0),(1,1)]], [0, 1])", "name the others: loft([(z,[(x,y),...]),...],segs=24"),
            ("a = pane(4,4,0.4,7,8)", "name the others: pane(w=4,h=4,frame=0.4)"),
            ("a = box(1,1,1) | array(3, 2)", "as in array(3, (2, 0, 0))"),
            ('a = box(1,1,1) | color("red")', 'mat("red_plastic")'),
            ("a = hexagon(1,1)", "polygon(6, r, h)"), ("a = wedge(1,1,1)", "extrude2d("),
            ('a = box(1,1,1) | rename("b")', "before its ="), ("a = box(1,1,1) | emissive((1,0,0))", "mat(color=, emissive="),
        ):
            ok, t = run(line); s.assertFalse(ok, line); s.assertIn(word, t, line)

    def test_no_wild_guess(s):
        # One letter is no misspelling of another one.
        ok, t = run("a = box(1,1,1) | radial(3, q=2)"); s.assertFalse(ok); s.assertNotIn("did you mean", t)
        # A function of the script is not explained by one of the language that has its name.
        ok, t = run("def loft(a) = a\nx = loft(1, 2)\n"); s.assertFalse(ok); s.assertNotIn("loft([", t)

    def test_rims_of_a_lying_cylinder(s):
        ok, t = run("a = cyl(1, 2, axis=y) | bevel(rim, 0.1)"); s.assertTrue(ok, t); s.assertIn("before rot()", t)


if __name__ == "__main__":
    unittest.main()
