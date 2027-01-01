#!/usr/bin/env python3
"""text3d(font=): a font made here, whole, broken and changed at random. Run with BLEEDNER=binary."""
import json, os, random, struct, subprocess, tempfile, unittest
BLEEDNER = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"


def simple(contours):
    """A glyph of loops [(x, y, on the curve)], the outer ones clockwise."""
    pts = [p for c in contours for p in c]; ends, n = [], -1
    for c in contours: n += len(c); ends.append(n)
    out = struct.pack(">hhhhh", len(contours), min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
    out += b"".join(struct.pack(">H", e) for e in ends) + struct.pack(">H", 0) + bytes(p[2] for p in pts)
    for k in (0, 1):
        last = 0
        for p in pts: out += struct.pack(">h", p[k] - last); last = p[k]
    return out + b"\0" * (-len(out) % 4)


def box(x0, y0, x1, y1, hole=False):
    l = [(x0, y0, 1), (x0, y1, 1), (x1, y1, 1), (x1, y0, 1)]
    return l[::-1] if hole else l


def font(kern="kern", form=4):
    """H of two overlapping loops and a bar; O, a ring of curves without a point on them; I; and Q, an I put down twice, once at half its size."""
    ring = lambda r, hole: [(500 + x * r, 500 + y * r, 0) for x, y in ([(-1, -1), (-1, 1), (1, 1), (1, -1)][::-1 if hole else 1])]
    two = struct.pack(">hhhhh", -1, 0, 0, 900, 1000) + struct.pack(">HHhh", 0x23, 3, 0, 0) + struct.pack(">HHhhh", 0x0b, 3, 500, 0, 8192)
    glyphs = [b"", simple([box(0, 0, 200, 1000), box(600, 0, 800, 1000), box(100, 400, 700, 600)]), simple([ring(500, False), ring(250, True)]), simple([box(0, 0, 200, 1000)]), two + b"\0" * (-len(two) % 4)]
    loca, glyf = [0], b""
    for g in glyphs: glyf += g; loca.append(len(glyf))
    codes = [(72, 1), (73, 3), (79, 2), (81, 4)]
    if form == 12: sub = struct.pack(">HHIII", 12, 0, 16 + 12 * 4, 0, 4) + b"".join(struct.pack(">III", c, c, g) for c, g in codes)
    else:
        ends = [c for c, _ in codes] + [0xffff]; deltas = [(g - c) & 0xffff for c, g in codes] + [1]; n = len(ends)
        sub = struct.pack(">HHHHHHH", 4, 16 + 8 * n, 0, n * 2, 8, 2, 2) + struct.pack(f">{n}H", *ends) + b"\0\0" + struct.pack(f">{n}H", *ends) + struct.pack(f">{n}H", *deltas) + b"\0\0" * n
    t = {b"cmap": struct.pack(">HHHHI", 0, 1, 3, 1, 12) + sub, b"glyf": glyf, b"head": struct.pack(">IIIIHH", 0x10000, 0, 0, 0x5F0F3CF5, 0, 1000) + b"\0" * 30 + struct.pack(">hh", 1, 0),
         b"hhea": struct.pack(">Ihhh", 0x10000, 1000, -200, 0) + b"\0" * 24 + struct.pack(">H", 5), b"hmtx": b"".join(struct.pack(">Hh", w, 0) for w in (500, 1000, 1000, 300, 1000)),
         b"loca": struct.pack(">6I", *loca), b"maxp": struct.pack(">IH", 0x10000, 5)}
    if kern == "kern": t[b"kern"] = struct.pack(">HHHHHHHHH", 0, 1, 0, 20, 1, 1, 6, 0, 0) + struct.pack(">HHh", 3, 3, -100)
    if kern == "GPOS":    # Pairs by class: of glyph 3 with glyph 3.
        pair = struct.pack(">HHHHHHHH", 2, 24, 4, 0, 30, 38, 2, 2) + struct.pack(">hhhh", 0, 0, 0, -100) + struct.pack(">HHH", 1, 1, 3) + struct.pack(">HHHH", 1, 3, 1, 1) + struct.pack(">HHHH", 1, 3, 1, 1)
        feats = struct.pack(">H4sH", 1, b"kern", 8) + struct.pack(">HHH", 0, 1, 0)
        look = struct.pack(">HH", 1, 4) + struct.pack(">HHHH", 2, 0, 1, 8) + pair
        t[b"GPOS"] = struct.pack(">IHHH", 0x10000, 10, 10, 10 + len(feats)) + feats + look
    at, head, body = 12 + 16 * len(t), struct.pack(">IHHHH", 0x10000, len(t), 0, 0, 0), b""
    for tag in sorted(t): d = t[tag] + b"\0" * (-len(t[tag]) % 4); head += struct.pack(">4sIII", tag, 0, at + len(body), len(t[tag])); body += d
    return head + body


class Letters(unittest.TestCase):
    def setUp(s):
        s.tmp = tempfile.TemporaryDirectory(); s.addCleanup(s.tmp.cleanup)

    def run_it(s, call, data=None, name="own.ttf"):
        with open(os.path.join(s.tmp.name, name), "wb") as f: f.write(font() if data is None else data)
        r = subprocess.run([BLEEDNER, "eval", "--json", "-"], input=f"a = {call}\n", cwd=s.tmp.name, capture_output=True, text=True, timeout=20)
        s.assertIn(r.returncode, (0, 1), r.stderr); return json.loads(r.stdout or r.stderr)

    def part(s, call, *a):
        j = s.run_it(call, *a); s.assertTrue(j["ok"], j); return j["parts"]["a"]

    def test_shapes(s):
        # size= is how tall an H is; loops that overlap count once, and what goes round the other way is a hole.
        h = s.part('text3d("H", size=1, depth=0.5, font="own.ttf")'); s.assertTrue(h["watertight"]); s.assertAlmostEqual(h["volume"], 0.5 * (0.2 + 0.2 + 0.4 * 0.2), 4); s.assertNotIn("components", h)
        s.assertEqual([h["bbox_min"][1], h["bbox_max"][1], h["bbox_min"][2], h["bbox_max"][2]], [-0.5, 0.5, 0, 0.5])
        o = s.part('text3d("O", size=1, depth=1, font="own.ttf", segs=32)'); s.assertEqual(o["genus"], 1)
        # Four parabolas round a square of side 2 r cover 10/3 r^2.
        s.assertAlmostEqual(o["volume"], 10 / 3 * (0.25 - 0.0625), 2)
        q = s.part('text3d("Q", size=1, depth=1, font="own.ttf")'); s.assertEqual(q["components"], 2); s.assertAlmostEqual(q["volume"], 0.2 + 0.05, 4)

    def test_lists_and_pairs(s):
        for kern, form, wide in (("kern", 4, 0.4), ("GPOS", 12, 0.4), ("", 12, 0.5)):
            p = s.part('text3d("II", size=1, font="own.ttf")', font(kern, form)); s.assertAlmostEqual(p["bbox_max"][0] - p["bbox_min"][0], wide, 4, kern)

    def test_lines_and_edge(s):
        p = s.part(r'text3d("H\nH", size=1, font="own.ttf")'); s.assertEqual(p["components"], 2); s.assertAlmostEqual(p["bbox_max"][1] - p["bbox_min"][1], 2.2, 4)
        flat, cut = (s.part(f'text3d("HO", size=1, depth=0.2, font="own.ttf", bevel={w})') for w in (0, 0.05))
        s.assertTrue(cut["watertight"]); s.assertEqual(cut["genus"], 1); s.assertLess(cut["volume"], flat["volume"]); s.assertEqual(cut["bbox_max"], flat["bbox_max"]); s.assertLess(cut["faces"], flat["faces"] * 6)

    def test_errors(s):
        for call, word in (('text3d("Hz", font="own.ttf")', "the font has no 'z'"), ('text3d("H", font="no.ttf")', "no.ttf"), ('text3d("H", font="own.ttf", bevel=0.2)', "bevel="), ('text3d("H", depth=1, font="own.ttf", bevel=0.4)', "wider than half"),
                           ('load("own.ttf")', "use text3d"), ('text3d(" ", font="own.ttf")', "the font has no ' '")):
            j = s.run_it(call); s.assertFalse(j["ok"], call); s.assertIn(word, j["error"], call)
        for data, word in ((b"wOF2" + bytes(60), "WOFF"), (b"", "not a TrueType"), (b"OTTO" + struct.pack(">HHHH", 1, 0, 0, 0) + struct.pack(">4sIII", b"CFF ", 0, 28, 4) + bytes(4), "PostScript")):
            j = s.run_it('text3d("H", font="own.ttf")', data); s.assertFalse(j["ok"]); s.assertIn(word, j["error"])

    def test_scribble(s):
        # A letter whose lines cross a million times is an error at once.
        r = random.Random(1); scribble = [[(r.randrange(1000), r.randrange(1000), 1) for _ in range(5000)]]; own, n = globals()["simple"], [0]
        def simple(contours): n[0] += 1; return own(scribble if n[0] == 3 else contours)
        globals()["simple"] = simple
        try: data = font()
        finally: globals()["simple"] = own
        j = s.run_it('text3d("I", font="own.ttf")', data); s.assertFalse(j["ok"]); s.assertIn("cross each other", j["error"])

    def test_broken(s):
        whole, r = font("GPOS"), random.Random(5)
        for i in range(150):
            d = bytearray(whole)
            if i % 3 == 0: d = d[:r.randrange(len(d))]
            else:
                for _ in range(r.choice((1, 3, 20))): d[r.randrange(12, len(d))] = r.choice((0, 1, 127, 128, 255, r.randrange(256)))
            s.run_it('text3d("HOQI", font="own.ttf", bevel=0.01)', bytes(d))


if __name__ == "__main__":
    unittest.main()
