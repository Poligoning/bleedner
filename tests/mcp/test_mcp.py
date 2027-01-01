#!/usr/bin/env python3
"""bleedner mcp, the server for AI programs: run with BLEEDNER=binary. Speaks to it as clients of the new and the older revisions do."""
import base64, json, os, select, struct, subprocess, sys, tempfile, unittest
BLEEDNER = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"
NEW = {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}}
BOX = 'a = box(2, 3, 4) | mat("plain", color="#c04030")\n'


def read(path):
    with open(path, "rb") as f:
        return f.read()


def write(path, text):
    with open(path, "w") as f:
        f.write(text)


class Server:
    def __init__(s, where, *args, older=None):
        s.p = subprocess.Popen([BLEEDNER, "mcp", *args], cwd=where, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        s.n, s.older = 0, older
        if older:
            s.hello = s.ask("initialize", {"protocolVersion": older, "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}})
            s.tell({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def tell(s, m):
        s.p.stdin.write((m if isinstance(m, bytes) else json.dumps(m).encode()) + b"\n"); s.p.stdin.flush()

    def hear(s):
        if not select.select([s.p.stdout], [], [], 20)[0]:
            raise AssertionError("no answer")
        return json.loads(s.p.stdout.readline())

    def ask(s, method, params=None, **more):
        s.n += 1
        params = dict(params or {})
        if not s.older:
            params.setdefault("_meta", NEW)
        s.tell({"jsonrpc": "2.0", "id": s.n, "method": method, "params": params, **more})
        r = s.hear()
        assert r["jsonrpc"] == "2.0" and r["id"] == s.n, r
        return r

    def call(s, tool, **a):
        r = s.ask("tools/call", {"name": tool, "arguments": a})["result"]
        return r["isError"], r["content"][0]["text"], [base64.b64decode(c["data"]) for c in r["content"][1:]]

    def end(s):
        out, err = s.p.communicate(timeout=10)
        return s.p.returncode, out, err


class Mcp(unittest.TestCase):
    def setUp(s):
        t = tempfile.TemporaryDirectory(); s.addCleanup(t.cleanup)
        s.top = os.path.realpath(t.name); s.d = s.top + "/work"; os.mkdir(s.d)

    def server(s, *a, **k):
        v = Server(s.d, *a, **k); s.addCleanup(lambda: (v.p.kill(), v.p.communicate()) if v.p.poll() is None else None); return v

    def test_new_clients(s):
        v = s.server(); r = v.ask("server/discover")["result"]
        s.assertEqual((r["resultType"], r["supportedVersions"], r["capabilities"], r["cacheScope"]), ("complete", ["2026-07-28"], {"tools": {}}, "public"))
        s.assertGreaterEqual(r["ttlMs"], 0); s.assertEqual(r["_meta"]["io.modelcontextprotocol/serverInfo"]["name"], "bleedner")
        r = v.ask("tools/list")["result"]
        s.assertEqual([t["name"] for t in r["tools"]], ["guide", "check", "render", "export", "inspect"]); s.assertIn("ttlMs", r)
        for t in r["tools"]:
            s.assertEqual((t["inputSchema"]["type"], t["inputSchema"]["additionalProperties"]), ("object", False))
        # Without what each request has to bring, or with a revision that is not known.
        s.assertEqual(v.ask("tools/list", {"_meta": {}})["error"]["code"], -32602)
        s.assertEqual(v.ask("tools/list", {"_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}})["error"]["code"], -32602)
        e = v.ask("tools/list", {"_meta": {**NEW, "io.modelcontextprotocol/protocolVersion": "1900-01-01"}})["error"]
        s.assertEqual((e["code"], e["data"]), (-32022, {"supported": ["2026-07-28"], "requested": "1900-01-01"}))
        s.assertEqual(v.ask("ping")["error"]["code"], -32601)

    def test_older_clients(s):
        for asked, got in (("2025-11-25",) * 2, ("2025-06-18",) * 2, ("2024-11-05",) * 2, ("2031-01-01", "2025-11-25")):
            v = s.server(older=asked); r = v.hello["result"]
            s.assertEqual((r["protocolVersion"], r["serverInfo"]["name"]), (got, "bleedner")); s.assertIn("guide", r["instructions"])
            s.assertEqual(v.ask("ping")["result"], {}); r = v.ask("tools/list")["result"]; s.assertEqual(set(r), {"tools"})
            s.assertFalse(v.call("check", script=BOX)[0]); s.assertEqual(v.end()[:2], (0, b""))

    def test_what_is_no_request(s):
        v = s.server()
        for line, code in ((b"{nonsense", -32700), (b"[]", -32600), (b"7", -32600), (b'{"id":null,"method":"x"}', -32600), (b'{"id":1}', -32600),
                           (b'{"id":1,"method":"x","params":[]}', -32602), (b"\xff\xfe", -32700), (b'{"id":1,"method":"x"} trailing', -32700)):
            v.tell(line); s.assertEqual(v.hear()["error"]["code"], code, line)
        for line in (b"", b"   ", b'{"jsonrpc":"2.0","method":"notifications/cancelled","params":{"requestId":1}}', b'{"jsonrpc":"2.0","id":9,"result":{}}'):
            v.tell(line)
        v.tell(b'{"jsonrpc":"2.0","id":"a \\"b\\"","method":"server/discover","params":{"_meta":' + json.dumps(NEW).encode() + b"}}")
        s.assertEqual(v.hear()["id"], 'a "b"')
        v.tell(b'{"id":2,"method":"' + b"x" * (9 << 20) + b'"}'); s.assertEqual(v.hear()["error"]["code"], -32600)
        s.assertEqual(v.ask("resources/list")["error"]["code"], -32601)
        s.assertEqual(v.ask("tools/call", {"name": "rm"})["error"]["code"], -32602)
        s.assertEqual(v.end()[:2], (0, b""))

    def test_guide_and_check(s):
        v = s.server(); s.assertIn("box(", v.call("guide")[1]); s.assertIn("wall", v.call("guide", topic="kit")[1]); s.assertTrue(v.call("guide", topic="--help")[0])
        bad, t, _ = v.call("check", script=BOX); s.assertFalse(bad, t); s.assertIn("WT=ok", t); s.assertIn("vol=24", t)
        bad, t, _ = v.call("check", script="a = box(1)\nb = nope(2)\n"); s.assertTrue(bad); s.assertIn("line 2", t); s.assertNotIn("/", t)
        write(s.d + "/p.pipe", BOX); s.assertFalse(v.call("check", file="p.pipe")[0])
        for a, word in (({}, "give script"), ({"script": BOX, "file": "p.pipe"}, "not both"), ({"script": 7}, "text"), ({"scrip": BOX}, "has no 'scrip'"), ({"file": "gone.pipe"}, "cannot be read")):
            bad, t, _ = v.call("check", **a); s.assertTrue(bad); s.assertIn(word, t)
        s.assertEqual(os.listdir(s.d), ["p.pipe"])

    def test_speaks_of_its_tools(s):
        v = s.server(); by_hand = lambda *a: subprocess.run([BLEEDNER, "spec", *a], capture_output=True, text=True).stdout
        for topic in ("", "roblox", "text3d", "materials"):
            bad, t, _ = v.call("guide", **({"topic": topic} if topic else {})); s.assertFalse(bad)
            for word in ("bleedner spec", "bleedner eval", " --"):
                s.assertNotIn(word, t, topic)
        t = v.call("guide")[1]; s.assertIn("guide with topic", t); s.assertIn("WT=ok", t); s.assertLess(len(t), len(by_hand())); s.assertIn("--collide", by_hand("roblox"))
        s.assertIn("guide with topic materials", v.call("check", script='a = box(1,1,1) | mat("bark")')[1]); s.assertIn("bleedner", v.call("guide", topic="cli")[1])
        bad, t, _ = v.call("export", script="a = torus(4, 1, segs=64)\n", out="r.glb", roblox=True, collide=1); s.assertFalse(bad, t); s.assertIn("raise collide", t); s.assertNotIn(" --", t)

    def test_text_round_a_mug(s):
        # As the guide says it: the letters lie on the mug, upright and to be read from the front.
        v = s.server(); t = v.call("check", script='a = text3d("FFFF", size=0.5, depth=0.02) | deform(bend,x,-degrees(0.86*0.5*4/1)) | rot(90,0,0) | move(0,-1,3)\n')[1]
        lo, hi = [eval("(" + x + ")") for x in t.split("bbox=[")[1].split("\n")[0].rstrip("]").split("]..[")]
        s.assertLess(lo[1], -1); s.assertAlmostEqual(hi[1], -0.68, delta=0.03); s.assertTrue(2.7 < lo[2] < hi[2] < 3.3)

    def test_render(s):
        v = s.server(); size = lambda p: struct.unpack(">II", p[16:24]); seen = set()
        turned = 'a = box(1,2,3) + box(0.5,0.5,0.5,at=(0.7,0.4,1.2))\ncamera((9,9,9),(0,0,0),fov=20)\n'
        for view in (None, "iso", "front", "back", "left", "right", "top"):
            bad, t, (p,) = v.call("render", script=turned, width=200, height=120, **({"view": view} if view else {}))
            s.assertFalse(bad, t); s.assertEqual((p[:4], size(p)), (b"\x89PNG", (200, 120))); s.assertNotIn(tempfile.gettempdir(), t); seen.add(p)
        s.assertEqual(len(seen), 7)
        bad, t, (p,) = v.call("render", script=BOX, good=True, width=96, height=64, save="look.png"); s.assertFalse(bad, t); s.assertEqual(read(s.d + "/look.png"), p)
        for a in ({"width": 5000}, {"width": 100.5}, {"view": "below"}, {"view": "--help"}, {"good": "yes"}, {"save": "x.sh"}):
            bad, t, pics = v.call("render", script=BOX, **a); s.assertTrue(bad, a); s.assertEqual(pics, [])
        bad, t, pics = v.call("render", script=BOX + "render(frames=2)\n", width=96, height=64)
        s.assertFalse(bad, t); s.assertEqual(size(pics[0]), (96, 64))
        s.assertEqual(size(v.call("render", script=BOX)[2][0]), (768, 576)); s.assertEqual(os.listdir(s.d), ["look.png"])

    def test_several_views(s):
        v = s.server(); size = lambda p: struct.unpack(">II", p[16:24])
        for w in (["front", "right", "back", "iso"], "front, right, back, iso"):
            bad, t, (p,) = v.call("render", script=BOX, views=w, width=100, height=80); s.assertFalse(bad, t); s.assertEqual(size(p), (200, 160))
        s.assertEqual(size(v.call("render", script=BOX, views=["top"], width=100, height=80)[2][0]), (100, 80))
        s.assertEqual(size(v.call("render", script=BOX, views=["top", "iso"])[2][0]), (1024, 384))
        for a in ({"views": []}, {"views": ["below"]}, {"views": ["top", "top"]}, {"views": [1]}, {"views": 3}, {"views": ["top", "iso"], "view": "top"}, {"views": ["top", "iso"], "width": 1600}):
            bad, t, pics = v.call("render", script=BOX, **a); s.assertTrue(bad, a); s.assertEqual(pics, [])

    def test_all_errors_at_once(s):
        bad, t, _ = s.server().call("check", script="a = bx(1)\nb = a | move(1,0,0)\nc = by(1)\n"); s.assertTrue(bad); s.assertIn("line 1", t); s.assertNotIn("line 2", t); s.assertIn("line 3", t)

    def test_finds_characters(s):
        v = s.server(); t = v.call("guide")[1]; s.assertIn("characters", t)
        for w in ("characters", "character", "NPC", "animation", "people"):
            bad, t, _ = v.call("guide", topic=w); s.assertFalse(bad, w); s.assertIn("skeleton(", t)
        # Its two examples work as they stand there.
        lines = v.call("guide", topic="characters")[1].splitlines(); all = [[]]
        for l in lines:
            if l.startswith(" "): all[-1].append(l[1:])
            elif all[-1]: all.append([])
        for a in [a for a in all if a]:
            bad, t, _ = v.call("check", script="\n".join(a) + "\n"); s.assertFalse(bad, t); s.assertNotIn("warning", t)

    def test_export_and_inspect(s):
        v = s.server(); os.mkdir(s.d + "/props")
        bad, t, _ = v.call("export", script=BOX, out="props/a.glb", save_script="props/a.pipe"); s.assertFalse(bad, t); s.assertEqual(sorted(os.listdir(s.d + "/props")), ["a.glb", "a.pipe"])
        s.assertEqual(read(s.d + "/props/a.pipe").decode(), BOX); bad, t, _ = v.call("inspect", file="props/a.glb"); s.assertFalse(bad, t); s.assertIn("vol=24", t)
        bad, t, _ = v.call("export", file="props/a.pipe", out="b.glb", roblox=True, collide=4); s.assertFalse(bad, t); s.assertTrue(os.path.exists(s.d + "/b.luau"))
        # The same files as by hand.
        subprocess.run([BLEEDNER, "eval", "--roblox", "--collide", "4", "--out", s.top + "/b.glb", "props/a.pipe"], cwd=s.d, check=True, capture_output=True)
        for e in (".glb", ".luau"):
            s.assertEqual(read(s.d + "/b" + e), read(s.top + "/b" + e))
        for a in ({"out": "a.exe"}, {"out": "a.stl", "roblox": True}, {"out": "a.glb", "texture": 64}, {"out": "a.glb", "save_script": ".bashrc"}, {"out": "no/a.glb"}, {}):
            s.assertTrue(v.call("export", script=BOX, **a)[0], a)

    def test_stays_in_its_folder(s):
        v = s.server(); out = s.top + "/out"; os.mkdir(out); write(out + "/secret.pipe", BOX); os.symlink(out, s.d + "/door"); os.symlink(out + "/new.glb", s.d + "/hole.glb")
        os.symlink(out + "/secret.pipe", s.d + "/in.pipe"); os.symlink(out + "/c.luau", s.d + "/c.luau"); os.mkdir(s.top + "/work2"); before = sorted(os.listdir(out))
        for p in ("../x.glb", out + "/x.glb", "door/x.glb", "hole.glb", "a/../../x.glb", "", ".", "/", "../work2/x.glb", "x\0.glb"):
            bad, t, _ = v.call("export", script=BOX, out=p); s.assertTrue(bad, p)
        for p in ("../out/secret.pipe", "door/secret.pipe", "in.pipe", "/etc/passwd"):
            bad, t, _ = v.call("check", file=p); s.assertTrue(bad, p); s.assertIn("not in the folder", t)
        s.assertTrue(v.call("export", script=BOX, out="c.glb", roblox=True)[0]); s.assertTrue(v.call("render", script=BOX, save="door/x.png")[0])
        s.assertTrue(v.call("export", script=BOX, out="ok.glb", save_script="../x.pipe")[0]); s.assertEqual(sorted(os.listdir(out)), before); s.assertEqual(os.listdir(s.top + "/work2"), [])
        # A whole path into the folder will do, and --dir names another one.
        s.assertFalse(v.call("export", script=BOX, out=s.d + "/whole.glb")[0]); w = s.server("--dir", out); s.assertFalse(w.call("export", script=BOX, out="far.glb")[0]); s.assertTrue(os.path.exists(out + "/far.glb"))

    def test_leaves_nothing_behind(s):
        mine = lambda: {f for f in os.listdir(tempfile.gettempdir()) if f.startswith("bleedner-") and os.stat(tempfile.gettempdir() + "/" + f).st_uid == os.getuid()}
        v = s.server(); was = mine(); v.call("render", script=BOX); v.call("check", script="a = nope()"); s.assertEqual(mine() - was, set())
        r = subprocess.run([BLEEDNER, "mcp", "--port", "1"], capture_output=True, text=True, stdin=subprocess.DEVNULL); s.assertEqual((r.returncode, r.stdout), (1, "")); s.assertIn("--dir", r.stderr)


if __name__ == "__main__":
    unittest.main()
