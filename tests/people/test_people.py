#!/usr/bin/env python3
"""People: closed parts, good weights, UVs, the same points for other faces, errors. Run with BLEEDNER=binary."""
import json, math, os, re, struct, subprocess, tempfile, unittest
from concurrent.futures import ThreadPoolExecutor
B = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"
ALL = '["shirt","trousers","shoes","gloves","skirt","dress","coat","robe"]'


def run(text, *more):
    r = subprocess.run([B, "eval", "-", *more], input=text + "\n", capture_output=True, text=True, timeout=60)
    return r.returncode == 0, r.stdout + r.stderr


def glb(text):
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "a.glb"); ok, t = run(text, "--scene", "--out", f); assert ok, t
        with open(f, "rb") as h: b = h.read()
    n = struct.unpack_from("<I", b, 12)[0]
    return json.loads(b[20:20 + n]), b[28 + n:], b


def numbers(j, b, i):
    a = j["accessors"][i]; v = j["bufferViews"][a["bufferView"]]; k = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}[a["type"]]
    c = {5126: "f", 5121: "B", 5123: "H", 5125: "I"}[a["componentType"]]; s = struct.calcsize(c) * k; step = v.get("byteStride", s); o = v.get("byteOffset", 0) + a.get("byteOffset", 0)
    return [struct.unpack_from(f"<{k}{c}", b, o + q * step) for q in range(a["count"])]


class People(unittest.TestCase):
    def test_a_new_look_still_moves(s):
        # A garment with another look after person() goes with the body in the clips.
        text = 'clips("walk")\nr = skeleton("person",1.6)\np = cycle(r,clip)\nperson(p, wear=["shirt"], detail=0)\nshirt = shirt | mat("denim", color=(0.2,0.3,0.5))'
        with tempfile.TemporaryDirectory() as d:
            ok, t = run(text, "--roblox", "--no-cache", "--texture", "16", "--out", os.path.join(d, "a.glb"))
        s.assertTrue(ok, t); s.assertNotIn("left out", t)

    def test_closed(s):
        # Every part of very different people is closed and none of its points is lost.
        who = ["", "sex=1", "build=1,muscle=1", "build=-1,sex=1", "heads=3,eyes=1.6", "heads=9", "heads=5,sex=0.5,build=0.5"]
        hair = "short chin long ponytail bun spiky curly buzz".split()
        jobs = [(w, hair[(i * 3 + d) % 8], d) for i, w in enumerate(who) for d in (0, 1)] + [("", h, 1) for h in hair]
        def one(j):
            w, h, d = j
            return j, run(f'r = skeleton("person",1.75{"," + w if w else ""})\nperson(r, wear={ALL}, hair="{h}", beard=0.6, detail={d}, smile=1, brows=-1)')
        with ThreadPoolExecutor(3) as ex:
            for j, (ok, t) in ex.map(one, jobs):
                s.assertTrue(ok, (j, t)); rows = [l for l in t.splitlines() if l.startswith("- ")]
                s.assertEqual(len(rows), 19, (j, t)); s.assertNotIn("WT=NO", t, j); s.assertNotIn("nan", t.lower(), j); s.assertNotIn("vol=-", t, j)
                skin = rows[0]; s.assertNotIn("pieces", skin, j); s.assertNotIn(" g=", skin, j)
                box = [float(x) for x in re.findall(r"-?\d+\.?\d*(?:e-?\d+)?", skin.split("bbox=")[1])]; s.assertLess(max(abs(x) for x in box), 2, (j, skin)); s.assertAlmostEqual(box[5], 1.75, delta=0.01)

    def test_weights_and_uvs(s):
        j, b, _ = glb('r = skeleton("person",1.75)\nperson(cycle(r,"walk",0.1), wear=["shirt","trousers","shoes"])')
        s.assertEqual(len(j["skins"]), 1); names = [j["nodes"][i]["name"] for i in j["skins"][0]["joints"]]
        for w in "hips spine chest neck head jaw arm_l forearm_r hand_l fingers_l fingers2_r thumb_l thigh_l shin_r foot_l toes_l eye_l lid_r".split(): s.assertIn(w, names)
        for m in j["meshes"]:
            for p in m["primitives"]:
                a = p["attributes"]; s.assertIn("TEXCOORD_0", a)
                for w in numbers(j, b, a["WEIGHTS_0"]): s.assertAlmostEqual(sum(w), 1, delta=1e-3)
                for u in numbers(j, b, a["TEXCOORD_0"]): s.assertTrue(-0.001 <= min(u) and max(u) <= 1.001)

    def test_even(s):
        # Left and right are alike, and the feet are on the ground.
        ok, t = run('r = skeleton("person",1.75,sex=1)\na = body(r)'); s.assertTrue(ok, t)
        lo, hi = [[float(x) for x in q.split(",")] for q in re.search(r"bbox=\[(.*?)\]\.\.\[(.*?)\]", t).groups()]
        s.assertEqual(lo[0], -hi[0]); s.assertEqual(lo[2], 0)

    def test_bind_after(s):
        # bind() takes the weights that were made for the part, and a part that was cut gets new ones.
        a = glb('r = skeleton("person",1.75)\np = pose(r,arm_l=40,shin_l=-60)\na = body(p)')[2]; b = glb('r = skeleton("person",1.75)\np = pose(r,arm_l=40,shin_l=-60)\na = body(r) | bind(p)')[2]
        s.assertEqual(a, b)
        ok, t = run('r = skeleton("person",1.75)\na = body(r) | cut(box(1,1,0.4,z0=0)) | bind(pose(r,arm_l=40))'); s.assertTrue(ok, t); s.assertIn("WT=ok", t)

    def test_cloth_over_skin(s):
        # At rest no point of the chest or the arms comes out of a tight shirt, however strong or heavy the body is.
        for who in ("muscle=1", "muscle=1,build=1", "sex=1,muscle=1", "build=-1", "heads=4"):
            j, b, _ = glb(f'r = skeleton("person",1.75,{who})\nskin = body(r)\nshirt = body(r,"shirt",loose=0,length=1)')
            at = {m["name"]: m["primitives"][0] for m in j["meshes"]}; P = {n: numbers(j, b, at[n]["attributes"]["POSITION"]) for n in at}
            N = numbers(j, b, at["shirt"]["attributes"]["NORMAL"]); grid = {}
            for q, n in zip(P["shirt"], N): grid.setdefault(tuple(math.floor(x / 0.04) for x in q), []).append((q, n))
            # A larger head leaves a smaller body.
            out = seen = 0; k = (1 - 1 / (4 if "heads=4" in who else 7.5)) / (1 - 1 / 7.5)
            for q in P["skin"]:
                # In the .glb up is y. Away from the hems: below the collar, above the waist, short of the wrist.
                if not (1.06 * k < q[1] < 1.33 * k and abs(q[0]) < 0.42 * k): continue
                c = [math.floor(x / 0.04) for x in q]
                near = [e for a in (-1, 0, 1) for d in (-1, 0, 1) for f in (-1, 0, 1) for e in grid.get((c[0] + a, c[1] + d, c[2] + f), [])]
                if not near: continue
                p, n = min(near, key=lambda e: sum((x - y) ** 2 for x, y in zip(e[0], q))); seen += 1
                out += sum((x - y) * z for x, y, z in zip(q, p, n)) > 0.001
            s.assertGreater(seen, 300, who); s.assertEqual(out, 0, (who, seen))

    def test_same_points(s):
        f = lambda x: re.search(r"F=(\d+)", run(f'r = skeleton("person",1.75)\na = body(r,"skin",{x})')[1]).group(1)
        s.assertEqual(len({f("smile=0"), f("smile=1"), f("brows=-1,smile=-1")}), 1)

    def test_same_bytes(s):
        t = 'r = skeleton("person",1.7,sex=1)\nperson(cycle(r,"run",0.3), wear=["dress","shoes"], hair="long")'
        s.assertEqual(glb(t)[2], glb(t)[2])

    def test_errors(s):
        for bad, say in (('body(skeleton("biped"))', "needs the skeleton of a person"), ('body(skeleton("person",1.7),"tail")', "what"), ('body(skeleton("person",1.7),"shirt",length=3)', "length"), ('skeleton("person",1.7,sex=2)', "sex"), ('skeleton("person",1.7,heads=0)', "heads"),
                         ('person(skeleton("person",1.7),wear=["hat"])', "wear"), ('body(skeleton("person",1.7),"skin",under=["eyes"])', "under"), ('person(skeleton("person",1.7),smile=5)', "smile"), ('body(3)', "person")):
            ok, t = run("a = " + bad); s.assertFalse(ok, bad); s.assertIn(say, t, bad); s.assertLess(len(t), 400)


if __name__ == "__main__":
    unittest.main()
