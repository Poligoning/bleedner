#!/usr/bin/env python3
"""--fast --gpu against --fast on the CPU: the card has to draw the same picture.

    BLEEDNER=path/to/bleedner python3 tests/gpu/test_draw.py [options] [SCENE ...]

30 scenes at 640x480 and, with --films, every frame of two films. A picture passes with at least 50 dB, at most 0.05 % of its
pixels off by more than 16 of 255, and no square of 8 pixels off by more than 10 on average; a frame of a film with 45 dB
and the same share of pixels. Without samples there is no noise, so the limits are far tighter than those of check.py.
What they are to find has been there: stripes where glass stands on the ground (0.15 % and 11.7), pictures without UVs
looked up in another way (4.4 % and 30), and a row of a picture from the other side of its tile (0.37 % and 66).

Without a card, or without kernels for drawing on it, the program says so and the test fails: it is for machines with one.
Pictures of what fails are in WORK/draw: CPU, card, the difference eight times over. It takes the scenes, the wrappers and
the other options from check.py. Needs numpy. Linux."""
import re, shlex, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import check

DB, FAR, SHARE, AREA, FILM = 50.0, 16, 0.05, 10.0, 45.0
SCENES = {
    "examples": "studio_product v8_engine sneaker interior_table alpine_valley tree material_spheres pond physical_sky_sunset shader_showcase "
                "night_skyline emissive_lights table_lamp rounded_edges breakfast_photo bicycle",
    "upstream": "image flag lamp room sky photo cut blur glass water house",
    "draw": "big level clearlevel panes",
}
MORE = {
    # Each point of each pixel is a thing of its own here, more than the card's list of them holds.
    "panes": """a = box(6,0.2,5,at=(0,0,2.5)) | mat("windows", scale=0.5)
b = sphere(0.5,at=(0,-1.5,1)) | mat("glass")
light("sun", dir=(-0.5,0.4,-1), power=2)
camera((0.5,-4,2.2), (0,0,2), fov=50)
""",
    "moving": """floor = box(6,6,0.1,at=(0,0,-0.05)) | mat("clay")
pole = box(0.2,0.2,3,at=(-2.5,2.5,1.5)) | mat("clay")
a = box(0.8,0.8,0.8,at=(-1,t,0.4)) | mat("red_plastic")
b = box(0.6,0.6,1.2,at=(1,0,0.6)) | mat("glass" if int(t*8) % 2 == 1 else "clay")
light("point", at=(0,-1.5,2.2), power=150 if t < 0.5 else 80, radius=0.05)
light("point", at=(2*t,-1.5,2.6), power=60, radius=0.05)
light("sun", dir=(-0.5,0.4,-1), power=2)
camera((3,-5,3.5), (0,0,0.4), fov=40)
""",
    "big": """a = sphere(0.5, segs=300, rings=150, at=(0,0,0.5)) | mat("marble")
b = box(0.4,0.4,1.2,at=(1.2,0,0.6)) | rot(20,0,30) | mat("wood")
c = sphere(0.2, segs=64, at=(-0.9,-0.3,0.2)) | mat(emissive=(1,0.5,0.2), emission=5)
render(transparent=true, bloom=0.5, lens=0.5, seed=81985529216486895)
""",
    "level": """a = cyl(0.3,0.8,at=(0,0,0.4),segs=48) | cut(box(0.3,1,0.3,at=(0,0,0.8))) | mat("steel")
b = box(0.5,0.5,0.5,at=(0.7,0.2,0.25)) | rot(0,0,20) | mat("wood")
light("area", at=(2,-2,3), look=(0,0,0), size=1, power=200)
camera((2,-3,1.8), (0.3,0,0.3), fov=30, ortho=true)
""",
    "clearlevel": """pool = box(1.6,1.2,0.2,at=(-0.7,0,0.1)) | mat("water")
cup = cyl(0.25,0.5,at=(0.3,-0.9,0.25),segs=24) | mat("glass", roughness=0.2, color=(0.6,0.9,0.7))
world(physical=1, sun=(-0.7,0.4,0.5))
camera((0,-4.2,1.6), (0,0,0), fov=36, ortho=true)
""",
}
# In the last one the camera stays, and a part, a lamp and what is glass change.
FILMS = {
    "studio_product": "camera((4.44*sin(0.6+t), -4.44*cos(0.6+t), 2.3), (0, 0, 0.35), fov=30)",
    "interior_table": "camera((1.25+0.3*t, -1.55, 1.05), (0.05, 0.1, 0.7), fov=40, aperture=0.012)",
    "moving": "camera((3, -5, 3.5), (0, 0, 0.4), fov=40)",
}


def apart(a, b):
    """How far the card's picture b is from a: dB, the share of pixels far off, the worst square, and whether alpha is."""
    d = np.abs(a.astype(float) - b)
    h, w = (n // 8 * 8 for n in a.shape[:2])
    square = (a.astype(float) - b)[:h, :w, :3].reshape(h // 8, 8, w // 8, 8, 3).mean(axis=(1, 3))
    share = lambda x: (x > FAR).mean() * 100
    return 20 * np.log10(255 / max(np.sqrt((d[..., :3] ** 2).mean()), 1e-3)), share(d[..., :3].max(axis=2)), np.abs(square).max(), share(d[..., 3])


class Draw(check.Check):
    def run(self, folder, out, script, card, *more):
        o = self.o
        via = shlex.split((o.card_via if card else o.cpu_via).replace("{dir}", str(folder)))
        how = shlex.split(o.card) if card else ["--cpu"]
        try:
            r = subprocess.run([*via, o.bin, "render", "--fast", *how, *more, "--out", str(out), script], cwd=folder, capture_output=True, text=True, timeout=o.limit + 300)
        except subprocess.TimeoutExpired:
            return f"did not end within {o.limit + 300} s"
        said = r.stdout + r.stderr
        if r.returncode:
            return said.strip()[-300:] or f"ended with {r.returncode}"
        return "" if not card or "backend=gpu" in said else "not drawn on the card: " + " ".join(re.findall(r"(?m)^note.*", said))

    def pair(self, group, name):
        folder, room = self.work / "stage" / group, self.work / "draw"
        files = [room / f"{group}-{name}-{k}.png" for k in ("cpu", "card")]
        why = [self.run(folder, f, f"{name}.pipe", card, "--size", "640x480", "--frames", "1") for f, card in zip(files, (False, True))]
        if any(why):
            return False, " / ".join(filter(None, why))
        a, b = (check.decode(f.read_bytes()) for f in files)
        if a.shape != b.shape:
            return False, "another size"
        db, far, area, alpha = apart(a, b)
        ok = db >= DB and far <= SHARE and area <= AREA and alpha <= SHARE
        if not ok:
            (room / f"{name}.png").write_bytes(check.sheet([a, b]))
        return ok, f"{db:5.1f} dB, {far:.2f} % far off, worst square {area:4.1f}" + (f", alpha {alpha:.2f} %" if alpha else "")

    def film(self, name):
        room, text = self.work / "draw", (self.work / "stage" / ("draw" if name in MORE else "examples") / f"{name}.pipe").read_text()
        text, n = re.subn(r"(?m)^camera\(.*$", FILMS[name], text)
        folder = self.work / "stage/draw"
        check.fresh(folder / f"film_{name}.pipe", (text + "\nrender(frames=24, fps=24)\n").encode())
        files = [room / f"film_{name}-{k}.png" for k in ("cpu", "card")]
        for old in room.glob(f"film_{name}-*_*.png"):
            old.unlink()
        why = [self.run(folder, f, f"film_{name}.pipe", card, "--size", "640x360") for f, card in zip(files, (False, True))]
        if n != 1 or any(why):
            return False, " / ".join(filter(None, why)) or "no camera to move"
        worst, most, count = 999.0, 0.0, 0
        for a in sorted(room.glob(f"film_{name}-cpu_*.png")):
            b = a.with_name(a.name.replace("-cpu_", "-card_"))
            if not b.exists():
                return False, f"no {b.name}"
            db, far, _, _ = apart(*(check.decode(f.read_bytes()) for f in (a, b)))
            worst, most, count = min(worst, db), max(most, far), count + 1
        return count == 24 and worst >= FILM and most <= SHARE, f"{count} frames, {worst:5.1f} dB at worst, {most:.2f} % far off at most"


def self_test():
    a = np.zeros((64, 64, 4), np.uint8) + 100
    assert apart(a, a) == (20 * np.log10(255 / 1e-3), 0, 0, 0)
    b = check.put(a, 8, 8, 8, 111)
    assert apart(a, b)[2] == 11 and apart(a, b)[1] == 0
    b = check.put(a, 8, 8, 2, 130)
    assert abs(apart(a, b)[1] - 400 / 4096) < 1e-9
    assert apart(a, check.put(a, 0, 0, 4, 0, 3))[3] > SHARE
    print("the comparison finds what it should")


def main():
    a = check.options(__doc__)
    a.add_argument("--films", action="store_true", help="the films too")
    a.add_argument("--self-test", action="store_true")
    a.add_argument("scenes", nargs="*")
    a.set_defaults(as_is=False)
    o = a.parse_args()
    self_test()
    if o.self_test:
        return 0
    o.ref = o.bin  # upstream's program has no part in this
    check.programs(o)
    c = Draw(o)
    (c.work / "draw").mkdir(exist_ok=True)
    (c.work / "stage/draw").mkdir(exist_ok=True)
    for name, text in MORE.items():
        check.fresh(c.work / "stage/draw" / f"{name}.pipe", text.encode())
    todo = [(g, n) for g, names in SCENES.items() for n in names.split() if not o.scenes or n in o.scenes]
    if missing := set(o.scenes) - {n for _, n in todo}:
        sys.exit(f"no scenes {' '.join(sorted(missing))}")
    bad = 0
    with ThreadPoolExecutor(3) as pool:
        jobs = [(n, pool.submit(c.pair, g, n)) for g, n in todo]
        if o.films:
            jobs += [(f"film of {n}", pool.submit(c.film, n)) for n in FILMS]
        for name, job in jobs:
            ok, what = job.result()
            bad += not ok
            print(f"{'ok  ' if ok else 'FAIL'} {name:22} {what}", flush=True)
    print(f"{len(jobs) - bad} of {len(jobs)} are drawn as the CPU draws them")
    return bad > 0


if __name__ == "__main__":
    sys.exit(main())
