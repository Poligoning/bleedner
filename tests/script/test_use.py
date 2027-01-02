#!/usr/bin/env python3
import json, os, pathlib, subprocess, sys, tempfile, time, unittest
TOP = pathlib.Path(__file__).resolve().parents[2]
sys.path += [str(TOP / "tests/sync"), str(TOP / "tests/mcp")]
from server import BLEEDNER, Server as Sync, write
from test_mcp import Server as Mcp

KIT = '''wood = "#8a5a33"
side = 2
def post(h) = { w = h/8; box(w,w,h,z0=0) | mat("wood",color=wood) }
def slab(a) = box(a,a,0.5) | mat("wood",color=wood)
crate = box(side,1,1) | mat("wood",color=wood)
'''


class Use(unittest.TestCase):
    def setUp(s):
        t = tempfile.TemporaryDirectory()
        s.addCleanup(t.cleanup)
        s.d = os.path.realpath(t.name)
        s.file("kit.pipe", KIT)

    def file(s, name, text):
        p = pathlib.Path(s.d, name)
        p.parent.mkdir(parents=True, exist_ok=True)
        write(p, text)
        return str(p)

    def run_it(s, text, *more, name="scene.pipe", cwd=None):
        s.file(name, text)
        r = subprocess.run([BLEEDNER, "eval", "--json", *more, name if cwd is None else os.path.join(s.d, name)], capture_output=True, text=True, timeout=60, cwd=cwd or s.d, env={**os.environ, "BLEEDNER_CACHE": "off"})
        return json.loads(r.stdout)

    def good(s, text, *more, **k):
        j = s.run_it(text, *more, **k)
        s.assertTrue(j["ok"], j)
        return j

    def wrong(s, text, *more, **k):
        j = s.run_it(text, *more, **k)
        s.assertFalse(j["ok"], j)
        return j.get("errors", [j["error"]])

    def size(s, j, part):
        a = j["parts"][part]
        return [round(y - x, 3) for x, y in zip(a["bbox_min"], a["bbox_max"])]

    def same_files(s, a, b, *ends):
        for e in ends:
            s.assertEqual(pathlib.Path(s.d, a + e).read_bytes(), pathlib.Path(s.d, b + e).read_bytes(), e)

    def test_functions_variables_and_parts(s):
        j = s.good('use("kit.pipe")\na = crate | move(5,0,0)\nb = post(8)\nc = box(side)\n')
        s.assertEqual(list(j["parts"]), ["a", "b", "c"])
        s.assertEqual([s.size(j, p) for p in "abc"], [[2, 1, 1], [1, 1, 8], [2, 2, 2]])
        s.assertNotIn("warnings", j)

    def test_the_same_bytes_as_in_one_file(s):
        scene = 'a = crate | move(5,0,0)\nb = post(8)\nlight("sun")\ncamera((9,9,5),(0,0,0))\n'
        s.good('use("kit.pipe")\n' + scene, "--scene", "--out", "two.glb", "--render", "two.png", "--size", "96x64", "--fast")
        s.good(KIT.replace("crate", "_crate") + scene.replace("crate", "_crate"), "--scene", "--out", "one.glb", "--render", "one.png", "--size", "96x64", "--fast")
        s.same_files("one", "two", ".glb", ".png")
        j = s.good('units("stud")\nuse("kit.pipe")\n' + scene, "--roblox", "--out", "r.glb")
        s.assertIn("r.luau", j["written"])

    def test_nothing_else_of_it_counts(s):
        bare = s.good('use("kit.pipe")\na = crate\n', "--scene", "--out", "a.glb")
        s.file("kit.pipe", KIT + 'camera((1,1,1),(0,0,0))\nlight("sun")\nrender(size=(9,9),frames=7)\nworld(color=(1,0,0))\ngroup("g",["crate"])\nclips("x")\n'
                                 'print("hi")\nn = inst(crate,at=[(0,0,0),(3,0,0)])\nbox(1,1,1)\nq = box(1,1,1,at=(0,0,9)) | drop()\n')
        full = s.good('use("kit.pipe")\na = crate\n', "--scene", "--out", "b.glb")
        for j in (bare, full):
            s.assertEqual(list(j["parts"]), ["a"])
        s.assertNotIn("log", full)
        s.assertNotIn("lights", full)
        s.same_files("a", "b", ".glb")
        s.file("kit.pipe", KIT + 'assert side > 5, "too narrow"\n')
        s.assertIn("kit.pipe line 6", s.wrong('use("kit.pipe")\na = crate\n')[0])

    def test_a_name_set_again(s):
        j = s.good('use("kit.pipe")\nside = 4\ndef post(h) = box(h,h,h)\na = crate | move(0,0,0)\nb = post(3)\nc = box(side)\n')
        s.assertEqual([s.size(j, p) for p in "abc"], [[2, 1, 1], [3, 3, 3], [4, 4, 4]])
        s.assertNotIn("warnings", j)
        s.file("kit.pipe", "side = 2\ndef one() = box(side,1,1)\ndef two() = one() | add(box(1,1,3))\n")
        j = s.good('use("kit.pipe")\nside = 4\na = two()\ndef one() = box(7,1,1)\nb = two()\n')
        s.assertEqual([s.size(j, p) for p in "ab"], [[4, 1, 3], [7, 1, 3]])
        j = s.good("def f() = box(1)\ndef f() = box(2)\na = f()\n")
        s.assertEqual(s.size(j, "a"), [1, 1, 1])

    def test_two_files_with_one_name(s):
        s.file("other.pipe", 'side = 6\n_w = 1\ndef post(h) = box(h,1,1)\n')
        j = s.good('use("kit.pipe")\nuse("other.pipe")\na = post(3)\nb = box(side)\n')
        s.assertEqual([s.size(j, p) for p in "ab"], [[3, 1, 1], [6, 6, 6]])
        s.assertEqual(len(j["warnings"]), 2)
        for w, n in zip(j["warnings"], ("side", "post()")):
            s.assertTrue(w.startswith("line 2: use: other.pipe sets %s again, which kit.pipe has set" % n), w)
        s.file("other.pipe", 'use("kit.pipe")\nside = 6\n')
        s.assertNotIn("warnings", s.good('use("other.pipe")\na = box(side)\n'))
        j = s.good('side = 9\nuse("kit.pipe")\na = box(side)\n')
        s.assertEqual(s.size(j, "a"), [2, 2, 2])
        s.assertIn("Put the use() above", j["warnings"][0])

    def test_helpers_of_two_files(s):
        s.file("a.pipe", "_w = 1\na = box(_w)\n")
        s.file("b.pipe", "_w = 2\nb = box(_w)\n")
        s.assertNotIn("warnings", s.good('use("a.pipe")\nuse("b.pipe")\nc = a\nd = b\n'))
        s.file("a.pipe", "_w = 1\ndef a() = box(_w)\n")
        s.assertIn("sets _w again", s.good('use("a.pipe")\nuse("b.pipe")\nc = a()\n')["warnings"][0])

    def test_a_word_of_the_language(s):
        s.file("kit.pipe", "def box(a) = cyl(a,a)\npi = 3\n")
        s.assertEqual(s.size(s.good('use("kit.pipe")\na = box(1) | move(pi,0,0)\n'), "a"), [2, 2, 1])

    def test_folders(s):
        s.file("lib/props.pipe", 'use("deep/base.pipe")\nuse("../kit.pipe")\nlid = crate | scale(unit)\n')
        s.file("lib/deep/base.pipe", 'use("../../kit.pipe")\nunit = 0.5\n')
        text = 'use("lib/props.pipe")\nuse("./lib/../kit.pipe")\na = lid\n'
        for k in ({}, {"cwd": "/"}):
            j = s.good(text, **k)
            s.assertEqual(s.size(j, "a"), [1, 0.5, 0.5])
            s.assertNotIn("warnings", j)
        j = s.good('use("../kit.pipe")\na = crate\n', name="lib/inner.pipe")
        s.assertEqual(s.size(j, "a"), [2, 1, 1])
        r = subprocess.run([BLEEDNER, "eval", "-"], input='use("../kit.pipe")\na = crate\n', capture_output=True, text=True, timeout=60, cwd=s.d + "/lib")
        s.assertEqual(r.returncode, 0, r.stderr)

    def test_runs_once(s):
        s.file("kit.pipe", "n = 1\n")
        s.file("more.pipe", 'use("kit.pipe")\nn = n + 1\n')
        s.assertEqual(s.size(s.good('use("more.pipe")\nuse("kit.pipe")\nuse("more.pipe")\na = box(n)\n'), "a"), [2, 2, 2])

    def test_errors_of_the_way_there(s):
        e = s.wrong('a = 1\nuse("nix.pipe")\nuse("lib/nox.pipe")\n')
        s.assertTrue(e[0].startswith("line 2: use: there is no file nix.pipe") and e[1].startswith("line 3: use: there is no file lib/nox.pipe"), e)
        s.file("lib/a.pipe", '\nuse("b.pipe")\n')
        s.assertIn("lib/a.pipe line 2: use: there is no file lib/b.pipe", s.wrong('use("lib/a.pipe")\n')[0])
        s.file("lib/b.pipe", 'use("a.pipe")\n')
        e = s.wrong('use("lib/a.pipe")\nx = crate\n')
        s.assertEqual(len(e), 1, e)
        s.assertIn("lib/b.pipe line 1: use: files that use each other have no beginning: lib/a.pipe uses lib/b.pipe uses lib/a.pipe", e[0])
        s.file("back.pipe", 'use("scene.pipe")\n')
        s.assertIn("scene.pipe uses back.pipe uses scene.pipe", s.wrong('use("back.pipe")\n')[0])
        for i in range(1, 18):
            s.file("n%d.pipe" % i, 'use("n%d.pipe")\n' % (i + 1) if i < 17 else "deep = 3\n")
        s.assertEqual(s.size(s.good('use("n2.pipe")\na = box(deep)\n'), "a"), [3, 3, 3])
        s.assertIn("n16.pipe line 1: use: n17.pipe is more than 16 files deep", s.wrong('use("n1.pipe")\na = box(deep)\n')[0])
        pathlib.Path(s.d, "raw.pipe").write_bytes(b"a = \xff\xfe\n")
        os.mkdir(s.d + "/dir.pipe")
        for p, w in (("m.glb", "load("), ("", "takes the path"), ("raw.pipe", "UTF-8"), ("dir.pipe", "reading dir.pipe")):
            s.assertIn(w, s.wrong('use("%s")\n' % p)[0])
        for t in ('a = use("kit.pipe")\n', 'p = "kit.pipe"\nuse(p)\n'):
            s.assertIn("on a line of its own", s.wrong(t)[0])

    def test_errors_inside(s):
        s.file("kit.pipe", KIT + "lid = box(1,1,1) | bevl(all,0.1)\ndef f(x) = nix(x)\n")
        e = s.wrong('use("kit.pipe")\na = lid\nb = f(1)\nc = bx(1)\nd = crate | move(1,0,0)\n')
        s.assertEqual([x.split(":")[0] for x in e], ["kit.pipe line 6 col 20", "line 4 col 5", "kit.pipe line 7 col 12"], e)
        s.file("kit.pipe", "a = 1\nb = box(1,\nc = box(2)\n")
        e = s.wrong('use("kit.pipe")\nd = b\n')
        s.assertIn("kit.pipe line 3 col 11: missing ')' for the '(' at kit.pipe line 2 col 8", e[0])
        e = s.wrong('use("kit.pipe")\nd = (1\n')
        s.assertTrue(e[0].startswith("line 2 col"), e)
        s.file("kit.pipe", 'a = load("gone.stl")\n')
        s.assertIn("kit.pipe line 1:", s.wrong('use("kit.pipe")\nb = a\n')[0])
        s.file("kit.pipe", "a = box(1,1,1) | cut(box(1,1,1,at=(9,0,0)))\n")
        s.assertEqual(s.good('use("kit.pipe")\nb = a\n')["warnings"], ["kit.pipe line 1: cut misses the part"])

    def test_units(s):
        s.file("kit.pipe", 'units("stud")\ncrate = box(4,4,4)\n')
        j = s.good('a = 1\nuse("kit.pipe")\nb = crate\n')
        s.assertEqual(s.size(j, "b"), [4, 4, 4])
        s.assertTrue(j["warnings"][0].startswith("line 2: use: kit.pipe is made in stud and this script in m") and j["warnings"][0].endswith("by 0.28"), j)
        for t in ('units("stud")\nuse("kit.pipe")\nb = crate\n', 'use("kit.pipe")\nb = crate\nunits("studs")\n'):
            s.assertNotIn("warnings", s.good(t))
        s.file("kit.pipe", "crate = box(4,4,4)\n")
        s.assertNotIn("warnings", s.good('units("ft")\nuse("kit.pipe")\nb = crate\n'))

    def test_set_and_batch(s):
        text = 'use("kit.pipe")\na = crate | move(1,0,0)\n'
        s.assertEqual(s.size(s.good(text, "--set", "side=5"), "a"), [5, 1, 1])
        s.assertEqual(s.size(s.good('use("kit.pipe")\nside = 3\na = box(side)\nb = crate\n', "--set", "side=5"), "b"), [2, 1, 1])
        s.assertIn("no top-level `nix", s.wrong(text, "--set", "nix=5")[0])
        s.file("lib/kit.pipe", KIT.replace("side = 2", "side = 7"))
        for p in ("one.pipe", "lib/two.pipe"):
            s.file(p, text)
        r = subprocess.run([BLEEDNER, "eval", "--json", "one.pipe", "lib/two.pipe", "--variant", "nix=1", "--variant", "side=3"], capture_output=True, text=True, timeout=60, cwd=s.d)
        rows = [json.loads(x) for x in r.stdout.splitlines()]
        s.assertEqual([s.size(j, "a")[0] if j["ok"] else None for j in rows], [None, 3, None, 3], r.stdout)
        r = subprocess.run([BLEEDNER, "eval", "--json", "--out-dir", ".", "one.pipe", "lib/two.pipe"], capture_output=True, text=True, timeout=60, cwd=s.d)
        s.assertEqual([s.size(json.loads(x), "a")[0] for x in r.stdout.splitlines()], [2, 7], r.stdout)

    def test_a_film(s):
        s.file("kit.pipe", "speed = 90\nbar = box(3,1,1) | rot(0,0,t*speed)\n_still = sphere(1) | move(0,0,2)\n")
        end = "b = _still | move(1,0,0)\nrender(frames=6,fps=6,size=(64,48))\n"
        s.good('use("kit.pipe")\na = bar | move(1,0,0)\n' + end, "--fast", "--render", "two.gif", "--scene", "--out", "two.glb")
        s.good("speed = 90\n_bar = box(3,1,1) | rot(0,0,t*speed)\n_still = sphere(1) | move(0,0,2)\na = _bar | move(1,0,0)\n" + end, "--fast", "--render", "one.gif", "--scene", "--out", "one.glb")
        s.same_files("one", "two", ".gif", ".glb")

    def test_names_inside_a_function(s):
        j = s.good("w = 9\ndef f(h, k=2) = {\n  w = h/2   # half\n  d = w*k; e = (w,\n    d)\n  box(e[0],\n      e[1], h)\n    | move(0,0,1)\n}\na = f(4)\nb = box(w)\ndef g(x) = { y = [i*x for i in range(3)]; join([box(1,1,1,at=(q*2,0,0)) for q in y]) }\nc = g(2)\ndef h(x) = { f(x) }\nd = h(4)\n")
        s.assertEqual([s.size(j, p) for p in "abcd"], [[2, 4, 4], [9, 9, 9], [9, 1, 1], [2, 4, 4]])
        for t, w in (("def f(x) = { w = 1 }\n", "without a name"), ("def f(x) = { w = 1 2 }\n", "expected a new line"), ("def f(x) = { w = 1; 2\n", "missing '}'"), ("a = { 1 }\n", "unexpected '{'")):
            s.assertIn(w, s.wrong(t)[0])

    def test_mcp(s):
        os.mkdir(s.d + "/work")
        s.file("work/lib/kit.pipe", KIT)
        s.file("work/lib/scene.pipe", 'use("kit.pipe")\na = crate | move(1,0,0)\n')
        os.symlink(s.d + "/kit.pipe", s.d + "/work/door.pipe")
        os.symlink(s.d, s.d + "/work/out")
        v = Mcp(s.d + "/work")
        s.addCleanup(lambda: (v.p.kill(), v.p.communicate()))
        text = 'use("lib/kit.pipe")\na = crate | move(1,0,0)\n'
        for given in ({"script": text}, {"file": "lib/scene.pipe"}):
            bad, t, _ = v.call("check", **given)
            s.assertFalse(bad, t)
            s.assertIn("a: F=6", t)
            bad, t, png = v.call("render", width=64, height=64, **given)
            s.assertFalse(bad, t)
            s.assertEqual(png[0][:4], b"\x89PNG")
            bad, t, _ = v.call("export", out="a.glb", roblox=True, texture=16, **given)
            s.assertFalse(bad, t)
        bad, t, _ = v.call("export", script='use("kit.pipe")\na = crate\n', out="b.glb", save_script="lib/new.pipe")
        s.assertFalse(bad, t)
        for p in ("../kit.pipe", s.d + "/kit.pipe", "door.pipe", "out/kit.pipe", "../nix.pipe", "/etc/passwd"):
            bad, t, _ = v.call("check", script='use("%s")\na = crate\n' % p)
            s.assertTrue(bad, p)
            s.assertIn("line 1: use: ", t)
            s.assertIn("is not in the folder of this server", t)
        s.file("work/lib/kit.pipe", 'use("../../kit.pipe")\n')
        bad, t, _ = v.call("check", file="lib/scene.pipe")
        s.assertTrue(bad)
        s.assertIn("lib/kit.pipe line 1: use: ", t)
        s.file("work/lib/kit.pipe", "crate = bx(1)\n")
        s.assertIn("lib/kit.pipe line 1 col 9: unknown function 'bx'", v.call("check", file="lib/scene.pipe")[1])

    def test_sync_sees_a_change(s):
        s.file("scene.pipe", 'use("lib/kit.pipe")\na = crate | move(1,0,0)\n')
        v = Sync(s.d, "scene.pipe")
        s.addCleanup(lambda: (v.p.kill(), v.p.wait(), v.log.close()))
        s.assertIn("no file lib/kit.pipe", v.until(lambda x: x["error"])["error"])
        s.file("lib/kit.pipe", KIT)
        v.until(lambda x: x["rev"] == 1 and not x["error"])
        s.file("lib/kit.pipe", KIT.replace("side = 2", "side = 3"))
        v.until(lambda x: x["rev"] == 2)
        s.file("lib/kit.pipe", KIT + "x = bx(1)\n")
        s.assertIn("lib/kit.pipe line 6", v.until(lambda x: x["error"])["error"])
        s.assertEqual(v.model()["rev"], 2)
        s.file("lib/kit.pipe", KIT)
        v.until(lambda x: x["rev"] == 3 and not x["error"])
        s.file("scene.pipe", 'use("lib/kit.pipe")\nuse("new.pipe")\na = crate | move(1,0,0)\n')
        v.until(lambda x: x["error"])
        s.file("new.pipe", "side = 1\n")
        v.until(lambda x: not x["error"])

    def test_view_sees_a_change(s):
        s.file("scene.pipe", 'use("kit.pipe")\na = crate | move(1,0,0)\n')
        env = {**os.environ, "SDL_VIDEO_DRIVER": "dummy", "SDL_RENDER_DRIVER": "software"}
        p = subprocess.Popen([BLEEDNER, "view", "--play", "--cpu", "--size", "320x200", "scene.pipe"], cwd=s.d, env=env, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        s.addCleanup(lambda: (p.kill(), p.communicate()))

        def state(fine):
            end = time.monotonic() + 30
            while True:
                p.stdin.write("wait 50\nkey f\nwait 50\nstate\n")
                p.stdin.flush()
                line = p.stdout.readline()
                if not line:
                    why = p.stderr.read()
                    if "needs SDL 3" in why:
                        s.skipTest("no SDL 3 here")
                    raise AssertionError("it ended: " + why)
                j = json.loads(line)
                if fine(j):
                    return j
                s.assertLess(time.monotonic(), end, j)
        a = state(lambda j: j["parts"] == 1)
        s.file("kit.pipe", KIT.replace("side = 2", "side = 20"))
        state(lambda j: j["dist"] > 4 * a["dist"])
        s.file("kit.pipe", KIT + "x = bx(1)\n")
        c = state(lambda j: j["wrong"])
        s.assertIn("kit.pipe line 6", c["wrong"])
        s.assertEqual(c["parts"], 1)
        s.file("kit.pipe", KIT)
        state(lambda j: not j["wrong"] and j["dist"] < 2 * a["dist"])
        s.file("scene.pipe", 'use("kit.pipe")\nuse("new.pipe")\na = crate\nb = more\n')
        s.assertIn("no file new.pipe", state(lambda j: j["wrong"])["wrong"])
        s.file("new.pipe", "more = box(1,1,1)\n")
        state(lambda j: j["parts"] == 2 and not j["wrong"])
        os.unlink(s.d + "/new.pipe")
        s.file("scene.pipe", 'use("kit.pipe")\na = crate\n')
        state(lambda j: j["parts"] == 1 and not j["wrong"])


if __name__ == "__main__":
    unittest.main()
