#!/usr/bin/env python3
"""A picture that is not square is as sharp on a part as the same picture in the corner of a square one.
Run: BLEEDNER=path/to/bleedner python3 tests/render/test_wide.py [--gpu]"""
import json, os, struct, subprocess, sys, tempfile, zlib
from pathlib import Path

PROGRAM = os.path.realpath(os.environ.get("BLEEDNER", "bleedner"))
ENV = {k: v for k, v in os.environ.items() if not k.startswith("BLEEDNER")}
ROOM = tempfile.TemporaryDirectory(prefix="bleedner-wide-")
DIR = Path(ROOM.name)
LONG, SHORT = 1536, 256


def png(name, w, h, shade):
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    rows = b"".join(b"\0" + bytes(v for x in range(w) for v in (shade(x, y),) * 3) for y in range(h))
    (DIR / name).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows, 1)) + chunk(b"IEND", b""))


def strip(name, w, h, u, v):
    """A rectangle of w x h metres that shows the upper left part of its picture, u wide and v high."""
    at = [(-w / 2, -h / 2, 0), (w / 2, -h / 2, 0), (w / 2, h / 2, 0), (-w / 2, h / 2, 0)]
    data = b"".join((struct.pack("<12f", *sum(at, ())), struct.pack("<8f", 0, v, u, v, u, 0, 0, 0), struct.pack("<6H", 0, 1, 2, 0, 2, 3)))
    j = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0, "name": "strip"}],
         "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "indices": 2}]}],
         "accessors": [{"bufferView": 0, "componentType": 5126, "count": 4, "type": "VEC3", "min": [-w / 2, -h / 2, 0], "max": [w / 2, h / 2, 0]},
                       {"bufferView": 1, "componentType": 5126, "count": 4, "type": "VEC2"}, {"bufferView": 2, "componentType": 5123, "count": 6, "type": "SCALAR"}],
         "bufferViews": [{"buffer": 0, "byteOffset": o, "byteLength": n} for o, n in ((0, 48), (48, 32), (80, 12))], "buffers": [{"byteLength": len(data)}]}
    head = json.dumps(j).encode()
    head += b" " * (-len(head) % 4)
    (DIR / name).write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(head) + len(data)) + struct.pack("<I4s", len(head), b"JSON") + head + struct.pack("<I4s", len(data), b"BIN\0") + data)


def seen(glb, picture, size, how):
    """The reds of the picture that a render gives."""
    pipe, out = DIR / "a.pipe", DIR / "a.png"
    out.unlink(missing_ok=True)
    pipe.write_text(f'p = load("{glb}") | mat("p", texture="{picture}", roughness=1, wear=0, round=0)\nlight("sun", dir=(0,1,-0.3), power=3)\n'
                    f'camera((0,-1.6,0), (0,0,0), fov={44 * size[1] / max(size):.3f})\nrender(size=({size[0]},{size[1]}), spp=16, ground=false)\n')
    r = subprocess.run([PROGRAM, "render", "-q", *how, "--out", out, pipe], cwd=DIR, env=ENV, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    b, at, data = out.read_bytes(), 8, b""
    while at < len(b):
        n, kind = struct.unpack(">I4s", b[at:at + 8])
        data, at = data + b[at + 8:at + 8 + n] if kind == b"IDAT" else data, at + n + 12
    raw, row, reds, w = zlib.decompress(data), [0] * (size[0] * 3), [], size[0] * 3
    for y in range(size[1]):
        k, line, new = raw[y * (w + 1)], raw[y * (w + 1) + 1:(y + 1) * (w + 1)], []
        for i, v in enumerate(line):
            a, up, c = new[i - 3] if i > 2 else 0, row[i], row[i - 3] if i > 2 else 0
            p = a + up - c
            near = min((a, up, c), key=lambda q: abs(p - q))
            new.append(v + (0, a, up, (a + up) // 2, near)[k] & 255)
        row = new
        reds += row[::3]
    return reds


def main():
    how = sys.argv[1:]
    stripes = lambda i: 0 if i // 6 % 2 else 255
    png("wide.png", LONG, SHORT, lambda x, y: stripes(x))
    png("tall.png", SHORT, LONG, lambda x, y: stripes(y))
    png("across.png", LONG, LONG, lambda x, y: stripes(x))
    png("down.png", LONG, LONG, lambda x, y: stripes(y))
    part, bad = SHORT / LONG, 0
    strip("wide.glb", 1.2, 0.2, 1, 1), strip("wide-part.glb", 1.2, 0.2, 1, part)
    strip("tall.glb", 0.2, 1.2, 1, 1), strip("tall-part.glb", 0.2, 1.2, part, 1)
    for name, square, size in (("wide", "across", (900, 160)), ("tall", "down", (160, 900))):
        for more in ([], ["--fast"]):
            a, b = seen(f"{name}.glb", f"{name}.png", size, how + more), seen(f"{name}-part.glb", f"{square}.png", size, how + more)
            off = max(abs(x - y) for x, y in zip(a, b))
            sharp = max(b) - min(b) > 150
            bad += off > 4 or not sharp
            print(f"{name}{' --fast' if more else ''}: {off} of 255 from the same stripes in a square picture{'' if sharp else ', which shows none'}")
    sys.exit(bad > 0)


main()
