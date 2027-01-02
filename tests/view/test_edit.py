#!/usr/bin/env python3
import json, math, os, stat, subprocess, sys, time, unittest
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from test_view import BLEEDNER, CARD, LAMPS, PARTS, ROOMY, SCENE, VIA, View, apart

CONTROL, SHIFT, ESCAPE, REMOVE = 64, 1, "\x1b", "\x7f"
STILL = 'camera((3,-4,2.5), (0.3,0,0.4), fov=35)\n'
LAMP = 'light("area", at=(2,-3,4), look=(0,0,0), size=1, power=200)\n'


def seen(state, point, fov=35, size=(640, 400)):
    pos, target = np.array(state["pos"]), np.array(state["target"])
    ahead = (target - pos) / np.linalg.norm(target - pos)
    right = np.cross(ahead, (0, 0, 1))
    right /= np.linalg.norm(right)
    up, rel = np.cross(right, ahead), np.array(point, float) - pos
    half = rel @ ahead * math.tan(math.radians(fov / 2))
    return ((rel @ right / half / (size[0] / size[1]) + 1) * size[0] / 2, (1 - rel @ up / half) * size[1] / 2)


class Edit(unittest.TestCase):
    def view(self, text, *args, **more):
        v = View(text, *args, **more)
        self.addCleanup(v.close_all)
        v.state("key p", "wait 50", "drawn")
        return v

    def bytes_view(self, data, *args):
        v = View("a = box(1)\n", *args)
        self.addCleanup(v.close_all)
        v.file.write_bytes(data)
        v.state("key p", "wait 500", "drawn")
        return v

    def click(self, v, point, **more):
        x, y = seen(v.state(), point, **more)
        return v.state(f"down 1 {x} {y}", f"up 1 {x} {y}", "wait 30", "drawn")

    def grip(self, state, axis):
        x0, y0, x1, y1 = state["arrows"][axis]
        return x0 + (x1 - x0) * 0.6, y0 + (y1 - y0) * 0.6, x1 - x0, y1 - y0

    def drag(self, v, axis, part=1.0, keys=(), last=True):
        x, y, dx, dy = self.grip(v.state(), axis)
        lines = [f"down 1 {x} {y}", *keys]
        lines += [f"motion {x + dx * part * k / 4} {y + dy * part * k / 4} 1" for k in range(1, 5)]
        if last:
            lines += [f"up 1 {x + dx * part} {y + dy * part}", *(["key x 0 1"] if keys else []), "wait 60", "drawn"]
        else:
            lines += ["wait 60", "drawn"]
        return v.state(*lines)

    def boxes(self, v):
        r = subprocess.run([*VIA, BLEEDNER, "eval", "--json", v.file.name], cwd=v.dir, capture_output=True, text=True, timeout=60)
        out = json.loads(r.stdout)
        self.assertTrue(out["ok"], out)
        return {k: (np.array(p["bbox_min"]), np.array(p["bbox_max"])) for k, p in out["parts"].items()}

    def near(self, a, b, by=1e-4):
        self.assertLess(float(np.abs(np.subtract(a, b)).max()), by, (a, b))

    def test_a_click_picks(self):
        v = self.view(SCENE)
        start = v.state()
        self.assertEqual((start["picked"], start["arrows"]), ("", []))
        plain = v.shot()
        s = self.click(v, (0, 0, 0.5))
        self.assertEqual(s["picked"], "a")
        self.assertIn("a, line 1", s["title"])
        self.assertIn("a, line 1", s["shown"])
        self.assertEqual((s["pos"], s["target"]), (start["pos"], start["target"]))
        self.assertGreater(apart(v.shot(), plain), 0.2)
        s = self.click(v, (1.2, 0, 0.3))
        self.assertEqual(s["picked"], "b")
        self.assertIn("b, line 2", s["title"])
        s = v.state("down 1 5 5", "up 1 5 5", "wait 30", "drawn")
        self.assertEqual(s["picked"], "")
        self.assertEqual(apart(v.shot(), plain), 0)
        self.assertEqual(v.file.read_text(), SCENE)

    def test_arrows_are_where_the_part_is(self):
        v = self.view(SCENE)
        s = self.click(v, (0, 0, 0.5))
        long = 0.4 * math.tan(math.radians(35 / 2)) * float(np.dot(np.subtract((0, 0, 0.5), s["pos"]), np.subtract(s["target"], s["pos"]))) / s["dist"]
        for axis in range(3):
            tip = [0, 0, 0.5]
            tip[axis] += long
            self.near(s["arrows"][axis], (*seen(s, (0, 0, 0.5)), *seen(s, tip)), 1e-3)
        p = v.shot().astype(int)
        for axis, at in enumerate(((226, 72, 62), (92, 186, 70), (72, 132, 240))):
            x, y, *_ = self.grip(s, axis)
            self.assertLess(np.abs(p[int(y) - 1:int(y) + 2, int(x) - 1:int(x) + 2] - at).sum(axis=2).min(), 12)
        x, y = seen(s, (0.5, -0.5, 0.25))
        self.assertLess(np.abs(p[int(y) - 1:int(y) + 2, int(x) - 1:int(x) + 2] - (255, 176, 64)).sum(axis=2).min(), 60)

    def test_a_drag_on_a_part_still_turns(self):
        v, w = self.view(SCENE), self.view(SCENE)
        x, y = seen(v.state(), (0, 0, 0.5))
        lines = lambda x, y: (f"down 1 {x} {y}", f"motion {x + 30} {y + 9} 1", f"up 1 {x + 30} {y + 9}", "wait 30", "drawn")
        a, b = v.state(*lines(x, y)), w.state(*lines(20, 20))
        self.assertEqual(a["picked"], "")
        self.near(a["pos"], b["pos"], 1e-9)
        s = self.click(w, (1.2, 0, 0.3))
        x, y = seen(s, (0, 0, 0.9))
        t = w.state(*lines(x, y))
        self.assertEqual(t["picked"], "b")
        self.assertGreater(float(np.linalg.norm(np.subtract(t["pos"], s["pos"]))), 0.1)
        x, y = seen(t, (0, 0, 0.5))
        s = w.state(f"down 1 {x} {y}", f"motion {x + 2} {y} 1", f"up 1 {x + 2} {y}", "wait 30", "drawn")
        self.assertEqual(s["picked"], "a")
        self.near(s["pos"], t["pos"], 1e-9)

    def test_moving_along_each_axis(self):
        for axis in range(3):
            with self.subTest("xyz"[axis]):
                v = self.view(SCENE)
                old = self.boxes(v)
                before = self.click(v, (0, 0, 0.5))
                s = self.drag(v, axis)
                text = v.file.read_text()
                want = [0.0, 0.0, 0.0]
                inside = text.split("\n")[0].split(" | move(")[1].rstrip(")").split(",")
                want[axis] = float(inside[axis])
                self.assertEqual([x for i, x in enumerate(inside) if i != axis], ["0", "0"])
                self.assertEqual(text, SCENE.replace('(0.8,0.2,0.1))\n', f'(0.8,0.2,0.1)) | move({",".join(inside)})\n'))
                self.assertLessEqual(len(inside[axis]), 6)
                new = self.boxes(v)
                for k in range(2):
                    self.near(new["a"][k], old["a"][k] + want)
                    self.near(new["b"][k], old["b"][k])
                self.near(s["arrows"][axis][:2], seen(s, np.add((0, 0, 0.5), want)), 0.01)
                self.assertGreater(want[axis], 0.1)
                self.assertEqual((s["picked"], s["wrong"]), ("a", ""))
                self.near(s["pos"], before["pos"], 1e-12)
                v.close_all()

    def test_what_is_held_stays_under_the_mouse(self):
        v = self.view(SCENE)
        s = self.click(v, (0, 0, 0.5))
        x, y, dx, dy = self.grip(s, 0)
        t = self.drag(v, 0, -0.8)
        moved = float(v.file.read_text().split("move(")[1].split(",")[0])
        grabbed = min(np.linspace(0, 1, 4001), key=lambda k: math.dist(seen(s, (k, 0, 0.5)), (x, y)))
        self.assertLess(math.dist(seen(t, (grabbed + moved, 0, 0.5)), (x - 0.8 * dx, y - 0.8 * dy)), 1.5)

    def test_it_moves_while_it_is_dragged(self):
        v = self.view(SCENE)
        s = self.click(v, (0, 0, 0.5))
        still = v.shot()
        t = self.drag(v, 0, last=False)
        self.assertGreater(t["arrows"][0][0], s["arrows"][0][0] + 20)
        self.assertIn("a: x +", t["shown"])
        self.assertEqual(v.file.read_text(), SCENE)
        live = v.shot()
        self.assertGreater(apart(live, still), 1)
        u = v.state(f"key {ESCAPE}", "wait 30", "drawn")
        self.assertEqual((u["picked"], u["arrows"]), ("a", s["arrows"]))
        self.assertEqual(v.file.read_text(), SCENE)
        u = v.state("motion 400 300 1", "motion 500 200 1", "up 1 500 200", "wait 30", "drawn")
        self.near(u["pos"], s["pos"], 1e-12)
        self.assertEqual(u["picked"], "a")
        v.state("wait 2600", "drawn")
        self.assertEqual(apart(v.shot(), still), 0)
        self.assertEqual(v.state(f"key {ESCAPE}", "wait 30", "drawn")["picked"], "")
        v.say(f"key {ESCAPE}", "wait 100000")
        self.assertEqual(v.p.wait(timeout=30), 0)

    def test_the_new_picture_is_that_of_the_new_script(self):
        v = self.view(ROOMY.format(parts=PARTS, lamps=LAMPS))
        self.click(v, (-1, 0, 0.4), fov=40)
        self.drag(v, 0, last=False)
        v.state(f"key {ESCAPE}", "wait 30", "up 1 0 0")
        self.drag(v, 1)
        mine = v.shot(f"key {ESCAPE}", "wait 2600", "drawn")
        w = self.view(v.file.read_text())
        self.assertIn("move(", v.file.read_text())
        self.assertLessEqual(apart(mine, w.shot()), 0 if CARD == ["--cpu"] else 0.02)

    def test_steps(self):
        for unit, size, at in (("m", 1, 0.1), ("stud", 4, 1), ("mm", 2, 0.1)):
            with self.subTest(unit):
                v = self.view(f'units("{unit}")\na = box({size})\n' + LAMP + f"camera(({3 * size},{-4 * size},{2.5 * size}), (0,0,0), fov=35)\n")
                self.click(v, (0, 0, 0))
                s = self.drag(v, 0, keys=("key x 64",))
                first = v.file.read_text().split("\n")[1]
                by = float(first.split("move(")[1].split(",")[0])
                self.assertGreater(by, 0)
                self.assertAlmostEqual(by / at, round(by / at), places=9)
                self.assertEqual(first, f"a = box({size}) | move({by:g},0,0)")
                self.near(self.boxes(v)["a"][0], (by - size / 2, -size / 2, -size / 2))
                self.assertEqual(s["picked"], "a")
                self.drag(v, 0, -1.0, keys=("key x 64",))
                second = float(v.file.read_text().split("move(")[1].split(",")[0])
                self.assertLess(second, by)
                self.assertEqual(v.file.read_text().count("move("), 1)
                self.near(self.boxes(v)["a"][0], (second - size / 2, -size / 2, -size / 2))
                v.close_all()

    def test_every_other_byte_stays(self):
        old = b'# \xc3\xa9 chair\r\n\r\nunits("mm")  \r\n\ta = box(1) \t| move( 0.25, -0.5,+1 )  # a | move(9,9,9)\r\n\r\n' + (LAMP + STILL).replace("\n", "\r\n").encode() + b"  # the end"
        v = self.bytes_view(old)
        self.click(v, (0.25, -0.5, 1))
        self.drag(v, 2, 0.5)
        new = v.file.read_bytes()
        up = new.split(b"-0.5,")[1].split(b" )")[0]
        self.assertEqual(new, old.replace(b"+1 )", up + b" )"))
        self.assertGreater(float(up), 1)
        self.near(self.boxes(v)["a"][0], (-0.25, -1, float(up) - 0.5))
        v.state("key z 64", "wait 60", "drawn")
        self.assertEqual(v.file.read_bytes(), old)
        v.state("key y 64", "wait 60", "drawn")
        self.assertEqual(v.file.read_bytes(), new)
        v.state("key z 64", "wait 30", f"key z {CONTROL | SHIFT}", "wait 60", "drawn")
        self.assertEqual(v.file.read_bytes(), new)
        s = v.state("key z 64", "wait 30", "key z 64", "wait 60", "drawn")
        self.assertEqual(v.file.read_bytes(), old)
        self.assertIn("nothing to undo", s["shown"])
        self.assertEqual(s["picked"], "a")

    def test_someone_else_wrote_the_file(self):
        v = self.view(SCENE)
        self.click(v, (0, 0, 0.5))
        self.drag(v, 0, last=False)
        mine = SCENE + "# mine\n"
        v.file.write_text(mine)
        s = v.state("up 1 300 300", "wait 500", "drawn")
        self.assertEqual(v.file.read_text(), mine)
        self.assertEqual((s["picked"], s["parts"], s["wrong"]), ("a", 2, ""))
        self.near(s["arrows"][0][:2], seen(s, (0, 0, 0.5)), 1e-3)
        self.drag(v, 0)
        mine = v.file.read_text().replace("# mine", "# still mine")
        self.assertIn("move(", mine)
        v.file.write_text(mine)
        s = v.state("key z 64", "wait 500", "drawn")
        self.assertEqual(v.file.read_text(), mine)
        self.assertIn("changed by something else", s["shown"])

    def test_a_second_change_waits_for_the_first(self):
        slow = "def w(n) = sum([sin(i) for i in range(n)])\nq = [w(30000) for i in range(60)]\n"
        v = self.view(slow + SCENE)
        v.state("wait 200", "drawn")
        s = self.click(v, (0, 0, 0.5))
        x, y, dx, dy = self.grip(s, 0)
        v.say(f"down 1 {x} {y}", f"motion {x + dx} {y + dy} 1", f"up 1 {x + dx} {y + dy}", f"down 1 {x + dx} {y + dy}", f"motion {x + 2 * dx} {y + 2 * dy} 1", f"up 1 {x + 2 * dx} {y + 2 * dy}", "key d 64")
        t = v.state("wait 5")
        self.assertEqual(t["shown"], "the last change is still loading")
        t = v.state("drawn")
        self.assertEqual(v.file.read_text().count("move("), 1)
        self.assertEqual((t["parts"], t["picked"]), (2, "a"))
        self.near(t["pos"], s["pos"], 1e-12)

    def test_what_is_refused(self):
        for what, text, point, name, why in (
            ("a loop", "a = [box(0.5, at=(i,0,0.3)) for i in range(2)]\n", (0, 0, 0.3), "a", "a loop in line 1"),
            ("copies", "a = box(0.5)\n[inst(a, name=f, at=(0,0,0.3)) for f in [\"k\"]]\n", (0, 0, 0.5), "k_0", "no line of its own"),
            ("copies of a part", "a = box(0.5, at=(5,5,5))\ninst(a, at=[(-5,-5,-4.7),(-4,-5,-4.7)])\n", (0, 0, 0.3), "a_0", "no line of its own"),
            ("no name", "box(0.5, at=(0,0,0.3))\n", (0, 0, 0.3), "result", "no line of its own"),
            ("a skeleton", 'rig = skeleton("biped", 1)\na = box(0.3,0.3,1,z0=0) | bind(rig)\n', (0, 0, 0.5), "a", "skeleton"),
        ):
            with self.subTest(what):
                v = self.view(text + LAMP + STILL)
                s = self.click(v, point)
                self.assertEqual((s["picked"], s["arrows"], s["wrong"]), (name, [], ""))
                self.assertIn(why, s["shown"].replace("\n", " "))
                self.assertIn(why, s["title"])
                self.assertEqual(v.file.read_text(), text + LAMP + STILL)
                v.close_all()

    def test_a_part_that_something_else_places(self):
        text = "a = sphere(0.4, at=(0,0,2)) | drop()\n" + LAMP + STILL
        v = self.view(text)
        s = self.click(v, (0, 0, 0.4))
        self.assertEqual(s["picked"], "a")
        t = self.drag(v, 2)
        self.assertEqual(v.file.read_text(), text)
        self.assertIn("something else in the script places it", t["shown"])
        self.near(t["arrows"][0], s["arrows"][0], 1e-3)
        self.assertEqual(v.state("key z 64", "wait 30")["shown"], "nothing to undo")

    def test_a_script_that_fails_with_the_change(self):
        text = SCENE + 'assert size_x(a) < 2\nassert clearance(a, b) > 0.35, "too near"\n'
        v = self.view(text)
        s = self.click(v, (0, 0, 0.5))
        t = self.drag(v, 0, 0.9)
        self.assertEqual(v.file.read_text(), text)
        self.assertEqual((t["picked"], t["wrong"], t["parts"]), ("a", "", 2))
        self.assertIn("too near", t["shown"])
        self.near(t["arrows"][0], s["arrows"][0], 1e-3)
        self.drag(v, 0, -0.5)
        self.assertIn("| move(-", v.file.read_text())

    def test_a_link_and_the_mode(self):
        v = self.view(SCENE)
        real = v.dir / "real"
        real.mkdir()
        v.file.rename(real / "x.pipe")
        v.file.symlink_to("real/x.pipe")
        (real / "x.pipe").chmod(0o640)
        v.state("wait 300", "drawn")
        self.click(v, (0, 0, 0.5))
        self.drag(v, 0)
        self.assertTrue(v.file.is_symlink())
        self.assertIn("move(", (real / "x.pipe").read_text())
        self.assertEqual(stat.S_IMODE((real / "x.pipe").stat().st_mode), 0o640)
        self.assertEqual(os.listdir(real), ["x.pipe"])

    def test_a_copy_and_taking_it_out(self):
        v = self.view(SCENE)
        self.click(v, (0, 0, 0.5))
        s = v.state("key d 64", "wait 60", "drawn")
        line = SCENE.split("\n")[0]
        self.assertEqual(v.file.read_text(), SCENE.replace(line, line + "\n" + line.replace("a = ", "a2 = ")))
        self.assertEqual((s["picked"], s["parts"]), ("a2", 3))
        self.assertIn("a2 is the copy", s["shown"].replace("\n", " "))
        self.drag(v, 0, -1.0)
        boxes = self.boxes(v)
        self.assertLess(boxes["a2"][0][0], boxes["a"][0][0] - 0.1)
        s = v.state(f"key {REMOVE}", "wait 60", "drawn")
        self.assertEqual((v.file.read_text(), s["picked"], s["parts"]), (SCENE, "", 2))
        self.assertIn("Ctrl+Z brings it back", s["shown"].replace("\n", " "))
        s = v.state("key z 64", "wait 60", "key z 64", "wait 60", "key z 64", "wait 60", "drawn")
        self.assertEqual((v.file.read_text(), s["parts"]), (SCENE, 2))

    def test_the_keys_of_a_mac(self):
        v = self.view(SCENE)
        self.click(v, (0, 0, 0.5))
        s = v.state("key d 1024", "wait 60", "drawn")
        self.assertEqual((s["picked"], s["parts"]), ("a2", 3))
        s = v.state("key \x08", "wait 60", "drawn")
        self.assertEqual((v.file.read_text(), s["parts"]), (SCENE, 2))
        s = v.state("key z 1024", "wait 60", "key z 1024", "wait 60", "drawn")
        self.assertEqual((v.file.read_text(), s["parts"]), (SCENE, 2))

    def test_a_part_with_detail_moves(self):
        text = '_f = icosphere(0.5, 4) | deform(noise, amount=0.1, scale=0.3)\na = _f | decimate(faces=100) | detail(_f, size=64)\n' + LAMP + STILL
        v = self.view(text)
        self.click(v, (0, 0, 0))
        s = self.drag(v, 0)
        self.assertEqual((s["picked"], s["wrong"]), ("a", ""))
        self.assertIn("| move(", v.file.read_text())

    def test_a_part_in_use_is_not_taken_out(self):
        text = SCENE + 'group("g", ["a"])\n'
        v = self.view(text)
        self.click(v, (0, 0, 0.5))
        s = v.state(f"key {REMOVE}", "wait 60", "drawn")
        self.assertEqual((v.file.read_text(), s["parts"]), (text, 2))
        self.assertIn("used in line 5", s["shown"])

    def test_level_view_and_a_choice(self):
        text = 'a = box(1, at=(0.3,0,0.4)) if 1 > 2 else box(0.5, at=(0.3,0,0.4)) | mat("clay")\n' + LAMP + STILL.replace("fov=35", "ortho=true")
        v = self.view(text)
        s = v.state("down 1 320 200", "up 1 320 200", "wait 30", "drawn")
        self.assertEqual(s["picked"], "a")
        self.near(s["arrows"][0][:2], (320, 200), 1e-6)
        t = self.drag(v, 0)
        new = v.file.read_text()
        by = float(new.split(") | move(")[1].split(",")[0])
        self.assertEqual(new, text.replace("a = ", "a = (").replace('mat("clay")', f'mat("clay")) | move({by:g},0,0)'))
        self.near(self.boxes(v)["a"][0], (0.05 + by, -0.25, 0.15))
        self.near(np.subtract(t["arrows"][0], s["arrows"][0])[:2], np.subtract(s["arrows"][0][2:], s["arrows"][0][:2]), 1.5)

    def test_the_only_part(self):
        text = "a = box(1)\na = a | flat()\n" + LAMP + STILL
        v = self.view(text)
        self.click(v, (0, 0, 0))
        s = v.state("key d 64", "wait 60", "drawn")
        self.assertIn("copy them by hand", s["shown"].replace("\n", " "))
        self.assertEqual(v.file.read_text(), text)
        s = v.state(f"key {REMOVE}", "wait 100", "drawn")
        self.assertEqual((v.file.read_text(), s["parts"], s["wrong"]), (LAMP + STILL, 0, ""))
        s = v.state("key z 64", "wait 100", "drawn")
        self.assertEqual((v.file.read_text(), s["parts"]), (text, 1))

    def test_a_move_before_the_look_changes(self):
        text = 'lid = cyl(0.6, 0.1) | move(0,0,0.55) | mat("wood",color="#7d5230")\n' + LAMP + STILL
        v = self.view(text)
        old = self.boxes(v)["lid"]
        self.click(v, (0, 0, sum(k[2] for k in old) / 2))
        s = self.drag(v, 2)
        up = v.file.read_text().split("move(0,0,")[1].split(")")[0]
        self.assertEqual(v.file.read_text(), text.replace("0.55", up))
        self.assertGreater(float(up), 0.65)
        for k in range(2):
            self.near(self.boxes(v)["lid"][k], old[k] + (0, 0, float(up) - 0.55))
        self.assertEqual((s["picked"], s["wrong"]), ("lid", ""))
        v.close_all()
        text = 'lid = cyl(0.6, 0.1) | move(0,0,0.55) | rot(0,0,30) | mat("wood")\n' + LAMP + STILL
        v = self.view(text)
        self.click(v, (0, 0, sum(k[2] for k in self.boxes(v)["lid"]) / 2))
        self.drag(v, 2)
        self.assertRegex(v.file.read_text(), r'^lid = cyl\(0.6, 0.1\) \| move\(0,0,0.55\) \| rot\(0,0,30\) \| mat\("wood"\) \| move\(0,0,[0-9.]+\)\n')

    def test_a_part_out_of_another_file(self):
        v = self.view(SCENE)
        (v.dir / "kit.pipe").write_text("lid = box(1, 1, 1, at=(0,0,0.5))\n")
        text = 'use("kit.pipe")\ninst(lid, at=(0,0,0))\nb = lid | move(1.5,0,0)\n' + LAMP + STILL
        v.file.write_text(text)
        r = subprocess.run([*VIA, BLEEDNER, "eval", v.file.name], cwd=v.dir, capture_output=True, text=True, timeout=60)
        if r.returncode:
            self.skipTest("this program does not know use()")
        v.state("wait 500", "drawn")
        s = self.click(v, (0, 0, 0.5))
        self.assertEqual((s["picked"], s["arrows"], s["wrong"]), ("lid_0", [], ""))
        for why in ("no line of its own", "kit.pipe"):
            self.assertIn(why, s["shown"].replace("\n", " "))
        v.state("key d 64", f"key {REMOVE}", "wait 60", "drawn")
        self.assertEqual(v.file.read_text(), text)
        self.click(v, (1.5, 0, 0.5))
        self.drag(v, 2)
        self.assertRegex(v.file.read_text(), r"\nb = lid \| move\(1.5,0,[0-9.]+\)\n")
        self.assertEqual((v.dir / "kit.pipe").read_text(), "lid = box(1, 1, 1, at=(0,0,0.5))\n")
        still = v.shot("wait 2600", "drawn")
        (v.dir / "kit.pipe").write_text("lid = box(0.5, 0.5, 0.5, at=(0,0,0.5))\n")
        self.assertGreater(apart(v.shot("wait 800", "drawn"), still), 1)

    def test_a_script_that_fails_follows_its_files(self):
        v = self.view(SCENE)
        mesh = lambda size: (v.dir / "m.obj").write_text(f"v 2 0 0\nv {2 + size} 0 0\nv 2 1 0\nf 1 2 3\n")
        mesh(1)
        v.file.write_text(SCENE + 'm = load("m.obj")\nassert size_x(m) > 2, "too small"\n')
        s = v.state("wait 500", "drawn")
        self.assertEqual(s["parts"], 2)
        self.assertIn("too small", s["wrong"])
        mesh(3)
        s = v.state("wait 500", "drawn")
        self.assertEqual((s["parts"], s["wrong"]), (3, ""))
        (v.dir / "m.obj").unlink()
        self.assertEqual(v.state("wait 500", "drawn")["parts"], 3)
        v.file.write_text(SCENE)
        s = v.state("wait 500", "drawn")
        self.assertEqual((s["parts"], s["wrong"]), (2, ""))

    def test_a_save_in_the_middle_of_a_write_wins(self):
        text = SCENE + "# " + "x" * (1 << 20) + "\n"
        met = 0
        for k in range(8):
            v = self.view(text)
            self.click(v, (0, 0, 0.5))
            theirs = v.dir / "theirs"
            theirs.write_text(SCENE + f"# theirs {k}\n")
            known = set(os.listdir(v.dir))
            v.say("key d 64", "wait 1500")
            end = time.monotonic() + 20
            while time.monotonic() < end and set(os.listdir(v.dir)) == known and v.file.stat().st_size == len(text):
                pass
            met += v.file.stat().st_size == len(text)
            os.replace(theirs, v.file)
            s = v.state("wait 600", "drawn")
            self.assertEqual(v.file.read_text()[-99:], (SCENE + f"# theirs {k}\n")[-99:])
            self.assertEqual((os.listdir(v.dir), s["parts"], s["wrong"]), ([v.file.name], 2, ""))
            v.close_all()
        self.assertGreater(met, 0)

    def failing(self):
        text = "a = box(1)\nb = box(1,at=(3,0,0))\nassert clearance(a,b)>1.8\n" + LAMP + "camera((4,-8,5), (1.5,0,0), fov=35)\n"
        v = self.view(text)
        self.click(v, (0, 0, 0))
        x, y, dx, dy = self.grip(v.state(), 0)
        return v, text, [f"down 1 {x} {y}", f"motion {x + dx} {y + dy} 1", f"up 1 {x + dx} {y + dy}"]

    def test_a_change_that_fails_never_reaches_the_file(self):
        for what, then in (("closed at once", ["close", "wait 1"]), ("undone and done again at once", ["key z 64", "key y 64"]), ("waited for", [])):
            with self.subTest(what):
                v, text, drag = self.failing()
                v.say(*drag, *then)
                if "close" in then:
                    v.p.wait(timeout=30)
                else:
                    self.assertEqual(v.state("wait 400", "drawn")["wrong"], "")
                    s = v.state("key y 64", "wait 400", "drawn")
                    self.assertIn("nothing to do again", s["shown"])
                    self.assertIn("nothing to undo", v.state("key z 64", "wait 400", "drawn")["shown"])
                self.assertEqual(v.file.read_text(), text)
                v.close_all()

    def test_a_part_that_goes_with_the_move(self):
        v, text, drag = self.failing()
        v.close_all()
        text = text.replace("assert clearance(a,b)>1.8", 'remove("a") if clearance(a,b)<1.8 else 0')
        v = self.view(text)
        self.click(v, (0, 0, 0))
        s = v.state(*drag, "wait 200", "drawn")
        self.assertEqual(v.file.read_text(), text)
        self.assertEqual((s["picked"], s["parts"]), ("a", 2))
        self.assertIn("a is not there any more with that", s["shown"].replace("\n", " "))

    def test_files_that_are_left_alone(self):
        for what, why in (("read only", "may only be read"), ("two names", "2 names")):
            with self.subTest(what):
                v = self.view(SCENE)
                other = v.dir / "other"
                if what == "two names":
                    os.link(v.file, other)
                else:
                    v.file.chmod(0o444)
                names, inode = sorted(os.listdir(v.dir)), v.file.stat().st_ino
                self.click(v, (0, 0, 0.5))
                s = self.drag(v, 0)
                self.assertIn(why, s["shown"].replace("\n", " "))
                self.assertEqual((v.file.read_text(), v.file.stat().st_ino, sorted(os.listdir(v.dir))), (SCENE, inode, names))
                self.assertEqual((s["picked"], s["wrong"]), ("a", ""))
                v.close_all()

    def test_over_a_traced_picture(self):
        v = self.view(SCENE)
        self.click(v, (0, 0, 0.5))
        s = v.state("key p", "samples 64")
        p = v.shot().astype(int)
        for axis, at in enumerate(((226, 72, 62), (92, 186, 70), (72, 132, 240))):
            x, y, *_ = self.grip(s, axis)
            self.assertLess(np.abs(p[int(y) - 1:int(y) + 2, int(x) - 1:int(x) + 2] - at).sum(axis=2).min(), 12)
        t = v.state(f"key {ESCAPE}", "wait 30")
        self.assertGreaterEqual(t["spp"], s["spp"])


if __name__ == "__main__":
    unittest.main()
