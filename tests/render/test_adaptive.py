#!/usr/bin/env python3
"""--adaptive: off by default, the same bytes for any number of threads, less noise for its samples, no other brightness.
Run: BLEEDNER=path/to/bleedner python3 tests/render/test_adaptive.py"""
import math, os, re, subprocess, sys, tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from test_better import pixels

BLEEDNER = os.path.realpath(os.environ.get("BLEEDNER", "bleedner"))
ENV = {k: v for k, v in os.environ.items() if not k.startswith("BLEEDNER")}
ROOM = tempfile.TemporaryDirectory(prefix="bleedner-adaptive-")
DIR = Path(ROOM.name)
# Most of the picture is an even wall in the sun; a fence and its shadow are small and hard to get right.
SCENE = """
floor = box(12,12,0.1, z0=-0.1) | mat(color=(0.7,0.7,0.7))
posts = box(0.08,0.08,1, at=[(x*0.3-1.5,0,0.5) for x in range(11)]) | mat("white_paint")
rails = box(3.2,0.05,0.08, at=[(0,0,0.3),(0,0,0.8)]) | mat("white_paint")
light("area", at=(-2,-2,2.5), look=(0,0,0.3), size=1.5, power=150)
ball = sphere(0.3, at=(0.6,-0.8,0.3)) | mat("chrome")
camera((3,-5,2.5), (0,0,0.4), fov=75)
render(size=(160,100), ground=false, exposure=0%s)
"""


def bleedner(more="", *args):
    pipe, png = DIR / "a.pipe", DIR / "a.png"
    pipe.write_text(SCENE % more)
    png.unlink(missing_ok=True)
    r = subprocess.run([BLEEDNER, "render", *args, "--out", png, pipe], cwd=DIR, env=ENV, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    return png.read_bytes()


def test_off_by_default():
    for more in ("", ", denoise=false"):
        plain = bleedner(more)
        assert plain == bleedner(more + ", adaptive=false")
        assert plain != bleedner(more, "--adaptive")
        assert bleedner(more, "--adaptive") == bleedner(more + ", adaptive=true")


def test_any_number_of_threads():
    for more in (", spp=24", ", spp=32, denoise=false", ", spp=16, transparent=true", ", spp=16, denoise=false, better=true"):
        a = bleedner(more + ", threads=1", "--adaptive")
        for n in (2, 5, 16):
            assert a == bleedner(f"{more}, threads={n}", "--adaptive"), f"{n} threads give another picture{more}"


def test_small_pictures_and_few_samples():
    for size in ("(1,1)", "(1,40)", "(40,1)", "(3,3)"):
        for more in (", spp=1", ", spp=5", ", spp=9, denoise=false", ", spp=64, denoise=false"):
            pipe = DIR / "s.pipe"
            pipe.write_text(SCENE.replace("(120,80)", size) % more)
            r = subprocess.run([BLEEDNER, "render", "--adaptive", "--out", DIR / "s.png", pipe], cwd=DIR, env=ENV, capture_output=True, text=True, timeout=120)
            assert r.returncode == 0, size + more + r.stdout + r.stderr


def test_cleaner_and_as_bright():
    global SCENE
    house = (Path(__file__).resolve().parents[2] / "examples/roblox/house.pipe").read_text()
    small, SCENE = SCENE, re.sub(r"(?m)^render\(.*$", 'render(size=(360,252), tonemap="none", exposure=0%s)', house.replace("%", "%%"))
    try:
        best = pixels(bleedner(", spp=1500, denoise=false, seed=77"))
        for more, least in ((", spp=48", 0.9), (", spp=64, denoise=false", 1.03)):
            off, bright = [], []
            for args in ((), ("--adaptive",)):
                p = [pixels(bleedner(f"{more}, seed={s}", *args)) for s in (1, 2)]
                off.append(math.sqrt(sum((a - b) ** 2 for q in p for a, b in zip(q, best)) / (len(p) * len(best))))
                bright.append(sum(map(sum, p)) / (len(p) * len(best)))
            print(f"  {more[2:]}: off by {off[0]:.2f} -> {off[1]:.2f} of 255, mean {bright[0]:.2f} -> {bright[1]:.2f}")
            assert off[1] < off[0] * least, "not cleaner"
            assert abs(bright[1] - bright[0]) < 0.1, "another brightness"
    finally:
        SCENE = small


# The example studio_product, whose lamps make much noise on brushed metal.
STUDIO = """
smooth(35)
_prof = [(-6, -0.05), (2.0, -0.05)] + [(2.0 + 2.5 * sin(radians(a)), 2.45 - 2.5 * cos(radians(a))) for a in range(5, 90, 5)] + [(4.5, 2.45), (4.5, 6), (4.55, 6), (4.55, 2.45)] + [(2.0 + 2.55 * sin(radians(a)), 2.45 - 2.55 * cos(radians(a))) for a in range(85, 0, -5)] + [(2.0, -0.1), (-6, -0.1)]
backdrop = extrude2d(_prof, -20, 20) | rot(90, 0, 90) | move(0, 0, 0.05) | mat(color=(0.916, 0.921, 0.931), roughness=0.7)
_body = cyl(0.9, 0.7, segs=96, z0=0) | cut(radial(box(0.3, 0.14, 0.5, at=(0.92, 0, 0), z0=0.3), 18))
knob = _body | bevel(top_rim, 0.04, segs=2) | mat("aluminum", color=(0.936, 0.941, 0.955), roughness=0.28)
grip = torus(0.86, 0.07) | move(0, 0, 0.16) | mat("rubber")
cap = cyl(0.62, 0.12, segs=96, z0=0.7) | bevel(top_rim, 0.05, segs=3) | mat("chrome")
dot = sphere(0.06, at=(0.42, 0, 0.83)) | mat(color=(1, 0.626, 0.248), emissive=(1, 0.626, 0.248), emission=6)
shaft = cyl(0.12, 0.25, segs=32, z0=-0.25) | mat("steel")
light("area", at=(-2.4, -2.6, 3.2), look=(0, 0, 0.4), size=2.2, power=110, color=(1, 0.987, 0.964))
light("area", at=(3.0, -2.0, 1.2), look=(0, 0, 0.4), size=2.5, power=30, color=(0.931, 0.955, 1))
light("area", at=(0.5, 3.2, 2.6), look=(0, 0, 0.5), size=1.2, power=70)
world(color=(0.248, 0.248, 0.272))
camera((2.6, -3.6, 2.3), (0, 0, 0.35), fov=30)
render(size=(200,150), bounces=8, ground=false%s)
"""


def test_light_is_not_lost():
    """If a pixel's own first samples had a say in how many it gets, those that missed the light would stay dark."""
    global SCENE
    small, SCENE = SCENE, STUDIO
    try:
        for more in (", spp=24", ", spp=24, denoise=false"):
            mean = []
            for args in ((), ("--adaptive",)):
                p = [pixels(bleedner(f"{more}, seed={s}", *args)) for s in range(1, 7)]
                mean.append(sum(map(sum, p)) / len(p) / len(p[0]))
            print(f"  {more[2:]}: mean {mean[0]:.3f} -> {mean[1]:.3f} of 255")
            assert abs(mean[1] - mean[0]) < 0.25, "another brightness"
    finally:
        SCENE = small


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"):
            f()
            print("ok", name)
