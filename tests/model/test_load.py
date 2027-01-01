#!/usr/bin/env python3
"""A GLB of several parts keeps its UVs through load(), a save and --roblox: run with BLEEDNER=binary. Each part is a box whose
UVs follow from the place and from which part it is, so that those of any point of the result can be worked out."""
import json, os, struct, subprocess, sys, tempfile, zlib

PROGRAM = os.path.realpath(os.environ.get("BLEEDNER", "bleedner"))
os.environ.setdefault("BLEEDNER_CACHE", "off")  # Else the tests fill the folder of who runs them.
STUD = 0.28
PARTS = 3


def uv_at(p):
    k = int((p[0] + 1) // 3)
    x = p[0] - 3 * k
    return 0.1 + 0.25 * k + 0.08 * x + 0.03 * p[2], 0.2 + 0.3 * p[1] + 0.05 * p[2]


def png(shade):
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    rows = b"".join(b"\0" + bytes((shade, x * 16, y * 16)[c] for x in range(16) for c in range(3)) for y in range(16))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 16, 16, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def write_glb(path, pictures, bare=()):
    """PARTS boxes 3 apart. pictures: for each part which picture it has, or None. bare: the parts without UVs."""
    data, views, acc, meshes, nodes = bytearray(), [], [], [], []

    def view(d):
        data.extend(b"\0" * (-len(data) % 4))
        views.append({"buffer": 0, "byteOffset": len(data), "byteLength": len(d)})
        data.extend(d)
        return len(views) - 1

    def numbers(rows, kind):
        flat = [x for r in rows for x in r]
        acc.append({"bufferView": view(struct.pack("<%d%s" % (len(flat), "H" if kind == "SCALAR" else "f"), *flat)), "count": len(rows),
                    "componentType": 5123 if kind == "SCALAR" else 5126, "type": kind})
        return len(acc) - 1
    for k in range(PARTS):
        at, ids = [], []
        for axis in range(3):
            for side in (0, 1):
                n = len(at)
                for a, b in ((0, 0), (1, 0), (1, 1), (0, 1)):
                    p = [0, 0, 0]
                    p[axis], p[(axis + 1) % 3], p[(axis + 2) % 3] = side, a, b
                    at.append(p)
                ids += [[n + i] for i in ((0, 1, 2, 0, 2, 3) if side else (0, 2, 1, 0, 3, 2))]
        has = {"POSITION": numbers(at, "VEC3")}
        if k not in bare:
            has["TEXCOORD_0"] = numbers([uv_at((p[0] + 3 * k, p[1], p[2])) for p in at], "VEC2")
        meshes.append({"primitives": [{"attributes": has, "indices": numbers(ids, "SCALAR"), "material": k}]})
        nodes.append({"mesh": k, "name": "part%d" % k, "translation": [3 * k, 0, 0]})
    used = sorted({p for p in pictures if p is not None})
    look = [{"baseColorFactor": [0.2 + 0.2 * k, 0.5, 0.5, 1]} if p is None else {"baseColorTexture": {"index": used.index(p)}} for k, p in enumerate(pictures)]
    j = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": list(range(PARTS))}], "nodes": nodes, "meshes": meshes,
         "materials": [{"name": "m%d" % k, "pbrMetallicRoughness": m} for k, m in enumerate(look)], "accessors": acc}
    if used:
        j["images"] = [{"mimeType": "image/png", "bufferView": view(png(60 * p))} for p in used]
        j["textures"] = [{"source": i} for i in range(len(used))]
    data.extend(b"\0" * (-len(data) % 4))
    j["bufferViews"], j["buffers"] = views, [{"byteLength": len(data)}]
    text = json.dumps(j).encode()
    text += b" " * (-len(text) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(data)) + struct.pack("<I4s", len(text), b"JSON") + text + struct.pack("<I4s", len(data), b"BIN\0") + data)


class Glb:
    def __init__(s, path):
        with open(path, "rb") as f:
            d = f.read()
        n = struct.unpack_from("<I", d, 12)[0]
        s.j, s.bin = json.loads(d[20:20 + n]), d[28 + n:]

    def rows(s, i):
        a = s.j["accessors"][i]
        k = {"VEC2": 2, "VEC3": 3}[a["type"]]
        x = struct.unpack_from("<%df" % (k * a["count"]), s.bin, s.j["bufferViews"][a["bufferView"]].get("byteOffset", 0) + a.get("byteOffset", 0))
        return [x[i:i + k] for i in range(0, len(x), k)]

    def points(s, scale):
        """(place, uv or None) of every point, in the space of the script."""
        for n in s.j["nodes"]:
            if "mesh" in n:
                by = n.get("translation", [0, 0, 0])
                for p in s.j["meshes"][n["mesh"]]["primitives"]:
                    at = s.rows(p["attributes"]["POSITION"])
                    uv = s.rows(p["attributes"]["TEXCOORD_0"]) if "TEXCOORD_0" in p["attributes"] else [None] * len(at)
                    for q, t in zip(at, uv):
                        yield [(a + b) * scale for a, b in zip(q, by)], t

    def picture(s, material):
        t = s.j["materials"][material]["pbrMetallicRoughness"]["baseColorTexture"]["index"]
        v = s.j["bufferViews"][s.j["images"][s.j["textures"][t]["source"]]["bufferView"]]
        return s.bin[v.get("byteOffset", 0):][:v["byteLength"]]


def run(d, script, *more):
    with open(d + "/s.pipe", "w") as f:
        f.write(script + "\n")
    r = subprocess.run([PROGRAM, "eval", *more, "--out", d + "/o.glb", d + "/s.pipe"], capture_output=True, text=True, cwd=d, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    return Glb(d + "/o.glb")


def check(glb, scale=1.0, bare=()):
    n, off = 0, 0.0
    for p, uv in glb.points(scale):
        assert uv is not None, "a point without UVs"
        want = (0, 1) if int((p[0] + 1) // 3) in bare else uv_at(p)
        off = max(off, abs(uv[0] - want[0]), abs(uv[1] - want[1]))
        n += 1
    assert n >= 8 * PARTS, "only %d points" % n
    assert off < 1e-5, "UVs are off by up to %.3g" % off
    return "%d points" % n


def main():
    bad = 0
    with tempfile.TemporaryDirectory() as d:
        write_glb(d + "/plain.glb", [None] * PARTS)
        write_glb(d + "/some.glb", [None] * PARTS, bare=(1,))
        write_glb(d + "/many.glb", [1, 2, 3])
        write_glb(d + "/one.glb", [1, 1, 1])
        with open(d + "/own.png", "wb") as f:
            f.write(png(200))

        def shared():
            g = run(d, 'a = load("one.glb", parts=true)', "--roblox")
            assert len(g.j["images"]) == 1, "one picture is in the file %d times" % len(g.j["images"])
            assert len(g.j["materials"]) == PARTS and len({g.picture(k) for k in range(PARTS)}) == 1
            return check(g, STUD)

        def apart():
            g = run(d, 'a = load("many.glb", parts=true)', "--roblox")
            assert len(g.j["images"]) == PARTS and len({g.picture(k) for k in range(PARTS)}) == PARTS
            return check(g, STUD)
        for name, job in (
            ("colours only, saved", lambda: check(run(d, 'a = load("plain.glb")'))),
            ("a part without UVs among them", lambda: check(run(d, 'a = load("some.glb")'), bare=(1,))),
            ("a picture each, saved", lambda: check(run(d, 'a = load("many.glb")'))),
            ("one part, and all of another file", lambda: check(run(d, 'a = load("many.glb", part="part1")\nb = load("plain.glb")'))),
            ("loaded, saved and loaded again", lambda: (run(d, 'a = load("plain.glb")'), os.replace(d + "/o.glb", d + "/again.glb"), check(run(d, 'a = load("again.glb")')))[2]),
            ("--roblox with a picture of its own", lambda: check(run(d, 'a = load("plain.glb") | mat(texture="own.png")', "--roblox"), STUD)),
            ("--roblox, parts that share a picture", shared),
            ("--roblox, parts with a picture each", apart),
        ):
            try:
                print("ok  ", name + ":", job())
            except AssertionError as e:
                bad += 1
                print("FAIL", name + ":", e)
        # A face with UVs that names a point that is not there is an error, not a fault of the program.
        with open(d + "/bad.obj", "w") as f:
            f.write("v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nvt 0 0\nvt 1 0\nvt 1 1\nvt 0 1\nf 1/1 2/2 3/3 9/4\n")
        r = subprocess.run([PROGRAM, "inspect", "bad.obj"], capture_output=True, text=True, cwd=d, timeout=60)
        good = r.returncode == 1 and "missing vertex" in r.stderr
        bad += not good
        print("ok  " if good else "FAIL", "a face with a point that is not there:", r.stderr.strip()[:80])
    sys.exit(bad > 0)


if __name__ == "__main__":
    main()
