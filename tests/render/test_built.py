#!/usr/bin/env python3
"""Materials for built places (floortiles to awning). Run: BLEEDNER=path/to/bleedner python3 tests/render/test_built.py. Needs no packages. Some 10 seconds."""
import struct, unittest, zlib
from test_looks import DIR, model, picture, run

KINDS = "floortiles walltiles concrete panels paper awning plaster floorboards wornpaint".split()
END = "\ncamera((0,-4,1.2), (0,0,0.5), fov=24)\nrender(size=(80,80), spp=8, ground=false)\n"
mean = lambda p: sum(p) / len(p)


class Built(unittest.TestCase):
    def test_each_shows(self):
        for more in ([], ["--fast"]):
            seen = {tuple(picture(f'a = sphere(0.5,at=(0,0,0.5)) | mat("x", shader="{k}")' + END, *more)[1]) for k in KINDS}
            self.assertEqual(len(seen), len(KINDS))

    def test_any_number_of_threads(self):
        s = "".join(f'a{i} = box(0.3,0.1,0.6,at=({i}*0.32-1.6,0,0.5)) | mat("x", shader="{k}")\n' for i, k in enumerate(KINDS)) + END
        for n in (1, 5):
            (DIR / "t.pipe").write_text(s.replace("spp=8", f"spp=8, threads={n}"))
            run("render", "--cpu", "--out", f"t{n}.png", "t.pipe")
        self.assertEqual((DIR / "t1.png").read_bytes(), (DIR / "t5.png").read_bytes())

    def test_paper_glows(self):
        s = 'a = box(1,1,1,at=(0,0,0.5)) | mat("x", shader="paper"%s)\nworld(color=(0,0,0), strength=0)' + END
        self.assertLess(max(picture(s % ", emission=0")[1]), 5)
        plain, grid = picture(s % "")[1], picture(s % ", grid=0.25")[1]
        self.assertGreater(max(plain), 120)
        self.assertLess(mean(grid), mean(plain))

    def test_whole_rows(self):
        # As many rows up a wall of 1 m as of 1.04 m: none is cut.
        for h in (1, 1.04):
            w, p = picture(f'a = box(4,0.1,{h},z0=0) | mat("x", shader="floortiles", color="#ffffff", color2="#000000")\ncamera((0.15,-4,{h / 2}), (0.15,0,{h / 2}), ortho={h})\nrender(size=(40,200), spp=16, ground=false, denoise=false)\n', "--fast")
            col = [mean(p[y * w + 15:y * w + 25]) for y in range(200)]
            col = [v for v in col if abs(v - col[0]) > 3 or v > col[0]][2:-2]  # without what is beside the wall
            dark = [y for y, v in enumerate(col) if v < sorted(col)[len(col) // 2] - 4]
            self.assertEqual(sum(b - a > 3 for a, b in zip([-9] + dark, dark)), 2, (h, col))

    def test_stripes_run_the_short_way_on_what_lies_flat(self):
        for size, across in (("2,1", 0), ("1,2", 1)):
            w, p = picture(f'a = box({size},0.02) | mat("x", shader="awning", color="#000000", color2="#ffffff")\ncamera((0,0,9), (0,0.001,0), fov=5)\nrender(size=(60,60), spp=16, ground=false, denoise=false)\n', "--fast")
            along = [sum(abs(p[i] - p[i + step]) for i in range(0, 59 * 60, 7)) for step in (1, 60)]
            self.assertGreater(along[across], 4 * along[1 - across], size)

    def test_worn_paint(self):
        s = 'a = box(1,1,1,at=(0,0,0.5)) | mat("x", shader="wornpaint", color="#ffffff"%s)' + END
        new, worn = (picture(s % f", color2=\"#000000\", on=\"wood\", grime={g}")[1] for g in (0, 1))
        self.assertGreater(mean(new), mean(worn) * 1.05)
        self.assertEqual(len({tuple(picture(s % f', on="{k}"')[1]) for k in ("metal", "wood", "concrete")}), 3)

    def test_names_do_not_mix_up(self):
        # "floortiles" has the word tiles in it, which are for roofs.
        end = "\n" + END
        self.assertNotEqual(picture('a = box(1,1,1,at=(0,0,0.5)) | mat("x", shader="tiles")' + end)[1], picture('a = box(1,1,1,at=(0,0,0.5)) | mat("x", shader="floortiles")' + end)[1])
        m = model('a = box(1,1,1) | mat("x", shader="floortiles")\n')[0]["materials"][0]["pbrMetallicRoughness"]
        self.assertAlmostEqual(m["baseColorFactor"][0], 0.66, 3)

    def test_roblox(self):
        for k in KINDS:
            m = model(f'a = box(1,0.2,1) | mat("x", shader="{k}")\n', "--roblox")[0]["materials"][0]
            self.assertIn("baseColorTexture", m["pbrMetallicRoughness"], k)
            self.assertEqual("emissiveTexture" in m, k == "paper", k)

    def test_holes_of_a_picture_stay_in_roblox(self):
        raw = b"".join(b"\0" + bytes(v for x in range(8) for v in (200, 200, 200, 255 if (x + y) % 2 else 0)) for y in range(8))
        part = lambda k, b: struct.pack(">I", len(b)) + k + b + struct.pack(">I", zlib.crc32(k + b))
        (DIR / "net.png").write_bytes(b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", 8, 8, 8, 6, 0, 0, 0)) + part(b"IDAT", zlib.compress(raw)) + part(b"IEND", b""))
        m = model('a = plane(1, 1) | unwrap() | mat("net", texture="net.png")\n', "--roblox")[0]["materials"][0]
        self.assertEqual(m.get("alphaMode"), "MASK")

    def test_what_is_wrong_is_said(self):
        for bad in ('mat("x", shader="wornpaint", on="glass")', 'mat("x", shader="plaster", on="wood")', 'mat("steel") | over("x", shader="wornpaint")'):
            (DIR / "a.pipe").write_text(f"a = box(1,1,1) | {bad}\n")
            self.assertNotEqual(run("eval", "--out", "a.glb", "a.pipe", ok=False).returncode, 0, bad)
        (DIR / "a.pipe").write_text('a = box(1,1,1) | mat("x", shader="wornpaint", on="wood") | over("moss", color="#506030", where="up")\n')
        run("eval", "--out", "a.glb", "a.pipe")


if __name__ == "__main__":
    unittest.main()
