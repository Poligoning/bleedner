#!/usr/bin/env python3
import json, os, pathlib, re, shutil, signal, subprocess, sys, tempfile, unittest
import xml.etree.ElementTree as xml
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from server import Server, write
HERE = pathlib.Path(__file__).resolve().parent
STUDIO = HERE.parents[1] / "studio"
HEADLESS = os.environ.get("RBX_HEADLESS") or shutil.which("rbx-headless")
CHAIR = '''units("stud")
seat = box(4, 4, 1) | move(0, 0, 3) | mat("wood", color="#a8763e")
leg = cylinder(0.5, 3) | move(1.5, 1.5, 1) | mat("steel", color="#808080")
back = box(4, 0.5, 4) | cut(box(2, 2, 2)) | move(0, 2, 5) | mat("glass", color="#a0c0ff")
bulb = sphere(0.5, segs=8) | move(0, 2, 8) | mat("glowing", color="#ffe2a8", emission=2)
group("Chair", ["seat", "leg"])
'''
STEPS = {
    "chair": CHAIR,
    "wider": CHAIR.replace("box(4, 4, 1)", "box(6, 4, 1)"),
    "broken": CHAIR + "x = bix(1, 1, 1)\n",
    "renamed": CHAIR.replace("leg", "foot"),
    "fewer": "\n".join(line for line in CHAIR.replace(', "leg"', "").split("\n") if not line.startswith(("leg", "bulb"))),
    "loose": "\n".join(line for line in CHAIR.split("\n") if not line.startswith("group")),
    "shifted": CHAIR.replace("move(0, 0, 3)", "move(0, 0, 4)").replace("move(1.5, 1.5, 1)", "move(1.5, 1.5, 2)").replace("move(0, 2, 5)", "move(0, 2, 6)"),
    "bricks": CHAIR.replace('mat("wood", color="#a8763e")', 'mat("x", shader="bricks")'),
}


def quoted(text):
    return "[=====[" + text + "]=====]"


@unittest.skipUnless(HEADLESS, "needs rbx-headless: RBX_HEADLESS=program when it is not on the PATH")
class Plugin(unittest.TestCase):
    @classmethod
    def setUpClass(s):
        t = tempfile.TemporaryDirectory(); s.addClassCleanup(t.cleanup)
        s.d = pathlib.Path(os.path.realpath(t.name)); (s.d / "assets").mkdir()
        subprocess.run([sys.executable, str(STUDIO / "build.py"), str(s.d / "assets" / "101.rbxmx")], check=True, capture_output=True, timeout=20)
        write(s.d / "chair.pipe", CHAIR)
        v = Server(s.d, "chair.pipe", "--collide", "4"); s.addClassCleanup(v.log.close); s.addClassCleanup(v.end, signal.SIGKILL)
        s.pages, rev = {}, 0
        for name, text in STEPS.items():
            write(s.d / "chair.pipe", text)
            state = v.until(lambda x: x["error"]) if name == "broken" else v.until(lambda x: x["rev"] > rev and not x["error"] and not x["busy"])
            rev = state["rev"]
            s.pages[name] = (v.get("/v1/state")[1].decode(), v.get("/v1/model")[1].decode())
        write(s.d / "pages.luau", "return {\n" + "".join("%s = { state = %s, model = %s },\n" % (n, quoted(a), quoted(b)) for n, (a, b) in s.pages.items()) + "}\n")
        for name in ("Link", "Widget"):
            shutil.copy(STUDIO / "src" / (name + ".luau"), s.d)
        write(s.d / "main.luau", "return function(plugin, settings, game, require, script)\n" + (STUDIO / "src" / "Main.server.luau").read_text(encoding="utf-8") + "\nend\n")

    def run_luau(s, name, *more):
        r = subprocess.run([HEADLESS, "--empty", "--assets", "assets", "--timeout", "60", *more, name], cwd=s.d, capture_output=True, text=True, timeout=120)
        return r.stdout + r.stderr, r.returncode

    def test_module(s):
        rights_of_a_plugin = (STUDIO / "src" / "Apply.luau").read_text(encoding="utf-8").replace("export type", "type")
        write(s.d / "plugin.test.luau", "local Apply = (function()\n" + rights_of_a_plugin + "\nend)()\n" + (HERE / "plugin.luau").read_text(encoding="utf-8"))
        out, code = s.run_luau("plugin.test.luau")
        names = re.findall(r"^function tests\.(\w+)", (HERE / "plugin.luau").read_text(), re.M)
        passed = re.findall(r"^pass\s+(\w+)", out, re.M)
        s.assertEqual(sorted(passed), sorted(names), out[-6000:])
        s.assertIn("finished", out); s.assertEqual(code, 0, out[-3000:])

    def test_file(s):
        top = xml.parse(s.d / "assets" / "101.rbxmx").getroot()
        found = {i.find("Properties/string").text: (i.get("class"), i.find("Properties/ProtectedString").text) for i in top.iter("Item")}
        s.assertEqual({n: c for n, (c, _) in found.items()}, {"Bleedner": "Script", "Apply": "ModuleScript", "Link": "ModuleScript", "Widget": "ModuleScript"})
        for name, (_, text) in found.items():
            file = "Main.server.luau" if name == "Bleedner" else name + ".luau"
            s.assertEqual(text, (STUDIO / "src" / file).read_text(encoding="utf-8"))
            s.assertNotIn("loadstring", text)


if __name__ == "__main__":
    unittest.main()
