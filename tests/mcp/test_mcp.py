#!/usr/bin/env python3
"""bleedner mcp, the server for AI programs: run with BLEEDNER=binary. Speaks to it as clients of the new and the older revisions do."""
import base64, json, os, re, select, struct, subprocess, sys, tempfile, unittest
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
        if not select.select([s.p.stdout], [], [], 80)[0]:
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
        s.assertEqual([t["name"] for t in r["tools"]], ["guide", "edit", "check", "render", "motion", "export", "inspect"]); s.assertIn("ttlMs", r)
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

    def test_agents_hear_what_looks_wrong(s):
        v = s.server(); loose = "a = box(1,1,10,z0=0)\nb = box(0.5,0.5,0.5,at=(0.9,0,8))\n"; s.assertIn("floats", v.call("check", script=loose)[1]); s.assertIn("floats", v.call("export", script=loose, out="l.glb")[1]); s.assertIn("floats", v.call("edit", file="l.pipe", script=loose)[1])

    def test_speaks_of_its_tools(s):
        v = s.server(); by_hand = lambda *a: subprocess.run([BLEEDNER, "spec", *a], capture_output=True, text=True).stdout
        for topic in ("", "roblox", "text3d", "materials"):
            bad, t, _ = v.call("guide", **({"topic": topic} if topic else {})); s.assertFalse(bad)
            for word in ("bleedner spec", "bleedner eval", " --"):
                s.assertNotIn(word, t, topic)
        t = v.call("guide")[1]; s.assertIn("guide with topic", t); s.assertIn("WT=ok", t); s.assertLess(len(t), len(by_hand())); s.assertIn("--collide", by_hand("roblox"))
        s.assertIn("guide with topic materials", v.call("check", script='a = box(1,1,1) | mat("bark")')[1]); s.assertIn("bleedner", v.call("guide", topic="cli")[1])
        bad, t, _ = v.call("export", script="a = torus(4, 1, segs=64)\n", out="r.glb", roblox=True, collide=1); s.assertFalse(bad, t); s.assertIn("raise collide", t); s.assertNotIn(" --", t)
        bad, t, _ = v.call("export", script="a = torus(1, 0.2, segs=64)\n", out="r.glb", roblox=True, budget=400); s.assertFalse(bad, t); s.assertIn("simplified from", t); s.assertNotIn(" --", t)

    def test_export_tells_of_bare_surfaces_and_unseen_models(s):
        v = s.server(); ball = 'units("stud")\nball = sphere(2, z0=0) | mat("skin", color="#8a5cc0")'; bare, unseen = "one flat colour: ball", "nobody has looked"
        v.call("edit", file="b.pipe", script=ball + "\n"); out = lambda **a: v.call("export", file="b.pipe", out="b.glb", roblox=True, texture=64, **a)[1]
        t = out(); s.assertIn(bare, t); s.assertIn(unseen, t); s.assertNotIn(bare, v.call("check", file="b.pipe")[1]); s.assertNotIn(unseen, out(views=["front", "back"]))
        v.call("edit", file="b.pipe", edits=[{"old": "sphere(2,", "new": "sphere(1.9,"}]); v.call("render", file="b.pipe", view="front", width=64, height=64); s.assertIn(unseen, out())
        v.call("render", file="b.pipe", view="back", width=64, height=64); s.assertNotIn(unseen, out()); v.call("edit", file="b.pipe", edits=[{"old": "sphere(1.9,", "new": "sphere(2,"}]); s.assertIn(unseen, out())
        v.call("render", file="b.pipe", views=["front", "back"], width=64, height=64); s.assertNotIn(unseen, out())
        v.call("edit", file="b.pipe", edits=[{"old": '"#8a5cc0")', "new": '"#8a5cc0") | paint(color="#402070", from=3, to=0)'}]); t = out(); s.assertIn(unseen, t); s.assertNotIn(bare, t)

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
        for a in ({"views": []}, {"views": ["below"]}, {"views": ["top", "top"]}, {"views": [1]}, {"views": 3}, {"views": ["top", "iso"], "view": "top"}, {"views": ["top", "iso"], "width": 1601}):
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
        for a in ({"out": "a.exe"}, {"out": "a.stl", "roblox": True}, {"out": "a.glb", "texture": 64}, {"out": "a.glb", "budget": 500}, {"out": "a.glb", "roblox": True, "budget": 0}, {"out": "a.glb", "save_script": ".bashrc"}, {"out": "no/a.glb"}, {}):
            s.assertTrue(v.call("export", script=BOX, **a)[0], a)

    def test_quotes_no_foreign_files(s):
        v = s.server(); os.mkdir(s.d + "/.git")
        for p in (".env", "notes.txt", ".git/config", ".h.pipe"): write(s.d + "/" + p, "KEY = hunter2\npassword: hunter2\n")
        os.symlink(".env", s.d + "/link.pipe")
        for p in (".env", "notes.txt", ".git/config", ".h.pipe", "link.pipe"):
            for tool, a in (("check", {"script": 'use("%s")\na = box(1)\n' % p}), ("check", {"file": p}), ("render", {"file": p}), ("export", {"file": p, "out": "a.glb"}), ("inspect", {"file": p})):
                bad, t, _ = v.call(tool, **a); s.assertTrue(bad, (p, tool)); s.assertNotIn("hunter2", t)

    def test_save_script_keeps_what_was_not_seen(s):
        v = s.server(); write(s.d + "/mine.pipe", "a = box(9)\n")
        bad, t, _ = v.call("export", script=BOX, out="a.glb", save_script="mine.pipe"); s.assertTrue(bad); s.assertIn("not seen", t); s.assertEqual(read(s.d + "/mine.pipe"), b"a = box(9)\n")
        v.call("inspect", file="mine.pipe"); s.assertFalse(v.call("export", script=BOX, out="a.glb", save_script="mine.pipe")[0]); s.assertEqual(read(s.d + "/mine.pipe").decode(), BOX)
        s.assertFalse(v.call("export", script=BOX + "b = box(1)\n", out="a.glb", save_script="mine.pipe")[0])

    @unittest.skipIf(os.name == "nt", "no pipes in folders there")
    def test_pipes_and_devices(s):
        v = s.server(); os.mkfifo(s.d + "/p.obj"); os.symlink("/dev/zero", s.d + "/z.stl"); os.symlink("/dev/zero", s.d + "/z.glb")
        for p in ("p.obj", "z.stl", "z.glb"):
            bad, t, _ = v.call("check", script='a = load("%s")\n' % p); s.assertTrue(bad); s.assertIn("a pipe or a device", t)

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

    def test_edit_writes_and_checks(s):
        v = s.server(); two = BOX + 'b = box(1, at=(5,0,0))\n'
        bad, t, pics = v.call("edit", file="p.pipe", script=two, budget=20); s.assertFalse(bad, t); s.assertEqual((read(s.d + "/p.pipe").decode(), pics), (two, []))
        for w in ("saved p.pipe", "2 parts, 24 triangles", "4 OVER the budget of 20", "- a: F=6 tris=12 WT=ok", "- b: F=6 tris=12"): s.assertIn(w, t)
        bad, t, pics = v.call("edit", file="p.pipe", edits=[{"old": "box(1, at", "new": "box(2, at"}], views=["front", "iso"]); s.assertFalse(bad, t); s.assertEqual(len(pics), 1)
        for w in ("- b: F=6 tris=12 WT=ok vol=8", "1 other parts as before", "4 OVER the budget of 20"): s.assertIn(w, t)
        s.assertNotIn("- a:", t); s.assertIn("- a:", v.call("check", file="p.pipe")[1])
        bad, t, _ = v.call("edit", file="p.pipe", edits=[{"old": "b = box(2", "new": "c = box(3"}, {"old": "c = box(3", "new": "c = box(4"}]); s.assertFalse(bad, t); s.assertIn("vol=64", t); s.assertIn("gone: b", t)
        s.assertEqual(len(v.call("edit", file="p.pipe", edits=[{"old": "box(4", "new": "box(5"}], focus=["c"])[2]), 1)
        bad, t, pics = v.call("edit", file="p.pipe", edits=[{"old": "box(5", "new": "bx(5"}], views=["iso"]); s.assertTrue(bad); s.assertEqual(pics, [])
        for w in ("saved p.pipe", "it has errors", "line 2"): s.assertIn(w, t)
        s.assertIn("bx(5", read(s.d + "/p.pipe").decode()); s.assertFalse(v.call("edit", file="p.pipe", edits=[{"old": "bx(5", "new": "box(5"}])[0]); s.assertEqual(os.listdir(s.d), ["p.pipe"])

    def test_edits_all_or_none(s):
        v = s.server(); text = "a = box(1)\nb = box(1) | move(3,0,0)\n# ä\n"; v.call("edit", file="p.pipe", script=text); fits = {"old": "a = box(1)", "new": "a = box(2)"}
        for e, w in (([fits, {"old": "box(1)", "new": "x"}, {"old": "nope", "new": ""}], "edit 3 of 3"), ([{"old": "box(1)", "new": "x"}], "2 times"), ([{"old": "box(1)", "new": "x"}], "line 2: b = box(1)"), ([{"old": "b=box(1)", "new": "x"}], "line 2: b"),
                     ([{"old": "b = box(7)", "new": "x"}], "line 2: b"), ([{"old": "", "new": "x"}], "old is empty"), ([], "must be a list"), (3, "must be a list"), ("x", "must be a list"), ([1], "must be a list"), ([{"old": "a"}], "must be a list"),
                     ([{**fits, "all": True}], "must be a list"), ([{"old": 1, "new": 2}], "has to be a text"), ({"old": "a", "new": "b"}, "must be a list")):
            bad, t, _ = v.call("edit", file="p.pipe", edits=e); s.assertTrue(bad, e); s.assertIn(w, t); s.assertEqual(read(s.d + "/p.pipe").decode(), text, e)
        for a, w in (({"edits": [fits], "script": text}, "one of them"), ({}, "one of them"), ({"edits": [fits], "all": 1}, "has no 'all'"), ({"edits": [fits], "budget": 0}, "whole number"), ({"edits": [fits], "views": ["below"]}, "views must be"), ({"edits": [fits], "focus": ["--out"]}, "list of names")):
            bad, t, _ = v.call("edit", file="p.pipe", **a); s.assertTrue(bad, a); s.assertIn(w, t); s.assertEqual(read(s.d + "/p.pipe").decode(), text, a)
        s.assertIn("not there yet", v.call("edit", file="new.pipe", edits=[fits])[1])
        s.assertFalse(v.call("edit", file="p.pipe", edits=json.dumps([fits]))[0]); s.assertIn("a = box(2)", read(s.d + "/p.pipe").decode())
        with open(s.d + "/w.pipe", "wb") as f: f.write(b"a = box(1)\r\nb = box(1)\r\n")
        s.assertFalse(v.call("edit", file="w.pipe", edits=[{"old": "1)\nb", "new": "2)\nc = box(3)\nb"}])[0]); s.assertEqual(read(s.d + "/w.pipe"), b"a = box(2)\r\nc = box(3)\r\nb = box(1)\r\n")

    def test_what_others_changed(s):
        v = s.server(); v.call("edit", file="p.pipe", script="a = box(1)\nb = box(1)\n"); write(s.d + "/p.pipe", "a = box(1)\nb = box(3)\n")
        bad, t, _ = v.call("edit", file="p.pipe", edits=[{"old": "a = box(1)", "new": "a = box(2)"}]); s.assertFalse(bad, t); s.assertIn("changed by somebody else", t); s.assertIn("line 2 is now:\n  b = box(3)", t)
        s.assertEqual(read(s.d + "/p.pipe").decode(), "a = box(2)\nb = box(3)\n"); s.assertNotIn("somebody", v.call("check", file="p.pipe")[1])
        write(s.d + "/p.pipe", "a = box(9)\n"); bad, t, _ = v.call("edit", file="p.pipe", script=BOX); s.assertTrue(bad); s.assertIn("box(9)", t); s.assertEqual(read(s.d + "/p.pipe").decode(), "a = box(9)\n")
        s.assertFalse(v.call("edit", file="p.pipe", script=BOX)[0]); write(s.d + "/q.pipe", "q = box(1)\n"); bad, t, _ = v.call("edit", file="q.pipe", script=BOX); s.assertTrue(bad); s.assertIn("inspect", t); s.assertEqual(read(s.d + "/q.pipe").decode(), "q = box(1)\n")
        s.assertEqual(v.call("inspect", file="q.pipe")[:2], (False, "q = box(1)\n")); s.assertFalse(v.call("edit", file="q.pipe", script=BOX)[0])

    def test_edit_stays_in_its_folder(s):
        v = s.server(); out = s.top + "/out"; os.mkdir(out); write(out + "/secret.pipe", BOX); os.symlink(out, s.d + "/door"); os.symlink(out + "/secret.pipe", s.d + "/in.pipe"); os.symlink(out + "/new.pipe", s.d + "/hole.pipe")
        os.mkdir(s.d + "/.git"); write(s.d + "/.git/hook", BOX); os.symlink(s.d + "/.git/hook", s.d + "/hook.pipe"); write(s.d + "/a.txt", BOX); os.symlink(s.d + "/a.txt", s.d + "/t.pipe"); os.mkdir(s.d + "/dir.pipe"); os.mkfifo(s.d + "/fifo.pipe")
        was = lambda: [(p, sorted(f)) for p, _, f in sorted(os.walk(s.top))]; before = was()
        for p in ("../x.pipe", out + "/x.pipe", "door/x.pipe", "door/secret.pipe", "in.pipe", "hole.pipe", "a/../../x.pipe", "", ".", "/", "x\0.pipe", "no/x.pipe", "a.txt", "x.sh", ".x.pipe", ".git/x.pipe", ".pipe", "hook.pipe", "t.pipe", "dir.pipe", "fifo.pipe", "a\nb.pipe"):
            for a in ({"script": "b = box(1)\n"}, {"edits": [{"old": "2, 3, 4", "new": "1"}]}):
                s.assertTrue(v.call("edit", file=p, **a)[0], p)
        s.assertEqual(was(), before); s.assertEqual([read(x).decode() for x in (out + "/secret.pipe", s.d + "/.git/hook", s.d + "/a.txt")], [BOX] * 3)
        write(s.d + "/real.pipe", BOX); os.symlink(s.d + "/real.pipe", s.d + "/way.pipe"); s.assertFalse(v.call("edit", file="way.pipe", edits=[{"old": "2, 3, 4", "new": "1"}])[0])
        s.assertTrue(os.path.islink(s.d + "/way.pipe")); s.assertIn("box(1)", read(s.d + "/real.pipe").decode())
        os.chmod(s.d + "/real.pipe", 0o444); bad, t, _ = v.call("edit", file="real.pipe", edits=[{"old": "box(1)", "new": "box(2)"}]); s.assertTrue(bad); s.assertIn("only be read", t); s.assertNotIn(s.d, t); s.assertIn("box(1)", read(s.d + "/real.pipe").decode())

    def test_folds_what_repeats(s):
        v = s.server(); apart = "".join(f"p{i} = box(1, at=({i * 9},0,0)) | add(box(1), at=({i * 9},5,0))\n" for i in range(3)); ring = "r = torus(4, 1, segs=64) | move(0,0,30)\nq = torus(2, 0.2, segs=64) | move(0,0,40)\n"
        t = v.call("check", script=apart)[1]; s.assertEqual(t.count("warning"), 1); s.assertIn("fine if meant: p0 2 (line 1), p1 2 (line 2), p2 2 (line 3)", t)
        t = v.call("check", script=apart.splitlines()[0])[1]; s.assertIn("does not touch the rest (fine if meant)", t)
        v.call("edit", file="p.pipe", script=apart); t = v.call("edit", file="p.pipe", edits=[{"old": "p0 = box(1", "new": "p0 = box(2"}])[1]; s.assertIn("the same parts as before", t); s.assertIn("p0 2", v.call("check", file="p.pipe")[1])
        bad, t, _ = v.call("export", script=ring, out="r.glb", roblox=True, collide=1); s.assertFalse(bad, t); line = [l for l in t.splitlines() if "without collision" in l]; s.assertEqual(len(line), 2, t); s.assertRegex(line[0], r"^warning: roblox: r: .*raise collide.* falls through it near \("); s.assertTrue(line[1].startswith("partly without collision: q "), t); s.assertIn("raise collide", line[1]); s.assertNotIn(" --", t)
        t = v.call("export", script='units("stud")\n' + "".join(f"q{i} = torus(1.2, {w}, segs=64) | move({i * 9},0,1)\n" for i, w in enumerate((0.5, 0.2, 0.35))), out="q.glb", roblox=True, collide=1)[1]; (line,) = [l for l in t.splitlines() if "without collision" in l]; s.assertNotIn("warning", line)
        much = [int(x.split("%")[0].split()[-1]) for x in line.split(",")[:3]]; s.assertEqual(len(much), 3); s.assertEqual(much, sorted(much, reverse=True)); s.assertGreater(much[0], much[2])
        t = v.call("check", script=apart + 'n = box(1, at=(0,0,9)) | mat("bark")\n')[1]; s.assertIn("guide with topic materials", t); s.assertIn("fine if meant", t)

    def test_pictures_of_parts_and_clips(s):
        v = s.server(); size = lambda p: struct.unpack(">II", p[16:24]); two = BOX + 'b = box(0.3, at=(6,0,0))\nrig = skeleton("person",1.7)\n'; seen = []
        for a in ({}, {"focus": ["b"]}, {"focus": "b"}, {"only": ["b"]}, {"collision": True}, {"collision": True, "collide": 1}):
            bad, t, pics = v.call("render", script=two, width=200, height=120, **a); s.assertFalse(bad, t); s.assertEqual(size(pics[0]), (200, 120)); seen.append(pics[0])
        s.assertEqual(seen[1], seen[2]); s.assertEqual(len({seen[0], seen[1], seen[3], seen[4]}), 4)
        walk = 'clips("walk")\nrig = skeleton("person",1.7)\np = cycle(rig,clip)\nbody = box(0.3,0.2,1.6,z0=0.05) | bind(p)\n'
        bad, t, (p,) = v.call("render", script=walk, clip="walk", times=[0, 0.3], view="right", width=100, height=80); s.assertFalse(bad, t); s.assertEqual(size(p)[0] * size(p)[1], 200 * 80)
        for a, w in (({"clip": "fly"}, "walk"), ({"clip": "--out"}, "name of a clip"), ({"clip": "walk", "times": []}, "1 to 12"), ({"clip": "walk", "times": [-1]}, "1 to 12"), ({"clip": "walk", "times": ["0"]}, "1 to 12"), ({"clip": "walk", "times": [0] * 13}, "1 to 12"), ({"times": [0]}, "goes with clip"),
                     ({"clip": "walk", "views": ["top", "iso"]}, "one side in views"), ({"focus": []}, "list of names"), ({"focus": ["a,b"]}, "list of names"), ({"only": [7]}, "list of names"), ({"focus": ["gone"]}, "body"), ({"collide": 4}, "collision: true"), ({"collision": "yes"}, "true or false")):
            bad, t, pics = v.call("render", script=walk, **a); s.assertTrue(bad, a); s.assertEqual(pics, []); s.assertIn(w, t); s.assertNotIn("--", t)

    def test_scripts_that_print_reports(s):
        v = s.server(); lines = ("OK [", "OK [1ms] parts=", "OK [1ms] parts=x", "tris: (", "tris:  (", "tris: 1 (\u00e4", "tris: 1 (a)", "tris: 7 (b 7, a x)", "roblox: studs, 3 triangles", "roblox:  studs, 3 triangles, ", "roblox: x 1 x 2 studs, 3 triangles", "roblox: 1 x 2 x 3 studs, 3 triangles",
            "- : F= WT=", "- a: F=6 WT=ok bbox=[1,2", "- a..: F=1 WT=ok", "roblox: x simplified from ", "roblox: 1 MeshParts, ", "warning: line 1: a is 2 separate pieces: ", "warning: line : is  separate pieces: ", "warning: roblox: a: 1 boxes leave x% of it without collision", "wrote ", "--focus", "render spp= bounces=")
        for l in lines + ("\\n".join(lines),):
            script = f'print("{l}")\na = box(1)\n'
            for tool, a in (("check", {}), ("export", {"out": "x.glb", "roblox": True})): s.assertFalse(v.call(tool, script=script, **a)[0], l)
        v.call("edit", file="p.pipe", script="".join(f'print("{l}")\n' for l in lines) + "a = box(1)\n"); v.call("edit", file="p.pipe", edits=[{"old": "box(1)", "new": "box(2)"}]); v.call("render", file="p.pipe", hide=["a"]); s.assertIn("vol=8", v.call("check", file="p.pipe")[1])

    def test_numbered_parts_and_use_alone(s):
        v = s.server(); t = v.call("edit", file="p.pipe", script="".join(f"leaf_{i} = box(1, at=({i * 3},0,0))\n" for i in range(5)))[1]; s.assertIn("- leaf_0..4: F=6 tris=60 in all WT=ok", t)
        s.assertFalse(v.call("render", file="p.pipe", hide=["leaf_2"])[0]); s.assertTrue(v.call("render", file="p.pipe", hide=["branch"])[0])
        bad, t, _ = v.call("render", script='use("p.pipe")\ncamera((9,9,9),(0,0,0))\n'); s.assertTrue(bad); s.assertIn("use() brings names and no parts", t); s.assertFalse(v.call("render", script='use("p.pipe")\na = leaf_0\n')[0])

    def test_says_at_once_how_to_come_down_to_a_budget(s):
        v = s.server(); ball = lambda n: f'units("stud")\nball = sphere(2, segs={n}) | move(0,0,2)\npea = sphere(0.1, segs=40) | move(0,0,4.05)\nbase = box(4,4,0.5, z0=-0.45)\n'
        t = v.call("edit", file="b.pipe", script=ball(80), budget=3000)[1]; line = [l for l in t.splitlines() if l.startswith("to fit, about: ")]; s.assertEqual(len(line), 1, t)
        all = int(re.search(r"(\d+) triangles, (\d+) OVER the budget of 3000", t)[1]); cut = [(int(a), int(b)) for a, b in re.findall(r"\w+ (\d+) to (\d+)", line[0].split(". ")[0])]; s.assertLessEqual(all - sum(a - b for a, b in cut), 3000); s.assertGreater(all - sum(a - b for a, b in cut), 2500)
        lost = int(re.search(r"Left to the export these lose most: .*pea \d+ to (\d+)", line[0])[1]); w = v.call("export", file="b.pipe", out="b.glb", roblox=True, budget=3000)[1]; s.assertRegex(w, rf"simplified.*pea \d+ to {lost}\b")
        t = v.call("edit", file="b.pipe", edits=[{"old": "z0=-0.45)", "new": "z0=-0.45) | mat(\"red\", color=\"#a03020\")"}])[1]; s.assertIn("OVER the budget of 3000", t); s.assertNotIn("to fit", t)
        t = v.call("edit", file="b.pipe", edits=[{"old": "segs=80", "new": "segs=24"}, {"old": "segs=40", "new": "segs=8"}])[1]; s.assertIn("under the budget of 3000", t); s.assertNotIn("to fit", t); s.assertNotIn("most triangles", t)
        n = re.search(r"(\d+) triangles", t)[1]; t = v.call("export", file="b.pipe", out="b.glb", roblox=True)[1]; s.assertIn(f" {n} triangles", t); s.assertNotIn("most triangles", t)

    def test_says_before_the_export_what_it_will_warn_of(s):
        v = s.server(); faults = {"thin": "thin = box(1,1,0.02, at=(3,0,0))", "no thickness": "flat = plane(1,1,t=0) | move(6,0,0)", "over Roblox's 2048": "long = box(3000,1,1, at=(0,9,0))", "at no lamp": "light(\"point\", at=(0,0,30), power=50)"}
        fine = 'units("stud")\na = box(1)\nb = box(1,1,0.05, at=(9,0,0)) | rot(0,0,30) | rot(20,30,0)\n'; t = v.call("edit", file="a.pipe", script=fine)[1]; s.assertNotIn("roblox", t); s.assertNotIn("thick", t)
        for w, l in faults.items():
            t = v.call("check", script=fine + l)[1]; s.assertIn(w if w != "thin" else "studs thick", t, l); s.assertNotIn("roblox", v.call("check", script=fine.replace('units("stud")', "") + l)[1], l)
        t = v.call("edit", file="p.pipe", script=fine + faults["thin"])[1]; s.assertIn("0.020 studs thick", t)
        t = v.call("edit", file="p.pipe", edits=[{"old": "a = box(1)", "new": "a = box(1)\nc = box(1, at=(0,4,0))"}])[1]; s.assertNotIn("studs thick", t); s.assertIn("1 warning as before", t); s.assertIn("studs thick", v.call("check", file="p.pipe")[1])
        t = v.call("export", file="p.pipe", out="p.glb", roblox=True)[1]; s.assertNotIn("studs thick", t); s.assertIn("1 warning as before", t)
        t = v.call("edit", file="p.pipe", edits=[{"old": "box(1,1,0.02", "new": "box(1,1,0.01"}])[1]; s.assertIn("0.010 studs thick", t); s.assertNotIn("as before: check", t)

    def test_says_what_to_do_about_a_budget(s):
        v = s.server(); v.call("edit", file="b.pipe", script='units("stud")\nball = sphere(1, segs=60, rings=40)\n', budget=300)
        t = v.call("export", file="b.pipe", out="b.glb", roblox=True)[1]; s.assertIn("OVER the budget of 300", t); s.assertIn("give budget to export", t)
        t = v.call("export", file="b.pipe", out="b.glb", roblox=True, budget=300)[1]; s.assertIn("under the budget", t); s.assertNotIn("give budget", t)
        s.assertNotIn("most triangles", v.call("render", file="b.pipe", width=64, height=64)[1])

    def test_folds_new_names(s):
        t = s.server().call("export", out="m.glb", roblox=True, script='units("stud")\nclips("idle")\nrig = skeleton("biped", 5)\np = cycle(rig, clip)\nhead = box(1,1,1,at=(0,0,4.5)) | bind(p, "head")\nhips = box(1,1,1,at=(0,0,2.5)) | bind(p, "hips")\n')[1]
        s.assertIn("other names in the file: head head_part, hips hips_part", t); s.assertNotIn(" is named ", t)

    def test_hides_parts(s):
        v = s.server(); v.call("edit", file="p.pipe", script=BOX + "roof = box(4, 4, 0.2, z0=3)\npost = [box(0.1, at=(i, 3, 0)) for i in range(4)]\n# end"); size = {"width": 200, "height": 120}; whole = v.call("render", file="p.pipe", **size)
        bad, t, pics = v.call("render", file="p.pipe", hide=["roof"], **size); s.assertFalse(bad, t); s.assertIn("without roof", t); s.assertNotEqual(pics, whole[2])
        self_same = v.call("render", file="p.pipe", **size); s.assertEqual(self_same[2], whole[2]); s.assertIn("parts as before", self_same[1]); s.assertNotIn("gone", self_same[1]); s.assertNotIn("del(", read(s.d + "/p.pipe").decode())
        for h in (["rof"], ['a") + box("'], ["a\nb"], [], [1]): bad, t, pics = v.call("render", file="p.pipe", hide=h); s.assertTrue(bad, h); s.assertEqual(pics, [])
        one = v.call("render", file="p.pipe", views=["top", "iso"], width=800, height=250); bad, t, pics = v.call("render", file="p.pipe", views=["top", "iso"], width=1600, height=500); s.assertFalse(bad, t); s.assertEqual(pics, one[2])
        s.assertTrue(v.call("render", file="p.pipe", views=["top", "iso"], width=1601)[0])

    def test_looks_from_a_point(s):
        v = s.server(); room = 'wall = box(8, 8, 4) | cut(box(7, 7, 3)) | mat("plain", color="#3050c0")\nlamp = sphere(0.5, at=(0, 2, 0)) | mat("plain", color="#e04020")\n'; v.call("edit", file="r.pipe", script=room); size = {"width": 200, "height": 120}
        bad, t, pics = v.call("render", file="r.pipe", camera=[0, -3, 0, 0, 2, 0], **size); s.assertFalse(bad, t); s.assertNotEqual(pics, v.call("render", file="r.pipe", **size)[2]); s.assertEqual(read(s.d + "/r.pipe").decode(), room)
        s.assertEqual(pics, v.call("render", script=room + "camera((0,-3,0),(0,2,0),fov=65)", **size)[2]); s.assertFalse(v.call("render", file="r.pipe", camera=[0.5, -3e0, 0, 0, 2, -0.25], hide=["lamp"], **size)[0])
        for c in ([0, 0, 1], [1, 1, 1, 1, 1, 1], ["0", 0, 0, 0, 0, "1)\na=b("], [0, 0, 0, 0, 0, 1e300], [0, 0, 0, 0, 1, 1, 1], "up", {}): s.assertTrue(v.call("render", file="r.pipe", camera=c)[0], c)
        for k, x in (("view", "top"), ("views", ["top"]), ("focus", ["lamp"])): bad, t, _ = v.call("render", file="r.pipe", camera=[0, -3, 0, 0, 2, 0], **{k: x}); s.assertTrue(bad); s.assertIn("not both", t)

    def test_one_box_round_pieces(s):
        v = s.server(); panes = 'units("stud")\nglass = box(20,0.2,4) | add(box(20,0.2,4), at=(0,12,0))\nfloor = box(20,12,1,z0=-3)\n'
        t = v.call("export", script=panes, out="g.glb", roblox=True, collide=1)[1]; s.assertIn("one collision box fills all of glass,", t)
        t = v.call("export", script=panes, out="g.glb", roblox=True, collide=16)[1]; s.assertNotIn("one collision box fills", t)

    def test_says_which_parts_are_not_shown(s):
        v = s.server(); t = v.call("check", script="a = box(1)\nb = a | move(3,0,0)\n")[1]; said = [l for l in t.splitlines() if "NOT SHOWN" in l]; s.assertEqual(len(said), 1, t); s.assertTrue(said[0].startswith("- a: "))
        for x in ("_a = box(1)\na = _a\nb = _a | move(3,0,0)\n", "".join(f"c_{i} = box(1, at=({i * 3},0,0))\n" for i in range(4)), "c_0 = box(1)\nc_1 = cyl(1,1,at=(5,0,0))\n"): s.assertNotIn("NOT SHOWN", v.call("check", script=x)[1])

    def test_export_counts_what_is_in_the_file(s):
        v = s.server(); t = v.call("export", script='units("stud")\na = icosphere(1,6)\nb = box(1, at=(4,0,0))\n', out="a.glb", roblox=True)[1]; s.assertIn(": 6 parts, ", t); s.assertIn(", 6 collision boxes", t)
        t = v.call("export", script='units("stud")\nFace = box(1,2,3)\nFace_part = box(0.2, at=(2,0,0))\n', out="b.glb", roblox=True)[1]; s.assertIn(": 2 parts, ", t); s.assertIn("2.6 x 2.0 x 3.0 studs", t)

    def test_export_is_whole_or_nothing(s):
        v = s.server(); v.call("edit", file="p.pipe", script="a = torus(1, 0.2, segs=64)\nb = box(1, at=(4,0,0))\n", budget=400); files = lambda: {f: read(s.d + "/" + f) for f in sorted(os.listdir(s.d)) if os.path.isfile(s.d + "/" + f)}
        bad, t, pics = v.call("export", file="p.pipe", out="p.glb", roblox=True, budget=400, views=["front", "iso"]); s.assertFalse(bad, t); s.assertEqual(len(pics), 1); s.assertEqual(list(files()), ["p.glb", "p.luau", "p.pipe"])
        for w in ("wrote p.glb and p.luau", "under the budget of 400", "studs (x, y, z)", "paste p.luau"): s.assertIn(w, t)
        t = v.call("export", file="p.pipe", out="p.glb", roblox=True)[1]; s.assertIn("OVER the budget of 400", t); had = files()
        v.call("edit", file="p.pipe", edits=[{"old": "box(1, at", "new": "bx(1, at"}]); bad, t, _ = v.call("export", file="p.pipe", out="p.glb", roblox=True); s.assertTrue(bad); s.assertIn("nothing was exported", t); s.assertEqual({k: x for k, x in files().items() if k != "p.pipe"}, {k: x for k, x in had.items() if k != "p.pipe"})
        v.call("edit", file="p.pipe", edits=[{"old": "bx(1, at", "new": "box(2, at"}]); os.remove(s.d + "/p.luau"); os.mkdir(s.d + "/p.luau"); write(s.d + "/p.luau/x", ""); glb = read(s.d + "/p.glb")
        bad, t, _ = v.call("export", file="p.pipe", out="p.glb", roblox=True); s.assertTrue(bad); s.assertIn("is a folder", t); s.assertEqual(read(s.d + "/p.glb"), glb); s.assertEqual(os.listdir(s.d + "/p.luau"), ["x"])
        s.assertEqual([f for f in os.listdir(s.d) if f.startswith(".")], [])

    def test_several_topics(s):
        v = s.server(); bad, t, _ = v.call("guide", topic="language, kit, roblox, kit"); s.assertFalse(bad); s.assertEqual([l for l in t.splitlines() if l.startswith("== ")], ["== language", "== kit", "== roblox"])
        for w in ("box(", "wall(", "Studio"): s.assertIn(w, t)
        s.assertEqual(v.call("guide", topic=["kit", "roblox"])[1], v.call("guide", topic="kit roblox")[1]); s.assertEqual(v.call("guide", topic="language")[1], v.call("guide")[1])
        bad, t, _ = v.call("guide", topic="kit, nosuch"); s.assertFalse(bad); s.assertIn("nosuch", t); s.assertIn("wall(", t)
        for x in ("nosuch", "kit, --help", ",".join("abcdefghijkl")): s.assertTrue(v.call("guide", topic=x)[0], x)

    def test_says_that_it_took_too_long(s):
        bad, t, _ = s.server().call("check", script="x = sum([sum([sum([i*j for i in range(100000)]) for j in range(99999)]) for k in range(50)])\na = box(1)\n"); s.assertTrue(bad); s.assertIn("stopped after 60 s", t); s.assertIn("too slow", t)

    def test_schemas_stay_small(s):
        r = s.server().ask("tools/list")["result"]; s.assertLess(len(json.dumps(r["tools"], separators=(",", ":"))), 7000)

    def test_leaves_nothing_behind(s):
        mine = lambda: {f for f in os.listdir(tempfile.gettempdir()) if f.startswith("bleedner-") and os.stat(tempfile.gettempdir() + "/" + f).st_uid == os.getuid()}
        v = s.server(); was = mine(); v.call("render", script=BOX); v.call("check", script="a = nope()"); s.assertEqual(mine() - was, set())
        r = subprocess.run([BLEEDNER, "mcp", "--port", "1"], capture_output=True, text=True, stdin=subprocess.DEVNULL); s.assertEqual((r.returncode, r.stdout), (1, "")); s.assertIn("--dir", r.stderr)


    def test_motion(s):
        v = s.server(); t = '# goal a: hand_r fastest at 0.5; legs unchanged\nclips(a=1, once=["a"])\nrig = skeleton("biped", 1.7)\np = pose(rig, arm_r=-90*t)\nb = box(1,1,1) | bind(p)\n'
        write(s.d + "/m.pipe", t); bad, one, _ = v.call("motion", file="m.pipe", clip="a"); s.assertFalse(bad, one); s.assertIn("MOMENTS", one); s.assertNotIn("CHANGED", one); s.assertNotIn(tempfile.gettempdir(), one)
        write(s.d + "/m.pipe", t.replace("-90", "-120")); bad, two, _ = v.call("motion", file="m.pipe", clip="a"); s.assertFalse(bad, two); s.assertIn("CHANGED", two); s.assertIn("arm_r by up to 30 degrees", two); s.assertIn("holds: legs unchanged", two)
        s.assertIn("arm_r by up to 30 degrees", v.call("motion", file="m.pipe", clip="a")[1])
        s.assertFalse(v.call("motion", file="m.pipe", clip="a", times=[0, 0.5])[0])
        write(s.d + "/old.pipe", t.replace("-90", "-60")); s.assertIn("arm_r by up to 60 degrees", v.call("motion", file="m.pipe", clip="a", since="old.pipe")[1])
        bad, e, _ = v.call("motion", file="m.pipe", clip="zzz"); s.assertTrue(bad); s.assertIn("there are: a", e)
        bad, e, _ = v.call("motion", script="p = nope(1)\n" + t.split("\n", 1)[1].replace("p = ", "q = ")); s.assertTrue(bad); s.assertIn("line 1", e); s.assertTrue(v.call("motion", file="m.pipe", since="../x.pipe")[0])
        bad, h, _ = v.call("motion", file="m.pipe", clip="a", how="hand_r", times=[0.5]); s.assertFalse(bad, h); s.assertIn("forearm_r: (10,0,0)", h)
        s.assertFalse(v.call("motion", script=t)[0]); s.assertEqual(sorted(os.listdir(s.d)), ["m.pipe", "old.pipe"])


if __name__ == "__main__":
    unittest.main()
