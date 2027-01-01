#!/usr/bin/env python3
"""Radiance .hdr files with CRLF line endings decode identically to LF ones."""
import os, subprocess, tempfile

PROGRAM = os.path.realpath(os.environ.get("BLEEDNER", "bleedner"))


def main():
    pixels = bytes([128, 128, 128, 128] * 16)
    with tempfile.TemporaryDirectory() as d:
        with open(d + "/lf.hdr", "wb") as f:
            f.write(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y 4 +X 4\n" + pixels)
        with open(d + "/crlf.hdr", "wb") as f:
            f.write(b"#?RADIANCE\r\nFORMAT=32-bit_rle_rgbe\r\n\r\n-Y 4 +X 4\r\n" + pixels)
        outs = []
        for name in ("lf", "crlf"):
            p = d + f"/{name}.pipe"
            o = d + f"/{name}.png"
            with open(p, "w") as f:
                f.write(f'world(hdri="{name}.hdr")\na = box(1)\n')
            r = subprocess.run([PROGRAM, "render", "--fast", "--size", "32x32", "--out", o, p],
                               cwd=d, capture_output=True, text=True, timeout=30)
            assert r.returncode == 0, (name, r.returncode, r.stderr)
            outs.append(open(o, "rb").read())
        assert outs[0] == outs[1], "CRLF .hdr render differs from LF .hdr render"
        print("ok   CRLF .hdr matches LF .hdr byte-for-byte")


if __name__ == "__main__":
    main()
