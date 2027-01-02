#!/usr/bin/env python3
"""A package of a release on the system that it is for: unpacked as a user does it, in a folder with a space and a letter beyond ASCII.

    BLEEDNER=path/to/bleedner python3 tests/package/test_package.py --make DIR      the files to compare with, on Linux
    PACKAGE=bleedner-1.2.3-SYSTEM.zip REFERENCE=DIR python3 tests/package/test_package.py [-v]

BLEEDNER=program in place of PACKAGE tries a program alone. WINE="wine" runs a Windows program on Linux; the Windows that counts
is a real one. Needs Python 3.9 and no card: with a driver for one on the machine, test_without_a_card is skipped."""
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WINE = shlex.split(os.environ.get("WINE", ""))
CLEAN = {**{k: v for k, v in os.environ.items() if not k.startswith("BLEEDNER")}, "BLEEDNER_CACHE": "off"}
SCENE = """a = box(1, 1, 1, at=(0,0,0.5)) | bevel(all, 0.05) | mat("clay", color=(0.8,0.2,0.1))
b = sphere(0.3, segs=32, at=(1.2,0,0.3)) | mat("glass")
c = cyl(0.2, 0.8, at=(-1,0,0.4), segs=24) | cut(box(0.2,1,0.3,at=(-1,0,0.8))) | mat("steel")
camera((3,-4,2.5), (0.3,0,0.4), fov=35)
"""
# What is made on every system, and has to be the same to the byte.
JOBS = {
    "scene.glb": ["eval", "scene.pipe"],
    "scene.stl": ["eval", "scene.pipe"],
    "scene.obj": ["eval", "scene.pipe"],
    "scene.3mf": ["eval", "scene.pipe"],
    "scene.step": ["eval", "scene.pipe"],
    "fast.png": ["render", "--fast", "--size", "320x200", "scene.pipe"],
    "traced.png": ["render", "--size", "160x100", "--spp", "16", "scene.pipe"],
    "crate.glb": ["eval", "--roblox", "crate.pipe"],
    "house.glb": ["eval", "--scene", "house.pipe"],
    "house.png": ["render", "--size", "160x120", "--spp", "8", "house.pipe"],
}
ALSO = {"crate.glb": ["crate.luau"]}


def scripts(folder):
    (folder / "scene.pipe").write_bytes(SCENE.encode())
    for name in ("crate", "house"):
        # Git may have put the line ends of Windows into it.
        (folder / f"{name}.pipe").write_bytes((ROOT / f"examples/roblox/{name}.pipe").read_bytes().replace(b"\r\n", b"\n"))


def run(program, folder, *words, **more):
    return subprocess.run([*WINE, str(program), *words], cwd=folder, capture_output=True, timeout=300, env=CLEAN, **more)


def made(program, folder, name):
    r = run(program, folder, JOBS[name][0], "--out", name, *JOBS[name][1:])
    if r.returncode:
        raise AssertionError(f"{name}: {(r.stdout + r.stderr).decode(errors='replace')}")
    return {n: (folder / n).read_bytes() for n in [name, *ALSO.get(name, [])]}


class Package(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        room = tempfile.TemporaryDirectory(prefix="bleedner-package-")
        cls.addClassCleanup(room.cleanup)
        top = Path(room.name).resolve()
        cls.home, cls.work = top / "program of Zoë", top / "my scenes"
        cls.home.mkdir()
        cls.work.mkdir()
        scripts(cls.work)
        cls.top = None
        if "PACKAGE" not in os.environ:
            cls.program = Path(os.environ["BLEEDNER"]).resolve()
        else:
            package = Path(os.environ["PACKAGE"]).resolve()
            if package.suffix == ".zip":
                with zipfile.ZipFile(package) as z:
                    z.extractall(cls.home)
            else:
                subprocess.run(["tar", "-xzf", package, "-C", cls.home], check=True)
            cls.top = cls.home / re.sub(r"\.(zip|tar\.gz)$", "", package.name)
            cls.program = cls.top / ("bleedner.exe" if package.suffix == ".zip" else "bleedner")
        cls.windows = cls.program.suffix == ".exe"

    def good(self, *words, **more):
        r = run(self.program, self.work, *words, **more)
        text = (r.stdout + r.stderr).decode(errors="replace")
        self.assertEqual(r.returncode, 0, text)
        return text

    def named(self, path):
        """A path as a user of this system types it."""
        return ("Z:" if WINE else "") + str(path).replace("/", "\\") if self.windows else str(path)

    def test_what_is_in_it(self):
        if not self.top:
            self.skipTest("a program alone")
        self.assertEqual([p.name for p in self.home.iterdir()], [self.top.name])
        has = {p.relative_to(self.top).as_posix() for p in self.top.rglob("*") if p.is_file()} - {"bleedner-gpu.kernels"}
        end = ".txt" if self.windows else ""
        self.assertEqual(has, {self.program.name, "START.txt", "MCP.md", "SYNC.md", "Bleedner.rbxmx", f"LICENSE{end}", f"THIRD-PARTY{end or '.md'}",
                               *(f"examples/{p.name}" for p in (ROOT / "examples/roblox").glob("*.pipe"))})
        # The first picture that START.txt tells of.
        self.good("render", "--fast", "--out", "first.png", self.named(self.top / "examples/house.pipe"))

    def test_start(self):
        version = re.search(r'VERSION: str = "(.*)"', (ROOT / "src/cli.blood").read_text(encoding="utf-8"))[1]
        self.assertIn(version, self.good("version"))
        if self.top:
            self.assertIn(f"-{version}-", self.top.name)
            self.assertIn(f"Bleedner {version}:", (self.top / "START.txt").read_text(encoding="utf-8"))
        self.assertIn("box(", self.good("spec"))

    def test_the_same_bytes_as_on_linux(self):
        if "REFERENCE" not in os.environ:
            self.skipTest("no REFERENCE")
        reference = Path(os.environ["REFERENCE"])
        for name in JOBS:
            with self.subTest(name):
                for n, data in made(self.program, self.work, name).items():
                    self.assertTrue(data == (reference / n).read_bytes(), f"{n} is not as on Linux")

    def test_paths(self):
        there = self.work / "a folder" / "ж 1"
        there.mkdir(parents=True)
        shutil.copy(self.work / "scene.pipe", there / "my box.pipe")
        beside = Path("a folder", "ж 1")
        inside = (lambda p: str(p).replace("/", "\\")) if self.windows else str
        # From the folder where one works, and whole.
        self.good("eval", "--out", inside(beside / "out 1.glb"), inside(beside / "my box.pipe"))
        self.good("eval", "--out", self.named(there / "out 2.glb"), self.named(there / "my box.pipe"))
        self.good("eval", "--out-dir", inside(beside), "--ext", "obj", inside(beside / "my box.pipe"))
        self.assertEqual({p.name for p in there.iterdir()}, {"my box.pipe", "out 1.glb", "out 2.glb", "my box.obj"})
        self.assertEqual((there / "out 1.glb").read_bytes(), (there / "out 2.glb").read_bytes())
        self.good("render", "--fast", "--size", "64x40", "--out", self.named(there / "p 1.png"), self.named(there / "my box.pipe"))
        self.assertTrue((there / "p 1.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

    def test_lines_as_windows_ends_them(self):
        (self.work / "ends.pipe").write_bytes(SCENE.replace("\n", "\r\n").encode())
        self.good("eval", "--out", "ends.stl", "ends.pipe")
        self.good("eval", "--out", "plain.stl", "scene.pipe")
        self.assertEqual((self.work / "ends.stl").read_bytes(), (self.work / "plain.stl").read_bytes())
        # And a script from a pipe.
        self.assertIn('"watertight":true', self.good("eval", "--json", "-", input=b"p = box(1, 1, 1)\r\n"))

    def test_mcp(self):
        folder = self.work / "for agents"
        folder.mkdir()
        (self.work / "secret.pipe").write_bytes(b"a = box(1)\n")
        call = lambda tool, **a: ("tools/call", {"name": tool, "arguments": a})
        asks = [("initialize", {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}}), ("tools/list", {}),
                call("guide"), call("check", script=SCENE), call("check", script="a = nope(1)\n"), call("export", script=SCENE, out="a b.glb", save_script="a b.pipe"),
                call("render", script=SCENE, width=96, height=64, save="look.png"), call("check", file="a b.pipe"), call("inspect", file="a b.glb"),
                call("check", file="../secret.pipe"), call("check", file=self.named(self.work / "secret.pipe"))]
        if self.windows:
            asks += [call("check", file="..\\secret.pipe"), call("export", script=SCENE, out="..\\out.glb"), call("export", script=SCENE, out="C:out.glb")]
        lines = [{"jsonrpc": "2.0", "id": i, "method": m, "params": p} for i, (m, p) in enumerate(asks)]
        lines.insert(1, {"jsonrpc": "2.0", "method": "notifications/initialized"})
        r = run(self.program, self.work, "mcp", "--dir", self.named(folder), input="".join(json.dumps(x) + "\n" for x in lines).encode())
        self.assertEqual(r.returncode, 0, r.stderr)
        if not WINE:  # which says things of its own
            self.assertEqual(r.stderr, b"")
        self.assertNotIn(b"\r", r.stdout)
        got = [json.loads(x) for x in r.stdout.splitlines()]
        self.assertEqual([g["id"] for g in got], list(range(len(asks))))
        self.assertEqual(got[0]["result"]["serverInfo"]["name"], "bleedner")
        self.assertEqual({t["name"] for t in got[1]["result"]["tools"]}, {"guide", "edit", "check", "render", "motion", "export", "inspect"})
        self.assertEqual([g["result"]["isError"] for g in got[2:]], [False, False, True, False, False, False, False] + [True] * (len(asks) - 9), r.stdout)
        self.assertEqual({p.name for p in folder.iterdir()}, {"a b.glb", "a b.pipe", "look.png"})
        self.assertFalse((self.work / "out.glb").exists())

    def test_without_a_card(self):
        text = self.good("devices")
        if "no usable GPU" not in text and not re.search(r"no \S+ on this machine", text):
            self.skipTest("this machine has a driver")
        r = run(self.program, self.work, "render", "--gpu", "--size", "64x40", "--out", "card.png", "scene.pipe")
        text = (r.stdout + r.stderr).decode(errors="replace")
        if r.returncode == 0:
            self.skipTest("this machine has a card")
        self.assertEqual(r.returncode, 1, text)
        self.assertIn("no usable GPU", text)
        self.assertIn("--cpu", text)
        self.assertFalse((self.work / "card.png").exists())


if __name__ == "__main__":
    if sys.argv[1:2] == ["--make"]:
        out = Path(sys.argv[2])
        out.mkdir(parents=True)
        with tempfile.TemporaryDirectory() as d:
            scripts(Path(d))
            for job in JOBS:
                for n, data in made(Path(os.environ["BLEEDNER"]).resolve(), Path(d), job).items():
                    (out / n).write_bytes(data)
        print(f"{out}: {len(list(out.iterdir()))} files")
    else:
        unittest.main()
