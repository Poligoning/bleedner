#!/usr/bin/env python3
import json, math, os, struct, subprocess, tempfile, unittest
BLEEDNER = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"
VARS = "xs = [3, 1, 4, 1, 5, 9, 2, 6]\nys = [0, 2, 7]\nzs = []\nrows = [[1, 2, 3], [4, 5, 6], [7, 8, 9]]\nn = 2\nk = -3\ns = \"scoop\"\n"


def run(text, *more):
    r = subprocess.run([BLEEDNER, "eval", *more, "-"], input=text, capture_output=True, text=True, timeout=120)
    return r.returncode, r.stdout, r.stderr


def good(text):
    code, out, err = run(text, "--json")
    assert code == 0, (text, out, err)
    return json.loads(out)


def warnings(text):
    return good(text).get("warnings", [])


def error(text):
    code, out, err = run(text)
    assert code == 1, (text, out, err)
    return err


def plain(x):
    if isinstance(x, (list, tuple, range)): return [plain(i) for i in x]
    return float(x) if isinstance(x, (bool, int, float)) else x


def read(path):
    with open(path, "rb") as f: return f.read()


def both(exprs):
    have = {}; exec(VARS + "def f(a, b=2, c=3): return a*100 + b*10 + c\ndef g(l): return l[1] - l[0]", have)
    log = good(VARS + "def f(a, b=2, c=3) = a*100 + b*10 + c\ndef g(l) = l[1] - l[0]\n" + "\n".join(f"print(({e}))" for e in exprs))["log"]
    assert len(log) == len(exprs), (len(log), len(exprs))
    def close(a, b): return len(a) == len(b) and all(map(close, a, b)) if isinstance(a, list) and isinstance(b, list) else a == b or isinstance(a, float) and isinstance(b, float) and math.isclose(a, b, rel_tol=1e-9)
    def value(t):
        try: return plain(json.loads(t))
        except ValueError: return t.strip()
    return [(e, eval(e, have), l) for e, l in zip(exprs, log) if not close(plain(eval(e, have)), value(l))]


class Python(unittest.TestCase):
    def test_every_slice(s):
        ends = ["", *map(str, range(-5, 6))]
        s.assertEqual(both([f"{x}[{a}:{b}:{c}]" for x in ("[7, 8, 9, 6]", "[1, 2, 3]", "[5, 4]", "zs") for a in ends for b in ends for c in ("", "1", "-1", "2", "-2", "3")]), [])
        s.assertEqual(both(["xs[-2::-1]", "rows[::-1][0][::-1]", "xs[::n]", "xs[::k]", "xs[::-1][::-1] == xs", "xs[:]", "xs[1:3]", "[i for i in xs[::-1] if i > 2]", "[r[::-1] for r in rows[::-1]]"]), [])
        for t, w in (("xs[::0]", "step of a slice cannot be 0"), ("xs[0.5::1]", "whole numbers, got 0.5"), ("rows[0,1]", "xs[0][1]"), ('xs["a"]', "with a string"), ("zzz[::2]", "unknown name 'zzz'"), ("xs[q]", "unknown name 'q'")): s.assertIn(w, error(VARS + "a = " + t))

    def test_in_and_chains(s):
        s.assertEqual(both(["n in xs", "n not in xs", "not n in xs", "7 in (1, 5)", "3 in range(5)", "0.5 in range(5)", "[4, 5, 6] in rows", "[4, 5] in rows", '"co" in s', '"" in s', '"x" not in s', '"b" in ["a", "b"]', "n in zs", "n in xs and k in xs or 7 in ys",
            "n in xs and not k in xs", "n + 1 in xs", "-k in xs", "[i for i in xs if i in ys]", "[i for i in xs if i not in (1, 5) and i % 2 == 1]", "[i for i in xs if not i in ys]", "1 if n in (1, 5) else 0", "1 < n < 3", "1 < 3 < n", "0 <= n <= 2 != 3", "1 < n in xs", "n == 2 in xs",
            "xs == xs[:]", "ys != [0, 2, 7]", "[1, 2] == [1, 2, 3]", "[[1], 2] == [[1], 2]", "None is None", "[None, 1] == [None, 1]", "None == 0", "n is not None"]), [])
        s.assertEqual(good("def f(side) = 1 if side in (left, right) else 2\nprint(f(left), f(top), f(\"right\"))")["log"], ["1 2 1 "])
        for t, w in (("3 in 4", "in needs a list"), ("3 in box(1,1,1)", "_legs"), ("3 in s", "only a string"), ("zzz in xs", "'zzz'"), ("3 in zzz", "'zzz'"), ("zzz and 1", "'zzz'"), ("1 if zzz else 2", "'zzz'"), ("not zzz", "'zzz'"), ("[1 for i in xs if zzz]", "'zzz'"), ("n + zzz", "'zzz'"), ("zzz == 3", "'zzz'")): s.assertIn(w, error(VARS + "a = " + t))

    def test_stars(s):
        s.assertEqual(both(["f(*[1])", "f(*[1, 2, 3])", "f(1, *[5, 6])", "f(*[1], 5, *[6])", "f(*ys)", "max(*xs)", "max(*xs, 20, *ys)", "min(*xs, *ys)", "[*xs, 1, *ys]", "[*ys]", "[*[1, 2]]", "[*zs]", "(*ys, 5)", "g([*[1, 5]])", "[a + b + c for a, b, c in zip(*rows)]", "sum(i * i for i in xs)", "sum([*xs][1:])", "f(1, *zs)", "len([*xs, xs])"]), [])
        p = good('_p = [box(1,1,1, at=(3*i,0,0)) for i in range(3)]\na = join(*_p)\nb = join(*_p, box(1,1,1, at=(0,5,0)), *[box(1,1,1, at=(0,9*i,0)) for i in (1,2)])\nc = box(9,9,1) | cut(*[cyl(0.2, 2, at=(i,0,0)) for i in (-1,1)])\n')["parts"]
        s.assertEqual([p["a"]["components"], p["b"]["components"], p["c"]["genus"]], [3, 6, 2])
        for t, w in (("def f(*args) = args", "f([1, 2])"), ("def f(**kw) = 1", "def f(xs)"), ("a = max(**3)", "write the keywords out"), ("a = max(*3)", "* needs a list"), ("b = box(1,1,1)\na = join(*b)", "*b needs a list, got a mesh"), ("a = max(*zzz)", "'zzz'"), ("def f(x) = x\na = f(*[1, 2])", "takes")): s.assertIn(w, error(t))

    def test_meshes_in_common(s):
        p = good('a = box(2,2,2) & box(2,2,2, at=(1,0,0))\nb = box(2,2,2) | intersect(box(2,2,2, at=(1,0,0)))\nc = box(2,2,2) & box(2,2,2, at=(1,0,0)) | mat("clay")\nd = box(4,4,4) & box(2,2,2) + box(2,2,2, at=(2,0,0))\ne = box(4,4,4) & box(2,2,2) - box(1,1,1)\nf = [box(1,1,1), box(1,1,1, at=(3,0,0))] & box(1,9,9)\n')["parts"]
        s.assertEqual([round(p[x]["volume"], 6) for x in "abcdef"], [4, 4, 4, 12, 7, 1]); s.assertEqual(p["c"]["material"], "clay")
        for t in ("1 & 2", "(1 < 2) & (2 < 3)", "box(1,1,1) & 3"): s.assertIn("write and", error("a = " + t))
        s.assertIn("write and", error("a = 1 && 2")); s.assertIn("write or", error("a = 1 || 2")); s.assertIn("( )", error("a = box(1,1,1) | move(1,0,0) & box(1,1,1)"))

    def test_lines(s):
        s.assertEqual(good("a = [1]\n+ [2]\nb = 2\n  * 3\n  # a note\n\n  / 2\nc = (1\n + 2) if 0 else 1\nd = box(1,1,1)\n  & box(1,1,0.5)\n  | mat(\"clay\")\ne = (1\n - 3)\nf = 5 -\n 3\nprint(a, b, c, e, f)")["log"], ["[1, 2] 3 1 -2 2 "])
        s.assertIn("line 2: a line that starts with -", warnings("a = 3\n- 2")[0]); s.assertIn("a line that starts with -", error("a = box(1,1,1)\n- box(1,1,0.5)")); s.assertIn("ends with an operator", error("a = 3 \\\n + 2"))
        s.assertIn("line 3 col 3", error("def f(x) = {\n  w = x\n  - 2\n}\na = f(1)"))
        s.assertEqual(good("def f(x) = {\n  w = x\n  -w\n}\nprint(f(1))")["log"], ["-1 "])

    def test_nothing_is_thrown_away_in_silence(s):
        for t in ("[1, 2]", "3", "(1, 2)", "1 + 2", "[i for i in range(3)]", "zzz", "x", "x if x else 2"): s.assertRegex(" ".join(warnings("x = 1\n" + t)), "^line 2", t)
        for t in ('"a note"', "sin(3)", "volume(a)"): s.assertRegex(" ".join(warnings("a = box(1,1,1)\n" + t)), "line 2: ")
        s.assertIn("line 3: _b stays a helper", " ".join(warnings("a = box(1,1,1)\n_b = box(1,1,1)\n_b")))
        for t in ("print(3)", "[print(i) for i in range(3)]", "a", "light(\"sun\", dir=(1,1,-1))", "light(\"sun\", dir=(1,1,-1)) if 1 else 0", "inst(a, at=[(3,0,0)])", "assert 1 < 2, \"no\"", "assert(1 < 2, \"no\")", "assert [1, 2] == [1, 2]", "del(\"a\")"): s.assertEqual(warnings("a = box(1,1,1)\n" + t), [], t)
        s.assertIn("no (", error('assert(1 > 2, "no")')); s.assertIn("does not repeat", error("a = \"ab\"*5"))

    def test_scripts_of_1_2_still_run(s):
        for t, log, w in (("print([5]*3)", "[15] ", "does not repeat"), ("xs = [2]\nprint(xs*2, [1, 2]*2)", "[4] [2, 4] ", "does not repeat"), ("print([x + y for x, y in [(1, 2, 3), (4, 5, 6)]])", "[3, 9] ", "one has 3: the rest is left out"),
            ("b = join(a, 3)\nprint(volume(b))", "1 ", "leaves out a number"), ("m = gold if 1 else steel\nb = a | mat(m)\nprint(m)", "gold ", "put it in quotes"), ("x = 3\n- 2\nprint(x)", "3 ", "starts with -"), ("x = 3\nx == 3\nprint(x)", "3 ", "thrown away")):
            g = good("a = box(1,1,1)\n" + t); s.assertEqual(g["log"], [log], t); s.assertEqual(len(g["warnings"]), 1, g["warnings"]); s.assertIn(w, g["warnings"][0])
        g = good("_p = [(i, 0, 5) for i in range(300)]\n_q = [sin(x)*cos(x)*sqrt(x+1)+exp(y)*sin(x+1)*cos(x+2)*atan(x)*sin(x+3) for x, y in _p]\na = box(1,1,1)\nprint(len(_q))"); s.assertEqual((g["log"], len(g["warnings"])), (["300 "], 1))

    def test_looks(s):
        p = good('_skin = mat("clay", color=(0.2,0.1,0.3))\na = box(1,1,1) | _skin\nb = box(1,1,1,at=(3,0,0)) | mat(_skin, roughness=0.9)\n_moss = over("moss", much=0.4, color="#5a5c33")\nc = box(1,1,1,at=(6,0,0)) | _skin | _moss\n_dark = mat(_skin, color=(0,0,0))\nd = box(1,1,1,at=(9,0,0)) | _dark\ndef leg(x) = box(1,1,1,at=(x,0,0)) | _skin\ne = leg(12)\n')["parts"]
        s.assertEqual({x["material"] for x in p.values()}, {"clay"})
        with tempfile.TemporaryDirectory() as d:
            one, two = d + "/1.glb", d + "/2.glb"
            s.assertEqual(run('_k = mat("clay", color=(0.2,0.1,0.3))\na = box(1,1,1) | _k\nb = box(1,1,1,at=(3,0,0)) | mat(_k, roughness=0.9)\n', "--out", one)[0], 0)
            s.assertEqual(run('a = box(1,1,1) | mat("clay", color=(0.2,0.1,0.3))\nb = box(1,1,1,at=(3,0,0)) | mat("clay", color=(0.2,0.1,0.3), roughness=0.9)\n', "--out", two)[0], 0)
            s.assertEqual(read(one), read(two))
        s.assertRegex(error('_k = mat("clay", colr=3)\na = box(1,1,1) | _k\n'), "^error: line 1 .*'color'"); s.assertEqual(error('_k = mat("clay", colr=3)\na = box(1,1,1) | _k\n').count("\n"), 1)
        s.assertIn("part | _look", error('mat("clay")'))
        w = warnings('_k = mat("zork")\na = box(1,1,1) | _k\nb = box(1,1,1,at=(3,0,0)) | _k\n'); s.assertEqual(len(w), 1, w)

    def test_habits_say_what_to_write(s):
        for t, w in (("f = lambda x: x*2", "def f(x)"), ('print(f"size {3}")', '"size " + x'), ("if 3 > 2:\n    a = 1", "a if c else b"), ("for i in range(3):\n    a = 1", "[f(i) for i in range(n)]"), ("import math\na = 1", "take the line out"), ("a = math.sin(3)", "sin without math."), ("_p = []\n_p.append(3)", "xs + [x]"),
            ("x = 1\nx += 2", "x = x + "), ('d = {"a": 1}', "list of pairs"), ("// note\na = 1", "#"), ("a = 1 // note", "#"), ('print("%d" % 3)', '"size " + x'), ('print("{}".format(3))', '"size " + x'), ("x = [1]\nx[0] = 2", "make a new one"), ("x: float = 3", "x = ..."), ("a = !1", "write not"), ("let a = 1", "write a ="),
            ("a = box(1,1,1).size", "a | move"), ("a = box(1.5.move(2))", "1.5."), ("_p = [1].extend([2])", "xs + [x]"), ("a = np.sin(3)", "sin without np."), ("a = box(1,1,1)\nb = a | a", "a + b"), ("a = pipe(0.3, 0.5, 1)", "outer radius first"), ("a = 3 if 1", "a if c else b"), ("a = [i for i in box(1,1,1)]", "_legs")): s.assertIn(w, error(t), t)
        s.assertEqual(error("import math\n_p = []\n_p.append(3)\na = join(_p)\nx = 1\nx += 1\nb = bx(1)\n").count("error:"), 4)
        s.assertEqual(good("def f(x): return x*2\ndef g(h, x) = h(x)\na = True and not False\nprint(f(2), g(f, 4), a, None, sorted([3,1,2], reverse=True), [i*x for i, x in enumerate([5,6])], list(reversed([1,2])), any([0,1]), all([0,1]))")["log"], ["4 8 1 none [3, 2, 1] [0, 6] [2, 1] 1 0 "])

    def test_a_dot_and_a_call_is_a_pipe(s):
        for dots, pipes in (("box(1).move(1,0,0.5).rot(0,0,30)", "box(1) | move(1,0,0.5) | rot(0,0,30)"), ("_l[0].add(_l[1]).add(box(.5), at=(0,0,3))", "_l[0] | add(_l[1]) | add(box(0.5), at=(0,0,3))"), ("box(1) | move(0,0,1).add(_l[1])", "box(1) | move(0,0,1) | add(_l[1])"),
            ("_l[1].add(_l[0]) if 1 > 2 else box(1).move(1.5,0,0)", "box(1) | move(1.5,0,0)"), ("join([box(1.), _l[1].move(.5,0,2)])", "join([box(1), _l[1] | move(0.5,0,2)])")):
            one, two = (good("_l = [box(1), cyl(0.3,2)]\na = " + t + "\nprint(bbox(a), volume(a))")["log"] for t in (dots, pipes)); s.assertEqual(one, two, dots)
        s.assertIn("unknown function 'mov'", error("a = box(1).mov(1,0,0)")); s.assertIn("must be a mesh", error("a = 3\nb = a.move(1,0,0)")); s.assertIn("expected ',' or ')'", error("a = box(1).move(1 2)"))

    def test_brackets_in_loops(s):
        for t, want in (("[n+a*b for n, (a, b) in enumerate([(1,2),(3,4)])]", "[2, 13]"), ("[n+a*b for (n, (a, b)) in enumerate([(1,2),(3,4)])]", "[2, 13]"), ("[a+b+c for (a, b), c in [((1,2),3),((4,5),6)]]", "[6, 15]"),
            ("[a+b+c+d for (a, b), (c, d) in zip([(1,2),(3,4)], [(5,6),(7,8)])]", "[14, 22]"), ("[a+b+c+d for a, (b, (c, d)) in [(1,(2,(3,4)))]]", "[10]"), ("[n for n, (a, b) in enumerate([(1,2),(4,3),(5,6)]) if a < b]", "[0, 2]"),
            ("[x*a for x in (1,10) for n, (a, b) in enumerate([(1,2),(3,4)])]", "[1, 3, 10, 30]"), ("[x+y for (x, y) in [(1,2)]]", "[3]"), ("[x+y for x, y in [(1,2)]]", "[3]"), ("[x for (x) in (1,2)]", "[1, 2]")):
            s.assertEqual(good("a = box(1,1,1)\nprint(" + t + ")")["log"], [want + " "], t)
        for t in ("[a for (a, 3) in [(1,2)]]", "[a for (a, b in [(1,2)]]", "[a for n, () in [(1,2)]]", "[a for " + "(" * 40 + "a" + ")" * 40 + " in [1]]"): s.assertIn("error", error("a = " + t), t)

    def test_parts_inside_out(s):
        cube = "[(0,0,0),(1,0,0),(1,1,0),(0,1,0),(0,0,1),(1,0,1),(1,1,1),(0,1,1)], [(0,1,2,3),(4,7,6,5),(0,4,5,1),(1,5,6,2),(2,6,7,3),(3,7,4,0)]"
        w = warnings(f"a = mesh({cube})\n"); s.assertEqual(len(w), 1); s.assertIn('"a" is inside out', w[0]); s.assertIn("| flip()", w[0])
        s.assertEqual(warnings(f"a = mesh({cube}) | flip()\n_b = mesh({cube})\nb = box(1,1,1,at=(5,0,0)) | mirror(z)\nc = plane(1,1) | move(9,0,0)"), [])

    def test_one_slip_one_warning(s):
        (w,) = warnings("a = box(1,1,1) | offset(-2)\n"); s.assertIn("offset: -2", w)

    def test_tools_inside_out(s):
        cube = "mesh([(0,0,0),(1,0,0),(1,1,0),(0,1,0),(0,0,1),(1,0,1),(1,1,1),(0,1,1)], [(0,1,2,3),(4,7,6,5),(0,4,5,1),(1,5,6,2),(2,6,7,3),(3,7,4,0)])"
        for op in ("add", "cut", "intersect"):
            (w,) = [w for w in warnings(f"_b = {cube}\na = box(3,3,1) | {op}(_b)\n") if "inside out" in w]; s.assertIn(op + ": ", w)
            s.assertEqual([w for w in warnings(f"_b = {cube} | flip()\na = box(3,3,1) | {op}(_b)\n") if "inside out" in w], [])

    def test_join_keeps_bones(s):
        rig = 'p = pose(skeleton("person", 1.75), arm_l=(0, 0, 20*sin(360*t/2)))\n'
        parts = '_a = tube([(0.2,0,1.3),(0.5,0,1.3)], 0.05) | bind(p)\n_b = sphere(0.1, at=(0,0,1.6)) | bind(p, "head")\n'
        with tempfile.TemporaryDirectory() as d:
            def skins(t):
                code, out, err = run(t, "--out", d + "/a.glb"); s.assertEqual(code, 0, err)
                b = read(d + "/a.glb"); n = struct.unpack_from("<I", b, 12)[0]; j = json.loads(b[20:20 + n])
                return ["JOINTS_0" in m["primitives"][0]["attributes"] for m in j["meshes"]], [m["primitives"][0].get("targets") for m in j["meshes"]], err
            have, targets, err = skins("clips(wave=2)\n" + rig + parts + "a = join(_a, _b)\n")
            s.assertEqual((have, targets), ([True], [None])); s.assertNotIn("bones", err)
            for t in ("join(_a, box(0.1,0.1,0.1))", "_a + _b", "_a | add(_b)"):
                s.assertIn("join or add parts at rest, then bind()", skins("clips(wave=2)\n" + rig + parts + f"a = {t}\n")[2], t)
        s.assertNotIn("bones", " ".join(warnings(rig + parts + "a = _a + _b\n")))

    def test_several_names_at_once(s):
        got = good("""
a, b = 1, 2
a, b = b, a
(c, d) = (3, 4)
[e, f] = [5, "six"]
def ends(l) = (l[0], l[-1])
g, h = ends([7, 8, 9])
big, small = split(join(box(1,1,1), box(0.2,0.2,0.2,at=(3,0,0))))
print([a, b, c, d, e, f, g, h])
def swap(p) = { x, y = p; [y, x] }
print(swap([1, 2]))
def less(p) = {
 x, y = p
 -x
}
print(less([1, 2]))
""")
        s.assertEqual(got["log"], ['[2, 1, 3, 4, 5, six, 7, 9] ', "[2, 1] ", "-1 "]); s.assertEqual(sorted(got["parts"]), ["big", "small"])
        for text, want in (("a, b = [1, 2, 3]", "line 1"), ("a, b = 1", "line 1"), ("a, b = b, a", "unknown name 'b'")): s.assertIn(want, error(text), text)

    def test_lines_that_models_wrote(s):
        got = good("""
low = 1
MW = 0.5
xs = linspace(-MW, MW, 15)
def chin(x) = 0.655 - 0.272*(1-(x/MW)**2)
def top(x) = 0.9 - 0.1*x*x
def prism(f,g) = extrude2d([(x,f(x)-0.004) for x in xs] + [(x,g(x)+0.004) for x in xs[::-1]], 0.5) | rot(90,0,0)
head = prism(chin,top) & (sphere(0.6,at=(0,0,0.8))-sphere(0.1,at=(0,0,0.8)))
wid = [0.075 if i in (1,5) else 0.055 for i in range(7)]
_up = [cone(0.01,w,0.1) | move(i*0.2,3,0) for i, w in enumerate(wid)]
teeth = join(*_up) | mat("plastic",color=(0.93,0.89,0.74))
claws = join(*[tube([(dx,dy,0),(dx,dy,0.2)],0.02) for dx,dy in [(5,0),(5.2,0.1)]])
toes = join(*[cone(0.022,0.002,0.06,segs=6) | rot(90,0,0) | move(7+dx,-0.155,0.025) for dx in (-0.032,0.032)])
_skin = mat("clay",color=(0.23,0.12,0.34))
limb = box(1,1,1,at=(9,0,0)) | _skin
def lk(a,b,w) = tube([a,b],w)
_rest = [lk(*s) for s in [((0,9,0),(0,9,1),0.1),((1,9,0),(1,9,1),0.1)]]
lashes = join(_rest)
def quads(m) = [(2*m+i, 2*m+i+1, 3*m+i+1, 3*m+i)[::-1] for i in range(m-1)]
print(quads(3))
def wing(s) = mesh([(0,0,0),(s,0,0),(0,1,0),(0,0,1)],
 | [(0,2,1),(0,1,3),(1,2,3),(2,0,3)] if s>0 else [(0,1,2),(0,3,1),(1,3,2),(2,3,0)])
wing_l = wing(1) | move(12,0,0)
wing_r = wing(-1) | move(15,0,0)
_ro = [(6.2*cos(a*pi/8), 3+2*sin(a*pi/8)) for a in range(9)]
_ri = [(x*0.9, z-0.2) for (x,z) in _ro]
roof = extrude2d(_ro
 + _ri[::-1], 2) | move(30,0,0)
ridge = extrude2d(_ro + [(x*0.9,y-0.2) for (x,y) in _ro[-2::-1]], 1) | move(50,0,0)
""")
        s.assertEqual(got.get("warnings", []), []); s.assertEqual(got["log"], ["[[9, 10, 7, 6], [10, 11, 8, 7]] "])
        s.assertEqual({n: p.get("components", 1) for n, p in got["parts"].items()}, dict(head=1, teeth=7, claws=2, toes=2, limb=1, lashes=2, wing_l=1, wing_r=1, roof=1, ridge=1)); s.assertTrue(all(p["watertight"] and p["volume"] > 0 for p in got["parts"].values()))
        s.assertIn("unless its name starts with _", error("for_w = [box(1,1,1,at=(i*3,0,0)) for i in range(2)]\na = for_w[0] + for_w[1]"))


if __name__ == "__main__": unittest.main()
