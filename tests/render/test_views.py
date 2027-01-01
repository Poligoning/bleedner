#!/usr/bin/env python3
"""Several views in one picture: run with BLEEDNER=binary."""
import os, struct, subprocess, tempfile, unittest, zlib
BLEEDNER = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"
SCENE = 'a = box(1,2,3) + box(0.5,0.5,0.5,at=(0.7,0.4,1.2)) | mat("brick")\nb = sphere(0.4,at=(1.5,0,0)) | mat("gold")\ncamera((9,9,9),(0,0,0),fov=20)\n'


def rows(path):
    """The lines of pixels of a PNG with 8 bits and no interlace, and its channels."""
    b = open(path, "rb").read(); i, d = 8, b""
    while i < len(b):
        n, k = struct.unpack(">I4s", b[i:i + 8])
        if k == b"IHDR": w, h, _, t = struct.unpack(">IIBB", b[i + 8:i + 18])
        if k == b"IDAT": d += b[i + 8:i + 8 + n]
        i += n + 12
    c = {2: 3, 6: 4}[t]; d = zlib.decompress(d); out, up = [], bytearray(w * c)
    for y in range(h):
        f, r = d[y * (w * c + 1)], bytearray(d[y * (w * c + 1) + 1:(y + 1) * (w * c + 1)])
        for x in range(w * c):
            l, u, q = (r[x - c] if x >= c else 0), up[x], (up[x - c] if x >= c else 0)
            if f == 4:
                p = l + u - q; a = min((abs(p - l), 0, l), (abs(p - u), 1, u), (abs(p - q), 2, q))[2]
            else: a = (0, l, u, (l + u) // 2)[f]
            r[x] = (r[x] + a) & 255
        out.append(bytes(r)); up = r
    return out, c


class Views(unittest.TestCase):
    def setUp(s):
        t = tempfile.TemporaryDirectory(); s.addCleanup(t.cleanup); s.d = t.name

    def shot(s, text, name, *a, ok=True):
        r = subprocess.run([BLEEDNER, "render", *a, "--out", name, "-"], input=text, cwd=s.d, capture_output=True, text=True, timeout=120)
        s.assertEqual(r.returncode == 0, ok, r.stderr); return rows(os.path.join(s.d, name)) if ok else r.stderr

    def same(s, text, *more):
        w, h, names = 96, 72, ("front", "right", "back", "iso"); all, c = s.shot(text, "all.png", "--size", f"{w}x{h}", "--views", ",".join(names), *more)
        s.assertEqual((len(all), len(all[0])), (2 * h, 2 * w * c))
        for k, n in enumerate(names):
            one, _ = s.shot(text, n + ".png", "--size", f"{w}x{h}", "--view", n, *more); x = k % 2 * w * c; y = k // 2 * h
            # Under the name, which covers 9 rows, each is the picture that --view makes.
            s.assertEqual([r[x:x + w * c] for r in all[y + 9:y + h]], one[9:], n)
            s.assertNotEqual([r[x:x + w * c] for r in all[y:y + 9]], one[:9], n)

    def test_each_is_the_view_alone(s):
        s.same(SCENE, "--fast")

    def test_traced(s):
        s.same(SCENE, "--spp", "4")

    def test_without_ground(s):
        s.same(SCENE + "render(transparent=true)\n", "--fast")

    def test_what_it_takes(s):
        for n, across in (("front,top", 2), ("front,top,iso", 3), ("front,top,iso,left,right,back", 3)):
            r, c = s.shot(SCENE, "n.png", "--fast", "--size", "64x48", "--views", n); s.assertEqual(len(r[0]), 64 * across * c)
        for bad in ("", "below", "front,front", "front,,iso"):
            s.assertIn("--views expects", s.shot(SCENE, "n.png", "--fast", "--views", bad, ok=False))
        s.assertIn("--frames 1", s.shot(SCENE + "render(frames=3)\n", "n.png", "--fast", "--views", "front,iso", ok=False))


if __name__ == "__main__":
    unittest.main()
