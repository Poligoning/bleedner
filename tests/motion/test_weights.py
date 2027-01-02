#!/usr/bin/env python3
import json, math, os, shutil, struct, subprocess, tempfile, unittest
B = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"
os.environ.setdefault("BLEEDNER_CACHE", "off")
HEAD = '''clips(talk=1)
rig = skeleton("biped",1.7,add=[("jaw",(0,-0.03,1.56),(0,-0.2,1.47),"head")])
p = pose(rig,jaw=-28*sin(pi*t),hand_l=(0,-50*sin(pi*t),0),hand_r=(0,50*sin(pi*t),0))
_h = sphere(0.2,segs=40,at=(0,0,1.6)) | remesh(0.016)
_two = sphere(0.1,segs=24,at=[(0.55,0,0.9),(-0.55,0,0.9)])
'''
JAW = 'weight("jaw",at=(0,-0.16,1.47),r=0.16,soft=0.6)'
ARM = '''clips(wave=1)
rig = skeleton("biped",4, chest=(0,0,1.9), shoulder_l=(0.55,0,2.3), arm_l=(1.02,0,2.33), forearm_l=(1.62,0.03,1.7), hand_l=(1.9,-0.08,0.98), fingers_l=(1.96,-0.14,0.7))
p = pose(rig,forearm_l=(0,-40*sin(pi*t),0),hand_l=(0,-20*sin(pi*t),0))
def arm(s) = join(tube([(s*0.85,0,2.3),(s*1.04,0,2.33),(s*1.33,0.015,2.02),(s*1.53,0.028,1.8),(s*1.62,0.03,1.7),(s*1.69,0.005,1.53),(s*1.8,-0.04,1.25),(s*1.9,-0.08,0.98)],
  [0.17,0.15,0.105,0.1,0.135,0.095,0.085,0.1], segs=9), sphere(0.17, segs=10) | scale(0.95,0.85,1.15) | move(s*1.93,-0.1,0.88))
'''
LEGS = '''rig = skeleton("biped",1.7)
p = %s
def leg(r) = tube([(0.09,0,0.9),(0.088,0,0.48),(0.09,0,0.1)],r) | mirror(x)
'''
WELDED = "leg([0.12,0.1,0.09])"
INNER = "leg([0.09,0.07,0.05])"


class Weights(unittest.TestCase):
    def setUp(s):
        s.d = tempfile.mkdtemp(prefix="weights")
        s.addCleanup(shutil.rmtree, s.d)

    def run_(s, text, *more, fail=False):
        with open(s.d + "/a.pipe", "w") as f:
            f.write(text)
        r = subprocess.run([B, "eval", *more, "a.pipe"], cwd=s.d, capture_output=True, text=True, timeout=100)
        s.assertEqual(r.returncode != 0, fail, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def file(s, text, *more, out="a.glb"):
        s.run_(text, *more, "--out", out)
        with open(s.d + "/" + out, "rb") as f:
            return f.read()

    def shares(s, b):
        n = struct.unpack_from("<I", b, 12)[0]
        j, d = json.loads(b[20:20 + n]), b[28 + n:]

        def acc(i):
            a = j["accessors"][i]
            v = j["bufferViews"][a["bufferView"]]
            row = "<%d%s" % ({"VEC3": 3, "VEC4": 4}[a["type"]], {5121: "B", 5123: "H", 5126: "f"}[a["componentType"]])
            at, step = v.get("byteOffset", 0) + a.get("byteOffset", 0), v.get("byteStride", struct.calcsize(row))
            return [struct.unpack_from(row, d, at + k * step) for k in range(a["count"])]
        names = [x.get("name", "") for x in j["nodes"]]
        over = {c: i for i, x in enumerate(j["nodes"]) for c in x.get("children", [])}
        out = []
        for x in j["nodes"]:
            if "skin" not in x:
                continue
            joints = j["skins"][x["skin"]]["joints"]
            for p in j["meshes"][x["mesh"]]["primitives"]:
                a = p["attributes"]
                for q, bones, ws in zip(acc(a["POSITION"]), acc(a["JOINTS_0"]), acc(a["WEIGHTS_0"])):
                    s.assertAlmostEqual(sum(ws), 1, 4)
                    held = {}
                    for b_, w in zip(bones, ws):
                        name = names[joints[b_]]
                        if name.endswith("_half"):
                            up = names[over[joints[b_]]]
                            name = name[:-5]
                            held[up] = held.get(up, 0) + w / 2
                            w /= 2
                        held[name] = held.get(name, 0) + w
                    out.append(((q[0], -q[2], q[1]), {k: w for k, w in held.items() if w > 0}))
        s.assertTrue(out)
        return out

    def near(s, shares, p):
        return min(shares, key=lambda v: sum((a - b) ** 2 for a, b in zip(v[0], p)))[1]

    def test_thin_arm_with_a_ball_for_a_hand_keeps_its_forearm(s):
        got = s.shares(s.file(ARM + 'a = join(arm(1),arm(-1)) | bind(p,["arm_l","forearm_l","hand_l","arm_r","forearm_r","hand_r"])\n'))
        for side, x in (("l", 1), ("r", -1)):
            for at in ((1.8, -0.04, 1.25), (1.88, -0.07, 1.0)):
                held = s.near(got, (x * at[0], at[1], at[2]))
                s.assertGreater(held.get("forearm_" + side, 0) + held.get("hand_" + side, 0), 0.95, (side, at, held))

    def stretch(s, part):
        def shape(pose):
            s.run_(LEGS % pose + f"h = {part} | bind(p)\n", "--out", "a.obj")
            with open(s.d + "/a.obj") as f:
                rows = [l.split() for l in f]
            return [[float(x) for x in r[1:4]] for r in rows if r and r[0] == "v"], [[int(x.split("/")[0]) - 1 for x in r[1:]] for r in rows if r and r[0] == "f"]
        rest, faces = shape("pose(rig)")
        edges = {(min(a, b), max(a, b)) for f in faces for a, b in zip(f, f[1:] + f[:1])}
        worst = 0
        for k in range(8):
            now, same = shape(f'cycle(rig,"walk",{k / 8})')
            s.assertEqual(faces, same)
            worst = max([worst] + [math.dist(now[a], now[b]) / math.dist(rest[a], rest[b]) for a, b in edges if math.dist(rest[a], rest[b]) > 0.002])
        return worst

    def test_legs_welded_along_the_middle(s):
        s.assertLess(s.stretch(WELDED), 7.5)
        s.assertLess(s.stretch(f"join({WELDED},{INNER})"), 3)
        got = s.shares(s.file('clips("walk")\n' + LEGS % "cycle(rig,clip)" + f"h = {WELDED} | bind(p)\n"))
        left = sum(w for b, w in s.near(got, (0, 0, 0.1)).items() if b.endswith("_l"))
        s.assertTrue(0.2 < left < 0.8, left)

    def test_trousers_over_legs_bend_at_the_knee(s):
        got = s.shares(s.file('clips("walk")\n' + LEGS % "cycle(rig,clip)" + "h = join(leg([0.085,0.08,0.075]),leg([0.07,0.06,0.045])) | bind(p)\n"))
        for x, side in ((0.168, "l"), (-0.168, "r")):
            held = s.near(got, (x, 0, 0.48))
            s.assertGreater(held.get("shin_" + side, 0), 0.3, held)
        s.assertLess(s.stretch("join(leg([0.085,0.08,0.075]),leg([0.07,0.06,0.045]))"), 1.6)

    def test_a_box_beside_the_bones_stays_stiff(s):
        rig = 'clips(bend=1)\nrig = skeleton([("low",(0,0,-0.5),(0,0,0),0),("top",0,(0,0,0.5),"low")])\np = pose(rig,top=(60*t,0,0))\n'
        got = s.shares(s.file(rig + "a = join(box(0.2,0.2,1),box(0.4,0.4,0.8,at=(0.5,0,0))) | bind(p)\n"))
        for q, held in got:
            if q[0] > 0.2:
                s.assertEqual(held, {"top": 1}, q)
        got = s.shares(s.file(rig + "a = join(cyl(0.1,1),box(0.5,0.5,0.5,at=(0,0,0.2))) | bind(p)\n"))
        for q, held in got:
            if abs(q[0]) > 0.2:
                s.assertEqual(held, {"top": 1}, q)
        got = s.shares(s.file(rig + "a = join(cyl(0.1,1),sphere(0.2)) | bind(p)\n"))
        s.assertGreater(s.near(got, (0.1, 0, -0.5)).get("low", 0), 0.95)

    def test_a_hand_beside_a_thigh_does_not_take_it(s):
        got = s.shares(s.file('clips("walk")\nrig = skeleton("biped",1.7,forearm_l=(0.3,0,1.1),hand_l=(0.25,0,0.8),fingers_l=(0.25,0,0.7))\np = cycle(rig,clip)\n'
                              'a = join(tube([(0.085,0,0.9),(0.088,0,0.1)],0.07),tube([(0.2,0,1.35),(0.3,0,1.1),(0.25,0,0.8),(0.25,0,0.68)],0.04)) | remesh(0.02) | bind(p)\n'))
        for q, held in got:
            if q[0] > 0.2 and q[2] < 1.0:
                s.assertLess(sum(w for b, w in held.items() if b.startswith(("thigh", "shin", "hips"))), 0.01, (q, held))

    def test_jaw(s):
        before = dict(s.shares(s.file(HEAD + 'h = _h | bind(p,"head")\n')))
        got = s.shares(s.file(HEAD + f'h = _h | bind(p,"head") | {JAW} | weight("jaw",at=(0,-0.19,1.64),r=0.13,by=0,soft=0.3)\n'))
        s.assertEqual(s.near(got, (0, -0.16, 1.47)), {"jaw": 1})
        s.assertEqual(s.near(got, (0, -0.19, 1.64)), {"head": 1})
        mixed = 0
        for q, held in got:
            s.assertLessEqual(len(held), 4)
            far = sum((a - b) ** 2 for a, b in zip(q, (0, -0.16, 1.47))) ** 0.5
            if far > 0.17:
                s.assertEqual(held, before[q])
            mixed += 0.05 < held.get("jaw", 0) < 0.95
        s.assertGreater(mixed, 20)

    def test_partly_and_not_at_all(s):
        for by, want in ((0.25, 0.25), (1, 1)):
            held = s.near(s.shares(s.file(HEAD + f'h = _h | bind(p,"head") | weight("jaw",at=(0,-0.2,1.6),r=0.1,by={by})\n')), (0, -0.2, 1.6))
            s.assertAlmostEqual(held["jaw"], want, 3)
        held = s.near(s.shares(s.file(HEAD + 'h = _h | bind(p,"jaw") | weight("jaw",at=(0,-0.2,1.6),r=0.1,by=0)\n')), (0, -0.2, 1.6))
        s.assertEqual(held, {"head": 1})

    def test_mirror(s):
        for bone, x in (("hand_l", 1), ("hand_r", -1)):
            got = s.shares(s.file(HEAD + f'h = _two | bind(p,"chest") | weight("{bone}",at=({x * 0.6},-0.05,0.9),r=0.1,mirror=true)\n'))
            at = {tuple(round(c, 4) + 0.0 for c in q): held for q, held in got}
            touched = 0
            for (a, b, c), held in at.items():
                other = at[(-a + 0.0, b, c)]
                s.assertAlmostEqual(held.get("hand_l", 0), other.get("hand_r", 0), 3)
                s.assertEqual(held.get("hand_l" if a < 0 else "hand_r", 0), 0)
                touched += bool(held.get("hand_l", 0))
            s.assertGreater(touched, 10)
        one = HEAD + 'h = _h | bind(p,"head") | weight("jaw",at=(%s,-0.15,1.5),r=0.1%s)\n'
        left = s.near(s.shares(s.file(one % (0.1, ",mirror=true"))), (-0.1, -0.15, 1.5))
        s.assertGreater(left.get("jaw", 0), 0.8)

    def test_across_the_air_and_overlapping(s):
        src = HEAD + '_g = join(sphere(0.06,at=(0.6,0,0.85)),sphere(0.02,at=(0.6,0,0.79)),box(0.1,0.1,0.4,at=(0.45,0,0.85)) | remesh(0.03))\n'
        got = s.shares(s.file(src + 'h = _g | bind(p,"chest") | weight("hand_l",at=(0.6,0,0.85),r=0.2,soft=0.1)\n'))
        for q, held in got:
            s.assertEqual(held, {"chest": 1} if q[0] < 0.51 else {"hand_l": 1}, q)

    def test_roblox_and_simpler(s):
        got = s.shares(s.file(HEAD + f'h = _h | bind(p,"head") | {JAW}\n', "--roblox"))
        k = max(q[2] for q, _ in got) / 1.8
        s.assertGreater(s.near(got, (0, -0.16 * k, 1.47 * k)).get("jaw", 0), 0.99)
        got = s.shares(s.file(HEAD + f'h = _h | bind(p,"head") | {JAW} | decimate(0.4)\n'))
        s.assertGreater(s.near(got, (0, -0.16, 1.47)).get("jaw", 0), 0.9)

    def test_shapes_stay(s):
        b = s.file(HEAD + f'h = _h | morph("puff",_h | inflate(at=(0.1,-0.17,1.6),r=0.1,by=0.03,split=false),t) | bind(p,"head") | {JAW}\n')
        j = json.loads(b[20:20 + struct.unpack_from("<I", b, 12)[0]])
        s.assertTrue(j["meshes"][0]["primitives"][0].get("targets"))
        s.assertEqual(s.near(s.shares(b), (0, -0.16, 1.47)), {"jaw": 1})

    def test_loaded_model(s):
        s.file(HEAD + 'h = _h | bind(p,"head")\n', out="in.glb")
        load = 'clips("in.glb")\nrig = skeleton("in.glb")\np = motion(rig,"in.glb",clip=clip)\n'
        plain = s.shares(s.file(load + 'h = load("in.glb") | bind(p)\n'))
        x = s.near(plain, (0, -0.16, 1.47))
        s.assertNotIn("jaw", x)
        got = s.shares(s.file(load + f'h = load("in.glb") | bind(p) | {JAW}\n'))
        s.assertGreater(s.near(got, (0, -0.16, 1.47)).get("jaw", 0), 0.99)
        s.assertEqual(s.near(got, (0, 0, 1.8)), s.near(plain, (0, 0, 1.8)))

    def test_picture_and_same_file(s):
        src = HEAD + f'h = _h | bind(p,"head") | {JAW}\n'
        a = s.file(src)
        s.assertEqual(a, s.file(src))
        s.assertEqual(a, s.file(src + "_v = volume(h)\n"))
        pictures = []
        for text in (src, HEAD + 'h = _h | bind(p,"head")\n'):
            with open(s.d + "/a.pipe", "w") as f:
                f.write(text)
            r = subprocess.run([B, "render", "--fast", "--clip", "talk", "--times", "0.5", "--views", "front", "--size", "120x120", "--out", "a.png", "a.pipe"], cwd=s.d, capture_output=True, text=True, timeout=100)
            s.assertEqual(r.returncode, 0, r.stderr)
            with open(s.d + "/a.png", "rb") as f:
                pictures.append(f.read())
        s.assertNotEqual(*pictures)

    def test_errors_say_what_to_write(s):
        for op, want in (
            ('weight("jaw",at=(0,-0.2,1.5),r=0.1)', "bind() it first"),
            ('bind(p) | weight("jow",at=(0,-0.2,1.5),r=0.1)', "did you mean 'jaw'?"),
            ('bind(p) | weight("jaw",at=(0,-3,1.6),r=0.1)', "as it stands at rest; its nearest point is at=(0, -0.199, 1.6)"),
            ('bind(p) | weight("jaw",at=(0,0,1.6),r=0.1)', "inside the part"),
            ('bind(p) | weight("jaw",r=0.1)', "missing at="),
            ('bind(p) | weight("jaw",at=(0,-0.2,1.5))', "missing r="),
            ('bind(p) | weight("jaw",at=(0,-0.2,1.5),r=0.1,by=3)', "by= goes from 0"),
            ('bind(p) | weight("jaw",at=(0,-0.2,1.5),r=0.1,soft=0)', "soft= goes from 0.1"),
            ('bind(p) | weight("jaw",at=(0,-0.2,1.5),r=0.1,size=3)', "unknown keyword 'size'"),
            ('bind(p) | move(0,0,1) | weight("jaw",at=(0,-0.2,1.5),r=0.1)', "right after it"),
            ('bind(p,"hips") | weight("hips",at=(0,-0.2,1.6),r=0.1,by=0)', "no bone above it"),
        ):
            with s.subTest(op):
                s.assertIn(want, s.run_(HEAD + f"h = _h | {op}\n", fail=True))


if __name__ == "__main__":
    unittest.main()
