#!/usr/bin/env python3
"""`--gpu` on a Mac with a chip of Apple's: the pictures against the CPU's, and that nothing bad comes of what can go wrong.

    BLEEDNER=path/to/bleedner python3 tests/gpu/test_metal.py [-v] [Metal.test_...]

bleedner-gpu.kernels has to be beside the program. Needs no packages. About a minute. Elsewhere all of it is skipped."""
import math, os, platform, re, struct, subprocess, sys, tempfile, time, unittest, zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PROGRAM = os.path.abspath(os.environ.get("BLEEDNER", "bleedner"))
KERNELS = Path(PROGRAM).resolve().parent / "bleedner-gpu.kernels"
LAMP = 'light("area", at=(2,-2,3), look=(0,0,0), size=1, power=200)\ncamera((2,-3,1.8), (0.1,0,0.3), fov=34)\n'
BOX = 'a = box(1,1,1,at=(0,0,0.5)) | mat("oak")\n' + LAMP
SCENES = {
    "materials": 'a = box(0.5,0.5,0.5,at=(-0.5,0,0.25)) | mat("brick")\nb = sphere(0.3,at=(0.3,0,0.3)) | mat("glass")\n'
                 'c = cyl(0.2,0.6,at=(0.8,0.4,0.3)) | mat("steel")\n' + LAMP,
    "blur": 'a = box(0.4,0.4,0.4,at=(-0.5+t,0,0.3)) | mat("red_plastic")\n' + LAMP + "render(fps=10, shutter=0.5)\n",
    "clear": 'a = sphere(0.5,at=(0,0,0.5)) | mat("glass")\nb = box(0.3,0.3,0.3,at=(0.7,0,0.2)) | mat("oak")\n' + LAMP + "render(transparent=true)\n",
    "sky": BOX + "world(physical=1, sun=(-0.7,0.4,0.5))\n",
    "bloom": 'a = sphere(0.3,at=(0,0,0.5)) | mat(emissive=(1,0.8,0.5), emission=20)\n' + LAMP + "render(bloom=0.4, lens=0.2)\n",
    "better": BOX + "render(better=true)\n",
    "fur": BOX.replace('mat("oak")', 'mat("coat") | fur(length=0.1)'),
    # Small things on a plain of kilometres, where the card is too coarse by itself.
    "wide": (HERE / "scenes/wide.pipe").read_text(),
}


def run(*args, env=None, limit=100, ok=True):
    e = {k: v for k, v in os.environ.items() if not k.startswith("BLEEDNER_GPU")}
    r = subprocess.run([PROGRAM, *map(str, args)], capture_output=True, text=True, timeout=limit, env={**e, **(env or {})})
    if ok and r.returncode:
        raise AssertionError(r.stderr)
    return r


def pixels(path):
    """Width, height, channels and the bytes of a PNG of 8 bits."""
    data, at, body = Path(path).read_bytes(), 8, b""
    while at < len(data):
        n, kind = struct.unpack_from(">I4s", data, at)
        if kind == b"IHDR":
            w, h, _, colour = struct.unpack_from(">IIBB", data, at + 8)
        if kind == b"IDAT":
            body += data[at + 8:at + 8 + n]
        at += n + 12
    k = {0: 1, 2: 3, 4: 2, 6: 4}[colour]
    raw, out, above = zlib.decompress(body), bytearray(), bytes(w * k)
    for y in range(h):
        how, line = raw[y * (w * k + 1)], bytearray(raw[y * (w * k + 1) + 1:(y + 1) * (w * k + 1)])
        for i in range(w * k) if how else ():
            a, b, c = line[i - k] if i >= k else 0, above[i], above[i - k] if i >= k else 0
            p = a + b - c
            line[i] = (line[i] + (a if how == 1 else b if how == 2 else a + b >> 1 if how == 3 else
                                  min((abs(p - a), 0, a), (abs(p - b), 1, b), (abs(p - c), 2, c))[2])) & 255
        above = bytes(line)
        out += above
    return w, h, k, bytes(out)


def apart(a, b):
    """Noise in decibels, and how much brighter b is."""
    (w, h, k, x), (w2, h2, k2, y) = pixels(a), pixels(b)
    assert (w, h, k) == (w2, h2, k2), "pictures of other sizes"
    off = sum((p - q) ** 2 for p, q in zip(x, y)) / len(x)
    return 10 * math.log10(65025 / max(off, 1e-6)), sum(y) / max(sum(x), 1)


def mac():
    return sys.platform == "darwin" and platform.machine() == "arm64"


@unittest.skipUnless(mac(), "for a Mac with a chip of Apple's")
class Metal(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)

    def script(self, text, name="s"):
        p = self.dir / f"{name}.pipe"
        p.write_text(text)
        return p

    def render(self, script, name, *args, **more):
        out = self.dir / f"{name}.png"
        return out, run("render", *args, "--out", out, script, **more)

    def other(self, *flags, source=None):
        """A file of kernels made in another way."""
        out = self.dir / "other.kernels"
        subprocess.run([sys.executable, ROOT / "gpu/build.py", "--arch", "apple", "-o", out, *flags], check=True, capture_output=True)
        return out

    def test_the_card_is_in_the_list(self):
        self.assertRegex(run("devices").stdout, r"^0 +Apple .*\(up to \d+ GB .*used by --gpu\n$")

    def test_nothing_of_apples_is_linked(self):
        said = subprocess.run(["otool", "-L", PROGRAM], capture_output=True, text=True).stdout
        self.assertNotRegex(said, "Metal|Foundation|CoreGraphics|libobjc")

    def test_pictures_are_those_of_the_cpu(self):
        for name, text in SCENES.items():
            with self.subTest(name):
                s = self.script(text, name)
                how = ["--size", "192x128", "--spp", "256"]
                card, r = self.render(s, name + "_card", "--gpu", *how)
                self.assertIn("backend=gpu", r.stdout + r.stderr)
                cpu, _ = self.render(s, name + "_cpu", "--cpu", *how)
                db, bright = apart(cpu, card)
                self.assertGreater(db, 36)
                self.assertLess(abs(bright - 1), 0.02)

    def test_the_same_scene_gives_the_same_bytes(self):
        s = self.script(SCENES["materials"])
        a, _ = self.render(s, "a", "--gpu", "--size", "400x300", "--spp", "32")
        b, _ = self.render(s, "b", "--gpu", "--size", "400x300", "--spp", "32", env={"BLEEDNER_GPU_SLICE": "10"})
        self.assertEqual(a.read_bytes(), b.read_bytes(), "how launches are cut changes the picture")

    def test_no_launch_is_long(self):
        s = self.script(SCENES["materials"])
        # 1000 ms are asked for, and not given.
        for size, spp in (("1920x1080", "16"), ("3840x2160", "2")):
            _, r = self.render(s, "a", "--gpu", "--size", size, "--spp", spp, env={"BLEEDNER_GPU_TIMES": "1", "BLEEDNER_GPU_SLICE": "1000"})
            longest = [float(x) for x in re.findall(r"the longest ([\d.]+) ms", r.stderr)]
            self.assertTrue(longest)
            self.assertLess(max(longest), 100, r.stderr)

    def test_an_empty_scene(self):
        _, r = self.render(self.script('light("point", at=(0,0,2), power=10)\ncamera((2,-3,1.8), (0,0,0))\n'), "a", "--gpu", "--size", "64x48", "--spp", "2", ok=False)
        self.assertIn(r.returncode, (0, 1), r.stderr)

    def test_what_the_card_cannot_do_is_for_the_cpu(self):
        for name, text, args in (("rain", BOX + "rain(1)\n", []), ("drawing", BOX, ["--fast"])):
            with self.subTest(name):
                s = self.script(text, name)
                how = [*args, "--size", "96x64", "--spp", "2"]
                card, r = self.render(s, name + "_card", "--gpu", *how)
                self.assertEqual(len(re.findall(r"^note: rendering on the CPU, because .*on a Mac$", r.stderr, re.M)), 1, r.stderr)
                cpu, _ = self.render(s, name + "_cpu", "--cpu", *how)
                self.assertEqual(card.read_bytes(), cpu.read_bytes())

    def test_bad_kernels_are_an_error_and_no_crash(self):
        good = KERNELS.read_bytes()
        cut, odd, none = self.dir / "cut", self.dir / "odd", self.dir / "none"
        cut.write_bytes(good[:len(good) // 2])
        flip = bytearray(good)
        # In the packed text of the first set, which every plain scene needs.
        flip[struct.unpack_from("<I", good, 32 + 20)[0] + 100] ^= 1
        odd.write_bytes(flip)
        s = self.script(BOX)
        cases = [(none, "are missing"), (cut, "is broken"), (odd, "is broken"),
                 (self.other("--quick", "--flags= -DRng=1"), "macOS does not take the kernels")]
        for file, what in cases:
            with self.subTest(what):
                env = {"BLEEDNER_GPU_KERNELS": str(file)}
                _, r = self.render(s, "a", "--gpu", "--size", "64x48", "--spp", "2", env=env, ok=False)
                self.assertEqual(r.returncode, 1, r.stderr)
                self.assertIn(what, r.stderr)
                # Without having been asked for, the card is given up and the picture is made.
                out, r = self.render(s, "b", "--size", "64x48", "--spp", "2", env={**env, "BLEEDNER_GPU": "1"})
                self.assertIn("note: rendering on the CPU", r.stderr)
                cpu, _ = self.render(s, "c", "--cpu", "--size", "64x48", "--spp", "2")
                self.assertEqual(out.read_bytes(), cpu.read_bytes())

    def test_waits_have_an_end(self):
        t = time.monotonic()
        _, r = self.render(self.script(BOX), "a", "--gpu", "--size", "640x480", "--spp", "4", env={"BLEEDNER_GPU_PATIENCE": "0.000001"}, ok=False, limit=30)
        self.assertEqual(r.returncode, 1)
        self.assertRegex(r.stderr, "has not answered|has not compiled")
        self.assertLess(time.monotonic() - t, 10)

    def test_a_system_without_a_card(self):
        # The sandbox keeps the program from the graphics, as if there were none.
        s = self.script(BOX)
        for args in (["devices"], ["render", "--gpu", "--size", "64x48", "--out", self.dir / "a.png", s]):
            r = subprocess.run(["sandbox-exec", "-p", "(version 1)(allow default)(deny iokit-open)", PROGRAM, *map(str, args)], capture_output=True, text=True, timeout=60)
            self.assertIn(r.returncode, (0, 1), r.stderr)
            self.assertIn("Apple", r.stdout + r.stderr)

    def test_a_film(self):
        s = self.script(SCENES["blur"])
        for how in ("--gpu", "--cpu"):
            run("render", how, "--frames", "3", "--size", "96x64", "--spp", "64", "--out", self.dir / f"f{how}.png", s)
        made = sorted(self.dir.glob("f--gpu*.png"))
        self.assertEqual(len(made), 3)
        for p in made:
            self.assertGreater(apart(str(p).replace("--gpu", "--cpu"), p)[0], 30)


if __name__ == "__main__":
    unittest.main()
