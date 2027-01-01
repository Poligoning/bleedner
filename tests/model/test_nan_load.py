#!/usr/bin/env python3
"""Binary STL, binary PLY, and GLB files with NaN vertices are rejected rather than zeroed."""
import json, os, struct, subprocess, tempfile

PROGRAM = os.path.realpath(os.environ.get("BLEEDNER", "bleedner"))


def main():
    nan = float("nan")
    with tempfile.TemporaryDirectory() as d:
        with open(d + "/nan.stl", "wb") as f:
            f.write(b"nan stl".ljust(80, b"\x00") + struct.pack("<I", 1) + struct.pack("<12fH", 0, 0, 1, nan, 0, 0, 1, 0, 0, 0, 1, 0, 0))
        with open(d + "/nan.ply", "wb") as f:
            f.write(b"ply\nformat binary_little_endian 1.0\nelement vertex 3\nproperty float x\nproperty float y\nproperty float z\nelement face 1\nproperty list uchar int vertex_indices\nend_header\n")
            f.write(struct.pack("<9f", nan, 0, 0, 1, 0, 0, 0, 1, 0) + struct.pack("<B3i", 3, 0, 1, 2))
        vbuf = struct.pack("<9f", nan, 0, 0, 1, 0, 0, 0, 1, 0)
        jdoc = json.dumps({
            "asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}],
            "nodes": [{"mesh": 0}], "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
            "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3"}],
            "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(vbuf)}],
            "buffers": [{"byteLength": len(vbuf)}],
        }).encode()
        jdoc += b" " * (-len(jdoc) % 4)
        with open(d + "/nan.glb", "wb") as f:
            f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(jdoc) + len(vbuf)) + struct.pack("<I4s", len(jdoc), b"JSON") + jdoc + struct.pack("<I4s", len(vbuf), b"BIN\0") + vbuf)
        for fn in ("nan.stl", "nan.ply", "nan.glb"):
            r = subprocess.run([PROGRAM, "inspect", d + "/" + fn], capture_output=True, text=True, timeout=30)
            assert r.returncode == 1, (fn, r.returncode, r.stdout, r.stderr)
            print("ok  ", fn, r.stderr.strip())


if __name__ == "__main__":
    main()
