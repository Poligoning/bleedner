#!/usr/bin/env python3
"""Light under the surface where parts touch, as lips, lids and eyes do on a face: none gets lost there and none shines through.
Run: BLEEDNER=path/to/bleedner python3 tests/render/test_skin.py"""
import sys
from test_glass import light, shot

LAMP = "world(color=(0,0,0), strength=0, sun=(-0.3,-0.2,1), sun_strength=3, sun_color=(1,1,1))\n"
SKIN = 'mat("skin", color=({}), roughness=0.9, subsurface=1, sss_radius=(0.004,0.002,0.001), wear=0, dirt=0, rough_var=0)'
LIGHT, DARK = SKIN.format("0.9,0.72,0.62"), SKIN.format("0.36,0.22,0.16")
PLATE = f"a = box(0.06,0.06,0.02,z0=-0.02) | {LIGHT}\n"
ABOVE = "camera((0,-0.001,0.2),(0,0,0),fov=2)\n"


def near(a, b, most):
    return all(abs(x / y - 1) < most for x, y in zip(a, b))


def test_parts_that_touch_are_as_one():
    one = light(((), LAMP + ABOVE + f"a = box(0.06,0.06,0.02,z0=-0.02) | add(box(0.02,0.02,0.002,z0=0)) | {LIGHT}\n"), 8, 512)
    for name, z in ("touching", 0), ("0.1 mm above", 0.0001), ("sunk in", -0.001):
        two = light(((), LAMP + ABOVE + PLATE + f"b = box(0.02,0.02,{0.002 - z},z0={z}) | {LIGHT}\n"), 8, 512)
        print(f"  {name}: {two[0]:.3f} {two[1]:.3f} {two[2]:.3f}, of one piece {one[0]:.3f} {one[1]:.3f} {one[2]:.3f}")
        assert near(two, one, 0.05), (two, one)


def test_what_is_under_a_lid_does_not_shine_through():
    lid = f"a = box(0.06,0.06,0.0008,z0=-0.0008) | {DARK}\n"
    thick = light(((), LAMP + ABOVE + f"a = box(0.06,0.06,0.02,z0=-0.02) | {DARK}\n"), 8, 512)
    for name, top in ("0.2 mm under it", -0.001), ("touching", -0.0008):
        eye = light(((), LAMP + ABOVE + lid + f"b = box(0.05,0.05,0.01,z0={top - 0.01}) | mat(color=(0.93,0.92,0.9), roughness=0.9)\n"), 8, 512)
        print(f"  white {name}: {eye[0]:.3f} {eye[1]:.3f} {eye[2]:.3f}, thick skin {thick[0]:.3f} {thick[1]:.3f} {thick[2]:.3f}")
        assert near(eye, thick, 0.15), (eye, thick)


def test_lips_of_a_person():
    face = 'rig = skeleton("person", 1.72, sex=1, heads=7)\nperson(rig, hair="short", skin=(0.9,0.72,0.62))\n'
    lamps = 'light("area", at=(-0.3,-1.2,1.8), look=(0,0,1.5), size=0.5, power=15)\n' + LAMP.replace("strength=3", "strength=0") + "camera((0.008,-0.6,1.512),(0.008,0,1.512),fov=0.6)\n"
    deep = light(((), face + lamps), 8, 256)
    plain = light(((), face + 'skin = skin | mat("plain", subsurface=0)\nlips = lips | mat("plain", subsurface=0)\n' + lamps), 8, 256)
    print(f"  lips {deep[0]:.3f} {deep[1]:.3f} {deep[2]:.3f}, without light under the skin {plain[0]:.3f} {plain[1]:.3f} {plain[2]:.3f}")
    assert deep[0] > 0.6 * plain[0] and deep[0] > 1.2 * deep[1], "black lips"


def test_any_number_of_threads():
    scene = LAMP + ABOVE.replace("fov=2", "fov=14") + PLATE + f"b = box(0.02,0.02,0.003,z0=-0.001) | {DARK}\n"
    one = shot(((), scene + "render(threads=1)\n"), 8, 16)
    assert all(shot(((), scene + f"render(threads={n})\n"), 8, 16) == one for n in (2, 5))


if __name__ == "__main__":
    bad = 0
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            try:
                test()
                print("ok  ", name)
            except AssertionError as e:
                bad += 1
                print("FAIL", name, str(e)[:600])
    sys.exit(bad > 0)
