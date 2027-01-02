#!/usr/bin/env python3
"""part | collide(): how many collision boxes one part gets from --roblox. Run with BLEEDNER=binary."""
import os, re, subprocess, tempfile, unittest
BLEEDNER = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"
TREE = 'units("stud")\ntrunk = icosphere(2,3) | move(0,0,2){}\nleaves = icosphere(3,2) | move(0,0,9){}\n'


def report(script, *more):
    with tempfile.TemporaryDirectory() as d:
        r = subprocess.run([BLEEDNER, "eval", "--roblox", "--out", "a.glb", *more, "-"], input=script, capture_output=True, text=True, timeout=120, cwd=d, env={**os.environ, "BLEEDNER_CACHE": "off"})
    return r.returncode, r.stdout + r.stderr


def boxes(script, *more):
    code, text = report(script, *more)
    assert code == 0, text
    return {n: int(k or 0) for n, k in re.findall(r"roblox: (\w+) [\d.]+ x .*? triangles(?:, (\d+) collision box)?", text)}


class Collide(unittest.TestCase):
    def test_each_part_has_its_own(self):
        usual = boxes(TREE.format("", ""))
        self.assertGreater(min(usual.values()), 1)
        self.assertEqual(boxes(TREE.format("", ' | collide("none")')), {**usual, "leaves": 0})
        self.assertEqual(boxes(TREE.format(' | collide("box")', " | collide(0)")), {"trunk": 1, "leaves": 0})
        few = boxes(TREE.format(" | collide(2)", ""))
        self.assertLessEqual(few["trunk"], 2)
        self.assertEqual(few["leaves"], usual["leaves"])

    def test_it_counts_for_more_than_the_option(self):
        self.assertEqual(boxes(TREE.format(' | collide("box")', ""), "--collide", "0"), {"trunk": 1, "leaves": 0})
        text = report(TREE.format(' | collide("box")', ""), "--collide", "0", "--collision", "--fast", "--size", "64x48", "--render", "a.png")[1]
        self.assertIn("as --collide 0 says: leaves", text)

    def test_it_stays_when_the_part_goes_on(self):
        self.assertEqual(boxes(TREE.format(' | collide("box") | mat("wood") | scale(1.5) | paint(color="#402020", from=3, to=0)', "")), {**boxes(TREE.format("", "")), "trunk": 1})

    def test_copies_that_differ_only_in_this(self):
        got = boxes('units("stud")\na = icosphere(2,3)\nb = icosphere(2,3) | move(9,0,0) | collide("none")\nc = icosphere(2,3) | move(18,0,0)\n')
        self.assertEqual(got["b"], 0)
        self.assertEqual(got["a"], got["c"])
        self.assertGreater(got["a"], 1)

    def test_no_word_of_what_it_leaves_open(self):
        ring = 'units("stud")\nring = torus(4,1,segs=64)'
        self.assertIn("without collision", report(ring + "\n", "--collide", "1")[1])
        self.assertNotIn("without collision", report(ring + " | collide(1)\n")[1])

    def test_a_character_gets_none(self):
        text = report('units("stud")\nclips("idle")\nrig = skeleton("biped", 5)\np = cycle(rig, clip)\nbody = box(1,1,4,z0=0.5) | collide(4) | bind(p)\n')[1]
        self.assertIn(" 0 collision boxes", text)

    def test_what_it_does_not_take(self):
        for x in ("-1", "257", "1.5", '"lots"', "", "1e99"):
            code, text = report(f"a = box(1) | collide({x})\n")
            self.assertEqual(code, 1, x)
            self.assertIn('collide("none")', text)


if __name__ == "__main__":
    unittest.main()
