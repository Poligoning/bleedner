#!/usr/bin/env python3
"""A backslash before a multi-byte UTF-8 character in a glTF name does not corrupt or truncate the name."""
import json, os, struct, subprocess, tempfile

PROGRAM = os.path.realpath(os.environ.get("BLEEDNER", "bleedner"))


def main():
    with tempfile.TemporaryDirectory() as d:
        v = struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 1, 0)
        j = json.dumps({
            "asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}],
            "nodes": [{"mesh": 0, "name": "PLACEHOLDER"}],
            "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
            "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"}],
            "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(v)}],
            "buffers": [{"byteLength": len(v)}],
        }).encode().replace(b'"PLACEHOLDER"', b'"a\\\xc3\xa9_rest"')
        j += b" " * (-len(j) % 4)
        with open(d + "/esc.glb", "wb") as f:
            f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(j) + len(v)) + struct.pack("<I4s", len(j), b"JSON") + j + struct.pack("<I4s", len(v), b"BIN\0") + v)
        r = subprocess.run([PROGRAM, "inspect", d + "/esc.glb"], capture_output=True, text=True, timeout=30)
        assert r.returncode == 0 and "a\u00e9_rest" in r.stdout, (r.returncode, r.stdout, r.stderr)
        print("ok   glTF UTF-8 escape preserved:", r.stdout.strip())


if __name__ == "__main__":
    main()
