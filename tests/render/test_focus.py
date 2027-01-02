#!/usr/bin/env python3
"""Pictures for looking closely, --focus, --only, --clip and --collision, and eval --tally: run with BLEEDNER=binary."""
import collections, glob, os, re, subprocess, sys, tempfile, time, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "../roblox")]
import test_core
from test_views import BLEEDNER, rows
ROOT = os.path.join(HERE, "../..")
W, H = 96, 72
SCENE = '''lid = box(4,4,0.1,z0=2) | mat(color=(0,0,1))
side = box(0.1,4,2,z0=0) | move(-2,0,0) | mirror(x) | mat(color=(0,0,1))
fronts = box(4,0.1,2,z0=0) | move(0,-2,0) | mirror(y) | mat(color=(0,0,1))
gem = sphere(0.1,at=(0,0,1)) | mat(color=(1,0,0))
_raw = box(0.3,0.3,0.3,at=(6,0,1)) | mat(color=(0,1,0))
inst(_raw, at=[(0,0,0),(0,2,0)], name="knob")
group("chest/inside", ["gem"])
'''
MOVES = '''clips(go=1.2, turn=0.6, once=["turn"])
post = box(0.3,0.3,2,at=(0,0,1)) | mat(color=(0,1,0))
car = box(0.5,0.5,0.5,at=(0,0,0.25)) | move(1+2*t,0,0) | mat(color=(1,0,0))
'''
DOOR = 'units("stud")\nframe = box(12,1,10,z0=0) | cut(box(4,3,7,z0=-0.5)) | mat(color=(0.5,0.5,0.5))\nbead = sphere(0.1,at=(0,0,11))\n'


class Focus(unittest.TestCase):
    def setUp(s):
        t = tempfile.TemporaryDirectory(); s.addCleanup(t.cleanup); s.d = t.name

    def run_it(s, command, text, *a, ok=True):
        r = subprocess.run([BLEEDNER, command, *a, "-"], input=text, cwd=s.d, capture_output=True, text=True, timeout=120, env={**os.environ, "BLEEDNER_CACHE": "off"})
        s.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr); s.said = r.stdout + r.stderr; return s.said

    def shot(s, text, *a):
        s.run_it("render", text, "--fast", "--size", f"{W}x{H}", "--out", "p.png", *a)
        out, c = rows(os.path.join(s.d, "p.png")); return [[tuple(r[x:x + 3]) for x in range(0, len(r), c)] for r in out]

    def much(s, px, k):
        return sum(p[k] > 60 and p[k] > 1.6 * max(p[j] for j in range(3) if j != k) for r in px for p in r)

    def cell(s, px, x, y):
        return [r[x * W:x * W + W] for r in px[y * H + 10:y * H + H]]

    def test_focus_fills_the_frame_with_what_is_named(s):
        for name in ("knob", "knob_1", "chest", "inside", "chest/inside"):
            a = s.shot(SCENE, "--view", "right", "--focus", name); k = 0 if "knob" not in name else 1
            s.assertGreater(s.much(a, k), 0.02 * W * H, name); s.assertGreater(s.much(a, k), (1 if name == "knob" else 4) * s.much(s.shot(SCENE, "--view", "right"), k), name)

    def test_what_hides_it_is_left_out_and_told(s):
        for view, gone in (("front", "fronts"), ("top", "lid"), ("left", "side")):
            s.assertGreater(s.much(s.shot(SCENE.replace("sphere(0.1", "sphere(0.7"), "--view", view, "--focus", "gem"), 0), 0.1 * W * H)
            s.assertIn("--focus: left out %s, which hid 100%% of it from %s" % (gone, view), s.said)
        s.shot(SCENE, "--view", "right", "--focus", "knob"); s.assertNotIn("left out", s.said)

    def test_only(s):
        px = s.shot(SCENE, "--views", "front,iso", "--only", "gem"); s.assertEqual(s.much(px, 2) + s.much(px, 1), 0); s.assertGreater(s.much(px, 0), 0.1 * 2 * W * H)
        px = s.shot(SCENE, "--only", "gem,knob"); s.assertGreater(s.much(px, 1), 0); s.assertEqual(s.much(px, 2), 0)

    def test_a_long_thing_from_its_end(s):
        long = 'rod = box(40,1,1,at=(0,0,2)) | mat(color=(1,0,0))\nring = box(1,2,2,at=(18,0,2)) | mat(color=(0,0,1))\n'
        px = s.shot(long, "--view", "left", "--focus", "rod,ring")
        wide = lambda k: max(sum(p[k] > 60 and p[k] > 1.6 * p[2 - k] for p in r) for r in px)
        s.assertLess(wide(0) / max(sum(p[0] > 60 and p[0] > 1.6 * p[2] or p[2] > 60 and p[2] > 1.6 * p[0] for p in r) for r in px), 0.65)

    def test_names(s):
        for a, want in ((("--focus", "gen"), "no part or group is named 'gen'"), (("--only", "_raw"), "_raw is a helper"), (("--focus", "gem,nob"), "knob")):
            s.assertIn(want, s.run_it("render", SCENE, "--fast", "--out", "p.png", *a, ok=False))
        s.assertIn("gem", s.run_it("render", SCENE, "--fast", "--out", "p.png", "--focus", "gen", ok=False))
        s.assertIn("add --render", s.run_it("eval", SCENE, "--focus", "gem", ok=False))
        s.shot('leg = box(1,1,1)\ntable = leg | add(box(3,3,0.2,at=(0,0,0.5)))\n', "--focus", "leg"); s.assertIn("--only shows it alone", s.said)

    def test_clip(s):
        px = s.shot(MOVES, "--clip", "go", "--times", "0,0.6,1.2", "--view", "front"); s.assertEqual((len(px), len(px[0])), (H, 3 * W))
        left = lambda q, k: min(x for r in q for x, p in enumerate(r) if p[k] > 60 and p[k] > 1.6 * max(p[j] for j in range(3) if j != k))
        at = [s.cell(px, i, 0) for i in range(3)]
        s.assertEqual(len({left(q, 1) for q in at}), 1); cars = [left(q, 0) for q in at]
        s.assertGreater(cars[1], cars[0] + 5); s.assertAlmostEqual(cars[2] - cars[1], cars[1] - cars[0], delta=1)
        px = s.shot(MOVES, "--clip", "go", "--times", "0,0.5,1", "--views", "front,top"); s.assertEqual((len(px), len(px[0])), (2 * H, 3 * W)); s.assertIn("top 0.5s:", s.said)
        px = s.shot(MOVES, "--clip", "go"); s.assertEqual((len(px), len(px[0])), (2 * H, 3 * W)); s.assertIn("1s:", s.said); s.assertNotIn("1.2s:", s.said)
        s.shot(MOVES, "--clip", "turn", "--frames", "1"); s.assertIn("0.6s:", s.said)
        s.shot("a = box(1,1,1) | move(t,0,0)\nrender(frames=30,fps=30)\n", "--times", "0,0.5", "--frames", "1"); s.assertIn("0.5s:", s.said)

    def test_what_a_clip_takes(s):
        bad = lambda text, *a: s.run_it("render", text, "--fast", "--out", "p.png", *a, ok=False)
        s.assertIn("go (1.2 s), turn (0.6 s)", bad(MOVES, "--clip", "og")); s.assertIn("lasts 1.2 s", bad(MOVES, "--clip", "go", "--times", "2"))
        s.assertIn("no clips()", bad(SCENE, "--clip", "go")); s.assertIn("--times needs --clip", bad(MOVES, "--times", "0"))
        s.assertIn("needs seconds", bad(MOVES, "--clip", "go", "--times", "0,x")); s.assertIn("--frames 1", bad(MOVES, "--focus", "car"))

    def test_collision_shows_the_boxes(s):
        plain, px = s.shot(DOOR, "--view", "front"), s.shot(DOOR, "--view", "front", "--collision")
        vivid = lambda q: sum(max(p) > 1.5 * min(p) + 20 for r in q for p in r)
        s.assertEqual(vivid(plain), 0); s.assertGreater(vivid(px), 0.2 * W * H); s.assertEqual(vivid([r[W // 2 - 5:W // 2 + 5] for r in px[H // 2:]]), 0)
        s.assertIn("without boxes, as under 0.5 studs: bead", s.said)
        rig = 'clips("idle")\nr = skeleton("biped",1.8)\nbody = tube([(0,0,1),(0,0,1.5)],0.15) | bind(r | cycle("idle"))\n'
        s.shot(rig, "--collision", "--frames", "1"); s.assertIn("--no-rig", s.said)

    def test_plain_pictures_stay(s):
        s.assertEqual(s.shot(SCENE, "--view", "iso"), s.shot(SCENE, "--views", "iso"))
        s.assertNotIn("tris: ", s.run_it("eval", SCENE))


class Export(unittest.TestCase):
    setUp = test_core.Roblox.setUp
    run_bleedner = test_core.Roblox.run_bleedner
    studio = test_core.Roblox.studio

    def said(s, src, *a):
        r = subprocess.run([BLEEDNER, "eval", *a, "-"], input=src, cwd=s.d, capture_output=True, text=True, timeout=120); s.assertEqual(r.returncode, 0, r.stderr); return r.stdout

    def counts(s, text):
        out = {}
        for p in (re.search(r"\((.*)\)", text) or [0, ""])[1].split(", "):
            if p: n, k = p.rsplit(" ", 1); out[n] = int(k)
        return out

    def test_tally_is_what_the_file_has(s):
        for f in sorted(glob.glob(ROOT + "/examples/*/*.pipe")):
            src = test_core.read(f).replace('"net.png"', '"' + os.path.dirname(f) + '/net.png"'); ps = s.run_bleedner(src); want = collections.Counter()
            for l in s.log:
                m = re.match(r"roblox: (\S+) .* studs, (\d+) triangles", l)
                if m: want[m[1]] += int(m[2])
            line = re.search(r"^tris: (\d+) .*$", s.said(src, "--tally"), re.M); name = os.path.basename(f)
            s.assertEqual(int(line[1]), sum(want.values()), name); want.update({n: int(k) for l in s.log for n, k in re.findall(r"(\S+) \((\d+) of its triangles\)", l)}); s.assertEqual(int(line[1]), sum(len(p["idx"]) // 3 for p in ps.values()), name)
            got = s.counts(line[0]); s.assertEqual(list(got.values()), sorted(got.values(), reverse=True), name)
            for n, k in got.items():
                if n in want: s.assertEqual(k, want[n], name)

    def test_tally_with_a_budget(s):
        src = "ball = sphere(1,segs=60,rings=40)\nbar = box(3,0.2,0.2,at=(0,0,2))\n"; s.run_bleedner(src, "--budget", "900")
        want = re.search(r"(\d+) triangles; after", " ".join(s.log))[1]; s.assertIn("tris: %s (" % want, s.said(src, "--tally", "--budget", "900")); s.assertLessEqual(int(want), 900)

    def test_tally_of_a_part_that_is_split(s):
        src = "ball = sphere(1,segs=300,rings=150)\n"; ps = s.run_bleedner(src, "--collide", "0")
        s.assertIn("tris: %d (ball " % sum(len(p["idx"]) // 3 for p in ps.values()), s.said(src, "--tally"))

    @unittest.skipUnless(test_core.LUA, "needs luajit or lua")
    def test_the_boxes_are_those_of_the_luau(s):
        src = test_core.read(ROOT + "/examples/roblox/stair_tower.pipe")
        for more in ((), ("--collide", "4"), ("--collide-ramps",)):
            ps = s.run_bleedner(src, *more); want = collections.Counter(l[1] for l in s.studio(ps, 1, 0) if l[0] == "BOX")
            line = s.said(src, "--fast", "--size", "64x48", "--render", "p.png", "--collision", *more)
            line = re.search(r"^collision boxes: (\d+) .*$", line, re.M); s.assertEqual(int(line[1]), sum(want.values()), more)

    def test_which_gaps_matter(s):
        hole = 'units("stud")\n' + "%s = box(40,40,1)" + "".join(" | cut(cyl(1.2,3,segs=12),at=(%d,%d,0))" % (x, y) for x in range(-16, 17, 8) for y in range(-16, 17, 8)) + "\n"
        s.run_bleedner(hole % "floor", "--collide", "3", "--gaps"); (w,) = [w for w in s.mine if "without collision" in w]
        s.assertRegex(w, r"^roblox: floor: 3 boxes leave \d+% of it without collision: raise --collide, or split it into parts\. A player falls through it near \(")
        bars = 'units("stud")\nlattice = box(0.2,0.2,6,at=[(x*0.8,0,3) for x in range(30)]) | add(box(24,0.2,0.2,at=(11.6,0,6)))\n'
        s.run_bleedner(bars, "--collide", "4", "--gaps"); (w,) = [w for w in s.mine if "without collision" in w]; s.assertIn("No gap in it lets a player through", w)
        under = hole % "floor" + "slab = box(40,40,1,at=(0,0,-0.9))\n"
        s.run_bleedner(under, "--collide", "3", "--gaps"); (w,) = [w for w in s.mine if "without collision" in w]; s.assertIn("No gap in it", w)
        s.run_bleedner(hole % "floor", "--collide", "3"); (w,) = [w for w in s.mine if "without collision" in w]; s.assertTrue(w.endswith("or split it into parts"), w)

    def test_the_search_for_gaps_ends(s):
        "What it may cost is counted for the whole scene: what it did not come to says nothing of gaps, and never that there are none."
        street = 'units("stud")\n' + "".join("w%d = box(40,40,1) | cut(cyl(0.9,3,segs=48),at=[(x*2.5-17,y*2.5-17,0) for x in range(14) for y in range(14)]) | move(%d,%d,0)\n" % (i, i % 6, i // 6) for i in range(36))
        t = time.monotonic(); s.run_bleedner(street, "--collide", "2"); t, plain = time.monotonic(), time.monotonic() - t; s.run_bleedner(street, "--collide", "2", "--gaps")
        ends = collections.Counter("No gap" in w or "gets" in w or "player" in w for w in s.mine if "without collision" in w)
        s.assertEqual(sum(ends.values()), 36); s.assertGreater(ends[False], 0, ends); s.assertLess(time.monotonic() - t, plain + 10)


if __name__ == "__main__":
    unittest.main()
