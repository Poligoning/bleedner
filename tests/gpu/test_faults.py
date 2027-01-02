#!/usr/bin/env python3
"""Everything that can go wrong with a graphics card, with the stand-in for its driver (standin/README.md). No card is used.

    BLEEDNER=path/to/bleedner python3 tests/gpu/test_faults.py                     every test, JOBS at a time (8)
    BLEEDNER=path/to/bleedner python3 tests/gpu/test_faults.py [-v] Faults.test_...  only these, in turn

BLEEDNER_KERNELS names bleedner-gpu.kernels if it is not beside bleedner; STANDIN a stand-in that is built already."""
import json
import lzma
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import zlib

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "standin"))
import build  # noqa: E402
from test_metal import pixels  # noqa: E402

ROOM = tempfile.TemporaryDirectory(prefix="bleedner-faults-")
WORK = Path(ROOM.name)
LIB = Path(os.environ["STANDIN"]).resolve() if "STANDIN" in os.environ else build.build(WORK / "standin.so")
BLEEDNER = Path(os.environ["BLEEDNER"]).resolve() if "BLEEDNER" in os.environ else None
KERNELS = Path(os.environ.get("BLEEDNER_KERNELS") or (BLEEDNER or HERE).parent / "bleedner-gpu.kernels").resolve()
ENTRY = 52  # the bytes of an entry in the file of kernels
MAKERS = {"cuda": "NVIDIA", "hip": "AMD"}
SCENES = {
    "plain": 'b = box(1) | mat("clay")\n',
    "blur": 'b = sphere(0.4, at=(t,0,0.4)) | mat("clay")\nrender(shutter=0.5, fps=10)\n',
    "fur": 'b = sphere(0.5) | fur(length=0.1, density=0.1)\n',
    "clear": 'b = sphere(0.4, at=(0,0,0.4)) | mat("glass")\nc = box(0.5, at=(0.9,0.6,0.25)) | mat("red_plastic")\nd = box(1,0.1,0.1, at=(0,1,1)) | mat(emissive=(1,0.7,0.4), emission=4)\n',
    "large": 'b = sphere(1, segs=500, rings=250) | mat("clay")\n',  # lists of more than 4 MB
    "turning": 'b = sphere(0.6, segs=160, rings=80, at=(1.5*t-0.6,0,0.6+t*0.3)) | mat("clay")\nrender(frames=8, fps=10)\n',
    "long": 'b = box(1) | mat("clay") | move(t,0,0)\nrender(frames=8, fps=10)\n',
    "furrain": 'b = sphere(0.5) | fur(length=0.1, density=0.1)\nrain(1)\n',
    "rain": 'b = box(1) | mat("clay")\nrain(1)\n',
    "texture": f'b = box(1) | mat(texture="{WORK}/tile.hdr", tscale=0.8)\n',
    "sky": f'b = box(1) | mat("clay")\nworld(hdri="{WORK}/tile.hdr")\n',
    "round": 'a = box(1) | mat("clay")\nb = sphere(0.4, at=(1,0,0)) | mat("glass")\nlight("point", at=(1,-2,2), power=100)\nlight("sun", dir=(-0.5,0.4,-1), power=2)\n'
             'camera((4*sin(t*2), -4*cos(t*2), 2), (0,0,0), fov=40)\nrender(frames=8, fps=10)\n',
    "wax": 'b = box(0.8, at=(0,0,0.4)) | mat(color=(0.9,0.8,0.6), subsurface=0.8)\nc = sphere(0.3, at=(0.8,0,0.3)) | mat("clay")\n',
    "film": 'b = box(1) | mat("clay") | move(t,0,0)\nrender(frames=3, fps=10)\n',
    # A lamp behind glass that colours its light, things brighter than white, what scatters light and gathers dirt, bumps in a low sun, frosted glass.
    "tinted": 'g = box(3,3,0.03, at=(0,0,1)) | mat("glass", color=(0.9,0.2,0.1))\nl = box(2.5,2.5,0.02, at=(0,0,1.03)) | mat(emissive=(1,0.9,0.8), emission=8)\n'
              'w = box(0.4, at=(0.2,0,0.2)) | mat("clay")\ncamera((1.5,-3,0.7), (0,0,0.4), fov=40)\n',
    "bright": 'a = sphere(0.25, at=(-0.4,0,0.6)) | mat(emissive=(1,0.7,0.4), emission=30)\nb = box(0.1,0.1,1.2, at=(0.3,-0.3,0.6)) | mat(emissive=(0.4,0.7,1), emission=12)\n'
              'c = box(0.5, at=(0.9,0.6,0.25)) | mat("red_plastic")\n',
    "around": 'b = box(0.8, at=(0,0,0.4)) | mat(color=(0.9,0.8,0.6), subsurface=0.8)\nd = box(0.5, at=(-0.9,0.1,0.25)) | mat("wood", dirt=0.8)\n'
              'light("area", at=(1,-2,2.5), look=(0,0,0.5), size=0.6, power=150)\n',
    "bumps": 'a = sphere(0.5, at=(-0.5,0,0.5)) | mat("brick")\nb = box(0.7, at=(0.6,0,0.35)) | mat("oak", bump=3)\nlight("sun", dir=(-0.9,0.3,-0.25), power=4, angle=8)\n',
    "frosted": 'p = box(1.6,0.06,1.2, at=(0,-0.5,0.6)) | mat("glass", roughness=0.35)\nb = sphere(0.35, at=(0,0.4,0.4)) | mat("red_plastic")\n'
               'light("area", at=(1,2,2.5), look=(0,0,0.5), size=0.6, power=150)\n',
    # A pattern of LOOKS.md with frosted glass, with fur and with both.
    "lookfrost": 'f = box(4,4,0.1, at=(0,0,-0.05)) | mat("floor", shader="tiles")\np = box(1.6,0.06,1.2, at=(0,-0.5,0.6)) | mat("glass", roughness=0.35)\n',
    "lookfur": 'f = box(4,4,0.1, at=(0,0,-0.05)) | mat("floor", shader="tiles")\nb = sphere(0.5, at=(0,0,0.5)) | fur(length=0.1, density=0.1)\n',
    "lookboth": 'f = box(4,4,0.1, at=(0,0,-0.05)) | mat("floor", shader="tiles")\np = box(1.6,0.06,1.2, at=(0,-0.8,0.6)) | mat("glass", roughness=0.35)\n'
                'b = sphere(0.5, at=(0,0,0.5)) | fur(length=0.1, density=0.1)\n',
}
for name, text in SCENES.items():
    (WORK / f"{name}.pipe").write_text(text)
(WORK / "tile.hdr").write_bytes(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y 4 +X 4\n" + bytes(v for i in range(16) for v in (40 + 12 * i, 200 - 9 * i, 90, 128)))
# A sky of 24 by 12 with a bright spot low on one side, and a room with one window to it.
(WORK / "sky.hdr").write_bytes(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y 12 +X 24\n" + bytes(
    v for y in range(12) for x in range(24) for v in ((250, 220, 160, 133) if y in (3, 4) and x in (5, 6) else (110, 140, 200, 128) if y < 7 else (70, 60, 50, 127))))
VIEW = f'ball = sphere(0.4, segs=48, at=(-0.4,0.6,0.5)) | mat("red_plastic")\nblock = box(0.6,0.6,0.8,at=(0.6,0.9,0.5)) | mat("oak")\n' \
       f'world(hdri="{WORK}/sky.hdr", rotation=40, strength=6)\ncamera((-0.9,-1.7,1.4), (0.2,0.8,0.7), fov=70)\nrender(denoise=false)\n'
SCENES |= {
    "room": 'walls = box(4,4,2.6,at=(0,0,1.3)) | cut(box(3.8,3.8,2.4,at=(0,0,1.3))) | cut(box(0.6,1.2,1,at=(1.9,0.3,1.4))) | mat(color=(0.75,0.72,0.68))\n' + VIEW,
    "open": 'floor = box(6,6,0.1,at=(0,0,-0.05)) | mat("concrete")\n' + VIEW,
    "roomblur": 'walls = box(4,4,2.6,at=(0,0,1.3)) | cut(box(3.8,3.8,2.4,at=(0,0,1.3))) | cut(box(0.6,1.2,1,at=(1.9,0.3,1.4))) | mat(color=(0.75,0.72,0.68))\n'
                'fast = sphere(0.2, at=(3*t-0.5,0.3,1.5)) | mat("clay")\n' + VIEW + 'render(shutter=0.5, fps=10)\n',
    "furfilm": 'b = sphere(0.5, at=(t,0,0)) | fur(length=0.1, density=0.1)\nrender(frames=3, fps=10)\n',
}
for name in ("room", "open", "roomblur", "furfilm"):
    (WORK / f"{name}.pipe").write_text(SCENES[name])
# A room with a lamp, things in the open, and a picture of specks: the sun through a small window.
SCENES |= {
    "closed": 'walls = box(4,4,2.6,at=(0,0,1.3)) | cut(box(3.8,3.8,2.4,at=(0,0,1.3))) | mat(color=(0.75,0.72,0.68))\n'
              'ball = sphere(0.4, segs=48, at=(-0.4,0.6,0.5)) | mat("red_plastic")\nblock = box(0.6,0.6,0.8,at=(0.6,0.9,0.5)) | mat("oak")\n'
              'light("area", at=(0,0.4,2.3), look=(0,0.4,0), size=0.6, power=60)\ncamera((-0.9,-1.7,1.4), (0.2,0.8,0.7), fov=70)\n',
    "product": 'a = cyl(0.3,0.8,at=(0,0,0.4),segs=48) | cut(box(0.3,1,0.3,at=(0,0,0.8))) | mat("steel")\nb = box(0.5,0.5,0.5,at=(0.7,0.2,0.25)) | mat("wood")\n'
               'c = sphere(0.25, segs=48, at=(-0.6,-0.3,0.25)) | mat("glass")\ncamera((2,-3,1.8), (0.1,0,0.3), fov=30)\n',
}
SCENES["specks"] = SCENES["room"].replace("render(denoise=false)\n", "")
SCENES["clearproduct"] = SCENES["product"] + "render(transparent=true)\n"
for name in ("closed", "product", "clearproduct", "specks"):
    (WORK / f"{name}.pipe").write_text(SCENES[name])
CLEAN = {k: v for k, v in os.environ.items() if not k.startswith(("BLEEDNER_", "STANDIN"))}
LIMIT = 60  # seconds: whoever takes longer hangs


def standin(code, **env):
    """Runs Python in a process of its own, with the stand-in as `d`."""
    head = "import ctypes, sys\nfrom ctypes import *\nd = CDLL(sys.argv[1])\np = c_uint64()\n"
    return subprocess.run([sys.executable, "-c", head + code, LIB], text=True, capture_output=True, timeout=LIMIT, env={**CLEAN, **env})


class StandIn(unittest.TestCase):
    """The stand-in does what it is told: a fault that never comes would let every other test pass."""

    def says(self, code, want, **env):
        r = standin(code, **env)
        self.assertEqual((r.returncode, r.stdout.split()), (0, want.split()), r.stderr)

    def test_faults_come_when_they_should(self):
        take = "print(*(d.hipMalloc(byref(p), 64) for _ in range(4)))"
        self.says(take, "0 0 0 0")
        self.says(take, "0 0 2 0", BLEEDNER_STANDIN_FAULT="alloc@3=2")
        self.says(take, "0 0 2 2", BLEEDNER_STANDIN_FAULT="alloc@3+=2")
        self.says(take, "7 7 7 7", BLEEDNER_STANDIN_FAULT="alloc=7")
        self.says("print(d.hipInit(0), d.cuInit(0), d.hipInit(0))", "0 100 0", BLEEDNER_STANDIN_FAULT="init@2=100")

    def test_mistakes_in_the_switches_are_said(self):
        for bad in ("alloc", "alloc@0=2", "aloc@1=2", "alloc@1=", "lost=709", "lost@1=hang"):
            with self.subTest(bad):
                self.assertEqual(standin("", BLEEDNER_STANDIN_FAULT=bad).returncode, 99)
        self.assertEqual(standin("", BLEEDNER_STANDIN_WITHOUT="hipNothing").returncode, 99)

    def test_functions_can_be_missing(self):
        self.says("print(hasattr(d, 'hipMalloc'), hasattr(d, 'cuMemAlloc_v2'), hasattr(d, 'hipFree'))", "False True True", BLEEDNER_STANDIN_WITHOUT="hipMalloc")

    def test_memory_ends(self):
        self.says("print(d.hipMalloc(byref(p), 1 << 20), d.hipMalloc(byref(p), 1), d.hipMalloc(byref(p), 0))", "0 2 1", BLEEDNER_STANDIN_MB="1")

    def test_copies_stay_in_their_block(self):
        self.says("b = create_string_buffer(65)\nd.hipMalloc(byref(p), 64)\nq = p.value\n"
                  "print(d.hipMemcpyHtoD(p, b, 64), d.hipMemcpyHtoD(p, b, 65), d.hipMemcpyDtoH(b, c_uint64(q + 1), 64), d.hipMemcpyDtoH(b, c_uint64(q - 1), 1),"
                  " d.hipFree(p), d.hipFree(p))", "0 1 1 1 0 1")

    def test_the_count_of_walks_given_up(self):
        # Only code that has it gives its place, and 4 bytes of it can be copied both ways.
        head = bytearray(64)
        head[:6], head[18], head[40] = b"\x7fELF\2\1", 224, 64
        head[58:62] = bytes((32, 0, 1, 0))
        for name, want in ((b"\0bleedner_stopped\0", "0 0 4 0 0 1 7 500"), (b"\0bleedner_nothing\0", "0 500")):
            self.says(f"code = {bytes(head) + name.ljust(32, bytes(1))!r}\nroom = create_string_buffer(8192)\nat = (addressof(room) + 4095) & ~4095\n"
                      "memmove(at, code, len(code))\nm, n, v = c_uint64(), c_size_t(), c_uint32(7)\nprint(d.hipModuleLoadData(byref(m), c_void_p(at)))\n"
                      "e = d.hipModuleGetGlobal(byref(p), byref(n), m, b'bleedner_stopped')\nprint(e)\nif e: sys.exit()\n"
                      "print(n.value, d.hipMemcpyHtoD(p, byref(v), 4))\nv.value = 0\nprint(d.hipMemcpyDtoH(byref(v), p, 4), d.hipMemcpyDtoH(byref(v), p, 5), v.value,"
                      " d.hipModuleGetGlobal(byref(p), byref(n), m, b'other'))", want)

    def test_copies_from_the_drivers_memory_are_late(self):
        # Filled again at once, the second text arrives twice; after a wait each arrives.
        code = ("h = c_void_p()\nprint(d.hipHostMalloc(byref(h), 8, 0), d.hipMalloc(byref(p), 16))\nq = c_uint64(p.value + 8)\n"
                "memmove(h, b'firstone', 8)\nd.hipMemcpyHtoD(p, h, 8)\nWAIT\nmemmove(h, b'then two', 8)\nd.hipMemcpyHtoD(q, h, 8)\n"
                "b = create_string_buffer(17)\nd.hipMemcpyDtoH(b, p, 16)\nprint(b.value.decode().replace(' ', '_'), d.hipMemcpyHtoD(p, h, 9))")
        self.says(code.replace("WAIT", "d.hipDeviceSynchronize()"), "0 0 firstonethen_two 1")
        self.says(code.replace("WAIT", ""), "0 0 then_twothen_two 1")

    def test_the_guard_stops_a_kernel_outside_its_memory(self):
        # bleedner_finish writes a picture of 8 by 8 pixels: with 256 bytes there is room, with 128 not.
        code = ("import struct\ncode = b'\\0.version .entry bleedner_finish('[1:] + b'\\0'\nm, f = c_uint64(), c_uint64()\n"
                "print(d.cuModuleLoadDataEx(byref(m), code, 0, None, None), d.cuModuleGetFunction(byref(f), m, b'bleedner_finish'))\n"
                "a = c_uint64()\nd.cuMemAlloc_v2(byref(a), 1024)\nd.cuMemcpyHtoD_v2(a, bytes(1024), 1024)\nd.cuMemAlloc_v2(byref(p), ROOM)\n"
                "c = bytearray(496)\nstruct.pack_into('<4I', c, 80, 8, 8, 1, 1)\n"
                "at = 272 + 8 * 14\nstruct.pack_into('<Q', c, at, a.value)\nstruct.pack_into('<Q', c, at + 32, p.value)\nstruct.pack_into('<2I', c, at + 40, 8, 8)\n"
                "job = create_string_buffer(bytes(c), 496)\nargs = (c_void_p * 1)(addressof(job))\n"
                "print(d.cuLaunchKernel(f, 1, 1, 1, 64, 1, 1, 0, None, args, None))\n")
        self.says(code.replace("ROOM", "256"), "0 0 0", BLEEDNER_STANDIN_GUARD="1")
        r = standin(code.replace("ROOM", "128"), BLEEDNER_STANDIN_GUARD="1")
        self.assertEqual(r.returncode, 98, r.stderr)
        self.assertIn("bleedner_finish touched", r.stderr)


class Run:
    def __init__(self, r, out, log, fault):
        self.code, self.text, self.err, self.out = r.returncode, r.stdout + r.stderr, r.stderr, out
        self.files = sorted(p.name for p in out.parent.iterdir())
        self.log = log.read_text().splitlines() if log.exists() else []
        self.fault = fault

    def count(self, what):
        return sum(re.match(rf"\d+ {what}", s) is not None for s in self.log)

    def left(self):
        """The blocks that were never given back, by process and place."""
        have = {}
        for s in self.log:
            if m := re.match(r"(\d+) alloc (\d+) bytes at (\w+),", s):
                have[m[1], m[3]] = int(m[2])
            elif m := re.match(r"(\d+) free \d+ bytes at (\w+),", s):
                del have[m[1], m[2]]
        return list(have.values())


@unittest.skipUnless(BLEEDNER, "BLEEDNER does not name the program")
class Missed(AssertionError):
    """The fault that a test asked for never came, so the run shows nothing."""


class Faults(unittest.TestCase):
    def setUp(self):
        self.room = tempfile.TemporaryDirectory(dir=WORK)
        self.addCleanup(self.room.cleanup)

    def env(self, api, log, env):
        return {**CLEAN, "BLEEDNER_GPU_LIB": str(LIB), "BLEEDNER_GPU_API": api, "BLEEDNER_GPU_KERNELS": str(KERNELS), "BLEEDNER_STANDIN_LOG": str(log), "BLEEDNER_STANDIN_THREADS": "2",
                "BLEEDNER_GPU_SLICE": "390",  # or the number of launches depends on how busy the machine is; from 400 on there are fewer waits
               
                **{k: str(v) for k, v in env.items()}}

    def render(self, api, *how, scene="plain", ext="png", spp=4, size="96x54", **env):
        """`how` is ("--gpu",), or () for a card if there is one, or ("cpu",)."""
        d = Path(tempfile.mkdtemp(dir=self.room.name))
        (d / "out").mkdir()
        out, log = d / "out" / f"a.{ext}", d / "log"
        if how == ("cpu",):
            how = ()
        elif not how:
            env.setdefault("BLEEDNER_GPU", 1)
        r = subprocess.run([BLEEDNER, "render", "-q", *how, "--size", size, "--spp", str(spp), "--out", out, WORK / f"{scene}.pipe"],
                           text=True, errors="replace", capture_output=True, timeout=LIMIT, cwd=d, env=self.env(api, log, env))
        return Run(r, out, log, str(env.get("BLEEDNER_STANDIN_FAULT", "")))

    def sane(self, r):
        """No crash, no trap, no wrong call, and nothing freed twice."""
        self.assertIn(r.code, (0, 1), r.text)
        for word in ("panic", "trap", "overflow", "out of bounds", "stand-in: "):
            self.assertNotIn(word, r.text.replace("stand-in: the log", ""))
        for s in r.log:
            self.assertNotRegex(s, "of no block|not in a block|wrong size|not in the code|not in the stand-in|alloc 0")

    def came(self, r):
        """The faults that count launches were met: else a test of the last one would show nothing."""
        for call, k in re.findall(r"(launch|lost|wait|stopped|counts|ways)@(\d+)", r.fault):
            if call == "stopped":
                self.assertEqual(r.count(r"launch \d+ stopped"), 1, f"{r.fault} never came")
                continue
            name = "counts" if call == "ways" else call
            seen = r.count("counts") if name == "counts" else r.count("wait .*(fails|hangs)") * 10**6 if name == "wait" else max(
                (int(m[1]) for s in r.log if (m := re.match(r"\d+ launch (\d+) ", s))), default=0)
            if seen < int(k):
                raise Missed(f"{r.fault} never came")

    def refused(self, r, *words):
        """--gpu: an error in words, and no file."""
        self.came(r)
        self.sane(r)
        self.assertEqual(r.code, 1, r.text)
        self.assertEqual(r.files, [], "a file was left behind")
        for w in words:
            self.assertRegex(r.text, w)
        self.assertRegex(r.text, "--cpu|renders on the CPU")

    def fell_back(self, r, *words, scene="plain", ext="png", files=None):
        """BLEEDNER_GPU=1: one note, and the picture of the CPU."""
        self.came(r)
        self.sane(r)
        self.assertEqual(r.code, 0, r.text)
        self.assertEqual(r.err.count("note: rendering on the CPU, because"), 1, r.text)
        for w in words:
            self.assertRegex(r.text, w)
        if files is None:
            self.assertEqual(r.out.read_bytes(), self.cpu(scene, ext))

    known = {}

    def cpu(self, scene, ext="png"):
        if (scene, ext) not in self.known:
            r = self.render("hip", "cpu", scene=scene, ext=ext)
            self.assertEqual((r.code, r.log), (0, []), r.text)
            self.known[scene, ext] = r.out.read_bytes()
        return self.known[scene, ext]

    def both(self, words, scene="plain", apis=MAKERS, **env):
        for api in apis:
            with self.subTest(api, **env):
                w = [x.replace("MAKER", MAKERS[api]) for x in ([words] if isinstance(words, str) else words)]
                self.refused(self.render(api, "--gpu", scene=scene, **env), *w)
                self.fell_back(self.render(api, scene=scene, **env), *w, scene=scene)

    # ---- All is well.
    def test_a_card_renders_every_kind_of_scene(self):
        for api in MAKERS:
            for scene in SCENES:
                for how in (("--gpu",), ()):
                    with self.subTest(api, scene=scene, how=how):
                        r = self.render(api, *how, scene=scene, BLEEDNER_STANDIN_GUARD=1)
                        self.sane(r)
                        self.assertEqual(r.code, 0, r.text)
                        self.assertNotIn("CPU, because", r.text)
                        self.assertGreater(r.count("launch"), 0)

    def test_without_the_option_no_driver_is_opened(self):
        r = self.render("hip", "cpu", BLEEDNER_STANDIN_FAULT="init=100")
        self.assertEqual((r.code, r.log), (0, []), r.text)
        self.assertNotIn("GPU", r.text)

    def test_devices(self):
        run = lambda api, **env: subprocess.run([BLEEDNER, "devices"], text=True, capture_output=True, timeout=LIMIT, env=self.env(api, WORK / "log", env))
        for api, maker in MAKERS.items():
            r = run(api, BLEEDNER_STANDIN_CARDS=2, BLEEDNER_STANDIN_UNITS="1,8")
            self.assertEqual(r.returncode, 0, r.stderr)
            lines = [s for s in r.stdout.splitlines() if maker in s]
            self.assertEqual(["used by" in s for s in lines], [False, True], r.stdout)
            r = run(api, BLEEDNER_STANDIN_CARDS=0)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn(f"{maker}: the driver is there but finds no card", r.stdout)

    # ---- No card, no driver, or an old one.
    def test_no_card(self):
        self.both(["no usable GPU", "MAKER: the driver is there but finds no card"], BLEEDNER_STANDIN_CARDS=0)
        self.both(["no usable GPU", "finds no card"], BLEEDNER_STANDIN_CARDS=-1)

    def test_no_library(self):
        text = WORK / "text.so"
        text.write_text("not a library")
        for path in ("/nonexistent/lib.so", text, WORK):
            self.both(["no usable GPU", "MAKER: no .* on this machine"], BLEEDNER_GPU_LIB=path)

    def test_a_library_of_something_else(self):
        self.both("no usable GPU", BLEEDNER_GPU_LIB="")
        self.both(["no usable GPU", r"has no (cu|hip)Init: it is too old"], BLEEDNER_GPU_LIB="libm.so.6")

    def test_the_driver_does_not_start(self):
        self.both(["MAKER: the driver did not start \\(error 100 .*[Nn][Oo]_?D"], BLEEDNER_STANDIN_FAULT="init=100")
        self.both(["MAKER: cannot count the cards \\(error 3 "], BLEEDNER_STANDIN_FAULT="count=3")
        self.both("cannot use the card \\(error 101 ", BLEEDNER_STANDIN_FAULT="select=101")

    def test_an_old_driver_without_a_function(self):
        for api, names in (("cuda", "cuInit cuDeviceGetCount cuDeviceGetName cuDeviceTotalMem_v2 cuDeviceGetAttribute cuDriverGetVersion cuModuleLoadDataEx "
                                    "cuModuleGetFunction cuMemAlloc_v2 cuMemFree_v2 cuMemcpyHtoD_v2 cuMemcpyDtoH_v2 cuLaunchKernel cuCtxSynchronize "
                                    "cuDevicePrimaryCtxRetain cuCtxSetCurrent"),
                           ("hip", "hipInit hipGetDeviceCount hipDeviceGetName hipDeviceTotalMem hipDeviceGetAttribute hipRuntimeGetVersion hipModuleLoadData "
                                   "hipModuleGetFunction hipMalloc hipFree hipMemcpyHtoD hipMemcpyDtoH hipModuleLaunchKernel hipDeviceSynchronize hipSetDevice")):
            for name in names.split():
                self.both(f"has no {name}: it is too old", apis=[api], BLEEDNER_STANDIN_WITHOUT=name)

    def test_functions_it_can_do_without(self):
        for api, name in (("cuda", "cuGetErrorName,cuMemGetInfo_v2,cuDevicePrimaryCtxSetFlags_v2"), ("hip", "hipGetErrorName,hipMemGetInfo,hipGetDevicePropertiesR0600")):
            r = self.render(api, "--gpu", BLEEDNER_STANDIN_WITHOUT=name)
            self.sane(r)
            self.assertEqual(r.code, 0, r.text)
            self.refused(self.render(api, "--gpu", BLEEDNER_STANDIN_WITHOUT=name, BLEEDNER_STANDIN_FAULT="alloc@2+=2"), r"no room for .*\(error 2\)")

    def test_a_kind_of_card_without_kernels(self):
        self.both(r"this kind of (AMD )?card \(gfx9999\) has no kernels", apis=["hip"], BLEEDNER_STANDIN_KIND="gfx9999")
        self.both("does not say what kind of card it is", apis=["hip"], BLEEDNER_STANDIN_FAULT="kind=1")
        self.both("does not say what kind of card it is", apis=["hip"], BLEEDNER_STANDIN_WITHOUT="hipGetDevicePropertiesR0600,hipGetDeviceProperties")

    def test_the_choice_of_a_card(self):
        for api in MAKERS:
            for n, word in (("5", "no device 5"), ("-1", "--device|device"), ("x", "--device expects"), ("99999999999999999999", "--device|device")):
                with self.subTest(api, n=n):
                    r = self.render(api, "--device", n)
                    self.sane(r)
                    self.assertEqual((r.code, r.files), (1, []), r.text)
                    self.assertRegex(r.text, word)
            r = self.render(api, "--device", "1", BLEEDNER_STANDIN_CARDS=2)
            self.assertEqual(r.code, 0, r.text)

    # ---- The kernels are not taken.
    def test_the_driver_refuses_the_kernels(self):
        self.both("did not take the kernels \\(error 200 ", BLEEDNER_STANDIN_FAULT="load=200")
        self.both(["did not take the kernels \\(error 218 ", "too old for these kernels", "stand-in: the log of the compiler"], apis=["cuda"], BLEEDNER_STANDIN_FAULT="load=218")
        self.both("bleedner_\\w+ \\(error 500 ", BLEEDNER_STANDIN_FAULT="function@3=500")

    def test_the_next_card_takes_over(self):
        for api in MAKERS:
            r = self.render(api, "--gpu", BLEEDNER_STANDIN_CARDS=2, BLEEDNER_STANDIN_FAULT="load@1=218")
            self.sane(r)
            self.assertEqual(r.code, 0, r.text)
            self.assertRegex(r.text, "note: rendering on .* because of")

    def test_no_file_of_kernels(self):
        empty = WORK / "empty.kernels"
        empty.write_bytes(b"")
        for path in ("/nonexistent/a.kernels", empty, WORK):
            self.both("kernels", BLEEDNER_GPU_KERNELS=path)

    def test_a_broken_file_of_kernels(self):
        whole = KERNELS.read_bytes()
        magic, _, abi, n, length, crc, _ = struct.unpack_from("<8s6I", whole)
        self.assertEqual((magic, length), (b"BLEEDNR\0", len(whole)))
        size = ENTRY
        at = {tuple(w.rstrip(b"\0").decode() for w in struct.unpack_from("<8s8s", whole, 32 + size * i)): 32 + size * i for i in range(n)}
        plain = [at[k] for k in (("kernels", "gfx1100"), ("kernels", "ptx"), ("inline", "ptx")) if k in at]

        def signed(b):
            """With a sum that is right, as a file made to do harm would have."""
            many, = struct.unpack_from("<I", b, 16)
            struct.pack_into("<I", b, 24, zlib.crc32(b[:24] + b[32:32 + size * many]))
            return b

        def entry(field, value, raw=False):
            b = bytearray(whole)
            for e in plain:
                struct.pack_into("<I", b, e + 16 + 4 * field, value)
            return b if raw else signed(b)

        def head(place, value, sign=True):
            b = bytearray(whole)
            struct.pack_into("<I", b, place, value)
            return signed(b) if sign and place != 16 else b

        def raw(data):
            return lzma.compress(data, format=lzma.FORMAT_RAW, filters=[dict(id=lzma.FILTER_LZMA1, lc=2, lp=2, pb=2, dict_size=1 << 24)])

        def packed(data, says=None, small=None):
            """The code replaced by `data`, all sums right. `says`: how long it claims to be; `small`: how it is packed."""
            small = small if small is not None else struct.pack("<2I", 1, len(raw(data))) + raw(data)
            b = bytearray(whole) + small
            struct.pack_into("<I", b, 20, len(b))
            says = len(data) if says is None else says
            for e in plain:
                struct.pack_into("<8I", b, e + 16, *struct.unpack_from("<I", b, e + 16), len(whole), len(small), says, zlib.crc32(small),
                                 zlib.crc32(data), 0xffffffff, says)
            return signed(b)

        flipped = bytearray(whole)
        for e in plain:
            flipped[struct.unpack_from("<I", whole, e + 20)[0] + 100] ^= 1
        cases = {"cut at 7": whole[:7], "cut at 31": whole[:31], "cut in the list": whole[:32 + 20], "cut in the middle": whole[:len(whole) // 2],
                 "one byte less": whole[:-1], "one byte more": whole + b"x", "other words": b"x" * len(whole), "a bit in the code": flipped,
                 "a bit in the list": entry(1, 77, raw=True), "format 9": head(8, 9), "the ABI after this": head(12, abi + 1), "the ABI before this": head(12, abi - 1),
                 "4 billion entries": head(16, 0xffffffff), "entries whose size wraps in 32 bits": head(16, (1 << 32) // size + 1), "no entries": signed(bytearray(head(16, 0))),
                 "place outside": entry(1, 0xfffffff0), "size outside": entry(2, 0xffffffff), "size 0": entry(2, 0),
                 "unpacked 4 GB": entry(7, 0xffffffff), "unpacked 0": entry(7, 0), "code 4 GB": entry(3, 0xffffffff),
                 "near outside": entry(6, 0xfffffffe), "near itself": entry(6, (plain[0] - 32) // size),
                 "not the code": packed(b"hello"), "nothing": packed(b""), "zeros": packed(bytes(100000)), "text without an end": packed(b".version 7.0\n" + b"x" * 100000), "more than it says": packed(bytes(1 << 26), 64),
                 "less than it says": packed(bytes(100000), 1 << 24), "no parts": packed(bytes(4096), small=struct.pack("<2I", 0, 0)),
                 "4 billion parts": packed(bytes(4096), small=struct.pack("<2I", 0xffffffff, 8)), "a part outside": packed(bytes(4096), small=struct.pack("<2I", 1, 0xfffffff0)),
                 "more parts than it has bytes for": packed(bytes(64), small=struct.pack("<9I", 8, *[0] * 8)), "empty parts": packed(bytes(4096), small=struct.pack("<5I", 4, 0, 0, 0, 0)),
                 "parts of noise": packed(bytes(1 << 20), small=struct.pack("<2I", 1, 5000) + bytes(i * i * 7 >> 3 & 255 for i in range(5000)))}
        cases |= {f"a tree of {k}": entry(8, k) for k in (0, 1, 3, 5, 8, 0xffffffff)}
        cases |= {f"format {k}": head(8, k) for k in (0, 1, 2)}
        path = WORK / "broken.kernels"
        for name, data in cases.items():
            path.write_bytes(data)
            for api in MAKERS:
                with self.subTest(name, api=api):
                    r = self.render(api, "--gpu", BLEEDNER_GPU_KERNELS=path)
                    self.refused(r)
                    self.assertRegex(r.text, "kernels|driver")
            with self.subTest(name, back=True):
                self.fell_back(self.render("hip", BLEEDNER_GPU_KERNELS=path))

    # ---- While it works.
    def test_the_card_has_too_little_memory(self):
        self.both([r"no room for .*, \d+\.\d MB: \d+ of its \d+ MB are free \(error 2 ", "A smaller picture needs less"], BLEEDNER_STANDIN_FAULT="alloc@5+=2")
        self.both("no room for ", BLEEDNER_STANDIN_MB=0)

    def test_the_words_for_a_card_that_gave_up(self):
        self.both(["\\(error 702 ", "BLEEDNER_GPU_SLICE=30"], BLEEDNER_STANDIN_FAULT="wait@1=702")
        for code in (700, 709, 719):
            self.both([f"\\(error {code} ", "The card gave up on this picture"], BLEEDNER_STANDIN_FAULT=f"lost@2={code}")
        self.both("(the picture did not come back|the count of lost rays) \\(error 999 ", BLEEDNER_STANDIN_FAULT="download=999")

    def test_walks_given_up_make_no_picture(self):
        """Code with ray instructions counts the walks that it gives up: then the picture is wrong."""
        good = self.render("hip", "--gpu", BLEEDNER_STANDIN_GUARD=1)
        if not good.count("function bleedner_trace with ray"):
            self.skipTest("the kernels for gfx1100 have no ray instructions")
        self.assertGreater(good.count("global"), 0, "nobody asks for bleedner_stopped")
        for scene, on in (("plain", 0), ("fur", 0), ("fur", 1), ("rain", 0), ("furrain", 1), ("blur", 0)):
            r = self.render("hip", "--gpu", scene=scene, BLEEDNER_GPU_QUEUES=on, BLEEDNER_STANDIN_GUARD=1)
            self.assertEqual(r.code, 0, r.text)
            walks = r.count(r"launch \d+ bleedner_(trace|flakes|stream_(near|shade|dark))")
            self.assertGreater(walks, 0)
            self.assertEqual(r.count("launch .* bleedner_stream_") > 0, on == 1)
            for k in {1, (walks + 1) // 2}:  # not the last: how many there are may change a little
                for many in (1, 1 << 30):
                    self.both("The GPU: |GPU did not", scene=scene, BLEEDNER_GPU_QUEUES=on, apis=["hip"], BLEEDNER_STANDIN_FAULT=f"stopped@{k}={many}")
        # What an earlier picture left does not spoil the next.
        r = self.render("hip", scene="film", BLEEDNER_STANDIN_FAULT="stopped@2=1")
        self.fell_back(r, files=True)
        self.assertEqual(len(r.files), 3)

    def queues(self, scene, api="hip", **more):
        """A good picture made with the queues for scenes with strands. Skips the test if the program does not know them."""
        r = self.render(api, "--gpu", scene=scene, BLEEDNER_GPU_QUEUES=1, BLEEDNER_STANDIN_GUARD=1, **more)
        self.sane(r)
        self.assertEqual(r.code, 0, r.text)
        if not any("bleedner_stream_" in s for s in r.log):
            self.skipTest(f"no queues for {api}")
        self.assertGreater(r.count("launch .* bleedner_stream_"), 0, "the queues were found and not used")
        self.assertFalse(r.count("launch .* bleedner_trace"), "both ways for one picture")
        return r

    def with_queues(self, scene="fur"):
        """For each maker whose code has queues: its name and a good picture."""
        for api in MAKERS:
            with self.subTest(api):
                yield api, self.queues(scene, api)

    def by_trace(self, r, good):
        """The same picture without the queues."""
        self.sane(r)
        self.assertEqual((r.code, r.count("launch .* bleedner_trace") > 0), (0, True), r.text)
        self.assertEqual(r.out.read_bytes(), good.out.read_bytes())

    def test_queues_make_the_same_picture(self):
        for scene in ("fur", "furrain"):
            for api, good in self.with_queues(scene):
                self.assertFalse(self.render(api, "--gpu", scene=scene, BLEEDNER_GPU_QUEUES=0).count("launch .* bleedner_stream_"))
                self.by_trace(self.render(api, "--gpu", scene=scene, BLEEDNER_GPU_QUEUES=0), good)
                # A module without them, and too little memory for them: smaller parts, then bleedner_trace.
                found = [s for s in good.log if " function " in s]
                at = next(i for i, s in enumerate(found) if "bleedner_stream_" in s) + 1
                r = self.render(api, "--gpu", scene=scene, BLEEDNER_GPU_QUEUES=1, BLEEDNER_STANDIN_FAULT=f"function@{at}+=500")
                self.assertEqual(r.count("launch .* bleedner_stream_"), 0)
                self.by_trace(r, good)
                for mb in range(1, 9):
                    r = self.render(api, "--gpu", scene=scene, BLEEDNER_GPU_QUEUES=1, BLEEDNER_STANDIN_MB=mb, BLEEDNER_STANDIN_GUARD=1)
                    self.sane(r)
                    self.assertIn((r.code, r.files), ((0, ["a.png"]), (1, [])), r.text)
                    if r.code == 0:
                        self.assertEqual(r.out.read_bytes(), good.out.read_bytes())

    def test_queues_in_parts(self):
        """With less memory the picture is made in parts, with too little by bleedner_trace. It stays the same."""
        self.queues("fur")
        seen = []
        for mb in (8192, 1100, 700):
            r = self.render("hip", "--gpu", scene="fur", size="1280x1024", spp=1, BLEEDNER_GPU_QUEUES=1, BLEEDNER_STANDIN_MB=mb, BLEEDNER_STANDIN_GUARD=1, BLEEDNER_STANDIN_THREADS=8)
            self.sane(r)
            self.assertEqual(r.code, 0, r.text)
            seen.append((r.count(r"launch \d+ bleedner_stream_start"), r.out.read_bytes()))
        self.assertEqual([n for n, _ in seen], [1, 2, 0])
        self.assertTrue(seen[0][1] == seen[1][1] == seen[2][1])

    def test_queues_that_count_wrong(self):
        """More pixels left than there were, or more ways to lights than those can have."""
        for api, good in self.with_queues():
            self.assertGreater(good.count("counts"), 3, "the counters are not read again and again")
            for fault in ("counts@1=5185", "counts@1=1000000", "counts@1=4294967295", "ways@1=40000", "ways@2=4294967295"):
                self.both("miscounted the rays", scene="fur", BLEEDNER_GPU_QUEUES=1, apis=[api], BLEEDNER_STANDIN_FAULT=fault)

    def test_queues_that_grow(self):
        """All pixels at work, after some were done. When that is depends on how busy the machine is, so the log has to tell."""
        for api, _ in self.with_queues():
            for turn in range(40):
                k = 3 + turn % 8
                r = self.render(api, "--gpu", scene="fur", BLEEDNER_GPU_QUEUES=1, BLEEDNER_STANDIN_FAULT=f"counts@{k}=5184")
                had = [int(m[1]) for s in r.log if (m := re.search(rf" counts {k} read, .* the first (\d+),", s))]
                if had and had[0] < 5184:
                    break
            else:
                self.fail("never fewer pixels at a reading")
            self.refused(r, "miscounted the rays")

    def test_queues_that_never_end(self):
        """There is a limit, and then bleedner_trace makes the picture."""
        for api, good in self.with_queues():
            r = self.render(api, "--gpu", scene="fur", BLEEDNER_GPU_QUEUES=1, BLEEDNER_STANDIN_FAULT="counts@1+=1")
            self.assertGreater(r.count("launch .* bleedner_stream_"), 1000)
            self.by_trace(r, good)

    def test_a_launch_of_the_queues_that_hangs(self):
        for api, good in self.with_queues():
            for k in (1, 2, 3, 4, good.count("launch") // 2):
                self.both("has not answered for", scene="fur", BLEEDNER_GPU_QUEUES=1, apis=[api], BLEEDNER_GPU_PATIENCE=0.3, BLEEDNER_STANDIN_FAULT=f"launch@{k}=hang")

    def test_queues_can_be_turned_off(self):
        """0 is never and 1 for every scene with strands. Without it they are for pictures of 900,000 pixels and more."""
        good = self.queues("fur")
        r = self.render("hip", "--gpu", scene="fur", BLEEDNER_GPU_QUEUES=0)
        self.assertEqual((r.code, r.count("launch .* bleedner_stream_")), (0, 0), r.text)
        self.assertEqual(r.out.read_bytes(), good.out.read_bytes())
        for size, on in (("640x360", False), ("1280x720", True)):
            with self.subTest(size=size):
                r = self.render("hip", "--gpu", scene="fur", size=size, spp=1, BLEEDNER_STANDIN_THREADS=8)
                self.sane(r)
                self.assertEqual((r.code, r.count("launch .* bleedner_stream_") > 0, r.count("launch .* bleedner_trace") > 0), (0, on, not on), r.text)
        # The plain set has no such kernels.
        plain = [self.render("hip", "--gpu", BLEEDNER_GPU_QUEUES=k) for k in (0, 1)]
        for r in plain:
            self.sane(r)
            self.assertEqual((r.code, r.count("launch .* bleedner_stream_")), (0, 0), r.text)
        self.assertEqual(plain[0].out.read_bytes(), plain[1].out.read_bytes())

    # ---- The path tracer in pieces for scenes without strands, which only NVIDIA's cards have.
    def test_pieces_make_the_same_picture(self):
        """Glass, motion, a transparent ground, and with the denoiser two passes, the second in portions."""
        for scene, spp, size in (("plain", 4, "96x54"), ("clear", 9, "65x33"), ("blur", 4, "96x54"), ("texture", 4, "96x54"), ("sky", 4, "96x54"), ("open", 4, "96x54"),
                                 ("closed", 48, "96x64"), ("product", 64, "97x61"), ("clearproduct", 48, "96x64"), ("plain", 1, "1x1")):
            with self.subTest(scene=scene, spp=spp):
                plain = self.render("cuda", "--gpu", scene=scene, spp=spp, size=size, BLEEDNER_GPU_TIMES=1)
                self.assertEqual((plain.code, plain.count("launch .* bleedner_stream_")), (0, 0), plain.text)
                for more in ({}, {"BLEEDNER_GPU_SLICE": 1}, {"BLEEDNER_STANDIN_THREADS": 1}):
                    r = self.render("cuda", "--gpu", scene=scene, spp=spp, size=size, BLEEDNER_GPU_QUEUES=1, BLEEDNER_GPU_TIMES=1, BLEEDNER_STANDIN_GUARD=1, **more)
                    self.sane(r)
                    self.assertEqual(r.code, 0, r.text)
                    self.assertGreater(r.count("launch .* bleedner_stream_"), 0, r.text)
                    self.assertEqual(r.count("launch .* bleedner_trace"), 0, "both ways for one picture")
                    self.assertEqual("spread by noise" in r.text, "spread by noise" in plain.text)
                    self.assertEqual(r.out.read_bytes(), plain.out.read_bytes())

    def test_no_pieces_by_cuda_for_what_looks_around(self):
        r = self.render("cuda", "--gpu", scene="wax", BLEEDNER_GPU_QUEUES=1, BLEEDNER_STANDIN_GUARD=1)
        self.by_trace(r, self.render("cuda", "--gpu", scene="wax"))

    def test_pieces_without_their_kernels_or_room(self):
        # The second pass wants 67 MB for its portions, with the pieces or without.
        for scene, spp, sizes in (("clear", 4, (1, 3, 5, 7, 9, 12, 24)), ("closed", 48, (5, 40, 66, 72, 80, 100, 200, 400))):
            plain = self.render("cuda", "--gpu", scene=scene, spp=spp)
            good = self.queues(scene, "cuda", spp=spp)
            found = [s for s in good.log if " function " in s]
            at = next(i for i, s in enumerate(found) if "bleedner_stream_" in s) + 1
            r = self.render("cuda", "--gpu", scene=scene, spp=spp, BLEEDNER_GPU_QUEUES=1, BLEEDNER_STANDIN_FAULT=f"function@{at}+=500")
            self.sane(r)
            self.assertEqual(r.count("launch .* bleedner_stream_"), 0)
            self.by_trace(r, plain)
            seen = set()
            for mb in sizes:
                with self.subTest(scene=scene, mb=mb):
                    r = self.render("cuda", "--gpu", scene=scene, spp=spp, BLEEDNER_GPU_QUEUES=1, BLEEDNER_STANDIN_MB=mb, BLEEDNER_STANDIN_GUARD=1)
                    self.sane(r)
                    self.assertIn((r.code, r.files), ((0, ["a.png"]), (1, [])), r.text)
                    if r.code == 0:
                        seen.add(r.count("launch .* bleedner_stream_") > 0)
                        self.assertEqual(r.out.read_bytes(), plain.out.read_bytes())
            self.assertEqual(seen, {True} if spp > 4 else {False, True})

    def test_pieces_that_go_wrong(self):
        """Counts that cannot be, in the first pass and the second, launches that hang, and rounds without an end."""
        for scene, spp, pixels in (("clear", 4, 96 * 54), ("closed", 48, 96 * 54)):
            good = self.queues(scene, "cuda", spp=spp)
            last = good.count("counts \\d+ read")
            self.assertGreater(last, 1)
            for fault in (f"counts@1={pixels + 1}", "counts@1=4294967295", "ways@1=4294967295"):
                with self.subTest(scene=scene, fault=fault):
                    self.refused(self.render("cuda", "--gpu", scene=scene, spp=spp, BLEEDNER_GPU_QUEUES=1, BLEEDNER_STANDIN_FAULT=fault), "miscounted the rays")
            for k in (1, 3, good.count("launch") // 2):
                with self.subTest(scene=scene, hang=k):
                    self.refused(self.render("cuda", "--gpu", scene=scene, spp=spp, BLEEDNER_GPU_QUEUES=1, BLEEDNER_GPU_PATIENCE=0.3, BLEEDNER_STANDIN_FAULT=f"launch@{k}=hang"), "has not answered for")
        plain = self.render("cuda", "--gpu", scene="clear")
        r = self.render("cuda", "--gpu", scene="clear", BLEEDNER_GPU_QUEUES=1, BLEEDNER_STANDIN_FAULT="counts@1+=1")
        self.assertGreater(r.count("launch .* bleedner_stream_"), 1000)
        self.by_trace(r, plain)

    def test_each_call_memory_pieces(self):
        self.each_call("clear", "alloc", "upload", BLEEDNER_GPU_QUEUES=1)

    def test_each_call_work_pieces(self):
        self.each_call("clear", "launch", "wait", "load", "function", "select", BLEEDNER_GPU_QUEUES=1)

    def each_call(self, scene, *calls, **env):
        """Wherever it stops: an error or the CPU's picture, no file, no free of what is free, and all memory back."""
        good = self.render("hip", "--gpu", scene=scene, **env)
        self.assertEqual(good.code, 0, good.text)
        kept = max(sum(good.left()), 1)
        many = {"alloc": good.count("alloc"), "launch": good.count("launch")}
        many |= {"upload": many["alloc"], "wait": many["launch"], "load": 1, "function": max(good.count("function"), 9), "select": 2}
        came = 0
        apis = ["cuda", "hip"]
        if env.get("BLEEDNER_GPU_QUEUES"):  # only those that have them
            apis = [a for a in apis if self.render(a, "--gpu", scene=scene, **env).count("launch .* bleedner_stream_")]
            self.assertTrue(apis)
            if "hip" not in apis:  # the path tracer in pieces
                good = self.render(apis[0], "--gpu", scene=scene, **env)
                self.assertEqual(good.code, 0, good.text)
                many |= {"alloc": good.count("alloc"), "launch": good.count("launch"), "function": max(good.count("function"), 9)}
                many |= {"upload": many["alloc"], "wait": many["launch"]}
        for call in calls:
            # With queues there are hundreds of launches: then the first 20, the last 20 and some between.
            n = many[call]
            for k in sorted({*range(1, min(n, 20) + 1), *range(max(n - 19, 1), n + 1), *range(1, n + 1, max(n // 20, 1))}):
                with self.subTest(scene=scene, call=call, k=k):
                    api = apis[k % len(apis)]
                    # Full once, it may free what it does not need and ask again.
                    if call == "alloc":
                        r = self.render(api, "--gpu", scene=scene, **env, BLEEDNER_STANDIN_FAULT=f"alloc@{k}=2")
                        self.sane(r)
                        self.assertIn((r.code, r.files), ((0, ["a.png"]), (1, [])), r.text)
                        if r.code == 0:
                            self.assertEqual(r.out.read_bytes(), good.out.read_bytes())
                    fault = f"{call}@{k}{'+' * (call == 'alloc')}=999"
                    r = self.render(api, "--gpu", scene=scene, **env, BLEEDNER_STANDIN_FAULT=fault)
                    if not r.count(f"{call} {k} fails"):
                        self.assertEqual(r.code, 0, r.text)  # there are fewer uploads than blocks
                        continue
                    came += 1
                    if call in ("alloc", "function") and good.count("function bleedner_stream_") and r.code == 0:
                        # Without room or kernels for the queues, bleedner_trace does it.
                        self.sane(r)
                        self.assertEqual(r.out.read_bytes(), good.out.read_bytes())
                        continue
                    self.refused(r, "error 999")
                    self.assertLessEqual(sum(r.left()), kept, "memory was not given back")
                    r = self.render(api, scene=scene, **env, BLEEDNER_STANDIN_FAULT=fault)
                    if r.count(f"{call} {k} fails"):
                        self.fell_back(r, scene=scene)
                    else:  # with queues the last few calls come only if the machine is busy
                        self.assertEqual((r.code, r.out.read_bytes()), (0, good.out.read_bytes()), r.text)
        self.assertGreater(came, 0)

    def test_each_call_memory_plain(self):
        self.each_call("plain", "alloc", "upload")

    def test_each_call_work_plain(self):
        self.each_call("plain", "launch", "wait", "load", "function", "select")

    def test_each_call_memory_blur(self):
        self.each_call("blur", "alloc", "upload")

    def test_each_call_work_blur(self):
        self.each_call("blur", "launch", "wait", "load", "function", "select")

    def test_each_call_memory_fur(self):
        self.each_call("fur", "alloc", "upload", BLEEDNER_GPU_QUEUES=0)

    def test_each_call_memory_fur_queues(self):
        self.queues("fur")
        self.each_call("fur", "alloc", "upload", BLEEDNER_GPU_QUEUES=1)

    def test_each_call_work_fur(self):
        self.each_call("fur", "launch", "wait", "load", "function", "select", BLEEDNER_GPU_QUEUES=0)

    def test_each_call_work_fur_queues(self):
        self.queues("fur")
        self.each_call("fur", "launch", "wait", "load", "function", "select", BLEEDNER_GPU_QUEUES=1)

    def test_each_call_memory_rain(self):
        self.each_call("rain", "alloc", "upload", BLEEDNER_GPU_QUEUES=0)

    def test_each_call_memory_rain_queues(self):
        self.queues("furrain")
        self.each_call("furrain", "alloc", "upload", BLEEDNER_GPU_QUEUES=1)

    def test_each_call_work_rain(self):
        self.each_call("rain", "launch", "wait", "load", "function", "select", BLEEDNER_GPU_QUEUES=0)

    def test_each_call_work_rain_queues(self):
        self.queues("furrain")
        self.each_call("furrain", "launch", "wait", "load", "function", "select", BLEEDNER_GPU_QUEUES=1)

    def test_a_file_that_was_there_stays_if_the_card_fails(self):
        d = Path(self.room.name)
        (d / "a.png").write_bytes(b"before")
        r = subprocess.run([BLEEDNER, "render", "-q", "--gpu", "--size", "96x54", "--spp", "4", "--out", d / "a.png", WORK / "plain.pipe"], capture_output=True,
                           timeout=LIMIT, env=self.env("hip", d / "log", {"BLEEDNER_STANDIN_FAULT": "wait@2=702"}))
        self.assertEqual(r.returncode, 1)
        self.assertEqual((d / "a.png").read_bytes(), b"before")

    def test_the_second_try_starts_from_the_same_scene(self):
        """With pictures read already, and with motion blur at the first moment and later ones."""
        for scene, faults in (("texture", (1, 2)), ("sky", (1, 2)), ("blur", (1, 2, 3, 5, 8))):
            for k in faults:
                with self.subTest(scene=scene, k=k):
                    self.fell_back(self.render("hip", scene=scene, BLEEDNER_STANDIN_FAULT=f"wait@{k}=702"), scene=scene)

    # ---- Copies go through memory of the driver's own, 4 MB at a time, or in pieces of 64 KB if it gives none.
    NONE = {"hip": "hipHostMalloc", "cuda": "cuMemHostAlloc"}

    def test_copies_through_the_drivers_memory(self):
        """Large lists and a large picture arrive whole and in order, in both ways."""
        for api in MAKERS:
            for how in (("--gpu",), ("--gpu", "--fast")):
                with self.subTest(api, how=how):
                    run = lambda **env: self.render(api, *how, scene="large", size="1280x1024", spp=1, BLEEDNER_STANDIN_THREADS=8, **env)
                    good = run(BLEEDNER_STANDIN_GUARD=1)
                    self.sane(good)
                    self.assertEqual(good.code, 0, good.text)
                    if not good.count("host \\d+ bytes"):
                        self.skipTest("this program does not ask for such memory")
                    self.assertEqual(good.count("host \\d+ bytes"), 1, "it is asked for once")
                    self.assertGreater(good.count("upload 4194304 bytes through"), 1, "no list was that long")
                    if how == ("--gpu",):
                        self.assertGreater(good.count("download 4194304 bytes through"), 0)
                    for env in ({"BLEEDNER_STANDIN_WITHOUT": self.NONE[api]}, {"BLEEDNER_STANDIN_FAULT": "host=2"}):
                        r = run(**env)
                        self.sane(r)
                        self.assertEqual((r.code, r.count(".* through the host")), (0, 0), r.text)
                        self.assertGreater(r.count("upload 65536 bytes"), 100)
                        self.assertEqual(r.count("(up|down)load (?!65536 )\\d{6,} bytes"), 0, "a piece was too long")
                        self.assertEqual(r.out.read_bytes(), good.out.read_bytes())

    def test_a_copy_that_fails_within_a_list(self):
        for api in MAKERS:
            for less in ({}, {"BLEEDNER_STANDIN_WITHOUT": self.NONE[api]}):
                good = self.render(api, "--gpu", scene="large", **less)
                self.assertEqual(good.code, 0, good.text)
                n, w = good.count("upload"), good.count("download")
                kept = sum(good.left())
                ups = range(1, n + 1) if n < 30 else (1, 2, 3, 50, n // 2, n - 1, n)
                for fault in [f"upload@{k}=999" for k in ups] + [f"download@{k}=999" for k in range(1, w + 1)] + ["wait@2=999", "wait@3=702", "lost@1=709"]:
                    with self.subTest(api, fault=fault, less=less):
                        r = self.render(api, "--gpu", scene="large", **less, BLEEDNER_STANDIN_FAULT=fault)
                        self.refused(r, "\\(error ")
                        self.assertLessEqual(sum(r.left()), kept)
                        if fault in (f"upload@{ups[1]}=999", "wait@3=702"):
                            self.fell_back(self.render(api, scene="large", **less, BLEEDNER_STANDIN_FAULT=fault), scene="large")

    def test_a_copy_that_hangs(self):
        """The card does a copy from the driver's memory while the program goes on: one that never ends has a limit as a launch has."""
        for api in MAKERS:
            for more in ((), ("--fast",)):
                good = self.render(api, "--gpu", *more, scene="large")
                self.assertEqual(good.code, 0, good.text)
                if not good.count("host \\d+ bytes"):
                    self.skipTest("this program does not ask for such memory")
                ups = [s for s in good.log if re.search(r" upload \d+ bytes", s)]
                late = [k for k, s in enumerate(ups, 1) if "through" in s]
                self.assertGreater(len(late), 3)
                for k in {late[0], late[1], late[len(late) // 2], late[-1]}:
                    with self.subTest(api, more=more, k=k):
                        r = self.render(api, "--gpu", *more, scene="large", BLEEDNER_GPU_PATIENCE=0.3, BLEEDNER_STANDIN_FAULT=f"upload@{k}=hang")
                        self.refused(r, "has not answered for")
                        self.assertEqual(r.count("host free"), 0, "something was asked of a dead card")
                self.both("has not answered for", scene="large", apis=[api], BLEEDNER_GPU_PATIENCE=0.3, BLEEDNER_STANDIN_FAULT=f"upload@{late[1]}=hang,exit=hang")

    def test_the_drivers_memory_is_given_back(self):
        for api in MAKERS:
            for more in ((), ("--fast",)):
                for scene in ("large", "turning"):
                    with self.subTest(api, more=more, scene=scene):
                        r = self.render(api, "--gpu", *more, scene=scene)
                        self.sane(r)
                        self.assertEqual(r.code, 0, r.text)
                        if not r.count("host \\d+ bytes"):
                            self.skipTest("this program does not ask for such memory")
                        self.assertEqual((r.count("host \\d+ bytes"), r.count("host free")), (1, 1))
                        last = [s for s in r.log if re.search(r" (host|upload|download|launch)", s)][-1]
                        self.assertIn("host free", last, "it was used after that")
            r = self.render(api, "--gpu", scene="large", BLEEDNER_STANDIN_WITHOUT="hipHostFree,cuMemFreeHost")
            self.assertEqual(r.code, 0, r.text)
            r = self.render(api, "--gpu", scene="large", BLEEDNER_GPU_PATIENCE=0.3, BLEEDNER_STANDIN_FAULT="launch@2=hang")
            self.assertEqual((r.code, r.count("host free")), (1, 0), r.text)

    def test_lanes_do_not_mix_their_copies(self):
        """Films make several frames at a time, all through one buffer: each has the triangles of its own moment."""
        for api in MAKERS:
            for how in (("--gpu",), ("--gpu", "--fast")):
                with self.subTest(api, how=how):
                    run = lambda **env: self.render(api, *how, scene="turning", **env)
                    films = [run(BLEEDNER_STANDIN_GUARD=1), run(), run(BLEEDNER_STANDIN_WITHOUT=self.NONE[api])]
                    for r in films:
                        self.sane(r)
                        self.assertEqual((r.code, len(r.files)), (0, 8), r.text)
                    if not films[0].count("host \\d+ bytes"):
                        self.skipTest("this program does not ask for such memory")
                    self.assertEqual([r.count("host \\d+ bytes") for r in films], [1, 1, 0], "one buffer for all frames")
                    self.assertGreater(films[0].count("upload \\d+ bytes through"), 8)
                    made = [[(r.out.parent / f).read_bytes() for f in r.files] for r in films]
                    self.assertEqual(len(set(made[0])), 8, "two frames are alike")
                    self.assertTrue(made[0] == made[1] == made[2])

    # ---- Films.
    def test_a_film_gives_its_memory_back(self):
        one = self.render("hip", "--gpu")
        film = self.render("hip", "--gpu", scene="film")
        self.sane(film)
        self.assertEqual(film.files, ["a_0000.png", "a_0001.png", "a_0002.png"], film.text)
        self.assertLessEqual(sum(film.left()), max(sum(one.left()), 1))

    def test_a_card_lost_in_the_middle_of_a_film(self):
        n = self.render("hip", "--gpu", scene="film").count("launch")
        for api in MAKERS:
            for ext in ("png", "gif", "y4m"):
                cpu = self.render(api, "cpu", scene="film", ext=ext)
                card = self.render(api, "--gpu", scene="film", ext=ext)
                for fault in (f"lost@{n // 2}=709", f"wait@{n // 2}=702"):
                    with self.subTest(api, ext=ext, fault=fault):
                        r = self.render(api, "--gpu", scene="film", ext=ext, BLEEDNER_STANDIN_FAULT=fault)
                        self.sane(r)
                        self.assertEqual(r.code, 1, r.text)
                        if ext == "png":
                            whole = [f for f in r.files if (r.out.parent / f).read_bytes().endswith(b"IEND\xaeB`\x82")]
                            self.assertEqual(r.files, whole, "a file is half written")
                        r = self.render(api, scene="film", ext=ext, BLEEDNER_STANDIN_FAULT=fault)
                        self.fell_back(r, files=True)
                        self.assertEqual(r.files, cpu.files)
                        if ext == "png":  # each frame is all of the card or all of the CPU, and some are the CPU's
                            by = [[(q.out.parent / f).read_bytes() == (r.out.parent / f).read_bytes() for f in r.files] for q in (card, cpu)]
                            self.assertTrue(all(map(any, zip(*by))), by)
                            self.assertTrue(any(by[1]), by)
                        else:
                            self.assertAlmostEqual(r.out.stat().st_size, cpu.out.stat().st_size, delta=cpu.out.stat().st_size // 5)

    def test_a_film_cut_off_says_where(self):
        """The file stays as far as it got, as upstream leaves it, and the program says which frame was the last."""
        n = self.render("hip", "--gpu", scene="film").count("launch")
        self.assertEqual(n % 3, 0)
        for ext in ("gif", "y4m"):
            for frame in (1, 2):
                with self.subTest(ext, frame=frame):
                    r = self.render("hip", "--gpu", scene="film", ext=ext, BLEEDNER_STANDIN_FAULT=f"wait@{frame * n // 3 + 2}=702")
                    self.sane(r)
                    self.assertEqual((r.code, r.files), (1, [f"a.{ext}"]), r.text)
                    self.assertIn("(error 702 ", r.text)
                    # Frames are made side by side, so the fault may come in another one: the file tells.
                    data = r.out.read_bytes()
                    there = data.count(b"FRAME\n") if ext == "y4m" else data.count(b"\x21\xf9\x04")
                    self.assertIn(there, (1, 2))
                    self.assertIn(f"The film is cut off after frame {there}\n", r.text)

    def test_a_batch_goes_on_after_a_fault(self):
        """A script with a mistake and a missing one fail alone; the others are whole pictures of the card or of the CPU."""
        d = Path(self.room.name)
        for i in range(4):
            (d / f"s{i}.pipe").write_text(f"p = box(1,1,{i + 1})\n" if i != 1 else "p = nothing(1)\n")

        def run(api, name, **env):
            r = subprocess.run([BLEEDNER, "eval", *(f"s{i}.pipe" for i in range(4)), "none.pipe", "--out-dir", ".", "--ext", "png", "--size", "48x27", "--spp", "4"], text=True,
                               capture_output=True, timeout=LIMIT, cwd=d, env=self.env(api, d / name, env))
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertEqual([json.loads(s)["ok"] for s in r.stdout.splitlines()], [True, False, True, True, False], r.stdout + r.stderr)
            return r, [(d / f"s{i}.png").read_bytes() for i in (0, 2, 3)]

        _, cpu = run("hip", "none")
        for api in MAKERS:
            _, card = run(api, "good", BLEEDNER_GPU=1)
            r, mixed = run(api, "bad", BLEEDNER_GPU=1, BLEEDNER_STANDIN_FAULT="wait@4+=702")
            self.assertEqual(r.stderr.count("note: rendering on the CPU"), 1, r.stderr)
            self.assertTrue(all(m in (a, b) for m, a, b in zip(mixed, cpu, card)))
            self.assertIn(True, [m == a for m, a in zip(mixed, cpu)])

    def optix(self, scene, queues=0, rays=1, **more):
        """A picture by CUDA's name with an OptiX that works: see standin/optix_driver.h."""
        more = {"BLEEDNER_STANDIN_GUARD": 1, **more}
        return self.render("cuda", "--gpu", scene=scene, BLEEDNER_STANDIN_OPTIX="works", BLEEDNER_GPU_RAYS=rays, BLEEDNER_GPU_QUEUES=queues, **more)

    def test_optix_finds_what_cuda_finds(self):
        """The same picture but for the last bits of where a ray meets something, and the same to the byte in one piece and in pieces."""
        for scene, spp in (("plain", 4), ("clear", 9), ("blur", 4), ("sky", 4), ("texture", 4), ("tinted", 9), ("bright", 9), ("around", 9), ("bumps", 4), ("closed", 48), ("clearproduct", 48),
                           ("fur", 4), ("furrain", 4)):
            with self.subTest(scene=scene):
                plain = self.optix(scene, rays=0, spp=spp)
                whole = self.optix(scene, spp=spp)
                strands = scene.startswith("fur")
                for r in (plain, whole, *([] if strands else [self.optix(scene, 1, spp=spp)])):
                    self.sane(r)
                    self.assertEqual((r.code, r.err), (0, ""), r.text)
                    self.assertEqual(r.count("optix: "), 0, [s for s in r.log if "optix: " in s])
                    self.assertEqual(r.count("launch .* __raygen__") > 0, r is not plain)
                    if r is not plain:
                        self.assertEqual(r.count("launch .* bleedner_trace"), 0, "both ways for one picture")
                        self.assertEqual(r.out.read_bytes(), whole.out.read_bytes())
                a, b = pixels(plain.out)[-1], pixels(whole.out)[-1]
                self.assertEqual(len(a), len(b))
                self.assertLess(sum((x - y) ** 2 for x, y in zip(a, b)) / len(a), 0.65, "less than 50 dB")

    def test_optix_in_pieces_walks_and_cuda_shades(self):
        r = self.optix("clear", 1)
        self.assertGreater(r.count("launch .* bleedner_stream_shade"), 0)
        self.assertEqual(r.count("launch .* bleedner_stream_(near|dark)"), 0)
        r = self.optix("around", 1)  # there OptiX shades as well, as CUDA has no tree to look around with
        self.assertEqual((r.count("launch .* bleedner_stream_(near|dark|shade)"), r.count("launch .* __raygen__shade") > 0), (0, True))

    def test_patterns_with_frosted_glass_or_fur(self):
        """Their kernels know weather too, and there is none here."""
        for scene in ("lookfrost", "lookfur", "lookboth"):
            for api in MAKERS:
                with self.subTest(scene=scene, api=api):
                    r = self.render(api, "--gpu", scene=scene)
                    self.sane(r)
                    self.assertEqual(r.code, 0, r.text)

    def test_frosted_glass_stays_with_cuda(self):
        plain = self.optix("frosted", rays=0)
        for queues in (0, 1):
            r = self.optix("frosted", queues)
            self.by_trace(r, plain)
            self.assertEqual(r.count("launch .* (__raygen__|bleedner_stream_)"), 0)

    def test_what_optix_does_not_manage_cuda_does(self):
        """Wherever OptiX fails: CUDA's picture with one note, or an error, and nothing of OptiX's is kept."""
        for scene, queues in (("clear", 0), ("clear", 1), ("around", 1), ("fur", 0)):
            plain, good = self.optix(scene, rays=0), self.optix(scene, queues)
            self.assertEqual(good.code, 0, good.text)
            kept = max(sum(good.left()), sum(plain.left()))
            pictures = {plain.out.read_bytes(), good.out.read_bytes()}
            many = {c: good.count(c) for c in ("alloc", "launch")} | {"optix": 40, "upload": 30, "wait": 12}
            for call, n in many.items():
                for k in sorted({*range(1, min(n, 12) + 1), *range(1, n + 1, max(n // 8, 1)), n}):
                    with self.subTest(scene=scene, queues=queues, call=call, k=k):
                        r = self.optix(scene, queues, BLEEDNER_STANDIN_FAULT=f"{call}@{k}=999")
                        self.sane(r)
                        self.assertIn((r.code, r.files), ((0, ["a.png"]), (1, [])), r.text)
                        self.assertLessEqual(sum(r.left()), kept, "memory was not given back")
                        if r.code == 0:
                            self.assertIn(r.out.read_bytes(), pictures)
                            self.assertLessEqual(r.err.count("note: rendering without the card's ray hardware"), 1)
                        if r.err.count("note: rendering without"):
                            self.assertEqual(r.count("optix context$"), r.count("optix context destroyed"))
                        if call == "optix" and r.count(f"optix {k} fails"):
                            self.assertEqual((r.code, r.out.read_bytes()), (0, plain.out.read_bytes()), r.text)

    def test_optix_with_little_memory(self):
        for queues in (0, 1):
            plain, good = self.optix("large", rays=0), self.optix("large", queues)
            pictures = {plain.out.read_bytes(), good.out.read_bytes()}
            for mb in (4, 8, 12, 16, 20, 24, 28, 32, 40, 48, 64, 96):
                with self.subTest(queues=queues, mb=mb):
                    r = self.optix("large", queues, BLEEDNER_STANDIN_MB=mb)
                    self.sane(r)
                    self.assertIn((r.code, r.files), ((0, ["a.png"]), (1, [])), r.text)
                    if r.code == 0:
                        self.assertIn(r.out.read_bytes(), pictures)

    def test_an_optix_launch_that_never_ends_is_given_up(self):
        for queues, launches in ((0, (1, 2)), (1, (2, 3, 4, 9))):
            for k in launches:
                with self.subTest(queues=queues, k=k):
                    r = self.optix("clear", queues, BLEEDNER_GPU_PATIENCE=0.3, BLEEDNER_STANDIN_FAULT=f"launch@{k}=hang")
                    self.refused(r, "has not answered for")
                    self.assertNotIn("rendering without", r.text)

    def test_the_check_of_a_card_with_optix(self):
        d = Path(self.room.name)
        r = subprocess.run([BLEEDNER, "devices", "--check"], text=True, capture_output=True, timeout=LIMIT * 3, cwd=d, env=self.env("cuda", d / "log", {"BLEEDNER_STANDIN_OPTIX": "works"}))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("by OptiX with queues", r.stdout)
        for start in ("trace", "near"):  # else the check would say so of a picture that CUDA made
            self.assertRegex((d / "log").read_text(), f"launch .* __raygen__{start}")
        r = subprocess.run([BLEEDNER, "devices", "--check"], text=True, capture_output=True, timeout=LIMIT * 3, cwd=d,
                           env=self.env("cuda", d / "log2", {"BLEEDNER_STANDIN_OPTIX": "works", "BLEEDNER_STANDIN_FAULT": "optix@12=999"}))
        self.assertIn(("OptiX did not manage it" in r.stdout, r.returncode), ((True, 1), (False, 0)), r.stdout + r.stderr)

    def test_without_optix(self):
        """Where OptiX is too old, has no units to work with or takes no programs, the kernels for CUDA trace, and say why if asked."""
        for scene in ("clear", "fur", "rain"):
            plain = self.render("cuda", "--gpu", scene=scene, BLEEDNER_GPU_RAYS=0)
            self.assertEqual(plain.code, 0, plain.text)
            for how, why in (("", "too old for OptiX"), ("units", "no ray hardware"), ("refuse", "refused as it was told")):
                with self.subTest(scene=scene, how=how):
                    r = self.render("cuda", "--gpu", scene=scene, BLEEDNER_STANDIN_OPTIX=how, BLEEDNER_GPU_RAYS=1, BLEEDNER_GPU_TIMES=1)
                    self.sane(r)
                    self.assertEqual(r.code, 0, r.text)
                    self.assertIn(why, r.text)
                    self.assertEqual(r.out.read_bytes(), plain.out.read_bytes())

    # ---- Drawing, --fast --gpu. Each test is there once more for cuda, see below the class.
    maker = "hip"

    def drawn(self, scene="plain", **env):
        """A good drawing of the card. Skips the test if the program cannot draw on one."""
        r = self.render(self.maker, "--gpu", "--fast", scene=scene, BLEEDNER_STANDIN_GUARD=1, **env)
        if "draw_" not in "".join(r.log) and r.code == 0 or '"draw"' in r.text or "no kernels" in r.text:
            self.skipTest("nothing draws on the card here")
        self.sane(r)
        self.assertEqual((r.code, r.count("launch .* draw_") > 0, r.count("launch .* bleedner_")), (0, True, 0), r.text)
        devices = subprocess.run([BLEEDNER, "devices"], text=True, capture_output=True, env=self.env(self.maker, WORK / "none", {})).stdout
        self.assertIn(MAKERS[self.maker], devices)  # the calls are those of this maker
        return r

    def drawing_refused(self, r, *words, kept=0):
        self.refused(r, *words)
        self.assertLessEqual(sum(r.left()), kept, "memory was not given back")

    def drawing_fell_back(self, ext="png", scene="film", **env):
        """A film with BLEEDNER_GPU=1 and a fault: one note, and every frame is all of the card's or all of the CPU's."""
        card, cpu = (self.render(self.maker, *how, "--fast", scene=scene, ext=ext, BLEEDNER_GPU=on) for how, on in ((("--gpu",), 1), ((), 0)))
        r = self.render(self.maker, "--fast", scene=scene, ext=ext, BLEEDNER_GPU=1, **env)
        self.fell_back(r, files=True)
        self.assertEqual(r.files, cpu.files)
        by = [[(x.out.parent / f).read_bytes() == (r.out.parent / f).read_bytes() for f in r.files] for x in (card, cpu)]
        self.assertTrue(all(map(any, zip(*by))), by)
        self.assertTrue(any(by[1]), by)

    def test_drawings_are_the_same_every_time(self):
        for scene in ("plain", "clear"):
            good = self.drawn(scene)
            for threads in (1, 4, 16):
                r = self.render(self.maker, "--gpu", "--fast", scene=scene, BLEEDNER_STANDIN_THREADS=threads)
                self.sane(r)
                self.assertEqual(r.out.read_bytes(), good.out.read_bytes())

    def test_drawing_without_its_kernels(self):
        self.drawn()
        whole = KERNELS.read_bytes()
        n, = struct.unpack_from("<I", whole, 16)
        b = bytearray(whole)
        for i in range(n):  # its entries get another name
            at = 32 + ENTRY * i
            if b[at:at + 8].rstrip(b"\0") == b"draw":
                b[at:at + 8] = b"dram".ljust(8, b"\0")
        struct.pack_into("<I", b, 24, zlib.crc32(b[:24] + b[32:32 + ENTRY * n]))
        path = WORK / "undrawn.kernels"
        path.write_bytes(b)
        self.drawing_refused(self.render(self.maker, "--gpu", "--fast", BLEEDNER_GPU_KERNELS=path), "kernels")
        self.drawing_fell_back(BLEEDNER_GPU_KERNELS=path)
        r = self.render(self.maker, "--gpu", BLEEDNER_GPU_KERNELS=path)  # paths are still traced
        self.assertEqual(r.code, 0, r.text)

    def test_drawing_when_memory_is_full(self):
        for scene in ("plain", "clear"):
            good = self.drawn(scene)
            for k in range(1, good.count("alloc") + 1):
                with self.subTest(scene=scene, k=k):
                    r = self.render(self.maker, "--gpu", "--fast", scene=scene, BLEEDNER_STANDIN_FAULT=f"alloc@{k}=2")
                    self.sane(r)
                    if r.code == 0:  # it made room and asked again
                        self.assertEqual(r.out.read_bytes(), good.out.read_bytes())
                    else:
                        self.drawing_refused(r, "no room")
                    self.drawing_refused(self.render(self.maker, "--gpu", "--fast", scene=scene, BLEEDNER_STANDIN_FAULT=f"alloc@{k}+=2"), "no room")
        for k in (1, 9, 20):
            self.drawing_fell_back(BLEEDNER_STANDIN_FAULT=f"alloc@{k}+=2")

    def test_drawing_and_tracing_in_one_run(self):
        """What the one leaves on the card must not take the other's room for good."""
        self.drawn()
        d = Path(self.room.name)
        (d / "a.pipe").write_text(SCENES["plain"] + "render(fast=true)\n")
        (d / "b.pipe").write_text(SCENES["plain"])
        (d / "c.pipe").write_text(SCENES["clear"] + "render(fast=true)\n")

        def run(name, **env):
            r = subprocess.run([BLEEDNER, "eval", "a.pipe", "b.pipe", "c.pipe", "--out-dir", ".", "--ext", "png", "--size", "96x54", "--spp", "4", "--gpu"], text=True,
                               capture_output=True, timeout=LIMIT, cwd=d, env=self.env(self.maker, d / name, env))
            log = (d / name).read_text().splitlines()
            return r, [json.loads(s)["ok"] for s in r.stdout.splitlines()], log, [(d / f"{n}.png").read_bytes() for n in "abc"]

        r, ok, log, good = run("good")
        self.assertEqual((r.returncode, ok), (0, [True] * 3), r.stdout + r.stderr)
        for word in ("draw_9_paint", "bleedner_trace"):
            self.assertTrue(any("launch" in s and word in s for s in log), word)
        for k in range(1, sum(" alloc " in s for s in log) + 1, 3):
            with self.subTest(k=k):
                r, ok, log, got = run(f"bad{k}", BLEEDNER_STANDIN_FAULT=f"alloc@{k}=2")
                self.assertIn(r.returncode, (0, 1), r.stderr)
                self.assertGreaterEqual(ok.count(True), 2, r.stdout + r.stderr)
                self.assertTrue(all(g == w for o, g, w in zip(ok, got, good) if o))

    def test_each_call_of_a_drawing(self):
        for scene in ("plain", "clear"):
            good = self.drawn(scene)
            n = good.count("launch")
            for call, many in (("launch", n), ("upload", good.count("alloc")), ("wait", 6), ("download", 9), ("load", 1), ("function", 19), ("select", 1)):
                for k in range(1, many + 1):
                    with self.subTest(scene=scene, call=call, k=k):
                        r = self.render(self.maker, "--gpu", "--fast", scene=scene, BLEEDNER_STANDIN_FAULT=f"{call}@{k}=999")
                        if r.count(f"{call} {k} fails"):
                            self.drawing_refused(r, "error 999")
                        else:
                            self.assertEqual((r.code, r.out.read_bytes()), (0, good.out.read_bytes()), r.text)
            for k in {1, 2, n // 2, n}:
                r = self.render(self.maker, "--gpu", "--fast", scene=scene, BLEEDNER_GPU_PATIENCE=0.3, BLEEDNER_STANDIN_FAULT=f"launch@{k}=hang")
                self.refused(r, "has not answered for")

    def test_a_drawn_film_that_loses_the_card(self):
        n = self.drawn().count("launch")
        for fault in (f"lost@{n // 2}=709", f"lost@{n * 2}=709", "wait@6=702", "download@8=999", f"launch@{n + 3}=719"):
            for scene in ("film", "long"):
                with self.subTest(fault, scene=scene):
                    self.drawing_fell_back(scene=scene, BLEEDNER_STANDIN_FAULT=fault)
        self.drawing_fell_back(scene="long", BLEEDNER_GPU_PATIENCE=0.3, BLEEDNER_STANDIN_FAULT=f"launch@{n * 3}=hang")

    def test_drawn_films_share_a_small_card(self):
        """Several frames are drawn at a time. With little memory they wait for each other, and none is lost or wrong."""
        self.drawn()
        for scene in ("long", "round"):  # a part moves, or the camera alone, when most of it stays on the card
            self.share(scene)

    def share(self, scene):
        good = self.render(self.maker, "--gpu", "--fast", scene=scene)
        self.sane(good)
        self.assertEqual((good.code, len(good.files)), (0, 8), good.text)
        most = max(int(m[1]) for s in good.log if (m := re.search(r"(\d+) in use", s))) >> 20
        frames = [(good.out.parent / f).read_bytes() for f in good.files]
        done = 0
        for part in range(1, 11):
            with self.subTest(scene, mb=most * part // 10, of=most):
                r = self.render(self.maker, "--gpu", "--fast", scene=scene, BLEEDNER_STANDIN_MB=most * part // 10, BLEEDNER_STANDIN_GUARD=1)
                self.sane(r)
                self.assertEqual([(r.out.parent / f).read_bytes() for f in r.files], frames[:len(r.files)])
                if r.code == 0:
                    done += 1
                    self.assertEqual(len(r.files), 8)
                else:
                    self.assertRegex(r.text, "no room")
                    self.assertEqual(done, 0, "less memory was enough")
                self.drawing_fell_back(scene=scene, BLEEDNER_STANDIN_MB=most * part // 10) if r.code else None
        self.assertGreater(done, 3)

    def test_the_lists_of_a_drawing(self):
        """The card says how many triangles and tiles it had: too many for the lists, for any, or some are lost."""
        good = self.drawn()
        kept = sum(good.left()) * 2  # these errors come between two plans, whose lists stay for the next picture
        r = self.render(self.maker, "--gpu", "--fast", BLEEDNER_STANDIN_FAULT="counts@1=300000", BLEEDNER_STANDIN_GUARD=1)
        self.sane(r)
        if r.code == 0:  # longer lists, once more
            self.assertEqual(r.out.read_bytes(), good.out.read_bytes())
            self.assertGreater(r.count("launch"), good.count("launch"))
        else:
            self.drawing_refused(r, "too many triangles", kept=kept)
        for fault in ("counts@1=4294967295", "counts@2=4294967295", "counts@3=1073741824", "counts@1+=300000"):
            self.drawing_refused(self.render(self.maker, "--gpu", "--fast", BLEEDNER_STANDIN_FAULT=fault), "too many triangles|do not fit", kept=kept)

    # ---- --better, with kernels of its own.
    def better(self, api, scene="room", *how, spp=16, **env):
        return self.render(api, *(how or ("--gpu",)), "--better", scene=scene, spp=spp, **env)

    def taught(self, api, scene="room", **env):
        """A good picture, whose first samples have taught the others. Skips the test if the program has no --better on cards."""
        r = self.better(api, scene, BLEEDNER_STANDIN_GUARD=1, BLEEDNER_GPU_TIMES=1, **env)
        if r.code and "--better" in r.text or not r.code and not r.count("load .* the set better"):
            self.skipTest("no --better on the card here")
        self.sane(r)
        self.assertEqual(r.code, 0, r.text)
        self.assertGreater(r.count("function bleedner_trace.* for --better"), 0)
        return r

    @staticmethod
    def unpacked(path):
        """The bytes of a PNG with 8 bits, rows without their filters."""
        b, at, data = path.read_bytes(), 8, b""
        while at < len(b):
            n, kind = struct.unpack_from(">I4s", b, at)
            if kind == b"IHDR":
                w, h, _, colour = struct.unpack_from(">IIBB", b, at + 8)
            elif kind == b"IDAT":
                data += b[at + 8:at + 8 + n]
            at += 12 + n
        data, each, rows, last = zlib.decompress(data), {2: 3, 6: 4}[colour], [], bytes(w * 4)
        for y in range(h):
            f, row = data[y * (w * each + 1)], bytearray(data[y * (w * each + 1) + 1:(y + 1) * (w * each + 1)])
            for i in range(len(row)):
                a, up, c = row[i - each] if i >= each else 0, last[i], last[i - each] if i >= each else 0
                if f == 4:
                    e = a + up - c
                    best = min((abs(e - a), 0, a), (abs(e - up), 1, up), (abs(e - c), 2, c))[2]
                row[i] = row[i] + (0, a, up, (a + up) // 2, best if f == 4 else 0)[f] & 255
            rows.append(row)
            last = row
        return w, h, each, rows

    def alike(self, one, two, light, areas):
        """Two pictures with other noise: how bright they are in all, and in squares of 12 pixels."""
        (w, h, each, a), (*_, b) = self.unpacked(one), self.unpacked(two)
        ratio = sum(map(sum, b)) / sum(map(sum, a))
        off = [sum(b[y + j][(x + i) * each + c] - a[y + j][(x + i) * each + c] for j in range(12) for i in range(12)) / 144
               for y in range(0, h - 11, 12) for x in range(0, w - 11, 12) for c in range(3)]
        self.assertLess(abs(ratio - 1), light)
        self.assertLess((sum(d * d for d in off) / len(off)) ** 0.5, areas)

    def test_better_as_the_cpu_does_it(self):
        for scene, words, areas in (("room", "samples have taught the others", 2.5), ("open", "samples had nothing to teach", 0.7), ("roomblur", "", 3)):
            made = []
            for api in MAKERS:
                with self.subTest(api, scene=scene):
                    self.taught(api)
                    r = self.better(api, scene, spp=64, size="192x108", BLEEDNER_GPU_TIMES=1, BLEEDNER_STANDIN_GUARD=1, BLEEDNER_STANDIN_THREADS=6)
                    self.sane(r)
                    self.assertEqual(r.code, 0, r.text)
                    self.assertIn(words, r.text)
                    cpu = self.render(api, "--cpu", "--better", scene=scene, spp=64, size="192x108")
                    self.assertEqual((cpu.code, cpu.count("launch")), (0, 0), cpu.text)
                    self.alike(cpu.out, r.out, 0.01, areas)
                    made.append(r.out.read_bytes())
            self.assertEqual(len(set(made)), 1, "hip and cuda differ")

    def test_better_in_small_pieces(self):
        for api in MAKERS:
            for scene in ("room", "roomblur"):
                good = self.taught(api, scene)
                for env in ({"BLEEDNER_GPU_SLICE": 1}, {"BLEEDNER_GPU_SLICE": 5}, {"BLEEDNER_STANDIN_THREADS": 1}, {"BLEEDNER_STANDIN_FAULT": "wait=slow20"}):
                    with self.subTest(api, scene=scene, **env):
                        r = self.better(api, scene, **env)
                        self.sane(r)
                        self.assertEqual((r.code, r.out.read_bytes()), (0, good.out.read_bytes()), r.text)

    def test_better_without_the_drivers_memory(self):
        for api in MAKERS:
            good = self.taught(api)
            r = self.better(api, BLEEDNER_STANDIN_WITHOUT=self.NONE[api], BLEEDNER_STANDIN_GUARD=1)
            self.sane(r)
            self.assertEqual((r.code, r.out.read_bytes()), (0, good.out.read_bytes()), r.text)

    def better_fails(self, api, *words, **env):
        """--gpu: an error. A card if there is one: the CPU's picture, with --better."""
        self.refused(self.better(api, **env), *words)
        r = self.better(api, "room", "--better", BLEEDNER_GPU=1, **env)
        self.fell_back(r, *words, files=True)
        if "better" not in self.known:
            self.known["better"] = self.render("hip", "--cpu", "--better", scene="room", spp=16).out.read_bytes()
        self.assertEqual(r.out.read_bytes(), self.known["better"])

    def test_the_lessons_do_not_arrive(self):
        """The counters are cleared, read back, and what was learnt is sent: 17, 17 and 8.5 MB in pieces of 4."""
        for api in MAKERS:
            good = self.taught(api)
            for call, more in (("upload", 5 + 3), ("download", 5)):
                all_ = [s for s in good.log if re.search(rf" {call} \d+ bytes", s)]
                big = [k for k, s in enumerate(all_, 1) if "4194304" in s]
                self.assertGreaterEqual(len(big), more - 2, f"{call}: the lessons are not there")
                for k in sorted({big[0], big[1], big[len(big) // 2], big[-1], big[-1] + 1}):
                    if k <= len(all_):
                        with self.subTest(api, call=call, k=k):
                            self.better_fails(api, "\\(error 999 ", BLEEDNER_STANDIN_FAULT=f"{call}@{k}=999")
                if call == "upload":
                    for k in (big[0], big[-1]):
                        with self.subTest(api, hang=k):
                            self.better_fails(api, "has not answered for", BLEEDNER_GPU_PATIENCE=0.3, BLEEDNER_STANDIN_FAULT=f"upload@{k}=hang")

    def test_no_room_for_the_lessons(self):
        for api in MAKERS:
            good = self.taught(api)
            blocks = [int(m[1]) for s in good.log if (m := re.search(r" alloc (\d+) bytes", s))]
            k = next(i for i, n in enumerate(blocks, 1) if n > 25000000)
            with self.subTest(api, k=k):
                self.better_fails(api, "no room for .*\\(error 2 ", BLEEDNER_STANDIN_FAULT=f"alloc@{k}+=2")
                self.better_fails(api, "no room for .*\\(error 2 ", BLEEDNER_STANDIN_MB=20)

    def test_better_with_calls_that_fail(self):
        for api in MAKERS:
            n = self.taught(api).count("launch")
            for fault in ("launch@1=719", "wait@2=702", f"launch@{n // 2}=719", f"lost@{n // 2}=709"):
                with self.subTest(api, fault=fault):
                    self.better_fails(api, "\\(error ", BLEEDNER_STANDIN_FAULT=fault)
            # The last launch: how many there are goes by how long they take, so on a busy machine the next run may have fewer.
            for left in range(5, -1, -1):
                try:
                    self.better_fails(api, "\\(error ", BLEEDNER_STANDIN_FAULT=f"lost@{self.taught(api).count('launch')}=709")
                    break
                except Missed:
                    if not left:
                        raise
            self.better_fails(api, "has not answered for", BLEEDNER_GPU_PATIENCE=0.3, BLEEDNER_STANDIN_FAULT="launch@2=hang")

    # ---- Two passes, the second where the noise is: what every picture with the denoiser gets.
    def spread(self, api, scene="closed", *how, spp=48, size="96x64", **env):
        return self.render(api, *(how or ("--gpu",)), scene=scene, spp=spp, size=size, **env)

    def test_two_passes_look_as_the_cpus(self):
        """As bright as the CPU's in squares of 12 pixels, with fewer samples than all would get, and in both makers' calls the same bytes."""
        for scene, areas in (("closed", 3), ("product", 2), ("clearproduct", 4)):
            made = set()
            for api in MAKERS:
                with self.subTest(api, scene=scene):
                    r = self.spread(api, scene, spp=64, size="192x108", BLEEDNER_GPU_TIMES=1, BLEEDNER_STANDIN_GUARD=1, BLEEDNER_STANDIN_THREADS=3)
                    self.sane(r)
                    self.assertEqual(r.code, 0, r.text)
                    self.assertLess(float(re.search(r"([\d.]+) samples a pixel, spread by noise", r.text)[1]), 64)
                    self.alike(self.render(api, "--cpu", scene=scene, spp=64, size="192x108").out, r.out, 0.02, areas)
                    made.add(r.out.read_bytes())
            self.assertEqual(len(made), 1, "hip and cuda differ")

    def test_two_passes_in_small_pieces(self):
        for api in MAKERS:
            for scene in ("closed", "product", "clearproduct"):
                good = self.spread(api, scene, BLEEDNER_STANDIN_GUARD=1)
                self.sane(good)
                self.assertEqual(good.code, 0, good.text)
                for env in ({}, {"BLEEDNER_GPU_SLICE": 1}, {"BLEEDNER_STANDIN_THREADS": 1}, {"BLEEDNER_STANDIN_FAULT": "wait=slow20"}):
                    with self.subTest(api, scene=scene, **env):
                        r = self.spread(api, scene, **env)
                        self.sane(r)
                        self.assertEqual((r.code, r.out.read_bytes()), (0, good.out.read_bytes()), r.text)

    def test_two_passes_in_odd_sizes(self):
        """Tiles that the picture ends in, and pictures smaller than one."""
        for api in MAKERS:
            for size in ("1x1", "7x5", "9x8", "65x33"):
                for spp in (4, 5, 16):
                    with self.subTest(api, size=size, spp=spp):
                        r = self.spread(api, "product", "--gpu", "--adaptive", size=size, spp=spp, BLEEDNER_STANDIN_GUARD=1)
                        self.sane(r)
                        self.assertEqual(r.code, 0, r.text)

    def test_specks_get_the_same_everywhere(self):
        """Where a few samples cannot tell where the noise is, the others are not spread by them, until there are many."""
        for spp, words in ((16, "in specks: the same samples for all"), (48, "spread by noise")):
            r = self.spread("hip", "specks", "--gpu", "--adaptive", spp=spp, BLEEDNER_GPU_TIMES=1)
            self.sane(r)
            self.assertEqual(r.code, 0, r.text)
            self.assertIn(words, r.text)

    def test_two_passes_with_calls_that_fail(self):
        """Its copies and launches: an error with --gpu, the CPU's picture with BLEEDNER_GPU=1."""
        cpu = self.spread("hip", "closed", "--cpu").out.read_bytes()
        for api in MAKERS:
            good = self.spread(api)
            for call in ("upload", "download", "launch", "alloc"):
                n = good.count(call)
                self.assertGreater(n, 2)
                for k in sorted({n - 1, n - 2, n // 2}):
                    fault = f"{call}@{k}={2 if call == 'alloc' else 999}"
                    with self.subTest(api, fault=fault):
                        r = self.spread(api, BLEEDNER_STANDIN_FAULT=fault)
                        if r.code == 0 and (call == "alloc" or good.count(call) != r.count(call)):
                            continue  # what this picture does not use has made room, or it was cut into fewer launches
                        self.sane(r)
                        self.assertEqual(r.code, 1, r.text)
                        r = self.render(api, scene="closed", spp=48, size="96x64", BLEEDNER_GPU=1, BLEEDNER_STANDIN_FAULT=fault)
                        if "did not" not in r.text:
                            continue  # cut into fewer launches, as it took another time
                        self.assertEqual((r.code, r.out.read_bytes()), (0, cpu), r.text)

    def test_what_has_no_second_pass(self):
        note = "note: on the card, --adaptive does nothing for fur and weather, without the denoiser, and on Macs"
        for scene, said in (("fur", 1), ("rain", 1), ("open", 1), ("product", 0)):
            with self.subTest(scene):
                r, plain = self.spread("hip", scene, "--gpu", "--adaptive", spp=8), self.spread("hip", scene, spp=8)
                self.sane(r)
                self.assertEqual((r.code, r.text.count(note), plain.text.count(note)), (0, said, 0), r.text)
                if said:
                    self.assertEqual(r.out.read_bytes(), plain.out.read_bytes())

    def test_few_samples_are_even(self):
        """Below 48 samples there is one pass, unless --adaptive asks for two."""
        for spp, how, two in ((47, ("--gpu",), False), (48, ("--gpu",), True), (16, ("--gpu", "--adaptive"), True)):
            with self.subTest(spp=spp, how=how):
                r = self.spread("hip", "closed", *how, spp=spp, BLEEDNER_GPU_TIMES=1)
                self.sane(r)
                self.assertEqual((r.code, "spread by noise" in r.text), (0, two), r.text)

    def test_better_without_its_kernels(self):
        self.taught("hip")
        whole = KERNELS.read_bytes()
        n, = struct.unpack_from("<I", whole, 16)
        b = bytearray(whole)
        for i in range(n):
            at = 32 + ENTRY * i
            if b[at:at + 8].rstrip(b"\0") == b"better":
                b[at:at + 8] = b"bitter".ljust(8, b"\0")
        struct.pack_into("<I", b, 24, zlib.crc32(b[:24] + b[32:32 + ENTRY * n]))
        path = WORK / "worse.kernels"
        path.write_bytes(b)
        for api in MAKERS:
            self.better_fails(api, "kernels", BLEEDNER_GPU_KERNELS=path)
            self.assertEqual(self.render(api, "--gpu", scene="room", BLEEDNER_GPU_KERNELS=path).code, 0)

    def test_fur_and_weather_go_without_better(self):
        """They keep their own kernels, and it is said once, for a film too. The exposure is fixed: --better measures it in another way."""
        for scene in ("fur", "rain", "furfilm", "blur"):
            (WORK / f"fixed{scene}.pipe").write_text(SCENES[scene] + 'render(tonemap="none", exposure=0)\n')
        note = "note: on the card, fur, weather and frosted glass are rendered without --better"
        for api in MAKERS:
            self.taught(api)
            for scene, name in (("fur", "bleedner_trace_fur"), ("rain", "bleedner_trace_air"), ("furfilm", "bleedner_trace_fur"), ("blur", None)):
                with self.subTest(api, scene=scene):
                    r, plain = self.better(api, "fixed" + scene, spp=4), self.render(api, "--gpu", scene="fixed" + scene)
                    self.sane(r)
                    self.assertEqual((r.code, r.err.count(note), plain.err.count(note)), (0, int(name is not None), 0), r.text)
                    self.assertEqual(r.files, plain.files)
                    self.assertEqual(r.count("load .* the set better"), int(name is None))
                    if name:
                        self.assertGreater(r.count(f"launch \\d+ {name} "), 0)
                        for f in r.files:
                            self.assertEqual((r.out.parent / f).read_bytes(), (plain.out.parent / f).read_bytes())

    # ---- bleedner devices --check.
    def check(self, *how, lib=LIB, api="hip", home=None, **env):
        d = Path(tempfile.mkdtemp(dir=self.room.name))
        before = set(Path("/tmp").glob("bleedner-check-*"))
        r = subprocess.run([env.pop("bleedner", BLEEDNER), "devices", "--check", *how], text=True, capture_output=True, timeout=LIMIT, cwd=home or d,
                           env={**self.env(api, d / "log", {"BLEEDNER_STANDIN_THREADS": 8, **env}), "BLEEDNER_GPU_LIB": str(lib), **({"HOME": str(home)} if home else {})})
        r.log = (d / "log").read_text().splitlines() if (d / "log").exists() else []
        if r.returncode and "--check" in r.stderr and "ok" not in r.stdout and "WRONG" not in r.stdout and "system:" not in r.stdout:
            self.skipTest("this program has no devices --check")
        self.assertIn(r.returncode, (0, 1), r.stdout + r.stderr)
        # Other tests at the same time have such folders too, for as long as a run may take. One that stays longer was left.
        new, end = set(Path("/tmp").glob("bleedner-check-*")) - before, time.time() + LIMIT + 30
        while any(p.exists() for p in new) and time.time() < end:
            time.sleep(0.1)
        self.assertFalse([p for p in new if p.exists()], "its folder was left behind")
        r.marks = [s.split()[0] for s in r.stdout.splitlines() if s.startswith(("ok ", "WRONG ", "skip "))]
        return r

    def test_check_passes_a_good_card(self):
        for api in MAKERS:
            r = self.check(api=api)
            self.assertEqual((r.returncode, r.marks), (0, ["ok"] * 10), r.stdout + r.stderr)
            self.assertIn("\nPASSED\n", r.stdout)
            self.assertTrue(any("launch" in s and "bleedner_stream_" in s for s in r.log), "no queues ran")
            self.assertTrue(any("launch" in s and "bleedner_trace_fur" in s for s in r.log))
            self.assertTrue(any("launch" in s and "draw_" in s for s in r.log), "nothing was drawn")

    def test_check_finds_a_wrong_card(self):
        self.check()
        a = "float3 t = finish_tone(c"
        for name, b, all_wrong in (("bright", a + " * 1.15f", True), ("square", "float3 t = finish_tone((p.x / 8u == 9u && p.y / 8u == 9u ? float3(1e3f) : c)", False)):
            with self.subTest(name):
                d = WORK / name
                shutil.copytree(build.KERNELS.parent, d)
                f = d / "metal/shaders/Finish.metal"
                text = f.read_text()
                self.assertEqual(text.count(a), 1)
                f.write_text(text.replace(a, b))
                r = self.check(lib=build.build(WORK / f"{name}.so", d / "gpu"))
                if all_wrong:
                    self.assertEqual((r.returncode, set(r.marks)), (1, {"WRONG"}), r.stdout)
                else:
                    self.assertTrue("WRONG" in r.marks or "lower than the" in r.stdout, r.stdout)
                    self.assertEqual(r.returncode, int("WRONG" in r.marks), r.stdout)

    def test_check_ends_when_the_card_does_not_work(self):
        self.check()
        for most, env in ((2, {"BLEEDNER_GPU_PATIENCE": 1, "BLEEDNER_STANDIN_FAULT": "launch@3=hang"}), (2, {"BLEEDNER_GPU_PATIENCE": 1, "BLEEDNER_STANDIN_FAULT": "launch@3=hang,exit=hang"}),
                          (3, {"BLEEDNER_STANDIN_FAULT": "lost@20=709"}), (2, {"BLEEDNER_STANDIN_FAULT": "load@1+=209"})):
            with self.subTest(**env):
                start = time.time()
                r = self.check(**env)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertNotIn("PASSED", r.stdout)
                self.assertTrue(1 <= r.marks.count("WRONG") <= most, r.stdout)
                self.assertLess(time.time() - start, 30)
                self.assertIn("issue", r.stdout + r.stderr)

    def test_check_says_what_is_missing(self):
        """That is no fault of the card: no scene is tried, and nobody is asked for an issue."""
        self.check()
        (WORK / "cut.kernels").write_bytes(KERNELS.read_bytes()[:5000])
        flipped = bytearray(KERNELS.read_bytes())
        flipped[40] ^= 1
        (WORK / "flipped.kernels").write_bytes(flipped)
        file = "Nothing checked yet: .*bleedner-gpu.kernels"
        for want, how, env in ((file, (), {"BLEEDNER_GPU_KERNELS": "/nonexistent/a.kernels"}), (file, (), {"BLEEDNER_GPU_KERNELS": WORK / "cut.kernels"}),
                               (file, (), {"BLEEDNER_GPU_KERNELS": WORK / "flipped.kernels"}), ("Nothing checked yet: .*gpu/build.py", (), {"BLEEDNER_STANDIN_KIND": "gfx9999"}),
                               ("Nothing to check: ", (), {"BLEEDNER_STANDIN_CARDS": 0}), ("Nothing to check: ", (), {"lib": "/nonexistent/lib.so"}),
                               ("Nothing to check: ", (), {"BLEEDNER_STANDIN_WITHOUT": "hipMalloc"}), ("there is no device 7: ", ("7",), {}), ("Not checked to the end: .*no room for .*try again", (), {"BLEEDNER_STANDIN_FAULT": "alloc=2"})):
            with self.subTest(want, **env):
                r = self.check(*how, **env)
                text = r.stdout + r.stderr
                self.assertEqual((r.returncode, r.marks), (1, []), text)
                self.assertRegex(text, re.compile(want, re.S))
                self.assertNotRegex(text, "(?i)wrong|issue|passed")
                self.assertFalse(any("launch" in s for s in r.log))

    def test_check_tells_nothing_of_the_user(self):
        """What it prints is made to be posted: no part of a folder's name, with spaces or not."""
        self.check()
        d = Path(self.room.name) / "Qzxname Wvbqk's" / "jyqx pkzw files" / "Ünqzal, Xq: x"
        d.mkdir(parents=True)
        shutil.copy(BLEEDNER, d / "bleedner")
        shutil.copy(KERNELS, d / "bleedner-gpu.kernels")
        shutil.copy(LIB, d / "libkqwz stand-in.so")
        broken = d / "vqkx broken.kernels"
        broken.write_bytes(KERNELS.read_bytes()[:1000])
        for env in ({}, {"BLEEDNER_GPU_KERNELS": d / "bleedner-gpu.kernels"}, {"BLEEDNER_GPU_KERNELS": d / "none here.kernels"}, {"BLEEDNER_GPU_KERNELS": broken}, {"BLEEDNER_GPU_KERNELS": d},
                    {"BLEEDNER_STANDIN_CARDS": 0}, {"BLEEDNER_STANDIN_FAULT": "load=200"}, {"BLEEDNER_STANDIN_FAULT": "wait@3=702"}, {"lib": d / "no such.so"}, {"lib": broken}):
            for bleedner in (BLEEDNER, d / "bleedner"):
                with self.subTest(bleedner=bleedner.parent.name[:5], **env):
                    r = self.check(bleedner=bleedner, home=d, **{"lib": d / "libkqwz stand-in.so", **env})
                    text = r.stdout + r.stderr
                    for word in ("qzxname", "wvbqk", "jyqx", "pkzw", "nqzal", "xq:", self.room.name.lower(), str(WORK).lower()):
                        self.assertNotIn(word, text.lower())

    # ---- A card that never answers.
    def test_a_launch_that_never_ends_can_be_stopped(self):
        # A launch that hangs has a limit, but these calls of a driver cannot be left.
        for call in ("launch@2", "wait@1", "alloc@3", "load@1", "upload@2", "download@1", "host@1"):
            scene = "large" if call == "host@1" else "plain"
            if scene == "large" and not self.render("hip", "--gpu", scene=scene).count("host \\d+ bytes"):
                continue  # an older program
            for sig in (signal.SIGINT, signal.SIGTERM):
                with self.subTest(call, sig=sig), tempfile.TemporaryDirectory(dir=self.room.name) as d:
                    log = Path(d) / "log"
                    p = subprocess.Popen([BLEEDNER, "render", "-q", "--gpu", "--size", "96x54", "--spp", "4", "--out", f"{d}/a.png", WORK / f"{scene}.pipe"], stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, env=self.env("hip", log, {"BLEEDNER_STANDIN_FAULT": f"{call}=hang"}),
                                         # A shell's job in the background has Ctrl-C ignored, and so would this program.
                                         preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))
                    try:
                        end = time.time() + 20
                        while not (log.exists() and "hangs" in log.read_text()):
                            self.assertLess(time.time(), end, "never came to the call that hangs")
                            time.sleep(0.02)
                        p.send_signal(sig)
                        self.assertNotEqual(p.wait(5), 0)
                    finally:
                        p.kill()
                        p.communicate()
                    self.assertFalse(Path(d, "a.png").exists())

    def test_a_launch_that_never_ends_is_given_up(self):
        """Even if the library would then hang in its own cleanup."""
        for more in ("", ",exit=hang"):
            for k in (1, 2, 4):
                with self.subTest(k=k, more=more):
                    self.both("has not answered for", BLEEDNER_GPU_PATIENCE=0.3, BLEEDNER_STANDIN_FAULT=f"launch@{k}=hang{more}")
        r = self.render("hip", scene="film", BLEEDNER_GPU_PATIENCE=0.3, BLEEDNER_STANDIN_FAULT="launch@14=hang")
        self.fell_back(r, "has not answered for", files=True)
        self.assertEqual(len(r.files), 3)

    def test_a_driver_without_a_query_waits_as_upstream(self):
        r = self.render("hip", "--gpu", BLEEDNER_STANDIN_WITHOUT="hipStreamQuery")
        self.sane(r)
        self.assertEqual(r.code, 0, r.text)

    def test_a_slow_card_is_no_fault(self):
        r = self.render("hip", "--gpu", BLEEDNER_STANDIN_FAULT="wait@1=slow1500")
        self.sane(r)
        self.assertEqual(r.code, 0, r.text)


def for_cuda(test):
    def run(self):
        self.maker = "cuda"
        test(self)
    run.__doc__ = test.__doc__
    return run


for name in [n for n in vars(Faults) if n.startswith("test_") and re.search("draw", n)]:
    setattr(Faults, name + "_cuda", for_cuda(getattr(Faults, name)))


def everything():
    """Each test in a process of its own, several at a time."""
    names = [f"{c.__name__}.{n}" for c in (StandIn, Faults) for n in unittest.defaultTestLoader.getTestCaseNames(c)]

    def one(name):
        start = time.time()
        r = subprocess.run([sys.executable, __file__, name], text=True, errors="replace", capture_output=True, env={**os.environ, "STANDIN": str(LIB)})
        word = "FAILED" if r.returncode else "skipped" if "skipped=" in r.stderr else "ok"
        print(f"{word:8}{time.time() - start:6.1f} s  {name}", flush=True)
        return name, word, r.stderr

    with ThreadPoolExecutor(int(os.environ.get("JOBS", 8))) as pool:
        done = list(pool.map(one, names))
    bad = [d for d in done if d[1] == "FAILED"]
    for name, _, text in bad:
        print(f"\n==== {name}\n{text}")
    print(f"{len(done)} tests, {len(bad)} failed, {sum(d[1] == 'skipped' for d in done)} skipped")
    return bool(bad)


if __name__ == "__main__":
    if sys.argv[1:]:
        unittest.main()
    sys.exit(everything())
