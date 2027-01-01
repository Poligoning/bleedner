#!/usr/bin/env python3
"""Clips of a GLB take a short way for parts that rest as in the first frame. A part that the script measures is not one of those,
so the same script with and without volume() of every part has to give the same file. Run with BLEEDNER=binary."""
import hashlib, os, subprocess, tempfile, unittest
from concurrent.futures import ThreadPoolExecutor
B = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"
RIG = 'clips("walk", nod=0.5)\nr = skeleton("biped", 1.8)\nP = cycle(r, "walk") if clip=="walk" else pose(r, head=20*sin(360*rad(t)), arm_l=40*t)\n'
ON = 'def on(p, b) = p | bind(P, b)\ndef up(p) = p | move(0,0,0.1) | on("chest")\n'
CASES = {
    "plain": (RIG + 'a = box(0.3,0.3,0.4,at=(0,0,1.2)) | bind(P, "chest") | mat("oak")\n_b = sphere(0.1)\nb = _b | move(0,0,1.7) | bind(P, "head")\n', "ab"),
    "functions": (RIG + ON + 'a = box(0.3,0.3,0.4,at=(0,0,1.2)) | on("chest") | mat("chest")\n_b = sphere(0.1,at=(0,0,1.7))\nb = _b | on("head")\nc = cyl(0.1,0.3,at=(0,0,1)) | up()\n', "abc"),
    "changes": (RIG + ON + 'a = box(0.3,0.3,0.4+t,at=(0,0,1.2)) | on("chest")\nb = (sphere(0.1) if clip=="walk" else box(0.2,0.2,0.2)) | move(0,0,1.7) | on("head")\nc = box(0.1,0.1,0.1+0.1*floor(t*4)) | bind(P)\n', "abc"),
    "twice": (RIG + ON + 'a = join(box(0.1,0.1,0.5,at=(0.2,0,1.2)) | on("arm_l"), box(0.1,0.1,0.5,at=(-0.2,0,1.2)) | on("arm_r")) | on("chest")\nb = box(0.1,0.1,0.5,at=(0.2,0,1.2)) | on("arm_l")\n', "ab"),
    "read": (RIG + ON + 'a = box(0.3,0.3,0.4,at=(0,0,1.2)) | on("chest")\nb = a | move(0.5,0,0)\nc = box(0.1,0.1,0.1,at=bbox(a)[1]) | on("head")\n', "abc"),
    "same name": (RIG + ON + 'head = sphere(0.1,at=(0,0,1.7)) | on("head") | mat("head")\nhead = head | scale(1,1,1+t)\nchest = box(0.3,0.3,0.4,at=(0,0,1.2)) | bind(P, "chest")\n', ["head", "chest"]),
    "own bind": (RIG + 'def body(p) = p | move(0,0,t) | bind(P)\na = box(0.3,0.3,0.4,at=(0,0,1.2)) | body()\n', "a"),
    "person": ('clips("walk")\nr = skeleton("person", 1.7)\nP = cycle(r, "walk")\nperson(P, wear=["shirt","trousers"], smile=0.5)\nshirt = body(P, "shirt", length=1) | mat("steel")\nhat = cyl(0.12,0.1,at=(0,0,1.7)) | bind(P, "head")\n', "skin eyes hair shirt trousers lips hat".split()),
    "smile": ('clips(smile=0.3)\nr = skeleton("person", 1.7)\nP = pose(r, head=30*t)\nperson(P, detail=0, smile=t*3)\n', "skin eyes lips brows".split()),
}


def made(text):
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "a.glb")
        p = subprocess.run([B, "eval", "-", "--out", f], input=text, capture_output=True, text=True, timeout=100)
        if p.returncode:
            return p.stderr + p.stdout
        with open(f, "rb") as h:
            return hashlib.sha256(h.read()).hexdigest()


class Still(unittest.TestCase):
    def test_same_file(s):
        def one(c):
            text, parts = CASES[c]
            return c, made(text), made(text + "".join(f"_{i}v = volume({p})\n" for i, p in enumerate(parts)))
        with ThreadPoolExecutor(3) as ex:
            for c, a, b in ex.map(one, CASES):
                with s.subTest(c):
                    s.assertEqual(len(a), 64, a)
                    s.assertEqual(a, b)


if __name__ == "__main__":
    unittest.main()
