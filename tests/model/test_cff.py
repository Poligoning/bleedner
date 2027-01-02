#!/usr/bin/env python3
import json, os, random, struct, subprocess, sys, tempfile, unittest
BLEEDNER = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"
NOTO = next((p for p in ("/usr/local/share/fonts/NotoSansCJK/NotoSansCJK-Regular.ttc", "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc") if os.path.exists(p)), None)
OPS = {"hstem": 1, "vmoveto": 4, "rlineto": 5, "hlineto": 6, "vlineto": 7, "rrcurveto": 8, "callsubr": 10, "return": 11, "endchar": 14, "hstemhm": 18, "hintmask": 19, "cntrmask": 20, "rmoveto": 21, "hmoveto": 22, "vstemhm": 23,
       "rcurveline": 24, "rlinecurve": 25, "vvcurveto": 26, "hhcurveto": 27, "callgsubr": 29, "vhcurveto": 30, "hvcurveto": 31, "hflex": (12, 34), "flex": (12, 35), "hflex1": (12, 36), "flex1": (12, 37)}


def code(text):
    out = b""
    for w in text.split():
        if w in OPS: out += bytes(OPS[w] if isinstance(OPS[w], tuple) else (OPS[w],))
        elif w.startswith("x"): out += bytes.fromhex(w[1:])
        elif "." in w: out += b"\xff" + struct.pack(">i", round(float(w) * 65536))
        else:
            n = int(w)
            if -107 <= n <= 107: out += bytes([n + 139])
            elif 108 <= n <= 1131: out += bytes([(n - 108 >> 8) + 247, n - 108 & 255])
            elif -1131 <= n <= -108: out += bytes([(-n - 108 >> 8) + 251, -n - 108 & 255])
            else: out += b"\x1c" + struct.pack(">h", n)
    return out


def index(items):
    if not items: return b"\0\0"
    at, ends = 1, [1]
    for i in items: at += len(i); ends.append(at)
    return struct.pack(">HB", len(items), 2) + struct.pack(f">{len(ends)}H", *ends) + b"".join(items)


def whole(n): return b"\x1d" + struct.pack(">i", n)


def cff(glyphs, subrs, gsubrs, cid=False, select=3):
    chars, local, glob = index(glyphs), index(subrs), index(gsubrs); private = whole(6) + b"\x13"; names, words = index([b"Own"]), index([b"Adobe", b"Identity"])
    def built(at):
        if not cid: return whole(at["chars"]) + b"\x11" + whole(len(private)) + whole(at["private"]) + b"\x12"
        return code("391 392 0") + b"\x0c\x1e" + whole(at["chars"]) + b"\x11" + whole(at["array"]) + b"\x0c\x24" + whole(at["select"]) + b"\x0c\x25"
    first = lambda at: b"\x01\0\x04\x02" + names + index([built(at)]) + words + glob
    at = dict.fromkeys(("chars", "private", "array", "select"), 0); start = len(first(at)); at["chars"] = start; at["private"] = start + len(chars); at["select"] = at["private"] + len(private) + len(local); n = len(glyphs)
    picks = (b"\0" + bytes([0] * (n - 1) + [1]) if select == 0 else b"\x03" + struct.pack(">HHBHBH", 2, 0, 0, n - 1, 1, n)) if cid else b""
    at["array"] = at["select"] + len(picks); half = b"\x1e\x0a\x00\x05\xff"
    dicts = index([whole(len(private)) + whole(at["private"]) + b"\x12", half + b"\x8b\x8b" + half + b"\x8b\x8b\x0c\x07"]) if cid else b""
    return first(at) + chars + private + local + picks + dicts


SQUARE = "0 hmoveto 1000 vlineto 1000 hlineto -1000 vlineto endchar"
SHAPES = {
    "H": "500 0 200 hstemhm 0 200 hintmask x80 0 hmoveto 1000 vlineto 200 hlineto -1000 vlineto 400 hmoveto 1000 vlineto 200 hlineto -1000 vlineto -700 400 rmoveto 200 vlineto 600 hlineto -200 vlineto endchar",
    "口": "-107 callsubr -800 200 rmoveto 600 hlineto 600 vlineto -600 hlineto endchar",
    "祭": "0 hmoveto -107 callgsubr endchar",
    "車": SQUARE,
    "a": "0 hmoveto 1000 vlineto 500 0 100 -100 400 0 rcurveline 0 -900 rlineto endchar",
    "b": "0 hmoveto 1000 vlineto 50 100 200 0 200 hhcurveto 500 hlineto -1050 vlineto endchar",
    "f": "0 hmoveto 1000 vlineto 200 200 50 200 200 200 200 hflex -1000 vlineto endchar",
    "g": "0 hmoveto 1000 vlineto 200 0 200 50 100 0 100 0 200 -50 200 0 50 flex -1000 vlineto endchar",
    "h": "0 hmoveto 1000 vlineto 200 0 200 50 100 100 200 -50 200 hflex1 -1000 vlineto endchar",
    "i": "0 hmoveto 1000 vlineto 200 0 200 50 100 0 100 0 200 -50 200 flex1 -1000 vlineto endchar",
    "半": SQUARE,
}
SUBRS = ["0 hmoveto 1000 vlineto 1000 hlineto -1000 vlineto return"]
GSUBRS = ["1000 vlineto 1000 hlineto -106 callgsubr return", "-1000 vlineto return"]


def font(shapes=SHAPES, subrs=SUBRS, gsubrs=GSUBRS, tag=b"CFF ", **how):
    chars = sorted(shapes, key=lambda c: (c == "半", ord(c))); n = len(chars) + 1
    codes = sorted((ord(c), i + 1) for i, c in enumerate(chars)); sub = struct.pack(">HHIII", 12, 0, 16 + 12 * len(codes), 0, len(codes)) + b"".join(struct.pack(">III", c, c, g) for c, g in codes)
    t = {tag: cff([code("endchar")] + [code(shapes[c]) for c in chars], [code(s) for s in subrs], [code(s) for s in gsubrs], **how), b"cmap": struct.pack(">HHHHI", 0, 1, 3, 10, 12) + sub,
         b"head": struct.pack(">IIIIHH", 0x10000, 0, 0, 0x5F0F3CF5, 0, 1000) + b"\0" * 34, b"hhea": struct.pack(">Ihhh", 0x10000, 1000, -200, 0) + b"\0" * 24 + struct.pack(">H", 1), b"hmtx": struct.pack(">Hh", 1000, 0), b"maxp": struct.pack(">IH", 0x5000, n)}
    at, head, body = 12 + 16 * len(t), b"OTTO" + struct.pack(">HHHH", len(t), 0, 0, 0), b""
    for k in sorted(t): d = t[k] + b"\0" * (-len(t[k]) % 4); head += struct.pack(">4sIII", k, 0, at + len(body), len(t[k])); body += d
    return head + body


def collection(*fonts):
    head, at, body = struct.pack(">4sII", b"ttcf", 0x10000, len(fonts)), 12 + 4 * len(fonts), b""
    for f in fonts:
        own = at + len(body); head += struct.pack(">I", own); d = bytearray(f)
        for i in range(struct.unpack_from(">H", d, 4)[0]): struct.pack_into(">I", d, 20 + i * 16, struct.unpack_from(">I", d, 20 + i * 16)[0] + own)
        body += bytes(d)
    return head + body


class Cff(unittest.TestCase):
    def setUp(s):
        s.tmp = tempfile.TemporaryDirectory(); s.addCleanup(s.tmp.cleanup)
        s.env = {**os.environ, "HOME": s.tmp.name, "XDG_DATA_HOME": os.path.join(s.tmp.name, "data")}

    def run_it(s, text, data=None, name="own.otf", how="size=1, depth=1", put="own.otf"):
        path = os.path.join(s.tmp.name, put); os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f: f.write(font() if data is None else data)
        r = subprocess.run([BLEEDNER, "eval", "--json", "-"], input=f'a = text3d("{text}", {how}, font="{name}")\n', cwd=s.tmp.name, env=s.env, capture_output=True, text=True, timeout=20)
        s.assertIn(r.returncode, (0, 1), r.stderr); return json.loads(r.stdout or r.stderr)

    def part(s, *a, **k):
        j = s.run_it(*a, **k); s.assertTrue(j["ok"], j); s.assertTrue(j["parts"]["a"]["watertight"], a); return j["parts"]["a"]

    def error(s, word, *a, **k):
        j = s.run_it(*a, **k); s.assertFalse(j["ok"]); s.assertIn(word, j["error"]); return j["error"]

    def test_shapes(s):
        for cid, select in ((False, 3), (True, 3), (True, 0)):
            data = font(cid=cid, select=select)
            for c, volume in (("H", 0.48), ("口", 0.64), ("祭", 1), ("車", 1), ("半", 0.25 if cid else 1)): s.assertAlmostEqual(s.part(c, data)["volume"], volume, 4, (c, cid, select))
        s.assertEqual(s.part("口")["genus"], 1)

    def test_curves(s):
        for c, wide, top in (("a", 1, 1), ("b", 1, 1.05), ("f", 1.2, 1.05), ("g", 1, 1.05), ("h", 1, 1.05), ("i", 1, 1.05)):
            p = s.part(c, how="size=1, depth=1, segs=32"); s.assertAlmostEqual(p["bbox_max"][0] - p["bbox_min"][0], wide, 3, c); s.assertAlmostEqual(p["bbox_max"][1] - p["bbox_min"][1], top, 2, c)

    def test_overlap_and_repeats(s):
        twice = dict(SHAPES, 車="0 hmoveto 600 vlineto 600 hlineto -600 vlineto -600 hlineto 0 hmoveto 600 vlineto 600 hlineto -600 vlineto -600 hlineto -400 400 rmoveto 600 vlineto 600 hlineto -600 vlineto endchar")
        s.part("車", font(twice)); s.part("祭口", how="size=1, depth=0.2, bevel=0.02")

    def test_collection(s):
        data = collection(font(), font(dict(SHAPES, 車=SHAPES["口"])))
        for name, volume in (("own.ttc", 1), ("own.ttc#1", 1), ("own.ttc#2", 0.64)): s.assertAlmostEqual(s.part("車", data, name, put="own.ttc")["volume"], volume, 4)
        for name in ("own.ttc#0", "own.ttc#3"): s.error("has 2 fonts", "車", data, name, put="own.ttc")

    def test_errors(s):
        s.error("the font has no '鬱'", "車鬱"); s.error("CFF2", "車", font(tag=b"CFF2")); s.error("cut short", "車", font()[:400])
        for bad in ("5 callsubr", "0 0 0 65 endchar", "0 hmoveto x0c0e endchar", " ".join(["1"] * 600) + " rlineto"): s.error("outline of '車'", "車", font(dict(SHAPES, 車=bad)))
        s.error("outline of '車'", "車", font(dict(SHAPES, 車="-107 callsubr endchar"), ["-107 callsubr -107 callsubr return"]))
        bomb = ["-%d callsubr " % (106 - i) * 60 + "return" for i in range(9)] + ["return"]
        s.error("outline of '車'", "車", font(dict(SHAPES, 車="-107 callsubr endchar"), bomb))

    def test_folders(s):
        fonts = "Library/Fonts" if sys.platform == "darwin" else "data/fonts"; put = fonts + "/deep/er/OwnKanji-Regular.otf"; s.assertAlmostEqual(s.part("車", name="OwnKanji-Regular.otf", put=put)["volume"], 1, 4)
        for name in ("OwnKanji-Bold.otf", "/no/where/OwnKanji-Regular.otf", "OwnKanji"): s.assertIn(f'font="{os.path.join(s.tmp.name, put)}"', s.error("Fonts like it here", "車", name=name, put=put))
        os.symlink("..", os.path.join(s.tmp.name, fonts, "deep/round")); s.assertLessEqual(s.error("OwnKanji", "車", name="OwnKanji-Bold.otf", put=put).count('"'), 6)
        s.assertNotIn("Fonts like it", s.error("qqxxzz.otf", "車", name="qqxxzz.otf"))

    def test_broken(s):
        r = random.Random(7)
        for i in range(150):
            d = bytearray(font(cid=i % 2 == 0, select=3 * (i % 4 < 2)))
            if i % 5 == 0: d = d[:r.randrange(len(d))]
            else:
                for _ in range(r.choice((1, 3, 20))): d[r.randrange(12, len(d))] = r.choice((0, 1, 14, 28, 127, 255, r.randrange(256)))
            s.run_it("H口祭半ghi", bytes(d))

    @unittest.skipUnless(NOTO, "Noto Sans CJK is not installed")
    def test_noto(s):
        for c, most in (("列", 400), ("車", 400), ("祭", 400), ("鬱", 800), ("あ", 400)): s.assertLess(s.part(c, b"", NOTO, how="size=1, depth=0.1")["faces"], most, c)


if __name__ == "__main__":
    unittest.main()
