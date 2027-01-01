#!/usr/bin/env python3
"""Edges of things brighter than white have tones in between, as many as the edge of a thing that is just white; all else stays.
Run: BLEEDNER=path/to/bleedner python3 tests/render/test_bright_edges.py
HOW=--gpu takes the card. BASE=path names a build without this, to see that other pictures keep their bytes."""
import os, subprocess, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_edges import pixels

PROGRAM = os.path.realpath(os.environ.get("BLEEDNER", "bleedner"))
BASE, HOW = os.environ.get("BASE"), os.environ.get("HOW", "--cpu")
ENV = {k: v for k, v in os.environ.items() if k != "BLEEDNER"}
ROOM = tempfile.TemporaryDirectory(prefix="bleedner-bright-")
DIR = Path(ROOM.name)
W, H = 180, 120
SCENE = """back = box(8,0.1,6,at=(0,1,0)) | mat("w",color=(0.03,0.03,0.03),roughness=1)
bar = box(%s) | rot(0,7,0) | mat("b",color=(%s),emissive=(1,1,1),emission_strength=%s)
world(color=(0.02,0.02,0.02), strength=1)
camera((0,-4,0),(0,0,0),fov=34%s)
render(size=(180,120), spp=64, tonemap="none", exposure=0, ground=false, bloom=%s%s)
"""
WIDE, THIN = "1.6,0.02,0.8", "1.6,0.02,0.012"


def picture(script, program=PROGRAM):
    (DIR / "a.pipe").write_text(script)
    (DIR / "a.png").unlink(missing_ok=True)
    r = subprocess.run([program, "render", HOW, "--out", DIR / "a.png", DIR / "a.pipe"], cwd=DIR, env=ENV, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    return pixels((DIR / "a.png").read_bytes())[::3]


def scene(shape, strength, lens="", bloom=0, more="", paint="0.8,0.8,0.8"):
    return picture(SCENE % (shape, paint, strength, lens, bloom, more))


def light(v):
    v /= 255
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def fits(shape, more="", **look):
    """How far the cover of each pixel at the edge, read from its tone, is from what one that is just white shows: mean and number."""
    white, bright = scene(shape, 1, more=more, **look), scene(shape, 8, more=more, **look)
    at = [(light(a), light(b)) for a, b in zip(white, bright) if 0.08 < light(a) < 0.92]
    between = sum(0.08 < b < 0.95 for _, b in at)
    off = sum(abs(a - b) for a, b in at) / len(at)
    print(f"  {len(at)} pixels at the edge, {between} with a tone in between, {off:.3f} of white off their cover")
    return len(at), between, off


def test_slanted_edge_fits_its_cover():
    n, between, off = fits(WIDE)
    assert n > 100 and between > 0.85 * n and off < 0.06


def test_the_same_without_the_denoiser():
    n, between, off = fits(WIDE, ", denoise=false")
    assert n > 100 and between > 0.85 * n and off < 0.06


def test_lamp_as_black_as_the_wall():
    # Nothing but the light tells them apart.
    n, between, off = fits(WIDE, paint="0.03,0.03,0.03")
    assert n > 100 and between > 0.85 * n and off < 0.06


def test_thin_line():
    n, between, off = fits(THIN)
    assert n > 60 and between > 0.8 * n and off < 0.12


def test_glow_is_that_of_the_full_light():
    # Away from the bar the bloom of one four times as bright is four times as much, edges and all.
    dark, a, b = (scene(WIDE, s, bloom=0.5) for s in (1, 4, 13))
    far = [(light(x), light(y), light(z)) for i, (x, y, z) in enumerate(zip(dark, a, b)) if i // W < 24]
    one, two = sum(y - x for x, y, _ in far), sum(z - x for x, _, z in far)
    print(f"  glow {two / one:.2f} times as much")
    assert 3.6 < two / one < 4.4


def test_any_number_of_threads():
    assert len({bytes(scene(WIDE, 8, more=f", threads={n}")) for n in (1, 3, 16)}) == 1


def test_rain_without_a_drop_is_not_black():
    plain = SCENE % (WIDE, "0.2,0.2,0.2", 0.7, "", 0, "")
    dry, wet = picture(plain), picture(plain + "rain(0.001, fog=0)\n")
    assert sum(wet) > 0.5 * sum(dry), f"{sum(wet)} beside {sum(dry)}"


def test_others_keep_their_bytes():
    if not BASE:
        return print("  left out: BASE is not set")
    plain = SCENE % (WIDE, "0.2,0.2,0.2", 0.7, "", 0, "")
    assert picture(plain) == picture(plain, os.path.realpath(BASE))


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
