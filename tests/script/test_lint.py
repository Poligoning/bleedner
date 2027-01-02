#!/usr/bin/env python3
"""What the report says is wrong with a model, and that it is silent about good ones: run with BLEEDNER=binary."""
import json, os, subprocess, tempfile, unittest
BLEEDNER = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"
RED = ' | mat("red", color=(0.8,0.1,0.1))\n'
BLUE = ' | mat("blue", color=(0.1,0.1,0.8))\n'
POST = "units(\"stud\")\npost = box(1,1,10,z0=0) | add(box(4,0.5,0.5,at=(2,0,9)))\n"
MAN = ('rig = skeleton("biped", 1.7)\np = cycle(rig, clip)\n'
       '_b = join(tube([(0,0,0.85),(0,0,1.4)],0.14,segs=20), sphere(0.13,at=(0,-0.02,1.55)), tube([(0.1,0,1.35),(0.45,0,1.1),(0.6,0,0.85)],0.05,segs=14)|mirror(x), '
       'tube([(LEG,0,0.9),(LEG,0,0.45),(LEG,0,0.06)],0.075,segs=14)|mirror(x)) | remesh(0.025)\nbody = _b | bind(p) | smooth(60)\n')
HAT = "hat = cone(0.17,0.02,0.3,z0=1.64)"
KINDS = ("float", "flicker", "hidden from", "too thin", "skin", "come off", "almost touch")


def warnings(script, *options):
    with tempfile.TemporaryDirectory() as d:
        r = subprocess.run([BLEEDNER, "eval", "--json", "--check", *[o.replace("DIR", d) for o in options], "-"], input=script, capture_output=True, text=True, timeout=120, cwd=d)
    got = json.loads(r.stdout.splitlines()[-1])
    assert got["ok"], got
    return [w for w in got.get("warnings", []) if any(k in w for k in KINDS)]


class Lint(unittest.TestCase):
    def one(self, script, *words, options=()):
        got = warnings(script, *options)
        self.assertEqual(len(got), 1, got)
        for w in words:
            self.assertIn(w, got[0])

    def silent(self, script, *options):
        self.assertEqual(warnings(script, *options), [])

    def test_a_lantern_beside_its_hook(self):
        self.one(POST + "lantern = box(1,1,1.5,at=(3.5,0,7.8))\n", '"lantern" floats', 'from "post"', "move(0,0,0.2")
        self.silent(POST + "lantern = box(1,1,1.5,at=(3.5,0,8.05))\n")

    def test_the_move_it_gives_mends_it(self):
        self.silent(POST + "lantern = box(1,1,1.5,at=(3.5,0,7.8)) | move(0,0,0.22)\n")

    def test_a_chain_holds_what_hangs_on_it(self):
        chain = "link = torus(0.2,0.05,segs=12) | rot(90,0,0) | move(3.5,0,8.55)\nlink2 = torus(0.2,0.05,segs=12) | rot(90,0,90) | move(3.5,0,8.2)\n"
        self.silent(POST + chain + "lantern = box(1,1,1.5,at=(3.5,0,7.25))\n")

    def test_what_is_meant_to_fly_or_lie_apart(self):
        self.silent(POST + "orb = sphere(0.5,at=(3.5,0,7.9))\n")
        self.silent(POST + "moving = sphere(0.5,at=(9,0,7.9))\n")
        self.silent("".join(f"p{i} = box(1,1,1,at=({i * 1.3},0,0))\n" for i in range(9)))

    def test_many_pieces_make_one_line(self):
        self.one("units(\"stud\")\nwall = box(20,1,10,z0=0)\nstud = box(0.5,0.5,0.5,at=[(x,-0.97,5) for x in range(-4,5,2)])\nbase = box(22,3,0.5)\n", '5 pieces of "stud" float')

    def test_faces_in_one_plane(self):
        wall = 'units("stud")\nwall = box(10,1,8,z0=0)' + RED
        self.one(wall + "sign = box(3,1,2,at=(0,0.2,4)) | move(0,-0.2,0)" + BLUE, '"wall" and "sign"', "flush on 2 sides")
        self.one(wall + "sign = box(3,0.5,2,at=(0,-0.25,4))" + BLUE, '"sign" | move(0,-0.02,0)', "area 6.00")
        self.silent(wall + "sign = box(3,0.5,2,at=(0,-0.27,4))" + BLUE)
        self.silent(wall + "sign = box(3,0.5,2,at=(0,-0.25,4))" + RED)
        self.silent(wall + "sign = box(3,0.5,2,at=(0,-0.25,4))" + BLUE + "lid = box(4,1,3,at=(0,-0.6,4))" + RED)

    def test_hidden_inside_another(self):
        inside = "units(\"stud\")\nrock = box(6,6,6,z0=0)\n"
        self.one(inside + "core = sphere(1,at=(0,0,3))\n", '"core"', 'inside "rock"', "triangles")
        self.silent(inside + "core = box(1,1,1,at=(0,0,3))\n")
        self.silent(inside + "core = sphere(1,at=(0,-3,3))\n")
        self.silent(inside + 'core = sphere(1,at=(0,0,3)) | mat("bulb", emissive="#ffb060", emission=1)\n')
        self.silent(inside.replace("z0=0)", 'z0=0) | mat("glass")') + "core = sphere(1,at=(0,0,3))\n")

    def test_what_stands_in_a_closed_room_is_not_hidden(self):
        self.silent("units(\"stud\")\nroom = box(20,20,12,z0=0) | cut(box(18,18,10,z0=1))\nball = sphere(2,at=(0,0,3))\n")

    def test_too_thin_to_see(self):
        post = "units(\"stud\")\npost = box(1,1,10,z0=0)\n"
        self.one(post + "wire = tube([(0.4,0,z/20) for z in range(20,180)],0.01,segs=8) | move(0.11,0,0)\n", "too thin to see", '"wire"')
        self.silent(post + "wire = tube([(0.51,0,1),(0.51,0,9)],0.01,segs=8)\n")

    def test_a_shaft_through_a_gem_touches_it(self):
        gem = "gem = revolve([(0,-0.2),(0.11,-0.19),(0.25,-0.14),(0.25,0.14),(0.11,0.19),(0,0.2)],segs=20) | rot(90,0,0) | move(0,0,4.6)\n"
        self.silent("units(\"stud\")\nshaft = revolve([(0,0.3),(0.158,0.3),(0.123,5.2),(0,5.25)],segs=12)\n" + gem)
        self.one("a = box(1,1,1,z0=0)\nb = box(1,1,1,z0=1.005)\n", "almost touch")

    def test_skin_between_the_feet(self):
        self.one('clips("walk")\n' + MAN.replace("LEG", "0.06"), "the skin tears", "in clip walk", "foot_", options=("--scene", "--out", "DIR/a.glb"))

    def test_a_body_bent_double(self):
        bent = "clips(bend=1)\n" + MAN.replace("LEG", "0.13").replace("0.14,segs=20", "0.2,segs=20").replace("0.075", "0.1")
        for turn, bad in ((170, True), (50, False)):
            script = bent.replace("cycle(rig, clip)", f"pose(rig, spine=({turn}*sin(pi*t),0,0), shin_l=(-{turn}*sin(pi*t),0,0))")
            if bad:
                self.one(script, "folds through itself", "in clip bend", "spine", options=("--scene", "--out", "DIR/a.glb"))
            else:
                self.silent(script, "--scene", "--out", "DIR/a.glb")

    def test_a_hat_that_stays_behind(self):
        man = 'clips("jump")\n' + MAN.replace("LEG", "0.09")
        self.one(man + HAT + "\n", "parts come off", '"hat" in clip jump', options=("--scene", "--out", "DIR/a.glb"))
        self.silent(man + HAT + ' | bind(p,"head")\n', "--scene", "--out", "DIR/a.glb")

    def test_what_is_fully_clear_is_left_out(self):
        scene = 'units("stud")\nwall = box(10,1,8,z0=0)' + RED + 'sign = box(3,0.5,2,at=(0,-0.25,4)) | mat("blue", color="#0000ff", alpha=ALPHA)\n'
        self.silent(scene.replace("ALPHA", "0"))
        self.one(scene.replace("ALPHA", "0.5"), "flicker", '"sign"')
        block = 'post = box(1,1,10,z0=0)\nblock = box(0.5,0.5,0.5,at=(0.9,0,8)) | mat("blue", alpha=ALPHA)\n'
        pad = "".join(f"pad{i} = box(1,1,1,at=({9 + i * 3},0,0.5))\n" for i in range(8))
        self.silent('units("stud")\n' + block.replace("ALPHA", "0") + pad)
        self.one('units("stud")\n' + block.replace("ALPHA", "0.5") + pad, '"block" floats')
        wire = 'units("stud")\nwire = tube([(0,0,z/20) for z in range(20,180)],0.01,segs=8) | mat("blue", alpha=ALPHA)\n'
        self.silent(wire.replace("ALPHA", "0"))
        self.one(wire.replace("ALPHA", "0.5"), "too thin")
        core = 'units("stud")\nrock = box(6,6,6,z0=0)\ncore = sphere(1,at=(0,0,3)) | mat("blue", alpha=ALPHA)\n'
        self.silent(core.replace("ALPHA", "0"))
        self.one(core.replace("ALPHA", "0.5"), "hidden from")
        man = 'clips("jump")\n' + MAN.replace("LEG", "0.09") + HAT + ' | mat("blue", alpha=ALPHA)\n'
        self.silent(man.replace("ALPHA", "0"), "--scene", "--out", "DIR/a.glb")
        self.one(man.replace("ALPHA", "0.5"), "parts come off", options=("--scene", "--out", "DIR/a.glb"))

    def test_only_whole_words_of_a_name_mean_that_it_flies(self):
        for name in ("drain", "sunken_box", "Firewood", "starter2"):
            self.one(f"a = box(1,1,10,z0=0)\n{name} = box(0.5,0.5,0.5,at=(0.9,0,8))\n", f'"{name}" floats')
        for name in ("rain", "rain_2", "blue_sparks", "star3", "MagicOrb"):
            self.silent(f"a = box(1,1,10,z0=0)\n{name} = box(0.5,0.5,0.5,at=(0.9,0,8))\n")

    def test_thickness_is_the_same_however_it_is_turned(self):
        for turn in ("0,0,0", "45,0,0", "0,90,0", "33,21,57"):
            for radius, thin in ((0.01, True), (0.03, False)):
                script = f'units("stud")\nwire = tube([(0,0,z/20) for z in range(20,180)],{radius},segs=8) | rot({turn})\n'
                if thin:
                    self.one(script, "too thin to see", '"wire"', "0.020 studs thick")
                else:
                    self.silent(script)
            self.silent(f'units("stud")\nsheet = box(3,2,0.01) | subsurf(4) | rot({turn})\n')

    def test_it_only_looks_if_asked(self):
        with tempfile.TemporaryDirectory() as d:
            for more in ([], ["--out", d + "/a.glb"], ["--roblox", "--out", d + "/b.glb"]):
                run = lambda *a: subprocess.run([BLEEDNER, "eval", "--json", *a, *more, "-"], input=POST + "lantern = box(1,1,1.5,at=(3.5,0,7.8))\n", capture_output=True, text=True, timeout=120).stdout
                self.assertNotIn("floats", run())
                self.assertIn("floats", run("--check"))

    def test_what_walks_past_a_post_has_not_come_off_it(self):
        walk = 'clips("walk")\n' + MAN.replace("LEG", "0.13").replace("bind(p)", "bind(p) | move(0,-0.5*t,0)") + "post = box(0.1,0.1,1.9,z0=0,at=(0.2,0,0))\n"
        self.silent(walk, "--scene", "--out", "DIR/a.glb")
        self.silent("a = box(0.1,0.1,0.5,z0=0)\nb = box(0.1,0.1,0.1,z0=0.5) | move(3*t,0,0)\nrender(frames=10)\n", "--scene", "--out", "DIR/a.glb")

    def test_a_few_hidden_triangles_are_not_worth_a_word(self):
        self.silent("units(\"stud\")\nrock = box(6,6,6,z0=0)\ncore = sphere(1,at=(0,0,3),segs=14,rings=8)\n")

    def test_odd_scenes(self):
        for s in ("a = box(1,1,1) & box(1,1,1,at=(9,0,0))\n", "a = plane(1,1)\n", "a = box(1e-9,1e-9,1e-9)\n", "a = box(1e8,1,1)\nb = box(1,1,1,at=(0,0,1))\n"):
            self.silent(s)

    def test_thousands_of_parts_in_one_place(self):
        """Every part lies in every cell of the grid, and each face in one plane with all others."""
        for look in ("", '|mat("m%d",color=(0,%d/3000,0))'):
            script = "".join("p%d=box(1)%s\n" % (i, look % (i, i) if look else "") for i in range(3000))
            r = subprocess.run([BLEEDNER, "eval", "--json", "-"], input=script, capture_output=True, text=True, timeout=30)
            self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
