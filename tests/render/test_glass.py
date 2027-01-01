#!/usr/bin/env python3
"""Light through clear glass, against what can be calculated and against what paths find that nothing helps.
Run: BLEEDNER=path/to/bleedner python3 tests/render/test_glass.py"""
import math, os, struct, subprocess, sys, tempfile, zlib
from pathlib import Path

PROGRAM = os.path.realpath(os.environ.get("BLEEDNER", "bleedner"))
ENV = {k: v for k, v in os.environ.items() if not k.startswith("BLEEDNER")}
ROOM = tempfile.TemporaryDirectory(prefix="bleedner-glass-")
DIR = Path(ROOM.name)
WAYS = ((), ("--better",))
DARK = "world(color=(0,0,0), strength=0)\n"
# The same even sky twice: a picture, of which places are picked, and a plain one, which only paths find.
PICTURE = 'world(hdri="even.hdr")\n'
PLAIN = "world(top=(1,1,1), horizon=(1,1,1), bottom=(1,1,1), strength=0.5)\n"
CLEAR = 'mat("glass", color=(1,1,1))'
# A dull plate, so dark that hardly any light goes back up, on black ground, so that none comes from below.
PLATE = "p = box(1,1,0.01,z0=-0.01) | mat(color=(0.3,0.3,0.3), roughness=1)\nf = box(60,60,0.01,z0=-0.03) | mat(color=(0,0,0), roughness=1)\ncamera((0.3,0,0.2),(0,0,0),fov=2)\n"


def pixels(png):
    at, data = 8, b""
    while at < len(png):
        n, kind = struct.unpack(">I4s", png[at:at + 8])
        if kind == b"IHDR":
            w, h, bits, colours = struct.unpack(">IIBB", png[at + 8:at + 18])
            assert (bits, colours) == (8, 2)
        if kind == b"IDAT":
            data += png[at + 8:at + 8 + n]
        at += n + 12
    raw, out, row = zlib.decompress(data), [], [0] * (w * 3)
    for y in range(h):
        k, line, new = raw[y * (w * 3 + 1)], raw[y * (w * 3 + 1) + 1:(y + 1) * (w * 3 + 1)], []
        for i, v in enumerate(line):
            a, b, c = new[i - 3] if i > 2 else 0, row[i], row[i - 3] if i > 2 else 0
            p = a + b - c
            near = min((abs(p - a), 0, a), (abs(p - b), 1, b), (abs(p - c), 2, c))[2]
            new.append((v + (0, a, b, (a + b) // 2, near)[k]) & 255)
        out += new
        row = new
    return out


def linear(v):
    v /= 255
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def shot(script, bounces=1, spp=1024, size=(24, 24), seed=0):
    """A small picture in linear light, 0 to 1."""
    how, script = script
    d = Path(tempfile.mkdtemp(dir=DIR))
    (d / "even.hdr").write_bytes(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y 16 +X 32\n" + bytes((128, 128, 128, 128)) * 512)
    (d / "a.pipe").write_text(script + f'render(size={size}, spp={spp}, bounces={bounces}, seed={seed}, ground=false, tonemap="none", exposure=0, denoise=false, clamp=0, bloom=0)\n')
    r = subprocess.run([PROGRAM, "render", *how, "--out", d / "a.png", d / "a.pipe"], cwd=d, env=ENV, capture_output=True, text=True, timeout=200)
    assert r.returncode == 0, r.stdout + r.stderr
    return [linear(x) for x in pixels((d / "a.png").read_bytes())]


def light(*how, **more):
    """The mean light in it, in red, green and blue."""
    v = shot(*how, **more)
    return [sum(v[k::3]) * 3 / len(v) for k in range(3)]


def lets_past(cos, ior=1.5):
    """What a surface of glass does not mirror (Fresnel)."""
    inside = math.sqrt(1 - (1 - cos * cos) / ior ** 2)
    a, b = (cos - ior * inside) / (cos + ior * inside), (ior * cos - inside) / (ior * cos + inside)
    return 1 - (a * a + b * b) / 2


def of_the_sky(panes):
    """How much of an even sky comes through panes on a level plate, with all that is thrown back between their surfaces."""
    n, sum_ = 5000, 0
    for i in range(n):
        f = 1 - lets_past((i + 0.5) / n)
        sum_ += (1 - f) / (1 + (2 * panes - 1) * f) * 2 * (i + 0.5) / n
    return sum_ / n


def pane(z, mat=CLEAR):
    return f"g{round(z * 100)} = box(60,60,0.01,z0={z}) | {mat}\n"


def sun(angle):
    a = math.radians(angle)
    return DARK + f'light("sun", dir=({-math.sin(a):.6f},0,{-math.cos(a):.6f}), power=1)\n'


def test_against_what_is_calculated():
    ball = DARK + "b = sphere(0.1,segs=64,rings=32,at=(0,0,0.6)) | mat(color=(0,0,0), emissive=(1,1,1), emission=12)\n"
    shade = f"s = sphere(0.25,segs=96,rings=48,at=(0,0,0.6)) | cut(sphere(0.245,segs=96,rings=48,at=(0,0,0.6))) | {CLEAR}\n"
    red = pane(0.5, 'mat("glass", color=(1,0,0))')
    for how in WAYS:
        for name, lamp, glass, right in (
                ("a sky picture through a pane", PICTURE, pane(0.5), [of_the_sky(1)] * 3),
                ("through two panes", PICTURE, pane(0.5) + pane(0.8), [of_the_sky(2)] * 3),
                ("through a red pane", PICTURE, red, [of_the_sky(1), 0, 0]),
                ("the sun at 30 degrees through a pane", sun(30), pane(0.5), [lets_past(math.cos(math.radians(30))) ** 2] * 3),
                ("the sun at 60 degrees through a pane", sun(60), pane(0.5), [lets_past(0.5) ** 2] * 3),
                ("a glowing ball in a glass shade", ball, shade, [lets_past(1) ** 2] * 3)):
            free, got = light((how, lamp + PLATE), 16), light((how, lamp + PLATE + glass), 16)
            got = [g / f for g, f in zip(got, free)]
            print(f"  {' '.join(how) or 'usual':8} {name}: {got[0]:.3f} of the light, right is {right[0]:.3f}")
            assert all(abs(g - r) < 0.02 for g, r in zip(got, right)), (got, right)


def test_against_paths_alone():
    walls = 'w = box(4,4,3,z0=0) | cut(box(3.8,3.8,2.8,z0=0.1)) | cut(box(0.6,1.6,1.4,at=(-2,0,1.6))) | mat(color=(0.8,0.8,0.8), roughness=1)\ncamera((1.6,-1.6,1.7),(-0.6,0.8,0.8),fov=75)\n'
    window = lambda mat, x=-1.95: f"g{round(-x * 100)} = box(0.01,1.8,1.6,at=({x},0,1.6)) | {mat}\n"
    basin = 'b = box(2,2,0.6,z0=0) | cut(box(1.8,1.8,0.6,z0=0.1)) | mat(color=(0.8,0.8,0.8), roughness=1)\nw = box(1.8,1.8,0.4,z0=0.1) | mat("water", color=(0.8,0.95,1))\ncamera((0.9,-1.6,2.2),(0,0,0.2),fov=40)\n'
    for how in WAYS:
        for name, scene, near in (
                ("an open window", walls, 0.03),
                ("a glazed window", walls + window(CLEAR), 0.04),
                ("a window with two panes", walls + window(CLEAR) + window(CLEAR, -1.85), 0.05),
                ("a green window", walls + window('mat("glass", color=(0.4,1,0.5))'), 0.05),
                ("a window with a sheet that lets half by", walls + window("mat(color=(0.5,0.5,0.5), roughness=1, alpha=0.5)"), 0.04),
                ("water in a basin", basin, 0.05)):
            picked, alone = (light((how, sky + scene), 12, 2048, (32, 24)) for sky in (PICTURE, PLAIN))
            free = [light((how, sky + PLATE)) for sky in (PICTURE, PLAIN)]
            got = [p / a * free[1][k] / free[0][k] for k, (p, a) in enumerate(zip(picked, alone))]
            print(f"  {' '.join(how) or 'usual':8} {name}: {got[0]:.3f} {got[1]:.3f} {got[2]:.3f} of what paths alone find")
            assert all(abs(g - 1) < near for g in got), got


def test_what_polished_things_mirror_of_a_window():
    # What is right on the mean can still be bright grain: the same as under a plain sky, where only paths find the light.
    room = f"""w = box(4,4,3,z0=0) | cut(box(3.8,3.8,2.8,z0=0.1)) | cut(box(0.6,1.6,1.4,at=(-2,0,1.6))) | mat(color=(0.8,0.8,0.8), roughness=1)
g = box(0.01,1.8,1.6,at=(-1.95,0,1.6)) | {CLEAR}
f = box(3.6,3.6,0.02,z0=0.11) | mat(color=(0.9,0.9,0.9), metallic=1, roughness=0.12)
camera((1.7,0,1.4),(-0.2,0,0.1),fov=50)
"""
    for how in WAYS:
        grain = []
        for sky in (PICTURE, PLAIN):
            a, b = (shot((how, sky + room), 12, 256, (48, 32), seed) for seed in (1, 2))
            grain.append(math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)) / 2 / len(a)) / (sum(a) / len(a)))
        print(f"  {' '.join(how) or 'usual':8} grain {grain[0]:.3f} of the mean light, by paths alone {grain[1]:.3f}")
        assert grain[0] < 1.3 * grain[1], "a mirrored window is grain"


def test_frosted_glass():
    """Rough glass spreads the light of the sun and of lamps. What comes through is as much as paths alone find; that is known from
    an even sky, which is the same from all sides, and from a large lamp, which paths find."""
    rough = lambda r: f'mat("glass", color=(1,1,1), roughness={r})'
    lamp = DARK + 'light("area", at=(0,0,1.5), look=(0,0,0), size=0.3, power=20)\n'
    for how in WAYS:
        for name, sky, pane_, right, near in (
                ("an even sky through frosted glass", PICTURE, pane(0.5, rough(0.35)), 0.785, 0.03),
                ("the sun through frosted glass", sun(0), pane(0.5, rough(0.35)), 0.95, 0.05),
                ("the sun through slightly frosted glass", sun(0), pane(0.5, rough(0.1)), 0.92, 0.04),
                ("a lamp through frosted glass", lamp, pane(0.7, rough(0.35)), 0.905, 0.04)):
            got = light((how, sky + PLATE + pane_), 16)[0] / light((how, sky + PLATE), 16)[0]
            print(f"  {' '.join(how) or 'usual':8} {name}: {got:.3f} of the light, right is {right:.3f}")
            assert abs(got - right) < near, (got, right)
        # Under the middle of a hole in a dark sheet: clear glass leaves the edge of the sun's spot sharp, frosted glass does not.
        hole = "k = box(8,8,0.01,at=(0,0,0.6)) | cut(box(0.3,0.3,1,at=(0,0,0.6))) | mat(color=(0,0,0), roughness=1)\n"
        inside, outside = [], []
        for r in (0, 0.35):
            scene = sun(0) + hole + f"g = box(0.4,0.4,0.01,at=(0,0,0.58)) | {rough(r)}\n"
            plate = "p = box(4,4,0.01,z0=-0.01) | mat(color=(0.9,0.9,0.9), roughness=1)\n"
            view = lambda x: f"camera(({x},0,0.5),({x},0,0),fov=2)\n"
            inside.append(light((how, scene + plate + view(0)), 16)[0])
            outside.append(light((how, scene + plate + view(0.3)), 16)[0])
        print(f"  {' '.join(how) or 'usual':8} beside the spot: {outside[0]:.4f} by clear glass, {outside[1]:.4f} by frosted; in it {inside[0]:.3f}, {inside[1]:.3f}")
        assert outside[1] > 0.003 and outside[1] > 5 * outside[0] and inside[1] < 0.9 * inside[0]


def test_soft():
    """render(soft=): wide shadows, as much light, and nothing else without it."""
    post = "k = box(0.4,8,0.02,at=(-0.2,0,1)) | mat(color=(0,0,0), roughness=1)\n"
    plate = "p = box(8,8,0.01,z0=-0.01) | mat(color=(0.5,0.5,0.5), roughness=1)\n"
    view = lambda x: f"camera(({x},0,0.5),({x},0,0),fov=2)\n"
    for name, lamp in (("sun", DARK.replace("strength=0", "strength=0, sun=(0,0,1), sun_strength=1")), ("point", DARK + 'light("point", at=(0,0,3), power=100)\n'),
                       ("area", DARK + 'light("area", at=(0,0,3), look=(0,0,0), size=0.1, power=30)\n')):
        got = {}
        for soft in (0, 0.5):
            extra = f"render(soft={soft})\n"
            got[soft] = [light(((), lamp + plate + post + view(x) + extra), 1)[0] for x in (0.1, 2.5)] + [light(((), lamp + plate + view(0) + extra), 1)[0]]
        print(f"  {name}: near the shadow {got[0][0]:.3f}, soft {got[0.5][0]:.3f}; in the open {got[0][2]:.3f}, soft {got[0.5][2]:.3f}")
        assert got[0.5][0] < 0.9 * got[0][0], "the shadow is as sharp as before"
        assert abs(got[0.5][2] / got[0][2] - 1) < 0.08, "another amount of light"  # straight under it a large lamp is further off
        assert shot(((), lamp + plate + post), 1, 16) == shot(((), lamp + plate + post + "render(soft=0)\n"), 1, 16)
    for args, ok in ((("--soft",), True), (("--soft", "0.3"), True), (("--soft", "2"), False)):
        d = Path(tempfile.mkdtemp(dir=DIR))
        (d / "a.pipe").write_text("b = box(1)\nrender(size=(32,32),spp=2)\n")
        r = subprocess.run([PROGRAM, "render", *args, "--out", d / "a.png", d / "a.pipe"], env=ENV, capture_output=True, text=True, timeout=60)
        assert (r.returncode == 0) == ok, (args, r.stderr)


def test_porcelain():
    """What light does under a surface: seen at a slant as bright as from above or more, no colour lost, no end where pixels get coarse."""
    sheet = 'b = box(1.2,1.2,0.03,z0=-0.03) | mat("ceramic", color=(0.9,0.9,0.9), clearcoat=0, roughness=1, wear=0, dirt=0, rough_var=0, subsurface=%d, sss_radius=%s)\n'
    day = DARK.replace("strength=0", "strength=0, sun=(0,0,1), sun_strength=2, sun_color=(1,1,1)")
    for name, at in (("from above", (0, -0.001, 0.3)), ("at a slant", (0.2, -0.22, 0.12))):
        dull, grey, warm = (light(((), day + sheet % k + f"camera({at},(0,0,0),fov=3)\n"), 12, 256) for k in ((0, 0.0013), (1, 0.0013), (1, "(0.002,0.0013,0.0009)")))
        print(f"  {name}: dull {dull[0]:.3f}, scattered {grey[0]:.3f}, with a radius for each colour {warm[0]:.3f} {warm[1]:.3f} {warm[2]:.3f}")
        assert 0.88 < grey[0] / dull[0] < 1.12
        assert all(abs(w / g - 1) < 0.04 for w, g in zip(warm, grey))


if __name__ == "__main__":
    bad = 0
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            try:
                test()
                print("ok  ", name)
            except AssertionError as e:
                bad += 1
                print("FAIL", name, str(e)[:600])
    sys.exit(bad > 0)
