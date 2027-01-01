#!/usr/bin/env python3
"""The Windows program on Linux, in Wine, beside the Linux program of the same source. No card and no window are used.

    BLEEDNER=path/to/bleedner BLEEDNER_EXE=path/to/bleedner.exe WINE="wine" python3 tests/windows/test_windows.py [-v]

WINE may be a wrapper; it has to see / as drive Z:, as Wine does by itself, and to hand on the environment. SDL names the SDL3.dll of an
official SDL3-...-win32-x64.zip, STANDIN a stand-in made with tests/gpu/standin/build.py --windows, and BLEEDNER_KERNELS its
bleedner-gpu.kernels: what needs one of them is skipped without it."""
import json, os, re, shlex, shutil, subprocess, tempfile, unittest
from pathlib import Path

BLEEDNER, EXE = (Path(os.environ[k]).resolve() for k in ("BLEEDNER", "BLEEDNER_EXE"))
WINE = shlex.split(os.environ.get("WINE", "wine"))
SDL, STANDIN, KERNELS = (os.environ.get(k) for k in ("SDL", "STANDIN", "BLEEDNER_KERNELS"))
CLEAN = {k: v for k, v in os.environ.items() if not k.startswith(("BLEEDNER", "SDL", "STANDIN"))}
SCENE = """a = box(1, 1, 1, at=(0,0,0.5)) | bevel(all, 0.05) | mat("clay", color=(0.8,0.2,0.1))
b = sphere(0.3, segs=32, at=(1.2,0,0.3)) | mat("glass")
c = cyl(0.2, 0.8, at=(-1,0,0.4), segs=24) | cut(box(0.2,1,0.3,at=(-1,0,0.8))) | mat("steel")
camera((3,-4,2.5), (0.3,0,0.4), fov=35)
"""


class Test(unittest.TestCase):
    def setUp(self):
        room = tempfile.TemporaryDirectory(prefix="bleedner-windows-")
        self.addCleanup(room.cleanup)
        # Spaces and letters beyond ASCII, as in the names of people.
        top = Path(room.name).resolve()  # a Mac has its folder for such things behind a link
        self.home, self.dir = top / "program of Zoë", top / "scenes ж"
        self.home.mkdir()
        self.dir.mkdir()
        shutil.copy(EXE, self.home / "bleedner.exe")
        (self.dir / "a.pipe").write_text(SCENE)

    def run_it(self, *words, exe=True, **env):
        r = subprocess.run([*(WINE + [self.home / "bleedner.exe"] if exe else [BLEEDNER]), *words], cwd=self.dir, capture_output=True, timeout=100,
                           env={**CLEAN, "BLEEDNER_CACHE": "off", **env})
        return r.returncode, (r.stdout + r.stderr).decode(errors="replace")

    def good(self, *words, **more):
        code, text = self.run_it(*words, **more)
        self.assertEqual(code, 0, text)
        return text

    def test_the_same_bytes_as_on_linux(self):
        for name, words in {"a.glb": ["eval"], "a.stl": ["eval"], "a.obj": ["eval"], "fast.png": ["render", "--fast", "--size", "320x200"],
                            "traced.png": ["render", "--size", "160x100", "--spp", "16"]}.items():
            with self.subTest(name):
                self.good(*words, "--out", name, "a.pipe")
                one = (self.dir / name).read_bytes()
                self.good(*words, "--out", name, "a.pipe", exe=False)
                self.assertEqual(one, (self.dir / name).read_bytes())

    def test_paths_with_backslashes(self):
        (self.dir / "sub").mkdir()
        shutil.copy(self.dir / "a.pipe", self.dir / "sub/b.pipe")
        self.good("eval", "--out-dir", "sub", "--ext", "glb", "sub\\b.pipe")
        self.assertTrue((self.dir / "sub/b.glb").exists(), sorted(self.dir.rglob("*")))

    def test_without_a_driver(self):
        code, text = self.run_it("devices")
        self.assertEqual(code, 0, text)
        self.assertRegex(text, "NVIDIA: no nvcuda.dll on this machine")
        self.assertRegex(text, "AMD: no amdhip64_7.dll on this machine")
        code, text = self.run_it("render", "--gpu", "--size", "64x40", "--out", "a.png", "a.pipe")
        self.assertEqual(code, 1, text)
        self.assertIn("--cpu", text)
        self.assertFalse((self.dir / "a.png").exists())
        text = self.good("render", "--size", "1280x720", "--spp", "1", "--out", "a.png", "a.pipe", BLEEDNER_GPU="1")
        self.assertIn("rendering on the CPU, because", text)

    def test_without_sdl(self):
        code, text = self.run_it("view", "--cpu", "a.pipe")
        self.assertEqual(code, 1, text)
        self.assertRegex(text, "SDL3.dll beside bleedner.exe.*github.com/libsdl-org/SDL/releases")

    @unittest.skipUnless(SDL and STANDIN, "no SDL or no STANDIN")
    def test_libraries_in_the_current_folder_are_not_loaded(self):
        shutil.copy(SDL, self.dir / "SDL3.dll")
        for name in ("nvcuda.dll", "amdhip64_7.dll", "amdhip64_6.dll", "amdhip64.dll"):
            shutil.copy(STANDIN, self.dir / name)
        self.assertNotIn("stand-in", self.good("devices"))
        self.assertIn("needs SDL 3", self.run_it("view", "--cpu", "a.pipe", SDL_VIDEO_DRIVER="dummy")[1])

    @unittest.skipUnless(SDL, "no SDL")
    def test_sdl_in_path(self):
        (self.dir / "lib").mkdir()
        shutil.copy(SDL, self.dir / "lib/SDL3.dll")
        # WINEPATH is put before PATH in Wine. A folder that is no whole path is left out.
        for path, found in {"Z:" + str(self.dir / "lib").replace("/", "\\"): True, "lib": False, ".\\lib": False}.items():
            with self.subTest(path):
                r = subprocess.run([*WINE, self.home / "bleedner.exe", "view", "--play", "--cpu", "--size", "320x200", "a.pipe"], cwd=self.dir, input=b"close\n", capture_output=True,
                                   timeout=60, env={**CLEAN, "BLEEDNER_CACHE": "off", "SDL_VIDEO_DRIVER": "dummy", "SDL_RENDER_DRIVER": "software", "WINEPATH": path})
                self.assertEqual(b"needs SDL 3" not in r.stderr, found, r.stderr[-600:])

    @unittest.skipUnless(SDL, "no SDL")
    def test_sdl_beside_the_program(self):
        shutil.copy(SDL, self.home / "SDL3.dll")
        r = subprocess.run([*WINE, self.home / "bleedner.exe", "view", "--play", "--cpu", "--size", "320x200", "a.pipe"], cwd=self.dir, input=b"drawn\nstate\nclose\n",
                           capture_output=True, timeout=100, env={**CLEAN, "BLEEDNER_CACHE": "off", "SDL_VIDEO_DRIVER": "dummy", "SDL_RENDER_DRIVER": "software"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertRegex(r.stdout.decode(), r'"w":320,"h":200')

    @unittest.skipUnless(STANDIN and KERNELS, "no STANDIN or no BLEEDNER_KERNELS")
    def test_the_stand_in(self):
        # The kernels are found beside the program, whose folder is not in ASCII.
        shutil.copy(KERNELS, self.home / "bleedner-gpu.kernels")
        shutil.copy(STANDIN, self.home / "driver ж.dll")
        for api, maker in {"hip": "AMD", "cuda": "NVIDIA"}.items():
            with self.subTest(api):
                text = self.good("render", "--gpu", "--size", "96x54", "--spp", "4", "--out", "a.png", "a.pipe", BLEEDNER_GPU_API=api, BLEEDNER_GPU_LIB=str(self.home / "driver ж.dll"))
                self.assertRegex(text, f'backend=gpu.*device="{maker} stand-in')

    def test_mcp_stays_in_its_folder(self):
        work, out = self.dir / "work", self.dir / "work2"
        for d in (work / "a", out):
            d.mkdir(parents=True)
        (out / "secret.pipe").write_text('print("SECRET")')
        (work / "a/in.pipe").write_text('a = box(1)')
        # Links as Windows has them: Wine shows those of Linux as plain folders.
        made = subprocess.run([*WINE, "cmd", "/c", "mklink /J door ..\\work2 & mklink /D door2 ..\\work2 & mklink hole.pipe ..\\work2\\secret.pipe"], cwd=work, capture_output=True, env=CLEAN)
        # On the disk their names have a mark of Wine's behind them.
        self.assertEqual(sum(n.startswith(("door", "hole")) for n in os.listdir(work)), 3, made)
        whole = "Z:" + str(out).replace("/", "\\")
        inside = "Z:" + str(work).replace("/", "\\")
        bad = ["..\\x.glb", "../x.glb", "a\\..\\..\\x.glb", "a/..\\../x.glb", whole + "\\x.glb", whole.replace("\\", "/") + "/x.glb", "\\x.glb", "/x.glb", "C:\\x.glb", "C:x.glb", "Z:x.glb", "z:..\\x.glb",
               "\\\\server\\share\\x.glb", "//server/share/x.glb", "\\\\?\\" + whole + "\\x.glb", "\\\\.\\" + whole + "\\x.glb", "\\??\\" + whole + "\\x.glb", inside + "2\\x.glb", "..\\work2\\x.glb",
               "NUL", "nul.glb", "CON.glb", "a\\COM1.glb", "aux/x.glb", "CONOUT$", "LPT1 .glb", "x.glb.", "x.glb ", ".. \\x.glb", "a\\.. \\.. \\x.glb", "...\\x.glb", "a\\in.pipe:x.glb", "a:x\\y.glb",
               "x.glb::$DATA", "a::$INDEX_ALLOCATION\\x.glb", "door\\x.glb", "door/x.glb", "door2\\x.glb", "", ".", "\\", "a\\", "x?.glb", "x\0.glb"]
        good = ["ok.glb", "a\\ok.glb", "a/ok2.glb", ".\\a\\..\\ok3.glb", inside + "\\ok4.glb", "ж b.glb", "console.glb"]
        asks = [("export", {"script": "a = box(1)", "out": p}) for p in bad + good]
        asks += [("check", {"file": p}) for p in ("..\\work2\\secret.pipe", "door\\secret.pipe", "hole.pipe", whole + "\\secret.pipe", "CON", "a\\in.pipe", "a/in.pipe")]
        meta = {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}}
        lines = [json.dumps({"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": t, "arguments": a, "_meta": meta}}) for i, (t, a) in enumerate(asks)]
        before = {p for p in self.dir.rglob("*")}
        r = subprocess.run([*WINE, self.home / "bleedner.exe", "mcp"], cwd=work, input="\n".join(lines).encode() + b"\n", capture_output=True, timeout=140,
                           env={**CLEAN, "BLEEDNER_CACHE": "off"})
        said = {m["id"]: m["result"] for m in map(json.loads, r.stdout.decode().splitlines())}
        self.assertEqual(len(said), len(asks), r.stderr)
        fine = {p for _, a in asks[:len(bad) + len(good)] if (p := a["out"]) in good} | {"a\\in.pipe", "a/in.pipe"}
        for i, (tool, a) in enumerate(asks):
            p = a.get("out", a.get("file"))
            with self.subTest(tool, path=p):
                self.assertEqual(said[i]["isError"], p not in fine, said[i]["content"][0]["text"])
                self.assertNotIn("SECRET", said[i]["content"][0]["text"])
        new = {os.path.relpath(p, work) for p in self.dir.rglob("*") if p not in before and p.suffix != ".luau"}
        self.assertEqual(new, {"ok.glb", "a/ok.glb", "a/ok2.glb", "ok3.glb", "ok4.glb", "ж b.glb", "console.glb"})

    @unittest.skipUnless(STANDIN, "no STANDIN")
    def test_check_tells_nothing_of_the_user(self):
        text = self.run_it("devices", "--check", BLEEDNER_GPU_API="hip", BLEEDNER_GPU_LIB=STANDIN)[1]
        self.assertRegex(text, r"system: windows \d+\.\d+\.\d+, ")
        self.assertIn("kernels for the card are missing", text)
        self.assertIsNone(re.search(r"[A-Za-z]:[\\/]|Zoë|Users", text), text)


if __name__ == "__main__":
    unittest.main()
