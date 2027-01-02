#!/usr/bin/env python3
"""picture(): textures painted in the script, read back from the GLB, and how they lie on parts.
Run: BLEEDNER=path/to/bleedner python3 tests/render/test_picture.py. Needs no packages. Under half a minute."""
import json, math, os, statistics, struct, subprocess, unittest
from test_paint import DIR, ENV, PROGRAM, File, near, picture as seen, png, run, unpng

WHITE, BLACK, RED, BLUE = (255, 255, 255), (0, 0, 0), (255, 0, 0), (0, 0, 255)


class Made:
    """The pixels of the picture `p` of a script, asked for by the place on it."""
    def __init__(self, script, w=1, h=None, name="p"):
        said = run(script + f'\n_t = box(1) | unwrap() | mat(color="#ffffff", texture={name})\nt = _t', "eval", "--out", "p.glb")
        self.said, raw = said.stdout + said.stderr, (DIR / "p.glb").read_bytes()
        n = struct.unpack_from("<I", raw, 12)[0]
        j, body = json.loads(raw[20:20 + n]), raw[28 + n:]
        v = j["bufferViews"][j["images"][0]["bufferView"]]
        self.raw = body[v.get("byteOffset", 0):][:v["byteLength"]]
        self.w, self.h, self.px = unpng(self.raw)
        self.size = (w, h or w)

    def at(self, x, y):
        w, h = self.size
        return self.px(min(int((x / w + 0.5) * self.w), self.w - 1), min(int((0.5 - y / h) * self.h), self.h - 1))

    def row(self, y): return [self.px(x, y)[0] for x in range(self.w)]
    def column(self, x): return [self.px(x, y)[0] for y in range(self.h)]


def plain(more, w=1, h=None, px=128, tile="false"):
    return Made(f'p = picture({w}, {h or w}, color="#ffffff", px={px}, tile={tile}) | {more}', w, h)


class Picture(unittest.TestCase):
    def check(self, p, places):
        for (x, y), c in places.items():
            self.assertTrue(near(p.at(x, y), c, 6), (x, y, p.at(x, y), c))

    def wrong(self, script, *words):
        r = run(script, "eval", "--check", ok=False)
        said = r.stdout + r.stderr
        self.assertNotEqual(r.returncode, 0, script)
        for w in words:
            self.assertIn(w, said)
        return said

    def test_size_and_pixels(self):
        p = Made('p = picture(4, 1, color="#336699")')
        self.assertEqual((p.w, p.h), (1024, 256))
        self.assertTrue(near(p.px(5, 5), (0x33, 0x66, 0x99), 1))
        p = Made('p = picture(1, 2, color=(1,0,0), px=64)')
        self.assertEqual((p.w, p.h), (32, 64))
        self.assertTrue(near(p.px(0, 0), RED, 1))

    def test_x_goes_right_and_y_up(self):
        p = plain('paint(color="#ff0000", at=(0.5,0.3), size=0.2)', 2, 1)
        self.check(p, {(0.5, 0.3): RED, (0.58, 0.3): RED, (0.5, -0.3): WHITE, (-0.5, 0.3): WHITE, (0.65, 0.3): WHITE})

    def test_spots_ellipses_and_boxes(self):
        self.check(plain('paint(color="#000", at=(0,0), size=(0.8,0.2))'), {(0.35, 0): BLACK, (0, 0.35): WHITE, (0.37, 0.07): WHITE})
        self.check(plain('paint(color="#000", size=(0.8,0.2), form=box)'), {(0.37, 0.07): BLACK, (0.37, 0.13): WHITE})
        self.check(plain('paint(color="#000", size=(0.8,0.2), form=box, rot=90)'), {(0.07, 0.37): BLACK, (0.37, 0.07): WHITE})
        self.check(plain('paint(color="#000", size=(0.8,0.1), rot=45)'), {(0.2, 0.2): BLACK, (0.2, -0.2): WHITE})
        self.check(plain('paint(color="#000", at=(0.3,0.2), size=0.2, mirror=x)'), {(0.3, 0.2): BLACK, (-0.3, 0.2): BLACK, (0.3, -0.2): WHITE})

    def test_lists_go_with_the_places(self):
        p = plain('paint(color="#000", at=[(-0.3,0),(0,0),(0.3,0)], size=[0.05,0.1,0.2], alpha=[1,0.5,0], form=box)')
        self.check(p, {(-0.3, 0): BLACK, (-0.25, 0): WHITE, (0, 0): (128,) * 3, (0.3, 0): WHITE})
        p = plain('paint(color="#000", at=[(-0.3,0),(0.3,0)], size=[(0.3,0.1),(0.3,0.1)], rot=[0,90], form=box)')
        self.check(p, {(-0.18, 0): BLACK, (-0.3, 0.12): WHITE, (0.3, 0.12): BLACK, (0.42, 0): WHITE})

    def test_edges_are_smooth_over_about_a_pixel_and_soft_over_more(self):
        for more, lo, hi in (('size=0.6', 0, 3), ('size=0.6, soft=0.5', 8, 60)):
            n = sum(10 < v < 245 for v in plain(f'paint(color="#000", {more})').row(64))
            self.assertTrue(lo <= n <= hi, (more, n))

    def test_a_line_has_round_ends_and_joints(self):
        p = plain('paint(color="#000", line=[(-0.3,-0.3),(-0.3,0.3),(0.3,0.3)], size=0.1)')
        self.check(p, {(-0.3, 0): BLACK, (0, 0.3): BLACK, (0.33, 0.3): BLACK, (-0.33, 0.33): BLACK, (0.345, 0.345): WHITE, (-0.345, 0.345): WHITE, (0, 0): WHITE})
        p = plain('paint(color="#000", line=[[(-0.4,y),(0.4,y)] for y in (-0.2,0.2)], size=[0.05,0.2])')
        self.check(p, {(0, -0.2): BLACK, (0, -0.25): WHITE, (0, 0.27): BLACK, (0, 0): WHITE})

    def test_more_points_than_on_a_part(self):
        p = plain('paint(color="#000", line=[(i/1000-0.5, sin(i/100)*0.3) for i in range(1000)], size=0.03) | paint(color="#f00", at=[(i%50/50-0.49, i//50/50-0.49) for i in range(2500)], size=0.01)', px=256)
        for i in range(20, 1000, 97):
            self.assertLess(p.at(i / 1000 - 0.5, math.sin(i / 100) * 0.3)[1], 60)
        self.wrong('a = box(1) | paint(color="#000", at=[(i/5000,0,0) for i in range(5000)], size=0.1)', "4096 places", "200000")

    def test_shapes_with_holes(self):
        square = lambda r: f"[({-r},{-r}),({r},{-r}),({r},{r}),({-r},{r})]"
        self.check(plain(f'paint(color="#000", shape={square(0.3)})'), {(0, 0): BLACK, (0.27, 0.27): BLACK, (0.33, 0): WHITE})
        self.check(plain(f'paint(color="#000", shape=[{square(0.3)},{square(0.1)}])'), {(0, 0): WHITE, (0.2, 0): BLACK})
        self.check(plain(f'paint(color="#000", shape={square(0.1)}, at=[(-0.3,0),(0.3,0)], size=[1,0.5], rot=45)'), {(-0.3, 0.12): BLACK, (-0.38, 0.08): WHITE, (0.3, 0.05): BLACK, (0.3, 0.12): WHITE})

    def test_text(self):
        p = plain('paint(color="#000", text="L", at=(0,0), size=0.7)')
        column, row = [sum(v < 128 for v in p.column(x)) for x in range(128)], [sum(v < 128 for v in p.row(y)) for y in range(128)]
        self.assertAlmostEqual(sum(v > 0 for v in row) / 128, 0.7, delta=0.12)
        self.assertLess(column.index(max(column)), 64)
        self.assertGreater(row.index(max(row)), 64)
        for c in "<>=#%*$[]|@^~_-.:&!?',/+()":
            self.assertLess(min(min(plain(f'paint(color="#000", text="{c}", size=0.5)', px=32).row(y)) for y in range(32)), 120, c)
        self.wrong('p = picture(1) | paint(color="#000", text="\u65e5", size=0.5)', 'font="file.ttf"')

    def test_a_gradient(self):
        p = plain('paint(color="#000", from=(0,-0.25), to=(0,0.25))')
        self.check(p, {(0, -0.4): WHITE, (0.4, 0.4): BLACK})
        c = p.column(64)
        self.assertEqual(c, sorted(c))

    def test_the_last_lies_on_top(self):
        self.check(plain('paint(color="#f00", size=0.5) | paint(color="#000", size=0.2)'), {(0, 0): BLACK, (0.2, 0): RED})
        self.check(plain('paint(color="#000", size=0.2) | paint(color="#f00", size=0.5)'), {(0, 0): RED})

    def test_a_picture_on_a_picture(self):
        s = '_q = picture(1, px=128) | paint(color="#f00", at=(0.25,0), size=0.3)\n'
        p = Made(s + 'p = picture(2, color="#ffffff", px=256) | paint(_q, at=(-0.5,0)) | paint(_q, at=(0.5,0), size=0.5, rot=90)', 2)
        self.check(p, {(-0.25, 0): RED, (-0.5, 0): WHITE, (0.5, 0.125): RED, (0.625, 0): WHITE, (0.5, 0.25): WHITE})

    def test_a_formula_is_what_python_makes_of_it(self):
        env = {**{k: getattr(math, k) for k in "sin cos tan sqrt exp log floor ceil hypot atan2 pi".split()}, "abs": abs, "min": min, "max": max, "round": round, "sum": sum, "range": range, "clamp": lambda v, a, b: min(max(v, a), b)}
        for f in ("x+0.5", "y+0.5", "r", "abs(x)+y*y", "(x+y)*0.5+0.5", "sin(x*6)*0.5+0.5", "cos(y*5+x)*0.4+0.5", "sqrt(abs(x))", "exp(-r*r*8)", "(x+0.5)**2", "0.5/(1+r)", "hypot(x, y*2)", "atan2(y, x+2)+0.5",
                  "min(x+0.5, y+0.5)", "max(x, y, 0)", "clamp(x*3+0.5, 0.1, 0.9)", "-x if x < 0 else x*0.5", "sum((x+i*0.1)**2 for i in range(4))", "max(abs(x-c) for c in [-0.3,0.3])", "log(2+x)", "tan(x)*0.5+0.5",
                  "1-abs((x*4)%1-0.5)", "floor(x*4)/8+0.5", "(x*4)//1/8+0.5", "0.25", "0", "ceil(y*4)/8+0.5", "round(x*4)/8+0.5"):
            p = plain(f'paint(color="#000", where={f})', px=64)
            worst = 0
            for i in range(2, 64, 7):
                for j in range(3, 64, 7):
                    x, y = (i + 0.5) / 64 - 0.5, 0.5 - (j + 0.5) / 64
                    want = min(max(eval(f, {**env, "x": x, "y": y, "r": math.hypot(x, y)}), 0), 1)
                    worst = max(worst, abs(1 - p.px(i, j)[0] / 255 - want))
            self.assertLess(worst, 0.02, f)

    def test_conditions_have_smooth_edges(self):
        p = plain('paint(color="#000", where=x > 0.1 and y < 0.2 or r < 0.1)')
        self.check(p, {(0.2, 0): BLACK, (0.2, 0.3): WHITE, (-0.2, 0): WHITE, (-0.05, 0): BLACK})
        p = plain('paint(color="#000", where=x*0.3+y > 0)')
        for row in (p.column(x) for x in range(0, 128, 9)):
            self.assertLessEqual(sum(10 < v < 245 for v in row), 3)
        self.assertGreater(len({v for x in range(128) for v in p.column(x)}), 6)
        self.check(plain('paint(color="#000", where=not x > 0)'), {(-0.2, 0): BLACK, (0.2, 0): WHITE})

    def test_own_functions_names_and_shapes_go_with_a_formula(self):
        s = 'k = 0.2\ndef band(v, w) = abs(v) < w/2\ndef grid(x, y) = max(band(x-i*k, 0.05) for i in range(-2,3))\n'
        p = Made(s + 'p = picture(1, color="#ffffff", px=128) | paint(color="#000", size=0.8, where=grid(x, y))')
        self.check(p, {(0, 0): BLACK, (0.2, 0.2): BLACK, (0.1, 0): WHITE, (0.4, 0.4): WHITE})

    def test_noise_is_spread_and_the_same_each_time(self):
        for f, least in (("noise(x*9,y*9)", 0.14), ("fbm(x*9,y*9)", 0.12)):
            p = plain(f'paint(color="#000", where={f})')
            all = [1 - v / 255 for y in range(0, 128, 3) for v in p.row(y)]
            self.assertAlmostEqual(statistics.mean(all), 0.5, delta=0.08, msg=f)
            self.assertGreater(statistics.pstdev(all), least, f)
            self.assertEqual(p.raw, plain(f'paint(color="#000", where={f})').raw)
            self.assertNotEqual(p.raw, plain(f'paint(color="#000", where={f[:-1]},seed=3))').raw)

    def test_cells_are_nought_at_their_borders(self):
        p = plain('paint(color="#000", where=cells(x*5,y*5) < 0.04)', px=256)
        dark = sum(v < 128 for y in range(256) for v in p.row(y)) / 65536
        self.assertTrue(0.04 < dark < 0.3, dark)
        self.assertGreater(max(plain('paint(color="#000", where=1-cells(x*5,y*5))').row(40)), 60)

    def test_tiles_have_no_seam(self):
        for f in ("noise(x*3.3,y*2.7)", "fbm(x*5,y*9)", "cells(x*4.2,y*4)", "sin(x*17)*0.5+0.5", "fbm(x*3+fbm(x*2,y*2),y*4)"):
            p = plain(f'paint(color="#000", where={f})', tile="true")
            for read in (p.row, p.column):
                inner, over = [], []
                for i in range(0, 128, 5):
                    v = read(i)
                    inner += [abs(a - b) for a, b in zip(v, v[1:])]
                    over.append(abs(v[0] - v[-1]))
                self.assertLess(statistics.mean(over), statistics.mean(inner) * 2.5 + 2, (f, read))
        rough = plain('paint(color="#000", where=x+0.5)')
        self.assertGreater(abs(rough.row(9)[0] - rough.row(9)[-1]), 200)

    def test_what_repeats_by_itself_stays(self):
        for f in ("(x*4)%1 < 0.5", "sin(x*4*pi)*0.5+0.5", "abs(y) < 0.2"):
            a, b = (plain(f'paint(color="#000", where={f})', tile=t) for t in ("true", "false"))
            self.assertLess(max(abs(u - v) for y in range(0, 128, 3) for u, v in zip(a.row(y)[1:-1], b.row(y)[1:-1])), 3, f)

    def test_shapes_come_in_again_on_the_other_side(self):
        spot = 'paint(color="#000", at=(0.5,0.5), size=0.4)'
        corners = [(-0.45, -0.45), (0.45, 0.45), (-0.45, 0.45), (0.45, -0.45)]
        for tile, dark in (("true", corners), ("false", corners[1:2]), ("x", corners[1:3]), ("y", [corners[1], corners[3]])):
            self.check(plain(spot, tile=tile), {c: BLACK if c in dark else WHITE for c in corners})

    def test_one_unit_is_one_unit_on_a_part(self):
        marks = 'p = picture(2, 1, color="#ffffff", px=256) | paint(color="#f00", at=(0.5,0.25), size=0.2)\n'
        for more in ('box(2,0.5,1)', 'box(2,0.5,1) | move(0,0,1)'):
            f = File(marks + f'a = {more} | mat(color="#ffffff", texture=p)', "--roblox")
            self.assertTrue(near(f.at(0.75, 0.75), RED), more)
            for x, z in ((0.25, 0.75), (0.75, 0.25), (0.5, 0.5)):
                self.assertTrue(near(f.at(x, z), WHITE), (more, x, z))
        f = File(marks + 'a = box(2,0.5,1) | mat(color="#ffffff", texture=p, tscale=1)', "--roblox")
        self.assertTrue(near(f.at(0.625, 0.625), RED) and near(f.at(0.75, 0.75), WHITE))

    def test_once_round_a_round_part(self):
        marks = 'p = picture(2, 1, color="#ffffff", px=256) | paint(color="#f00", at=(0,0.25), size=0.2) | paint(color="#000", at=(0.5,0), size=0.2)\n'
        for shape in ("cyl(1/pi, 1, segs=64)", "sphere(0.5, segs=64) | scale(2/pi,2/pi,1)"):
            f = File(marks + f'a = {shape} | mat(color="#ffffff", texture=p, uv=true)')
            self.assertTrue(near(f.at(0.5, 0.75), RED), shape)
            self.assertTrue(near(f.at(0.98, 0.5), BLACK), shape)
            for x, z, side in ((0.02, 0.5, -1), (0.5, 0.25, -1), (0.5, 0.75, 1)):
                self.assertTrue(near(f.at(x, z, side), WHITE), (shape, x, z, side))

    def test_a_band_lies_at_its_height(self):
        bowl = "revolve([(0,0.1),(0.5,0),(0.7,0),(1,1),(0.9,1),(0.55,0.15),(0,0.15)], segs=48)"
        band = lambda y: f'_p = picture(2*pi, 1, color="#ffffff", px=512, tile=x) | paint(color="#f00", at=(0,{y}), size=(2*pi,0.12), form=box) | paint(color="#00f", at=(0,-0.1), size=0.16)\n'
        look = "| mat(color=\"#ffffff\", texture=_p, uv=true)"
        half = "cut(box(3,3,3,at=(0,-1.5,0)))"
        for how in (f"{bowl} {look}", f"{bowl} | rot(0,0,35) | move(0,0,2) {look} | move(0,0,-2)", f"{bowl} {look} | move(3,0,1) | move(-3,0,-1)", f"{bowl} | scale(2) | mat(color=\"#ffffff\", texture=_p, tscale=4*pi, uv=true) | scale(0.5)",
                    f"{bowl} | rot(90,0,0) | rot(-90,0,0) {look}", f"{bowl} | move(5,0,0) | scale(-1,1,1) | move(5,0,0) {look}"):
            f = File(band(0.2) + f"a = {how}")
            self.assertTrue(near(f.at(0.5, 0.7), RED) and near(f.at(0.3, 0.7), RED) and near(f.at(0.5, 0.58), WHITE) and near(f.at(0.5, 0.82), WHITE), how)
            self.assertTrue(near(f.at(0.5, 0.4), BLUE) and near(f.at(0.36, 0.4), WHITE) and near(f.at(0.5, 0.4, 1), WHITE), how)
            f = File(band(0.2) + f"a = {how} | {half} | rot(0,0,0)")
            for x, z in ((0.5, 0.7), (0.3, 0.7)):
                self.assertTrue(near(f.at(x, z), RED), (how, "inside"))
            self.assertTrue(near(f.at(0.5, 0.58), WHITE) and near(f.at(0.5, 0.82), WHITE), (how, "inside"))

    def test_round_things_without_a_word(self):
        p = '_p = picture(pi, 1, color="#ffffff", px=256, tile={}) | paint(color="#f00", at=(0,0.25), size=(pi,0.2), form=box) | paint(color="#000", at=(pi/2,-0.25), size=0.3)\n'
        can = 'a = cyl(0.5,1,segs=48) | mat(color="#ffffff", texture=_p{})'
        seen_ = lambda tile, more="", at=can: [near(File(p.format(tile) + at.format(more), "--roblox").at(0.5, z, side), c) for z, side, c in ((0.75, -1, RED), (0.25, -1, WHITE), (0.25, 1, BLACK))]
        self.assertEqual(seen_("x"), [True] * 3)
        self.assertEqual(seen_("true", ", uv=true"), [True] * 3)
        for other in (("true",), ("x", ", uv=false")):
            self.assertFalse(seen_(*other)[2], other)
        self.assertIn("parts=1", run(p.format("x") + 'a = box(1,2,1) | mat(texture=_p)', "eval").stdout)
        self.wrong(p.format("x") + 'a = box(1,2,1) | mat(texture=_p, uv=true)', "unwrap()")
        for shape in ("cyl(0.5,1,segs=6)", "cone(0.5,0.3,1)", "sphere(0.5)", "icosphere(0.5,3)", "torus(0.5,0.2)", "cyl(0.5,1) | scale(2,1,1)", "cyl(0.5,0.02)", "cyl(0.5,1) | rot(0,90,0)"):
            self.assertIn("parts=1", run(p.format("x") + f"a = {shape} | mat(texture=_p, uv=true)", "eval").stdout, shape)

    def test_more_pixels_than_roblox_takes(self):
        r = run('_p = picture(1, color="#ffffff", px=2048) | paint(color="#f00", size=0.5)\na = box(1) | mat(texture=_p)', "eval")
        self.assertIn("1024 at most", r.stdout + r.stderr)
        self.assertEqual(Made('p = picture(1, 0.5, color="#ffffff", px=4096)').w, 1024)

    def test_a_word_beside_a_variable(self):
        head = 'top = picture(0.5, color="#f00", px=3000)\nfront = 3\nx = 0.4\n'
        for more in ("paint(top, at=(0,0,0), side=top)", "paint(top, at=(0,0,0), side=front)", 'paint(color="#f00", at=(0.3,-0.5,0), size=0.1, mirror=x)', 'mat(texture=picture(1, tile=x, color="#f00"))', 'mirror(x)', 'deform("bend", axis=x, angle=20)'):
            self.assertIn("parts=1", run(head + f"_b = box(1)\na = _b | {more}", "eval").stdout, more)
        self.assertIn("parts=1", run(head.replace("front = 3", "front = (1,0,0)") + 'a = box(1) | paint(top, at=(0,0,0), side=front)', "eval").stdout)
        self.assertIn("[6", run("def f(side) = side*2\nfront = 3\na = box(1)\nprint([f(side=front)])", "eval").stdout)
        for line in ('inset(faces(facing=front), 0.2)', 'bevel(edges(along=x), 0.1)'):
            self.assertEqual(run(f"front = box(1)\nx = 0.4\na = box(2) | {line}", "eval").stdout.split("a:")[1], run(f"a = box(2) | {line}", "eval").stdout.split("a:")[1], line)
        self.wrong('front = "nowhere"\na = box(1) | paint(color="#f00", at=(0,0,0), size=1, side=front)', "side= is where")
        self.wrong("y = (1,0,0)\na = box(1) | mirror(y)", "axis must be x, y or z")

    def test_a_decal_has_its_own_size(self):
        sign = '_p = picture(0.4, 0.2, px=128) | paint(color="#f00", size=(0.4,0.2), form=box, where=x < 0)\n'
        for more, x in (("", 0.35), (", size=0.8", 0.15)):
            for how in ([], ["--roblox"]):
                f = File(sign + f'a = box(1) | mat(color="#ffffff") | paint(_p, at=(0,-0.5,0), side=front{more})', *how)
                self.assertTrue(near(f.at(x, 0.5), RED), (more, how))
                self.assertTrue(near(f.at(x - 0.1, 0.5), WHITE) and near(f.at(0.55, 0.5), WHITE), (more, how))

    def test_a_clear_picture_cuts_holes(self):
        s = '_p = picture(1, px=128) | paint(color="#f00", where=x < 0)\na = box(1,0.01,1) | unwrap() | mat(color="#ffffff", texture=_p)'
        run(s, "eval", "--out", "a.glb")
        raw = (DIR / "a.glb").read_bytes()
        j = json.loads(raw[20:20 + struct.unpack_from("<I", raw, 12)[0]])
        self.assertEqual(j["materials"][0].get("alphaMode"), "MASK")
        look = '\ncamera((0,-4,0),(0,0,0),fov=28)\nrender(size=(160,160),spp=8)'
        s = '_p = picture(1, px=128) | paint(color="#f00", where=x < 0)\na = box(1,0.01,1) | mat(color="#ffffff", texture=_p)\nb = box(3,0.01,3,at=(0,1,0)) | mat(color="#00f")' + look
        for how in ([], ["--fast"]):
            p = seen(s, *how)
            self.assertGreater(p(70, 80)[0], p(70, 80)[2] * 2, how)
            self.assertGreater(p(95, 80)[2], p(95, 80)[0] * 2, how)

    def test_all_the_maps_take_pictures(self):
        p = 'p = picture(1, color="#808080", px=64, tile=true) | paint(color="#ffffff", where=noise(x*9,y*9) > 0.5)\n'
        for word in ("texture", "rough_tex", "bump_tex"):
            look = f'a = sphere(0.5) | mat(color="#aa5533", roughness=0.4, bump=1, {word}=%s)\ncamera((0,-3,1),(0,0,0),fov=24)\nrender(size=(60,60),spp=4)'
            with_p, without = (seen(p + s) for s in (look % "p", look.replace(f", {word}=%s", "")))
            self.assertGreater(sum(abs(with_p(x, y)[0] - without(x, y)[0]) for x in range(20, 40) for y in range(20, 40)), 400, word)
        n = 'n = picture(1, color="#8080ff", px=64)\n'
        run(n + 'a = sphere(0.5) | mat(color="#aa5533", normal_tex=n)', "eval", "--out", "a.glb")

    def test_fast_shows_boxed_pictures_as_finely_as_they_are(self):
        png(DIR / "stripes.png", 256, 256, lambda x, y: (0, 0, 0, 255) if x // 2 % 2 else (255,) * 4)
        look = '\ncamera((0,-4,0),(0,0,0),fov=18)\nrender(size=(640,640),spp=16)'
        made = 'p = picture(1, color="#000", px=256, tile=true) | paint(color="#fff", where=(x*64)%1 < 0.5)\n'
        for first, name in (("", '"stripes.png"'), (made, "p")):
            for how in ([], ["--fast"]):
                p = seen(f'{first}a = box(1) | mat(color="#ffffff", roughness=1, texture={name}, tscale=1)' + look, *how)
                v = [p(x, 320)[1] for x in range(100, 540)]
                mid = (min(v) + max(v)) / 2
                self.assertGreater(sum((a < mid) != (b < mid) for a, b in zip(v, v[1:])), 80, (name, how))
                self.assertGreater(max(v) - min(v), 60, (name, how))

    def test_the_same_with_any_number_of_threads(self):
        s = 'p = picture(1, color="#ffffff", px=512, tile=true) | paint(color="#a00", where=fbm(x*7,y*5) > 0.5) | paint(color="#000", at=[(rand(i),rand(i,1)) for i in range(500)], size=0.03, soft=0.4) | paint(color="#06c", where=cells(x*6,y*6) < 0.1)'
        cpus, got = sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else [0], []
        for n in {1, min(3, len(cpus)), len(cpus)}:
            keep = (lambda n=n: os.sched_setaffinity(0, cpus[:n])) if len(cpus) > 1 else None
            (DIR / "p.pipe").write_text(s + '\na = sphere(0.5) | mat(texture=p, uv=true, color="#ffffff")')
            subprocess.run([PROGRAM, "eval", "--out", "n.glb", "p.pipe"], cwd=DIR, env=ENV, check=True, capture_output=True, preexec_fn=keep)
            got.append((DIR / "n.glb").read_bytes())
        self.assertEqual(len(set(got)), 1)

    def test_from_another_file_and_in_a_function(self):
        (DIR / "kit.pipe").write_text('red = picture(1, color="#ff0000", px=16)\ndef sign(c) = picture(1, color=c, px=16) | paint(color="#000", size=0.5)\n')
        p = Made('use("kit.pipe")\np = sign("#ffffff") | paint(red, at=(0.4,0.4), size=0.2)')
        self.check(p, {(0, 0): BLACK, (0.4, 0.4): RED, (-0.4, 0.4): WHITE})

    def test_mistakes_are_told_with_the_line(self):
        on = 'a = box(1)\np = picture(1) | '
        for more, *words in (("paint(size=1)", "color="), ('paint(color="#fff", at=(0,0))', "size="), ('paint(color="#fff", at=(0,0,1), size=1)', "(x, y)"), ('paint(color="#fff", line=[(0,0),(1,1)])', "how wide"),
                             ('paint(color="#fff", at=[(0,0),(0,0.1)], size=[1,2,3])', "3 numbers for 2 places"), ('paint(color="#fff", where=z > 0)', "'z'", "x, y and r"), ('paint(color="#fff", where=nois(x,y))', "did you mean 'noise'"),
                             ('paint(color="#fff", where="a")', "got a string"), ('paint(color="#fff", where=x/0)', "division by zero"), ('paint(color="#fff", size=1, side=front)', "unknown keyword 'side'"), ("move(1,0,0)", "not a picture"),
                             ('paint("eye.png", size=1)', "goes on a part"), ('paint(color="#fff", shape=[(0,0),(1,1)])', "3 points")):
            self.assertIn("line 2", self.wrong(on + more, *words), more)
        self.wrong('p = picture(0)\na = box(1)', "above 0")
        self.wrong('p = picture(1, px=4)\na = box(1)', "1024")
        self.wrong('p = pictur(1)\na = box(1)', "did you mean 'picture'")
        self.wrong('a = box(1) | paint(color="#fff", where=x > 0)', "where= is for pictures")

    def test_a_first_mistake_brings_no_others(self):
        s = 'a = picture(1, colr="#fff") | paint(color="#000", where=x > 0)\nb = a | paint(color="#000", where=fbm(x,y) > 0.5)\nc = box(1) | mat("oak", texture=b)'
        self.assertEqual(self.wrong(s, "did you mean 'color'").count("error"), 1)

    def test_old_scripts_may_have_the_new_names(self):
        said = run('def noise(a) = a*2\ndef fbm(x, y) = x+y\ndef picture(a) = box(a)\nx = 3\ny = 4\nr = 5\nwhere = 1\ncells = fbm(x, y)\na = picture(noise(x)+y+r+where+cells)', "eval").stdout
        self.assertIn("bbox=[-11.5,", said)
        said = run('def noise(x, y) = x\np = picture(1, color="#ffffff", px=32) | paint(color="#000", where=noise(x, y) > 0)\na = box(1) | mat(texture=p)', "eval").stdout
        self.assertIn("parts=1", said)


if __name__ == "__main__":
    unittest.main()
