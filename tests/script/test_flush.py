#!/usr/bin/env python3
import os, re, subprocess, tempfile, unittest

BIN = os.environ["BLEEDNER"]
WARNS = "faces of one part on top of each other"
BANDS = 'units("stud")\nbox0 = box(3.9,0.9,0.9)\n{}\n'


class Flush(unittest.TestCase):
    def said(s, script, *more):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "a.pipe")
            with open(path, "w") as f:
                f.write(script)
            r = subprocess.run([BIN, "eval", "--check", *[x.replace("DIR", d) for x in more], path], capture_output=True, text=True, timeout=100)
            s.assertNotIn("blood trap", r.stderr + r.stdout)
            return r.stderr + r.stdout

    def found(s, script):
        return [l for l in s.said(script).splitlines() if WARNS in l]

    def test_says_where_and_what_to_write(s):
        (w,) = s.found(BANDS.format("# a band of two\nbands = join(box(4,1,1), box(0.6,1,3))"))
        for x in ('"bands" (line 4) near (', "area 1.20 on 2 sides", "0.01 further out", "add() in place of join()"):
            s.assertIn(x, w)
        y = float(re.search(r"near \(([^,]+), ([^,]+), ", w)[2])
        s.assertAlmostEqual(abs(y), 0.5, 3)

    def test_takes_the_last_line_that_makes_the_part(s):
        (w,) = s.found(BANDS.format("bands = box(1)\nbandsaw = box(1, at=(0,0,9))\nbands = join(box(4,1,1), box(0.6,1,3))"))
        s.assertIn('"bands" (line 5) near', w)

    def test_what_cannot_be_seen_or_is_mended_stays_quiet(s):
        quiet = {
            "add": "bands = add(box(4,1,1), box(0.6,1,3))",
            "moved": "bands = join(box(4,1,1), box(0.6,1.02,3))",
            "back to back": "bands = join(box(1), box(1, at=(1,0,0)))",
            "buried": "bands = join(box(4,1,1), box(0.6,1,3), box(1,1.2,3.2))",
            "apart": "bands = join(box(1), box(1, at=(3,0,0)))",
            "on the ground": "bands = join(box(4,1,1,z0=0), box(0.6,1.2,3,z0=0))",
        }
        for why, line in quiet.items():
            s.assertEqual(s.found(BANDS.format(line)), [], why)

    def test_foresees_what_the_export_says(s):
        scripts = {
            "studs thick": "a = box(1)\nb = box(1,1,0.02, at=(3,0,0))",
            "no thickness": "a = plane(1,1,t=0)\nb = box(1, at=(3,0,0))",
            "clashes": "a_b = box(1)\nA_b = box(1, at=(3,0,0))",
            "left out, for it has no clips": 'rig = skeleton("biped",4)\np = pose(rig, hips=(0,0,0))\na = box(1, at=(0,0,2)) | bind(p,"hips")\nb = box(1, at=(9,0,0))',
            "without collision": "a = torus(6,1,segs=32) | move(0,0,1)\nb = box(1)",
            "209 of them copies": "".join(f"b{i} = box(1, at=({i * 3},0,0))\n" for i in range(210)),
            "fur": "a = sphere(1) | fur(length=0.1)",
        }
        for want, body in scripts.items():
            script = 'units("stud")\n' + body + "\n"
            tell = lambda out: sorted(l for l in out.splitlines() if l.startswith(("warning: roblox: ", "warning: fur")))
            early = tell(s.said(script, "--tally", "--roblox", "--gaps", "--collide", "2"))
            late = tell(s.said(script, "--roblox", "--gaps", "--collide", "2", "--texture", "16", "--out", "DIR/a.glb"))
            s.assertTrue(any(re.search(want, l) for l in early), (want, early, late))
            s.assertEqual(early, late, want)
            s.assertEqual(tell(s.said(script, "--tally")), [], want)

    def test_foresees_nothing_of_parts_that_become_one_face(s):
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../examples/roblox/guide.pipe")) as f:
            out = s.said(f.read(), "--tally", "--roblox", "--gaps")
        s.assertIn("tris: ", out)
        s.assertNotIn("studs thick", out)

    def test_says_the_part_at_the_limit_is_fine(s):
        for t, warns in ((0.05, False), (0.049, True)):
            out = s.said(f'units("stud")\na = box(1,1,{t}) | rot(0,0,30) | rot(0,20,0) | rot(0,-20,0)\n', "--tally", "--roblox")
            s.assertEqual("studs thick" in out, warns, out)


if __name__ == "__main__":
    unittest.main()
