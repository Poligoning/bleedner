#!/usr/bin/env python3
"""`bleedner view` without a window: SDL's dummy screen, and mouse, wheel and keys as SDL's own events.

    BLEEDNER=path/to/bleedner python3 tests/view/test_view.py [-v] [Test.test_...]

VIEW_CARD="--gpu" (or "--device 1") tests with a card, else with the CPU. VIEW_VIA is a wrapper for the program, for example a
sandbox. Needs SDL 3 and numpy. With `--play` the program reads lines from standard input, each when it is done with the last:
motion X Y BUTTONS, down/up BUTTON X Y, wheel DY X Y, key K [MODS] [1 for up], size W H, wait MS, drawn (at full size),
samples N, shot FILE.png, state (one line of JSON), close."""
import json, math, os, shlex, subprocess, sys, tempfile, time, unittest, zlib, struct
from pathlib import Path
import numpy as np

BLEEDNER = os.environ.get("BLEEDNER", "bleedner")
CARD = shlex.split(os.environ.get("VIEW_CARD", "--cpu"))
VIA = shlex.split(os.environ.get("VIEW_VIA", ""))
ROOM = tempfile.TemporaryDirectory(prefix="bleedner-view-", dir=os.environ.get("VIEW_TMP"))
SCENE = """a = box(1, 1, 1, at=(0,0,0.5)) | mat("clay", color=(0.8,0.2,0.1))
b = sphere(0.3, at=(1.2,0,0.3)) | mat("steel")
light("area", at=(2,-3,4), look=(0,0,0), size=1, power=200)
camera((3,-4,2.5), (0.3,0,0.4), fov=35)
"""
# The floor and the pole hold the box round all, so that nothing but what a test changes gives the lamps other maps.
ROOMY = """floor = box(6, 6, 0.1, at=(0,0,-0.05)) | mat("clay")
pole = box(0.2, 0.2, 3, at=(-2.5,2.5,1.5)) | mat("clay")
{parts}
{lamps}
camera((3,-5,3.5), (0,0,0.4), fov=40)
"""
PARTS = """a = box(0.8, 0.8, 0.8, at=(-1,0,0.4)) | mat("clay")
b = box(0.6, 0.6, 1.2, at=(1,0,0.6)) | mat("clay")"""
LAMPS = """light("point", at=(0,-1.5,2.2), power=150, radius=0.05)
light("sun", dir=(-0.5,0.4,-1), power=2)"""


def pixels(path):
    data = Path(path).read_bytes()
    at, body = 8, b""
    while at < len(data):
        n, kind = struct.unpack_from(">I4s", data, at)
        if kind == b"IHDR":
            w, h = struct.unpack_from(">II", data, at + 8)
        if kind == b"IDAT":
            body += data[at + 8:at + 8 + n]
        at += n + 12
    raw = np.frombuffer(zlib.decompress(body), np.uint8).reshape(h, 1 + w * 3)
    out = np.zeros((h, w * 3), np.uint8)
    for y in range(h):
        how, line, above = raw[y, 0], raw[y, 1:], out[y - 1] if y else np.zeros(w * 3, np.uint8)
        if how == 2:
            out[y] = line + above
        elif how == 0:
            out[y] = line
        else:  # left, mean or Paeth: a pixel after the other
            row = [0, 0, 0]
            for i, v in enumerate(line.tolist()):
                a, b, c = row[i], int(above[i]), int(above[i - 3]) if i > 2 else 0
                p = a + b - c
                near = min((abs(p - a), 0, a), (abs(p - b), 1, b), (abs(p - c), 2, c))[2]
                row.append(v + (a if how == 1 else (a + b) // 2 if how == 3 else near) & 255)
            out[y] = row[3:]
    return out.reshape(h, w, 3)


class View:
    def __init__(self, text=SCENE, *args, env=None, name="scene.pipe", card=CARD):
        self.dir = Path(tempfile.mkdtemp(dir=ROOM.name))
        self.file = self.dir / name
        self.file.write_text(text)
        env = {**os.environ, "SDL_VIDEO_DRIVER": "dummy", "SDL_RENDER_DRIVER": "software", **(env or {})}
        self.p = subprocess.Popen([*VIA, BLEEDNER, "view", "--play", *card, "--size", "640x400", *args, name], cwd=self.dir, env=env, text=True,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def close_all(self):
        if self.p.poll() is None:
            self.p.kill()
        self.p.communicate()

    def say(self, *lines):
        self.p.stdin.write("".join(f"{x}\n" for x in lines))
        self.p.stdin.flush()

    def state(self, *lines):
        self.say(*lines, "state")
        line = self.p.stdout.readline()
        if not line:
            raise AssertionError("it ended: " + self.p.stderr.read())
        return json.loads(line)

    def shot(self, *lines):
        f = self.dir / f"shot{time.monotonic_ns()}.png"
        self.state(*lines, f"shot {f}")
        return pixels(f)

    def end(self):
        if self.p.poll() is None:
            self.say("close", "wait 1")
        out, err = self.p.communicate(timeout=60)
        return self.p.returncode, err


def apart(a, b):
    return float(np.abs(a.astype(int) - b.astype(int)).mean()) if a.shape == b.shape else 255.0


class Test(unittest.TestCase):
    # Never more at once. With eleven open on one card, pictures once took seconds, and the card may be the one that
    # draws the screen of whoever runs this.
    MOST = 2

    def setUp(self):
        self.open = []

    def view(self, *a, **k):
        self.open = [v for v in self.open if v.p.poll() is None]
        self.assertLess(len(self.open), self.MOST, "too many programs at once: close one first")
        v = View(*a, **k)
        self.open.append(v)
        self.addCleanup(v.close_all)
        return v

    def close(self, a, b, by=1e-6):
        for x, y in zip(a, b):
            self.assertAlmostEqual(x, y, delta=by)

    def test_first_picture_is_the_scripts(self):
        v = self.view()
        s = v.state("key p", "drawn")
        self.close(s["pos"], (3, -4, 2.5))
        self.close(s["target"], (0.3, 0, 0.4))
        self.assertEqual((s["w"], s["h"], s["wrong"], s["parts"]), (640, 400, "", 2))
        mine = v.shot()
        out = v.dir / "ref.png"
        r = subprocess.run([*VIA, BLEEDNER, "render", "--fast", *CARD, "--size", "640x400", "--out", str(out), v.file.name], cwd=v.dir, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        # How light it is, is measured in a smaller picture, so all may differ a little.
        self.assertLess(apart(mine, pixels(out)), 0.3)
        self.assertEqual(v.end()[0], 0)

    def test_turning(self):
        v = self.view()
        a = v.state("drawn")
        # Half a window's height to the right is a quarter of a turn, and the target stays.
        b = v.state("down 1 100 100", "motion 200 100 1", "motion 300 100 1", "up 1 300 100", "wait 50", "drawn")
        self.close(b["target"], a["target"])
        self.assertAlmostEqual(b["dist"], a["dist"], places=9)
        angle = lambda s: math.atan2(s["pos"][1] - s["target"][1], s["pos"][0] - s["target"][0])
        self.assertAlmostEqual((angle(a) - angle(b)) % (2 * math.pi), math.pi / 2, places=6)
        # Straight up and beyond it stops, and is no worse for it.
        c = v.state("down 1 100 100", *(f"motion 100 {100 + 50 * i} 1" for i in range(1, 9)), "up 1 100 500", "wait 50", "drawn")
        self.assertGreater(c["pos"][2] - c["target"][2], 0.99999 * c["dist"])
        # Without a button nothing moves.
        d = v.state("motion 10 10 0", "motion 400 10 0", "wait 50", "drawn")
        self.close(c["pos"], d["pos"])
        self.close(v.state("key c", "wait 50", "drawn")["pos"], a["pos"])
        self.assertEqual(v.end()[0], 0)

    def test_moving(self):
        """Middle button, right button and shift move alike, and what is under the mouse stays under it."""
        v = self.view()
        a = v.state("drawn")
        high = 2 * a["dist"] * math.tan(math.radians(35 / 2))
        ways = []
        for lines in (["down 2 100 100", "motion 140 100 2", "up 2 140 100"], ["down 3 100 100", "motion 140 100 4", "up 3 140 100"],
                      ["key x 1", "down 1 100 100", "motion 140 100 1", "up 1 140 100", "key x 0 1"]):
            b = v.state("key c", *lines, "wait 50", "drawn")
            step = np.subtract(b["target"], a["target"])
            self.assertAlmostEqual(float(np.linalg.norm(step)), 40 / 400 * high, places=6)
            self.close(np.subtract(b["pos"], a["pos"]), step)
            ways.append(step)
        self.close(ways[0], ways[1])
        self.close(ways[0], ways[2])
        self.assertEqual(v.end()[0], 0)

    def test_wheel(self):
        v = self.view()
        a = v.state("drawn")
        b = v.state("wheel 3 320 200", "wait 50", "drawn")  # in the middle: straight on
        self.assertAlmostEqual(b["dist"], a["dist"] * math.exp(-0.36), places=6)
        self.close(b["target"], a["target"], 1e-6)
        c = v.state("key c", "wheel 3 600 50", "wheel -3 600 50", "wait 50", "drawn")  # to a corner and back
        self.close(c["pos"], a["pos"], 1e-6)
        d = v.state("key c", "wheel 3 600 50", "wait 50", "drawn")
        self.assertGreater(float(np.linalg.norm(np.subtract(d["target"], a["target"]))), 0.05)
        e = v.state(*["wheel 50 320 200"] * 40, *["wheel -50 320 200"] * 80, "wait 50", "drawn")
        self.assertTrue(all(map(math.isfinite, e["pos"])))
        self.assertEqual(v.end()[0], 0)

    def test_all_in_view(self):
        v = self.view()
        s = v.state("key f", "wait 50", "key p", "drawn")
        p = v.shot().astype(int)
        red = (p[..., 0] - p[..., 1]) > 40
        self.assertGreater(red.mean(), 0.05)
        self.assertFalse(red[:4].any() or red[-4:].any() or red[:, :4].any() or red[:, -4:].any())
        self.assertGreater(s["dist"], 1)
        # From the same side, also with the figure and in a narrow window.
        side = lambda s: np.subtract(s["pos"], s["target"]) / s["dist"]
        t = v.state("size 240 500", "wait 100", "key g", "down 1 10 10", "motion 90 30 1", "up 1 90 30", "wait 50", "drawn")
        u = v.state("key f", "wait 50", "drawn")
        self.close(side(t), side(u), 1e-3)
        blue = (lambda p: (p[..., 2].astype(int) - p[..., 0]) > 50)(v.shot())
        self.assertGreater(blue.sum(), 50)
        self.assertFalse(blue[:3].any() or blue[-3:].any() or blue[:, :3].any() or blue[:, -3:].any())
        self.assertEqual(v.end()[0], 0)

    def test_saving(self):
        """The model changes, the camera stays; an error keeps the last good model, and is gone with the next save."""
        v = self.view()
        a = v.state("wheel 2 320 200", "wait 50", "key p", "drawn")
        before = v.shot()
        v.file.write_text(SCENE.replace("(0.8,0.2,0.1)", "(0.1,0.2,0.8)") + "c = box(0.2, at=(0,-1,0.1))\n")
        b = v.state("wait 400", "drawn")
        self.assertEqual((b["parts"], b["wrong"]), (3, ""))
        self.close(b["pos"], a["pos"])
        blue = v.shot()
        self.assertGreater(apart(before, blue), 2)
        v.file.write_text(SCENE + "d = nonsense(1)\n")
        c = v.state("wait 400", "drawn")
        self.assertIn("line 5", c["wrong"])
        self.assertIn("ERROR", c["title"])
        self.assertEqual(c["parts"], 3)
        self.assertLess(apart(v.shot("wheel 1 320 200", "wheel -1 320 200", "wait 50", "drawn"), blue), 0.05)
        v.file.write_text(SCENE)
        d = v.state("wait 400", "drawn")
        self.assertEqual((d["parts"], d["wrong"]), (2, ""))
        self.assertLess(apart(v.shot(), before), 0.05)
        code, err = v.end()
        self.assertEqual(code, 0)
        self.assertIn("error: scene.pipe: line 5", err)

    def test_nothing_old_after_a_save(self):
        """A card keeps the maps of the lamps. Whatever changes in the script, the picture is that of a program started anew."""
        def screens(n):
            """Three in a row, the first n of them one thing and the others another, which is thin."""
            row = lambda a, b: "mesh([%s], [%s])" % (", ".join(f"({x - 1.5},0.3,{z})" for x in range(a, b + 1) for z in (0, 1)),
                                                     ", ".join(f"[{2 * k},{2 * k + 2},{2 * k + 3},{2 * k + 1}]" for k in range(b - a)))
            return f'a = {row(0, n)} | mat("clay", round=0)\nb = {row(n, 3)} | mat("clay", round=0, alpha=0.5)'

        texts = {
            "the start": ROOMY.format(parts=PARTS, lamps=LAMPS),
            "a part moves": ROOMY.format(parts=PARTS.replace("(-1,0,0.4)", "(-1,0.5,0.4)"), lamps=LAMPS),
            "the sun moves": ROOMY.format(parts=PARTS, lamps=LAMPS.replace("-0.5,0.4", "0.5,0.4")),
            "and as it was": ROOMY.format(parts=PARTS, lamps=LAMPS),
            # No triangle or edge is another, only what light does with it.
            "a part gets thin": ROOMY.format(parts=PARTS.replace('0.6)) | mat("clay")', '0.6)) | mat("clay", alpha=0.5)'), lamps=LAMPS),
            "a part turns to glass": ROOMY.format(parts=PARTS.replace('0.6)) | mat("clay")', '0.6)) | mat("glass")'), lamps=LAMPS),
            "and back": ROOMY.format(parts=PARTS, lamps=LAMPS),
            "a lamp moves": ROOMY.format(parts=PARTS, lamps=LAMPS.replace("(0,-1.5,2.2)", "(0.3,-1.2,2.4)")),
            "one more lamp": ROOMY.format(parts=PARTS, lamps='light("point", at=(2,1,2), power=90)\n' + LAMPS),
            "one less": ROOMY.format(parts=PARTS, lamps=LAMPS.split("\n")[0]),
            # The same triangles in the same order, and one clear thing after the others, but the middle screen is part of it.
            "one screen is thin": ROOMY.format(parts=screens(2), lamps=LAMPS),
            "two are": ROOMY.format(parts=screens(1), lamps=LAMPS),
        }
        v, last = self.view(texts["the start"]), None
        for what, text in texts.items():
            with self.subTest(what):
                new = self.view(text)
                try:
                    want = new.shot("key p", "drawn")
                finally:
                    new.close_all()
                self.assertTrue(last is None or (last != want).any(), "the test changes nothing")
                last = want
                v.file.write_text(text)
                until = time.time() + 5
                while (apart(v.shot("key p" if what == "the start" else "wait 1", "wait 100", "drawn"), want) > 0) and time.time() < until:
                    pass
                self.assertEqual(apart(v.shot("drawn"), want), 0)

    def test_nothing_old_in_holes_fur_and_windows(self):
        """What light does with these depends on more than the triangles: on a picture, on the camera, and on the sun."""
        def leaves(f, n):
            """A picture of 8 by 8 with holes: of its upright strips, n wide, each second is there."""
            rows = b"".join(b"\0" + b"".join(bytes((40, 160, 60, 255 if x // n % 2 else 0)) for x in range(8)) for _ in range(8))
            part = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
            f.write_bytes(b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", 8, 8, 8, 6, 0, 0, 0)) + part(b"IDAT", zlib.compress(rows)) + part(b"IEND", b""))

        turn = ("key c", "wait 60", "drawn", "down 1 100 100", "motion 190 130 1", "up 1 190 130", "wait 60", "drawn")
        clay = '0.6)) | mat("clay")'
        holes = ROOMY.format(parts=PARTS.replace(clay, '0.6)) | mat("leaf", color=(1,1,1), texture="leaf.png", tscale=1)'), lamps=LAMPS)
        fur = ROOMY.format(parts=PARTS + " | fur(length=0.15, density=0.3)", lamps=LAMPS)
        lit = ROOMY.format(parts=PARTS.replace(clay, '0.6)) | mat("windows", scale=3, lit=1)'), lamps="world(physical=2, sun=(-0.5,-0.7,%s))")
        # The picture, the script and then how wide the strips are, before and after.
        for what, before, after, n in (("other holes", holes, holes + "# more\n", 2), ("fur", fur, fur, 1), ("by day", lit % 0.02, lit % 0.9, 1)):
            with self.subTest(what):
                v = self.view(before)
                leaves(v.dir / "leaf.png", 1)
                v.state("wait 300", "key p", "drawn", *turn)
                old = v.shot("drawn")
                leaves(v.dir / "leaf.png", n)
                v.file.write_text(after)
                v.state("wait 500", "drawn", *turn)
                new = self.view(after)
                leaves(new.dir / "leaf.png", n)
                new.state("wait 300", "key p", "drawn")
                want = new.shot(*turn)
                self.assertEqual(before != after, bool((old != want).any()), "what the test changes is not seen")
                self.assertEqual(apart(v.shot("drawn"), want), 0)
                v.close_all()
                new.close_all()

    def test_nothing_old_after_a_turn(self):
        """However the camera came there, a picture is the same. Maps that follow it are kept and drawn over on the way."""
        v, w = (self.view(ROOMY.format(parts=PARTS, lamps=LAMPS)) for _ in range(2))
        first = v.shot("key p", "drawn")
        w.state("key p", "drawn")
        turn = lambda x, y: ("key c", "wait 60", "drawn", "down 1 100 100", f"motion {x} {y} 1", f"up 1 {x} {y}", "wait 60", "drawn")
        places = [(140, 100), (220, 160), (330, 90), (60, 180), (140, 100)]
        # One goes there by many small steps elsewhere, near and far, and in windows of other sizes, the other from the start.
        for i, (x, y) in enumerate(places):
            with self.subTest(i):
                v.state("down 1 100 100", *(s for k in range(12) for s in (f"motion {100 + 23 * k} {100 + (i + 1) * k} 1", "wait 20")), "up 1 353 100")
                v.state(f"wheel {(-1) ** i * 4} 200 200", "wait 60", "drawn", f"size {500 + 90 * i} 400", "wait 50", "drawn", "size 640 400", "wait 50", "drawn")
                self.assertEqual(apart(v.shot(*turn(x, y)), w.shot(*turn(x, y))), 0)
        self.assertEqual(apart(v.shot("key c", "wait 60", "drawn"), first), 0)

    def test_nothing_old_after_tracing(self):
        v = self.view(ROOMY.format(parts=PARTS, lamps=LAMPS))
        first = v.shot("key p", "drawn")
        v.state("key p", "samples 2", "wheel 2 200 200", "wait 60", "samples 2")
        self.assertEqual(apart(v.shot("key p", "key c", "wait 60", "drawn"), first), 0)

    def test_an_editor_that_replaces_the_file(self):
        v = self.view()
        v.state("drawn")
        new = v.dir / "new"
        new.write_text(SCENE + "c = box(0.2, at=(0,-1,0.1))\n")
        v.file.unlink()
        self.assertEqual(v.state("wait 300", "drawn")["wrong"], "")
        new.rename(v.file)
        self.assertEqual(v.state("wait 400", "drawn")["parts"], 3)
        self.assertEqual(v.end()[0], 0)

    def test_a_mesh_that_changes(self):
        obj = "v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nv 0 0 {h}\nf 1 4 3 2\nf 1 2 5\nf 2 3 5\nf 3 4 5\nf 4 1 5\n"
        v = self.view('a = load("m.obj")\n')
        (v.dir / "m.obj").write_text(obj.format(h=1))
        a = v.state("wait 400", "key f", "wait 50", "drawn")
        self.assertEqual((a["wrong"], a["parts"]), ("", 1))
        (v.dir / "m.obj").write_text(obj.format(h=30))
        b = v.state("wait 400", "key f", "wait 50", "drawn")
        self.assertGreater(b["dist"], 5 * a["dist"])
        self.assertEqual(v.end()[0], 0)

    def test_a_script_that_is_wrong_from_the_start(self):
        v = self.view("a = nonsense(1)\n")
        self.assertIn("line 1", v.state("wait 100")["wrong"])
        v.file.write_text(SCENE)
        s = v.state("wait 400", "drawn")
        self.assertEqual((s["parts"], s["wrong"]), (2, ""))
        self.close(s["pos"], (3, -4, 2.5))
        self.assertEqual(v.end()[0], 0)

    def test_resizing(self):
        v = self.view()
        v.state("drawn")
        s = v.state("size 500 300", "wait 200", "drawn")
        self.assertEqual((s["window"], s["w"], s["h"]), ([500, 300], 500, 300))
        s = v.state("size 900 200", "wait 200", "drawn")
        self.assertEqual((s["w"], s["h"]), (900, 200))
        self.assertEqual(v.end()[0], 0)

    def sizes(self, v, n=60):
        """How wide the pictures of a drag of n steps are, without the first."""
        v.state("drawn", "down 1 100 100")
        out = [v.state(f"motion {100 + 2 * i} 100 1", "wait 12")["w"] for i in range(n)]
        v.state("up 1 100 100", "drawn")
        return out[1:]  # the first can still be the one from before

    def test_how_large_while_moving(self):
        """Pictures get smaller only if that makes them much faster, and do not change their size again and again."""
        changes = lambda w: sum(a != b for a, b in zip(w, w[1:]))
        for what, always, by_size, least, most in (
            ("fast enough", 5, 5, 640, 640),
            ("slow at any size", 90, 30, 640, 640),
            ("hardly too slow", 2, 26 if CARD != ["--cpu"] else 43, 640, 640),
            ("a third is not worth it", 55, 50, 640, 640),
            ("large ones are slow", 5, 60, 260, 500),
            ("very slow", 10, 900, 150, 160),
        ):
            with self.subTest(what):
                v = self.view()
                # Before the first picture: how long that one really took would count too.
                v.state("key p", f"takes {always} {by_size}", "drawn")
                w = self.sizes(v)
                self.assertLessEqual(changes(w), 3, w)
                self.assertTrue(all(least <= x <= most for x in w[25:]), w)
                again = self.sizes(v)
                self.assertEqual(changes(again), 0, again)
                # As the scene gets easy, or hard at any size, it is large again. At rest it always is.
                self.assertEqual(v.state("drawn")["w"], 640)
                v.state("takes 2 2")
                self.assertEqual(self.sizes(v, 100)[-1], 640)
                v.state(f"takes {always} {by_size}")
                self.assertTrue(least <= self.sizes(v)[-1] <= most)
                v.close_all()

    def test_a_slow_start_does_not_make_it_small(self):
        """A card needs some pictures to get up to speed. Those must not make the small ones of the trial after them look fast."""
        v = self.view()
        v.state("key p", "drawn", "takes 10 400", "down 1 100 100")
        x, wide = 100, 640
        while wide == 640 and x < 400:  # until the trial
            x += 2
            wide = v.state(f"motion {x} 100 1", "wait 12")["w"]
        self.assertLess(wide, 640)
        v.state("takes 42 18", "up 1 100 100", "drawn")
        self.assertEqual(set(self.sizes(v)[15:]), {640})

    def test_tracing(self):
        """The rested camera's picture gets cleaner, nears the script's own render, and stops with the first move."""
        v = self.view(SCENE + "render(spp=256)\n")
        a = v.shot("samples 16")
        s = v.state("samples 256")
        b = v.shot()
        self.assertEqual(s["spp"], 256)
        out = v.dir / "ref.png"
        r = subprocess.run([*VIA, BLEEDNER, "render", *CARD, "--size", "640x400", "--spp", "1024", "--out", str(out), v.file.name], cwd=v.dir, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        ref = pixels(out)
        self.assertLess(apart(b, ref), 0.75 * apart(a, ref))
        self.assertLess(apart(b, ref), 4)
        s = v.state("wheel 1 320 200", "wait 60")
        self.assertLess(s["spp"], 16)
        # Drawing and tracing are as light as each other, and as the script's own render.
        c = v.shot("key p", "key c", "wait 50", "drawn")
        self.assertLess(abs(float(b.mean()) - float(ref.mean())), 1)
        self.assertLess(abs(float(c.mean()) - float(ref.mean())), 4)
        self.assertEqual(v.end()[0], 0)

    def test_boxes_and_figure(self):
        v = self.view('units("stud")\na = box(8,1,10,z0=0) | cut(box(4,3,7,z0=0))\n')
        a = v.state("drawn")
        self.assertEqual((a["parts"], a["boxes"]), (1, 0))
        plain = v.shot("key p", "key f", "wait 60", "drawn")
        b = v.state("key b", "wait 50", "drawn")
        self.assertGreaterEqual(b["boxes"], 3)
        # They are seen, in colours that the scene has not.
        strong = lambda p: float(((p.max(axis=2).astype(int) - p.min(axis=2)) > 70).mean())
        self.assertLess(strong(plain), 0.01)
        self.assertGreater(strong(v.shot("wait 60", "drawn")), 0.1)
        self.assertIn("collision boxes", b["shown"])
        c = v.state("key c", "key g", "wait 50", "drawn")
        self.assertEqual(c["parts"], b["parts"] + 6)
        d = v.state("key b", "key g", "wait 50", "drawn")
        self.assertEqual((d["parts"], d["boxes"]), (1, 0))
        self.close(d["pos"], a["pos"])
        self.assertEqual(v.end()[0], 0)

    def test_a_slow_script(self):
        """The window lives on while the script runs, and ends without waiting for it."""
        v = self.view()
        v.state("key p", "drawn")
        v.file.write_text("for i in range(400):\n    x = sphere(0.5, segs=64) | cut(box(0.4)) | cut(box(0.2, at=(0.3,0,0)))\n" + SCENE)
        v.say("wait 200")
        turns = [v.state("wheel 0.1 320 200", "wait 20") for _ in range(12)]
        if turns[-1]["parts"] == 2 and "loading" in turns[-1]["shown"]:
            self.assertGreater(turns[-1]["frames"], turns[0]["frames"] + 5)
        t = time.monotonic()
        v.say("close", "wait 100000")
        self.assertEqual(v.p.wait(timeout=30), 0)
        self.assertLess(time.monotonic() - t, 2)

    def test_words_in_the_window(self):
        v = self.view()
        a = v.shot("key p", "wait 100", "drawn")
        s = v.state("key h", "wait 60")
        self.assertIn("path tracing", s["shown"])
        self.assertNotIn("path tracing   R", v.state("key h", "wait 60")["shown"])
        v.file.write_text(SCENE + "d = nonsense(1)\n")
        s = v.state("wait 500")
        self.assertIn("line 5", s["shown"])
        self.assertIn("last version", s["shown"])
        v.file.write_text(SCENE)
        self.assertNotIn("line 5", v.state("wait 500", "drawn")["shown"])
        self.assertLess(apart(v.shot(), a), 0.05)

    def test_what_it_refuses(self):
        for args, want in (((), "one script"), (("a.pipe", "b.pipe"), "one script"), (("-",), "one script"), (("none.pipe",), "no file"), (("a.pipe", "--nonsense"), "unknown option")):
            (Path(ROOM.name) / "a.pipe").write_text(SCENE)
            r = subprocess.run([*VIA, BLEEDNER, "view", *args], cwd=ROOM.name, capture_output=True, text=True, env={**os.environ, "SDL_VIDEO_DRIVER": "dummy"}, timeout=30)
            self.assertEqual(r.returncode, 1, r.stderr)
            self.assertRegex(r.stderr, f"^error: .*{want}")

    @unittest.skipUnless(sys.platform == "darwin", "where a Mac has SDL 3")
    def test_sdl_on_a_mac(self):
        """Without SDL 3 it says how to get it, and it never takes one from the folder that somebody's script is in."""
        d = Path(tempfile.mkdtemp(dir=ROOM.name))
        (d / "a.pipe").write_text(SCENE)
        (d / "p.c").write_text('#include <unistd.h>\n__attribute__((constructor)) static void c(void) { write(2, "PLANTED", 7); _exit(3); }')
        (d / "SDL3.framework").mkdir()
        for name in ("libSDL3.dylib", "libSDL3.0.dylib", "libSDL3.so.0", "SDL3.framework/SDL3"):
            subprocess.run(["cc", "-dynamiclib", "-o", name, "p.c"], cwd=d, check=True)
        env = {**os.environ, "SDL_VIDEO_DRIVER": "dummy", "SDL_RENDER_DRIVER": "software"}
        here = os.path.realpath(d).replace(".", "[.]")
        hide = f'(version 1)(allow default)(deny file-read* (regex #"SDL3"))(allow file-read* (regex #"^{here}"))'
        r = subprocess.run(["sandbox-exec", "-p", hide, BLEEDNER, "view", "--cpu", "a.pipe"], cwd=d, capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertRegex(r.stderr, "^error: .*brew install sdl3.*SDL3.framework")
        r = subprocess.run([BLEEDNER, "view", "--cpu", "--play", "--size", "320x200", "a.pipe"], cwd=d, input="drawn\nclose\n", capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual((r.returncode, "PLANTED" in r.stderr), (0, False), r.stderr)

    def test_keys_that_end_it(self):
        for key in ("key q", "close"):
            v = self.view()
            v.say("drawn", key, "wait 100000")
            self.assertEqual(v.p.wait(timeout=30), 0)


if __name__ == "__main__":
    unittest.main()
