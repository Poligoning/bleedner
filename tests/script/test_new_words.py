#!/usr/bin/env python3
"""The words of 1.2 with files made to do harm, with each other, and written wrongly: run with BLEEDNER=binary."""
import json, os, struct, subprocess, tempfile, unittest
BLEEDNER = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"
RIG = 'rig = skeleton("biped", 1.7)\n'
MAN = 'rig = skeleton("person", 1.7)\n'
BOX = "b = box(0.3, 0.2, 1.6, at=(0,0,0.9)) | bind(p)\n"
TURN = "CHANNELS 3 Zrotation Xrotation Yrotation"
ALL = "CHANNELS 6 Xposition Yposition Zposition Zrotation Xrotation Yrotation"


def bvh(hips=ALL, last=TURN, leg=4, numbers=24):
    joint = lambda name, at, turn, more: f"JOINT {name}\n{{\nOFFSET {at}\n{turn}\n{more}}}\n"
    end = "End Site\n{\nOFFSET 0 -1 0\n}\n"
    legs = "".join(joint(s + "UpLeg", f"{x} 0 0", TURN, joint(s + "Leg", f"0 {-leg} 0", TURN, joint(s + "Foot", f"0 {-leg} 0", TURN, end))) for s, x in (("Left", 1), ("Right", -1)))
    return f"HIERARCHY\nROOT Hips\n{{\nOFFSET 0 9 0\n{hips}\n{legs}{joint('Head', '0 6 0', last, end)}}}\nMOTION\nFrames: 2\nFrame Time: 0.1\n" + (" ".join(["1.5"] * (numbers + 3)) + "\n") * 2


def glb(keys, samplers, channels):
    """One joint that turns, with so many keys, samplers that share them, and channels."""
    data = struct.pack(f"<{keys}f", *(i / keys * 3000 for i in range(keys))) + struct.pack("<4f", 0, 0, 0, 1) * keys
    g = {"asset": {"version": "2.0"}, "nodes": [{"name": "hips"}], "buffers": [{"byteLength": len(data)}],
         "bufferViews": [{"buffer": 0, "byteLength": keys * 4}, {"buffer": 0, "byteOffset": keys * 4, "byteLength": keys * 16}],
         "accessors": [{"bufferView": 0, "componentType": 5126, "count": keys, "type": "SCALAR"}, {"bufferView": 1, "componentType": 5126, "count": keys, "type": "VEC4"}],
         "animations": [{"samplers": [{"input": 0, "output": 1}] * samplers, "channels": [{"sampler": 0, "target": {"node": 0, "path": "rotation"}}] * channels}]}
    j = json.dumps(g).encode(); j += b" " * (-len(j) % 4)
    return struct.pack("<3I2I", 0x46546C67, 2, 28 + len(j) + len(data), len(j), 0x4E4F534A) + j + struct.pack("<2I", len(data), 0x4E4942) + data


def bars(n):
    """A font whose A is n bars that lie, its B n that stand, neither with a width: the two lie over each other."""
    def glyph(loops):
        pts = [p for l in loops for p in l]; out = struct.pack(">5h", len(loops), 0, 0, 1000, 1000) + b"".join(struct.pack(">H", i * 4 + 3) for i in range(len(loops))) + b"\0\0" + b"\1" * len(pts)
        for k in (0, 1):
            last = 0
            for p in pts: out += struct.pack(">h", p[k] - last); last = p[k]
        return out + b"\0" * (-len(out) % 4)
    lie = [[(0, i * 2), (0, i * 2 + 1), (1000, i * 2 + 1), (1000, i * 2)] for i in range(n)]
    a, b = glyph(lie), glyph([[(y, x) for x, y in l][::-1] for l in lie])
    t = {b"cmap": struct.pack(">HHHHI", 0, 1, 3, 10, 12) + struct.pack(">HHIIIIII", 12, 0, 28, 0, 1, 65, 66, 1), b"glyf": a + b, b"head": b"\0" * 18 + struct.pack(">H", 1000) + b"\0" * 30 + struct.pack(">HH", 1, 0),
         b"hhea": b"\0" * 4 + struct.pack(">3h", 800, -200, 0) + b"\0" * 24 + struct.pack(">H", 1), b"hmtx": b"\0" * 16, b"loca": struct.pack(">4I", 0, 0, len(a), len(a + b)), b"maxp": struct.pack(">IH", 0x10000, 3)}
    head, body, at = struct.pack(">I4H", 0x10000, len(t), 0, 0, 0), b"", 12 + 16 * len(t)
    for k, d in t.items(): d += b"\0" * (-len(d) % 4); head += struct.pack(">4s3I", k, 0, at + len(body), len(d)); body += d
    return head + body


class NewWords(unittest.TestCase):
    def setUp(s):
        t = tempfile.TemporaryDirectory(); s.addCleanup(t.cleanup); s.d = t.name

    def run_it(s, text, **files):
        for n, d in files.items():
            with open(os.path.join(s.d, n.replace("_", ".")), "wb") as f: f.write(d if isinstance(d, bytes) else d.encode())
        r = subprocess.run([BLEEDNER, "eval", "--json", "-"], input=text, cwd=s.d, capture_output=True, text=True, timeout=30)
        s.assertIn(r.returncode, (0, 1), r.stderr[-300:]); return json.loads(r.stdout)

    def wrong(s, text, *words, **files):
        j = s.run_it(text, **files); s.assertFalse(j["ok"], text)
        for w in words: s.assertIn(w, j["error"], text)

    def warns(s, text, word):
        j = s.run_it(text); s.assertTrue(j["ok"], j); s.assertTrue(any(word in w for w in j.get("warnings", [])), (text, j.get("warnings")))

    def test_bvh(s):
        use = RIG + 'p = motion(rig, "a.bvh", 0)\n' + BOX
        good = s.run_it(use, a_bvh=bvh()); s.assertTrue(good["ok"], good)
        s.assertEqual(s.run_it(use, a_bvh=b"\xef\xbb\xbf" + bvh().encode())["parts"], good["parts"])
        # Channels told twice, where the numbers of a frame end.
        s.wrong(use, "channels", a_bvh=bvh(last=ALL + "\n" + ALL, numbers=33))
        s.wrong(use, "too large", a_bvh=bvh().replace("OFFSET 0 9 0", "OFFSET 0 1e308 0").replace("Xposition", "Xrotation"))
        s.wrong(use, "too large", a_bvh=bvh().replace("\n1.5", "\n1e200"))
        for n in (3, 26): s.wrong(use, "too large", a_bvh=bvh().replace(" ".join(["1.5"] * 27), " ".join(["1.5"] * (n) + ["1.1e308"] + ["1.5"] * (26 - n))))
        # Legs without a length put nobody out of the world.
        flat = s.run_it(use, a_bvh=bvh(leg=0)); s.assertTrue(flat["ok"], flat); s.assertLess(max(map(abs, flat["parts"]["b"]["bbox_max"])), 100)

    def test_glb_clips(s):
        use = RIG + 'p = motion(rig, "a.glb", 0)\n' + BOX
        s.assertTrue(s.run_it(use, a_glb=glb(100, 50, 50))["ok"])
        s.wrong(use, "too many keys", a_glb=glb(200000, 4000, 1)); s.wrong(use, "too many keys", a_glb=glb(2, 1, 40000))

    def test_letters_over_each_other(s):
        s.assertTrue(s.run_it('a = text3d("AB", font="a.ttf")\n', a_ttf=bars(5))["ok"])
        s.wrong('a = text3d("AB", font="a.ttf")\n', "lie over each other", a_ttf=bars(300))

    def test_detail_with_stacked_uvs(s):
        s.wrong("_h = sphere(0.5)\n_p = plane(1,1,t=0)\na = _p | add(_p, at=[(0,0,i*0.0001) for i in range(1,4000)]) | detail(_h)\n", "line 3", "unwrap()")

    def test_dressed(s):
        names = lambda more: set(s.run_it(MAN + f"person(rig, detail=0{more})\n")["parts"])
        s.assertTrue({"shirt", "trousers", "shoes", "soles"} <= names("")); s.assertFalse({"shirt", "shoes"} & names(", wear=[]")); s.assertEqual(names(', wear="robe"') & {"robe", "shirt"}, {"robe"})

    def test_second_person(s):
        s.warns(MAN + "person(rig, detail=0)\nperson(pose(rig, move=(1,0,0)), detail=0)\n", "takes the place of the person of line 2")
        j = s.run_it(MAN + "person(pose(rig, head=(0,0,20*t)), detail=0)\nrender(frames=3)\n"); s.assertNotIn("takes the place", json.dumps(j))

    def test_bent_twice(s):
        p = MAN + "p = pose(rig, arm_l=(0,60,0))\n"
        s.warns(p + 'a = body(p, "skin", detail=0) | bind(p)\n', "bent twice")
        for good in ('body(rig, "skin", detail=0) | bind(p)', 'body(p, "skin", detail=0)'): s.assertNotIn("warnings", s.run_it(p + f"a = {good}\n"), good)

    def test_what_to_write(s):
        s.wrong("person()\n", "needs the skeleton of a person", 'skeleton("person"'); s.wrong('a = text3d("Hi", font="Arial")\n', "line 1", "path of a .ttf")
        s.wrong('a = text3d("Hi", bevel=0.01)\n', 'font="file.ttf"'); s.wrong("a = box(1,1,1) | detail(300)\n", "the finer part"); s.wrong("a = box(1,1,1) | detail()\n", "the finer part")
        s.wrong('a = box(1,1,1) | morph("smile", 0.5)\n', "pulls are"); s.wrong("a = box(1,1,1)\nrender(soft=7)\n", "line 2", "0 (off) to 1")
        s.warns("_h = box(1,1,1) | move(9,0,0)\na = box(1,1,1) | detail(_h, 64)\n", "detail: changed nothing")

    def test_lines_of_late_errors(s):
        s.wrong("a = box(1)\nrender(frames=-5)\n", "line 2: render: frames"); s.wrong('a = box(1)\n\ndrop("nope")\n', "line 3: drop:")

    def test_obj_without_such_a_point(s):
        v = "v 0 0 0\nv 1 0 0\nv 0 1 0\n"
        for f in ("f 0 1 2", "f 1 2 -999999", "f 1 2 3 0"): s.wrong('a = load("a.obj")\n', "missing vertex", a_obj=v + f + "\n")
        for f in ("f 1 2 3 # 0", "f -3 -2 -1", "f 1/1/1 2/2/2 3/3/3"): s.assertEqual(s.run_it('a = load("a.obj")\n', a_obj=v + f + "\n")["parts"]["a"]["faces"], 1, f)


if __name__ == "__main__":
    unittest.main()
