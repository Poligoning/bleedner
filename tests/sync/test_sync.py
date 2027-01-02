#!/usr/bin/env python3
import base64, json, os, pathlib, re, shutil, signal, socket, struct, subprocess, sys, tempfile, time, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from server import BLEEDNER, LOCAL, Server, code_of, everything, write
TOP = pathlib.Path(__file__).resolve().parents[2]
CHAIR = '''units("stud")
seat = box(4, 4, 1) | move(0, 0, 3) | mat("wood", color="#a8763e")
leg = box(1, 1, 3) | move(1.5, 1.5, 1) | mat("steel", color="#808080")
group("Chair", ["seat", "leg"])
'''
DIGITS = {c: i for i, c in enumerate("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_.")}


def triples(flat):
    return list(zip(flat[::3], flat[1::3], flat[2::3]))


def volume(points, indices):
    v = 0
    for t in range(0, len(indices), 3):
        a, b, c = (points[i] for i in indices[t:t + 3])
        v += a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0]) + a[2] * (b[0] * c[1] - b[1] * c[0])
    return v / 6


def bounds(points):
    return [min(p[k] for p in points) for k in range(3)], [max(p[k] for p in points) for k in range(3)]


def placed(model, part):
    mesh = model["meshes"][part["mesh"]]
    return [tuple(a + b for a, b in zip(p, part["position"])) for p in triples(mesh["vertices"])], mesh["indices"]


def glb_parts(path):
    data = pathlib.Path(path).read_bytes()
    n = struct.unpack_from("<I", data, 12)[0]
    doc, rest = json.loads(data[20:20 + n]), data[28 + n:]

    def numbers(i):
        a = doc["accessors"][i]
        size = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}[a["type"]]
        kind = {5123: "H", 5125: "I", 5126: "f"}[a["componentType"]]
        flat = struct.unpack_from("<%d%s" % (size * a["count"], kind), rest, doc["bufferViews"][a["bufferView"]].get("byteOffset", 0))
        return flat if size == 1 else [flat[k:k + size] for k in range(0, len(flat), size)]
    out = {}

    def walk(i, at, path):
        node = doc["nodes"][i]
        at = [a + b for a, b in zip(at, node.get("translation", [0, 0, 0]))]
        if "mesh" in node:
            p = doc["meshes"][node["mesh"]]["primitives"][0]
            out[node["name"]] = {
                "group": "/".join(path), "pivot": at, "normals": numbers(p["attributes"]["NORMAL"]), "indices": numbers(p["indices"]),
                "points": [tuple(a + b for a, b in zip(q, at)) for q in numbers(p["attributes"]["POSITION"])],
                "uvs": numbers(p["attributes"]["TEXCOORD_0"]) if "TEXCOORD_0" in p["attributes"] else None,
            }
        for c in node.get("children", []):
            walk(c, at, path + [node["name"]])
    for r in doc["scenes"][0]["nodes"]:
        walk(r, [0, 0, 0], [])
    return out


def packed(word, size):
    n = 2 if word[0] == "=" else 3
    out = []
    for at in range(0 if n == 3 else 1, len(word), 6 * n):
        p = []
        for q in range(6):
            x = 0
            for c in word[at + q * n:at + q * n + n]:
                x = x * 64 + DIGITS[c]
            p.append(x / (64 ** n - 1))
        out.append(([(p[k] + p[k + 3] - 1) / 2 * size[k] for k in range(3)], [(p[k + 3] - p[k]) * size[k] for k in range(3)]))
    return out


def exported(path):
    text = re.search(r"local DATA = \[\[\n(.*?)\]\]", pathlib.Path(path).read_text(), re.S).group(1)
    shapes, looks, parts, lights, origin, top, pivot = [], [], {}, [], None, 0, None
    for line in text.split(";"):
        f = line.split()
        def v(i): return [float(x) for x in f[i:i + 3]]
        if not f:
            continue
        if f[0] == "S":
            size, boxes, i = v(1), [], 4
            while i < len(f):
                w = f[i][0]
                if w == "*":
                    boxes.append(([0, 0, 0], size, None))
                elif w in "UT":
                    boxes.append((v(i + 1), v(i + 4), (v(i + 7), v(i + 10)) if w == "T" else None))
                    i += 12 if w == "T" else 6
                elif w == "R":
                    mid, x, y = v(i + 1), v(i + 7), v(i + 10)
                    z = [x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0]]
                    for c, s in packed(f[i + 13], v(i + 4)):
                        boxes.append(([mid[k] + x[k] * c[0] + y[k] * c[1] + z[k] * c[2] for k in range(3)], s, (x, y)))
                    i += 13
                else:
                    boxes += [(c, s, None) for c, s in packed(f[i], size)]
                i += 1
            shapes.append((size, boxes))
        elif f[0] == "C":
            looks.append((f[1], f[2], float(f[3]), float(f[4])))
        elif f[0] == "P":
            n, i = None if f[2] == "-" else int(f[2]), 5
            if f[4] == "a":
                pivot, i = v(5), 8
            elif f[4] == "b":
                pivot = None
            shape = None
            while i < len(f):
                if f[i] == "+":
                    shape = shapes[top]
                    top += 1
                elif f[i] != "0":
                    shape = shapes[int(f[i]) - 1]
                at = v(i + 1)
                parts[f[1] if n is None else f[1] + str(n)] = {
                    "size": shape[0], "at": at, "look": looks[int(f[3]) - 1], "pivot": pivot or [at[0], at[1] - shape[0][1] / 2, at[2]],
                    "boxes": [([a + b for a, b in zip(at, c)], s, axes) for c, s, axes in shape[1]],
                }
                n, i = None if n is None else n + 1, i + 4
        elif f[0] == "L":
            lights.append({"part": list(parts)[int(f[1]) - 1], "kind": int(f[2]), "at": v(3), "color": f[9], "bright": float(f[10]), "range": float(f[11]), "angle": float(f[12])})
        elif f[0] == "O":
            origin = v(1)
    return parts, lights, origin


class Sync(unittest.TestCase):
    def setUp(s):
        t = tempfile.TemporaryDirectory(); s.addCleanup(t.cleanup)
        s.d = os.path.realpath(t.name)

    def near(s, a, b, by, what=""):
        s.assertEqual(len(a), len(b), what)
        for x, y in zip(a, b):
            s.assertLessEqual(abs(x - y), by, "%s: %s is not %s" % (what, a, b))

    def serve(s, text, *more, name="chair.pipe", **k):
        if text is not None:
            write(s.d + "/" + name, text)
        v = Server(s.d, name, *more, **k); s.addCleanup(v.log.close); s.addCleanup(v.end, signal.SIGKILL)
        return v

    def refused(s, *args):
        r = subprocess.run([BLEEDNER, "sync", *args], cwd=s.d, capture_output=True, text=True, timeout=20)
        s.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        s.assertTrue(r.stderr.startswith("error: "), r.stderr)
        return r.stderr


class Served(Sync):
    def test_state_and_model(s):
        v = s.serve(CHAIR); state = v.ready()
        s.assertEqual((state["program"], state["version"], state["name"], state["rev"], state["error"]), ("bleedner", 1, "chair", 1, ""))
        m = v.model(1)
        s.assertEqual((m["name"], m["rev"], m["session"]), ("chair", 1, state["session"]))
        s.assertEqual(m, v.model())
        seat, leg = m["parts"]
        s.assertEqual((seat["name"], seat["group"], seat["size"], seat["position"]), ("seat", "Chair", [4, 1, 4], [0, 3, 0]))
        s.assertEqual((leg["name"], leg["size"], leg["position"], leg["color"], leg["material"]), ("leg", [1, 3, 1], [1.5, 1, -1.5], "808080", "Metal"))
        s.assertEqual([g["path"] for g in m["groups"]], ["Chair"])

    def test_an_edit_is_a_new_revision(s):
        v = s.serve(CHAIR); v.ready()
        write(s.d + "/chair.pipe", CHAIR.replace("box(4, 4, 1)", "box(6, 4, 1)"))
        s.assertEqual(v.ready(2)["rev"], 2)
        s.assertEqual(v.model(2)["parts"][0]["size"], [6, 1, 4])
        code, body, _ = v.get("/v1/model?rev=1")
        s.assertEqual((code, json.loads(body)["error"]), (409, "the model is at rev 2 now"))

    def test_a_save_that_changes_nothing_keeps_the_revision(s):
        v = s.serve(CHAIR); v.ready()
        write(s.d + "/chair.pipe", CHAIR + "# a comment\n")
        end = time.monotonic() + 20
        while "the model is the same" not in v.said():
            s.assertLess(time.monotonic(), end, v.said()); time.sleep(0.05)
        s.assertEqual(v.state()["rev"], 1)

    def test_an_error_keeps_the_last_model(s):
        v = s.serve(CHAIR); v.ready()
        write(s.d + "/chair.pipe", CHAIR + "back = bix(1, 1, 1)\n")
        state = v.until(lambda x: x["error"])
        s.assertIn("bix", state["error"])
        s.assertEqual(state["rev"], 1)
        s.assertEqual(len(v.model(1)["parts"]), 2)
        write(s.d + "/chair.pipe", CHAIR + "back = box(1, 1, 1)\n")
        s.assertEqual(v.until(lambda x: x["rev"] == 2)["error"], "")
        s.assertEqual(len(v.model(2)["parts"]), 3)

    def test_back_to_the_model_before_an_error(s):
        v = s.serve(CHAIR); v.ready()
        write(s.d + "/chair.pipe", "seat = (\n"); v.until(lambda x: x["error"])
        write(s.d + "/chair.pipe", CHAIR)
        s.assertEqual(v.until(lambda x: not x["error"])["rev"], 1)

    def test_a_script_with_an_error_at_the_start(s):
        v = s.serve("seat = (\n"); state = v.until(lambda x: x["error"])
        s.assertEqual(state["rev"], 0)
        s.assertEqual(v.get("/v1/model")[0], 404)
        write(s.d + "/chair.pipe", CHAIR)
        s.assertEqual(v.ready()["error"], "")

    def test_a_deleted_script(s):
        v = s.serve(CHAIR); v.ready()
        os.remove(s.d + "/chair.pipe")
        s.assertEqual(v.until(lambda x: x["error"])["rev"], 1)
        write(s.d + "/chair.pipe", CHAIR.replace("box(1, 1, 3)", "box(1, 1, 2)"))
        s.assertEqual(v.ready(2)["error"], "")

    def test_a_script_without_parts(s):
        v = s.serve(CHAIR); v.ready()
        for text in ("", "# nothing yet\n", "_a = box(1, 1, 1)\n"):
            write(s.d + "/chair.pipe", text)
            s.assertIn("makes no part", v.until(lambda x: x["error"])["error"])
            s.assertEqual(len(v.model(1)["parts"]), 2)
            write(s.d + "/chair.pipe", CHAIR)
            s.assertEqual(v.until(lambda x: not x["error"])["rev"], 1)

    def test_an_editor_that_swaps_the_file(s):
        v = s.serve(CHAIR); v.ready()
        write(s.d + "/new", CHAIR.replace("box(1, 1, 3)", "box(1, 1, 2)"))
        os.replace(s.d + "/new", s.d + "/chair.pipe")
        s.assertEqual(v.ready(2)["error"], "")
        s.assertNotIn("error", v.said())

    def test_a_loaded_file(s):
        obj = "v 0 0 0\nv %d 0 0\nv 0 2 0\nv 0 0 2\nf 1 3 2\nf 1 2 4\nf 1 4 3\nf 2 3 4\n"
        write(s.d + "/rock.obj", obj % 2)
        v = s.serve('units("stud")\nrock = load("rock.obj")\n', name="rock.pipe"); v.ready()
        first = v.model()["parts"][0]["size"]
        write(s.d + "/rock.obj", obj % 5)
        v.ready(2)
        s.assertNotEqual(v.model()["parts"][0]["size"], first)

    def test_clean_end(s):
        for how in (signal.SIGINT, signal.SIGTERM):
            v = s.serve(CHAIR); v.ready()
            s.assertEqual(v.end(how), 0)
            s.assertIn("sync: ended", v.said())
            s.assertEqual(s.serve(CHAIR, port=v.port).ready()["rev"], 1)

    def test_words_before_it_starts(s):
        v = s.serve(CHAIR)
        s.assertIn("port %d is taken" % v.port, s.refused("--port", str(v.port), "chair.pipe"))
        s.assertEqual(v.ready()["rev"], 1)
        s.assertIn("one script", s.refused())
        s.assertIn("no file gone.pipe", s.refused("gone.pipe"))
        for port in ("80", "70000", "x", ""):
            s.assertIn("from 1024 to 65535", s.refused("chair.pipe", "--port", port))
        s.assertIn("not --fast", s.refused("--fast", "chair.pipe"))

    def identity(s, name, where=""):
        v = Server(os.path.join(s.d, where), name); s.addCleanup(v.log.close); s.addCleanup(v.end, signal.SIGKILL)
        v.ready(); body = v.get("/v1/model")[1].decode(); v.end()
        s.assertNotIn(s.d, body)
        return json.loads(body)["id"]

    def test_the_identity_of_a_script(s):
        os.mkdir(s.d + "/other")
        for name in ("my-chair.pipe", "my_chair.pipe", "other/my_chair.pipe"):
            write(s.d + "/" + name, CHAIR)
        first = s.identity("my_chair.pipe")
        s.assertRegex(first, "^[0-9a-f]{16}$")
        s.assertEqual(len({first, s.identity("my-chair.pipe"), s.identity("other/my_chair.pipe")}), 3)
        write(s.d + "/my_chair.pipe", CHAIR.replace("box(4, 4, 1)", "box(6, 4, 1)"))
        for same in ("my_chair.pipe", s.d + "/my_chair.pipe", "other/../my_chair.pipe"):
            s.assertEqual(s.identity(same), first)
        s.assertEqual(s.identity("../my_chair.pipe", "other"), first)

    @unittest.skipIf(sys.platform == "win32", "links need rights there")
    def test_a_link_has_the_identity_of_its_script(s):
        write(s.d + "/chair.pipe", CHAIR)
        os.symlink("chair.pipe", s.d + "/seat.pipe")
        s.assertEqual(s.identity("seat.pipe"), s.identity("chair.pipe"))

    def test_settings(s):
        v = s.serve('units("stud")\nn = param("n", 2)\na = box(n, 1, 1)\n', "--set", "n=5")
        v.ready()
        s.assertEqual(v.model()["parts"][0]["size"], [5, 1, 1])


class Guarded(Sync):
    def setUp(s):
        super().setUp(); s.v = s.serve(CHAIR); s.v.ready()

    def ask(s, first="GET /v1/state HTTP/1.1", *headers):
        host = ["Host: %s:%d" % (LOCAL, s.v.port)]
        return s.v.raw(("\r\n".join([first, *(headers or host)]) + "\r\n\r\n").encode())

    def tearDown(s):
        s.assertEqual(s.v.state()["rev"], 1)

    def test_hosts(s):
        port = s.v.port
        for host in ("127.0.0.1:%d" % port, "localhost:%d" % port, "LOCALHOST:%d" % port):
            s.assertEqual(s.v.get("/v1/state", host)[0], 200, host)
        for host in ("evil.com", "evil.com:%d" % port, "127.0.0.1", "localhost:1", "localhost.evil.com:%d" % port, "127.0.0.1:%d.evil.com" % port, "[::1]:%d" % port, "0.0.0.0:%d" % port):
            for path in ("/v1/state", "/v1/model", "/"):
                code, body, _ = s.v.get(path, host)
                s.assertEqual(code, 403, host)
                s.assertNotIn(b"chair", body)
        good = "Host: localhost:%d" % port
        s.assertEqual(code_of(s.ask("GET /v1/state HTTP/1.1", "Accept: */*")), 400)
        s.assertEqual(code_of(s.ask("GET /v1/state HTTP/1.1", good, "Host: evil.com")), 400)

    def test_only_get(s):
        for method in ("POST", "PUT", "DELETE", "OPTIONS", "HEAD", "get"):
            s.assertEqual(code_of(s.ask(method + " /v1/state HTTP/1.1")), 405, method)
        good = "Host: localhost:%d" % s.v.port
        s.assertEqual(code_of(s.ask("POST /v1/state HTTP/1.1", good, "Content-Length: 5")), 400)
        s.assertEqual(code_of(s.ask("GET /v1/state HTTP/1.1", good, "Transfer-Encoding: chunked")), 400)

    def test_no_words_for_other_sites(s):
        code, _, headers = s.v.get("/v1/model")
        s.assertEqual(code, 200)
        s.assertFalse([h for h in headers if h.startswith("access-control")])
        s.assertEqual((headers["cache-control"], headers["x-content-type-options"]), ("no-store", "nosniff"))

    def test_no_web_pages(s):
        for h in ("Origin: https://example.com", "Origin: null", "Origin: http://127.0.0.1:%d" % s.v.port, "Sec-Fetch-Site: cross-site", "Sec-Fetch-Site: same-site"):
            for path in ("/v1/state", "/v1/model"):
                s.assertEqual(code_of(s.ask("GET %s HTTP/1.1" % path, "Host: 127.0.0.1:%d" % s.v.port, h)), 403, h)
        s.assertEqual(code_of(s.ask("GET /v1/state HTTP/1.1", "Host: 127.0.0.1:%d" % s.v.port, "Sec-Fetch-Site: none")), 200)

    def test_paths(s):
        for path in ("/", "/chair.pipe", "/v1/", "/v1/state/", "/v1/state?x", "/v1/../etc/passwd", "/../../../../etc/passwd", "/%2e%2e/%2e%2e/etc/passwd", "//etc/passwd", "/v1/model/../../chair.pipe", "/v1/models"):
            code, body, _ = s.v.get(path)
            s.assertEqual(code, 404, path)
            s.assertNotIn(b"root:", body); s.assertNotIn(b"units", body)
        for rev in ("", "x", "-1", "1.0", "../chair.pipe", "1&x=2", "9" * 40):
            s.assertEqual(s.v.get("/v1/model?rev=" + rev)[0], 400, rev)
        s.assertEqual(s.v.get("/v1/model?rev=2")[0], 409)

    def test_damaged_requests(s):
        good = "Host: localhost:%d" % s.v.port
        for first in ("GET", "GET /v1/state", "GET  /v1/state HTTP/1.1", "GET http://x/ HTTP/1.1", "GET /v1/state HTTP/2", " "):
            s.assertEqual(code_of(s.ask(first)), 400, first)
        s.assertEqual(code_of(s.ask("GET /v1/state HTTP/1.1", good, "no colon")), 400)
        s.assertEqual(code_of(s.ask("GET /v1/state HTTP/1.1", good, "Bad name: x")), 400)
        s.assertEqual(code_of(s.v.raw(b"GET /v1/\xff\x00state HTTP/1.1\r\nHost: localhost\r\n\r\n")), 400)
        s.assertEqual(code_of(s.v.raw(b"GET /v1/state HTTP/1.1\nHost: localhost\n\r\n\r\n")), 400)

    def test_huge_header(s):
        s.assertEqual(code_of(s.ask("GET /v1/state HTTP/1.1", "X: " + "a" * 9000)), 431)
        s.v.raw(b"a" * 2_000_000)

    def test_slow_client(s):
        t = time.monotonic()
        with socket.create_connection((LOCAL, s.v.port), 20) as c:
            c.sendall(b"GET /v1/st")
            s.assertEqual(s.v.state()["rev"], 1)
            s.assertEqual(code_of(everything(c)), 408)
        s.assertLess(time.monotonic() - t, 10)

    def test_a_request_in_pieces(s):
        with socket.create_connection((LOCAL, s.v.port), 20) as c:
            for piece in ("GET /v1/state HT", "TP/1.1\r\nHost: local", "host:%d\r\n\r" % s.v.port, "\n"):
                c.sendall(piece.encode()); time.sleep(0.1)
            s.assertEqual(code_of(everything(c)), 200)

    def test_too_many_guests(s):
        idle = [socket.create_connection((LOCAL, s.v.port), 20) for _ in range(16)]
        try:
            time.sleep(0.3)
            with socket.create_connection((LOCAL, s.v.port), 20) as c:
                s.assertEqual(code_of(everything(c)), 503)
        finally:
            for c in idle:
                c.close()
        time.sleep(0.3)
        s.assertEqual(s.v.state()["rev"], 1)

    def test_a_client_that_goes(s):
        for _ in range(40):
            c = socket.create_connection((LOCAL, s.v.port), 20)
            c.sendall(("GET /v1/model HTTP/1.1\r\nHost: localhost:%d\r\n\r\n" % s.v.port).encode())
            c.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0)); c.close()
        time.sleep(0.3)

    def test_only_this_machine(s):
        if not sys.platform.startswith("linux"):
            s.skipTest("reads /proc")
        rows = [r.split()[1] for p in ("/proc/net/tcp", "/proc/net/tcp6") for r in pathlib.Path(p).read_text().splitlines()[1:] if r.split()[3] == "0A"]
        s.assertEqual([r for r in rows if r.endswith(":%04X" % s.v.port)], ["0100007F:%04X" % s.v.port])


class Agrees(Sync):
    def compare(s, script, *more):
        shutil.copy(script, s.d) if os.path.sep in script else None
        name = os.path.basename(script)
        v = s.serve(None, *more, name=name); v.ready(); m = v.model()
        s.assertEqual(v.state()["error"], "")
        v.end()
        told = subprocess.run([BLEEDNER, "eval", "--json", "--roblox", "--no-rig", *more, "--out", "out.glb", name], cwd=s.d, capture_output=True, text=True, timeout=120)
        s.assertEqual(told.returncode, 0, told.stdout + told.stderr)
        pictured = []
        glb = glb_parts(s.d + "/out.glb"); parts, lights, origin = exported(s.d + "/out.luau")
        s.assertEqual([p["name"] for p in m["parts"]], list(parts))
        s.assertEqual(set(glb), set(parts))
        for p in m["parts"]:
            n, g, e = p["name"], glb[p["name"]], parts[p["name"]]
            points, indices = placed(m, p)
            s.assertEqual(p["group"], g["group"], n)
            s.assertEqual(m["meshes"][p["mesh"]]["triangles"], len(indices) // 3, n)
            s.assertLessEqual(len(indices) // 3, 20000, n)
            size = max(e["size"])
            if g["uvs"]:
                pictured.append(n)
            else:
                s.assertEqual(indices, list(g["indices"]), n)
                for a, b in zip(points, g["points"]):
                    s.near(a, b, 2e-4 + size * 1e-6, n)
                for a, b in zip(triples(m["meshes"][p["mesh"]]["normals"]), g["normals"]):
                    s.near(a, b, 2e-3, n)
            s.assertLessEqual(abs(volume(points, indices) - volume(g["points"], g["indices"])), 1e-3 * max(1, size ** 3) , n)
            lo, hi = bounds(points)
            s.near(p["size"], [b - a for a, b in zip(lo, hi)], 3e-4, n)
            s.near(p["position"], [(a + b) / 2 for a, b in zip(lo, hi)], 3e-4, n)
            s.near(p["position"], e["at"], 2e-3, n)
            s.near(p["size"], e["size"], 2e-3, n)
            s.near(p["pivot"], e["pivot"], 2e-3, n)
            s.assertEqual((p["color"].upper(), p["material"]), e["look"][:2], n)
            s.near((p["transparency"], p["reflectance"]), e["look"][2:], 0.006, n)
            s.assertEqual(len(p["boxes"]), len(e["boxes"]), n)
            for a in p["boxes"]:
                level = "right" not in a
                at, extent, axes = min((b for b in e["boxes"] if (b[2] is None) == level), key=lambda b: max(abs(x - y) for x, y in zip(b[0] + b[1], a["at"] + a["size"])))
                s.near(a["at"], at, 1e-2 + size * 3e-4, n)
                s.near(a["size"], extent, 1e-2 + size * 6e-4, n)
                if axes:
                    s.near(a["right"] + a["up"], axes[0] + axes[1], 1e-3, n)
        s.assertEqual(len(m["lights"]), len(lights))
        for a, b in zip(m["lights"], lights):
            s.assertEqual((a["part"], a["color"].upper()), (b["part"], b["color"]))
            s.near(a["position"], b["at"], 2e-3)
            s.near((a["brightness"], a["range"], a["angle"]), (b["bright"], b["range"], b["angle"]), 0.06)
        s.near(m["pivot"], origin, 2e-3)
        s.assertEqual(any(x.startswith("Patterns and pictures") for x in m["notes"]), bool(pictured), pictured)
        return m, json.loads(told.stdout)["parts"]

    def measured(s, m, told):
        for p in m["parts"]:
            points, indices = placed(m, p)
            e = told[p["name"]]
            s.assertLessEqual(abs(volume(points, indices) - e["volume"]), 2e-3 * max(1, e["volume"]), p["name"])
            (ax, ay, az), (bx, by, bz) = e["bbox_min"], e["bbox_max"]
            lo, hi = bounds(points)
            s.near(lo, [ax, az, -by], 6e-3, p["name"]); s.near(hi, [bx, bz, -ay], 6e-3, p["name"])

    def test_examples(s):
        for name in ("crate", "house", "lamp_post", "stair_tower", "rock", "imp"):
            with s.subTest(name):
                m, told = s.compare(str(TOP / "examples" / "roblox" / (name + ".pipe")))
                if name in ("crate", "house", "lamp_post"):
                    s.measured(m, told)

    def test_collide_and_lights(s):
        script = str(TOP / "examples" / "roblox" / "lamp_post.pipe")
        m, _ = s.compare(script, "--collide", "0", "--no-lights")
        s.assertEqual((m["lights"], [p["boxes"] for p in m["parts"]]), ([], [[], [], []]))
        m, _ = s.compare(script, "--collide", "3")
        s.assertTrue(all(1 <= len(p["boxes"]) <= 3 for p in m["parts"])); s.assertEqual(len(m["lights"]), 1)

    def test_over_20000_triangles(s):
        write(s.d + "/ball.pipe", 'units("stud")\nball = sphere(5, segs=180)\nb = box(1, 1, 1) | move(9, 0, 0)\n')
        m, told = s.compare("ball.pipe")
        cut = [p for p in m["parts"] if p["name"].startswith("ball")]
        s.assertGreater(len(cut), 1)
        s.assertTrue([n for n in m["notes"] if n.startswith("ball has ") and "over Roblox's 20000" in n], m["notes"])
        whole = sum(volume(*placed(m, p)) for p in cut)
        s.assertLess(abs(whole / told["ball"]["volume"] - 1), 2e-3)
        m, _ = s.compare("ball.pipe", "--roblox-decimate")
        s.assertEqual([p["name"] for p in m["parts"]], ["ball", "b"])

    def test_copies_share_a_mesh(s):
        write(s.d + "/posts.pipe", 'units("stud")\n' + "".join('p%d = cylinder(0.5, 4) | move(%d, 0, 0)\n' % (i, i * 3) for i in range(5)))
        m, _ = s.compare("posts.pipe")
        s.assertEqual((len(m["parts"]), len(m["meshes"])), (5, 1))

    def test_names_that_differ_only_in_case(s):
        write(s.d + "/odd.pipe", 'units("stud")\nleg = box(1, 1, 1)\nLeg = box(1, 1, 2) | move(3, 0, 0)\n')
        m, _ = s.compare("odd.pipe")
        s.assertEqual(len({p["name"].lower() for p in m["parts"]}), 2)

    def test_uvs_of_its_own(s):
        write(s.d + "/uv.pipe", 'units("stud")\na = box(4, 2, 1) | unwrap()\n')
        m, _ = s.compare("uv.pipe")
        uvs = m["meshes"][0]["uvs"]
        s.assertEqual(len(uvs) * 3, len(m["meshes"][0]["vertices"]) * 2)
        s.assertTrue(0 <= min(uvs) < max(uvs) <= 1, uvs)

    def test_pictures(s):
        write(s.d + "/wall.pipe", 'units("stud")\na = box(6, 1, 4) | mat("x", shader="bricks")\nb = box(1, 1, 1) | move(9, 0, 0) | mat("y", color="#ff0000")\n')
        v = s.serve(None, name="wall.pipe"); v.ready(); m = v.model()
        a, b = (next(p for p in m["parts"] if p["name"] == n) for n in "ab")
        s.assertNotIn("picture", b)
        t = m["pictures"][a["picture"]]
        px = base64.b64decode(t["rgba"])
        s.assertEqual(len(px), t["width"] * t["height"] * 4)
        s.assertLessEqual(max(t["width"], t["height"]), 512)
        s.assertEqual(set(px[3::4]), {255})
        s.assertGreater(len(set(px[::4])), 8)
        uvs = m["meshes"][a["mesh"]]["uvs"]
        s.assertEqual(len(uvs) * 3, len(m["meshes"][a["mesh"]]["vertices"]) * 2)
        s.assertTrue(-1e-4 <= min(uvs) < max(uvs) <= 1.0001)

    def test_a_detail_after_a_save(s):
        text = 'units("stud")\n_f = icosphere(2, 4) | deform(noise, amount=0.3, scale=0.6)\na = _f | decimate(faces=100) | detail(_f, size=64)\n'
        write(s.d + "/rock.pipe", text)
        v = s.serve(None, name="rock.pipe"); v.ready()
        for k in (2, 3):
            write(s.d + "/rock.pipe", text + "b = box(1, 1, %d) | move(9, 0, 0)\n" % k)
            state = v.until(lambda x: not x["busy"] and (x["rev"] >= k or x["error"]))
            s.assertEqual((state["rev"], state["error"]), (k, ""))

    def test_the_export_stays(s):
        write(s.d + "/chair.pipe", CHAIR)
        def files():
            subprocess.run([BLEEDNER, "eval", "--roblox", "--out", "chair.glb", "chair.pipe"], cwd=s.d, check=True, capture_output=True, timeout=60)
            return [pathlib.Path(s.d, f).read_bytes() for f in ("chair.glb", "chair.luau")]
        before = files()
        v = s.serve(None); v.ready(); v.end()
        s.assertEqual(files(), before)
        s.assertEqual(sorted(os.listdir(s.d)), ["chair.glb", "chair.luau", "chair.pipe"])

    @unittest.skipUnless(sys.platform == "darwin" and shutil.which("nm"), "about macOS, needs nm")
    def test_an_export_does_not_pay_for_sockets(s):
        "A Mac looks up what a program is linked with at every start: see src/far.blood."
        names = set(subprocess.run(["nm", "-u", BLEEDNER], check=True, capture_output=True, text=True).stdout.split())
        s.assertIn("_open", names); s.assertEqual(names & {"_socket", "_bind", "_listen", "_accept", "_recv", "_send", "_setsockopt", "_shutdown", "_poll"}, set())


if __name__ == "__main__":
    unittest.main()
