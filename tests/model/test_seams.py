#!/usr/bin/env python3
"""unwrap(seams=): cuts where the script says. Run with BLEEDNER=binary."""
import json, os, struct, subprocess, tempfile, unittest
BLEEDNER = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"
ENV = {**os.environ, "BLEEDNER_CACHE": "off"}


def faces(data):
    n = struct.unpack_from("<I", data, 12)[0]
    j, body = json.loads(data[20:20 + n]), data[28 + n:]
    def read(i):
        a = j["accessors"][i]
        v, k = j["bufferViews"][a["bufferView"]], {"SCALAR": 1, "VEC2": 2, "VEC3": 3}[a["type"]]
        form = "<%d%s" % (k, {5126: "f", 5125: "I", 5123: "H"}[a["componentType"]])
        return list(struct.iter_unpack(form, body[v.get("byteOffset", 0) + a.get("byteOffset", 0):][:a["count"] * struct.calcsize(form)]))
    p = j["meshes"][0]["primitives"][0]
    at, uv, ix = read(p["attributes"]["POSITION"]), read(p["attributes"]["TEXCOORD_0"]), [i for i, in read(p["indices"])]
    return [[(at[i], uv[i]) for i in ix[k:k + 3]] for k in range(0, len(ix), 3)]


def pieces(tris):
    up = {}
    def top(a):
        while up.setdefault(a, a) != a: a = up[a]
        return a
    key = lambda c: (tuple(round(x, 5) for x in c[0]), tuple(round(x, 5) for x in c[1]))
    for t in tris:
        up[top(key(t[0]))] = top(key(t[1])); up[top(key(t[1]))] = top(key(t[2]))
    out = {}
    for t in tris: out.setdefault(top(key(t[0])), []).append(t)
    return sorted(out.values(), key=len, reverse=True)


class Seams(unittest.TestCase):
    def setUp(s):
        s.tmp = tempfile.TemporaryDirectory(); s.addCleanup(s.tmp.cleanup)

    def run_it(s, script, ok=True):
        r = subprocess.run([BLEEDNER, "eval", "--json", "--out", "a.glb", "-"], input=script + "\n", cwd=s.tmp.name, env=ENV, capture_output=True, text=True, timeout=60)
        s.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
        if not ok: return json.loads(r.stdout or r.stderr)["error"]
        with open(os.path.join(s.tmp.name, "a.glb"), "rb") as f: return f.read()

    def strip(s, piece, long, wide):
        """It fills a rectangle of these sizes, all at one scale."""
        us, vs = ([c[1][k] for t in piece for c in t] for k in (0, 1))
        w, h = sorted((max(us) - min(us), max(vs) - min(vs)))
        s.assertAlmostEqual(h / w, long / wide, delta=0.01 * long / wide)
        area = sum(abs((b[1][0] - a[1][0]) * (c[1][1] - a[1][1]) - (c[1][0] - a[1][0]) * (b[1][1] - a[1][1])) / 2 for a, b, c in piece)
        s.assertAlmostEqual(area, w * h, delta=0.001 * w * h)

    def test_cylinder(s):
        got = pieces(faces(s.run_it("a = cyl(0.3,1) | unwrap(seams=edges(along=z, near=(0,0.3,0)))")))
        s.assertEqual(len(got), 3)
        s.strip(got[0] if len(got[0]) == 64 else next(p for p in got if len(p) == 64), 32 * 0.6 * 0.0980171, 1)
        side = next(p for p in got if len(p) == 64)
        ends = {}
        for t in side:
            for at, uv in t: ends.setdefault(tuple(round(x, 4) for x in at), set()).add(tuple(round(x, 4) for x in uv))
        twice = [at for at, uv in ends.items() if len(uv) == 2]
        s.assertEqual(len(twice), 2)
        for at in twice: s.assertAlmostEqual(abs(at[2]), 0.3, delta=1e-4); s.assertAlmostEqual(at[0], 0, delta=1e-4)

    def test_sleeve(s):
        got = pieces(faces(s.run_it("a = tube([(0,0,0),(0.1,0,0.5),(0.35,0,1),(0.7,0,1.4)], r=0.08) | unwrap(seams=edges(near=(0.1,0.08,0.5), along=(0.3,0,1), angle=25))")))
        s.assertEqual(len(got), 3)

    def test_only_seams(s):
        s.assertEqual(len(pieces(faces(s.run_it("a = box(1) | unwrap()")))), 6)
        s.assertEqual(len(pieces(faces(s.run_it("a = box(1) | unwrap(angle=180, seams=vertical)")))), 1)
        s.assertEqual(len(pieces(faces(s.run_it("a = cyl(0.3,1) | unwrap(angle=180, seams=[rim, edges(along=z, near=(0,0.3,0))])")))), 3)

    def test_as_before(s):
        for shape in ("cyl(0.3,1)", "box(1) | bevel(all,0.1)"):
            s.assertEqual(s.run_it(f"a = {shape} | unwrap()"), s.run_it(f"a = {shape} | unwrap(45)"))

    def test_errors(s):
        for call, word in (("sphere(0.5) | unwrap(seams=edges(along=z, near=(0,0.5,0)))", "cannot be laid flat: cut it at ("), ("cyl(0.3,1) | unwrap(seams=edges(along=z))", "add near="),
                           ("box(1) | unwrap(seams=7)", "edges(along=z, near="), ("sphere(0.5) | unwrap(seams=vertical)", "no such edge"), ("box(1) | unwrap(seams=faces(facing=up))", "edges(along=z, near=")):
            s.assertIn(word, s.run_it("a = " + call, ok=False))


if __name__ == "__main__":
    unittest.main()
