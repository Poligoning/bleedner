#!/usr/bin/env python3
"""Oversized PNG and JPEG textures are rejected with an error instead of exhausting memory."""
import os, struct, subprocess, tempfile, zlib

PROGRAM = os.path.realpath(os.environ.get("BLEEDNER", "bleedner"))


def make_png(w, h):
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)
    comp = zlib.compressobj(level=9)
    row = b"\x00" + bytes(w)
    idat = b"".join(comp.compress(row) for _ in range(h)) + comp.flush()
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def make_jpg(w, h):
    nblocks = (w // 8) * (h // 8)
    scan = bytes((nblocks * 2 + 7) // 8)
    dqt = b"\xff\xdb" + struct.pack(">H", 67) + b"\x00" + bytes([1] * 64)
    sof0 = b"\xff\xc0" + struct.pack(">HBHHBBBB", 11, 8, h, w, 1, 1, 0x11, 0)
    dht_dc = b"\xff\xc4" + struct.pack(">HB", 20, 0x00) + bytes([1] + [0] * 15) + b"\x00"
    dht_ac = b"\xff\xc4" + struct.pack(">HB", 20, 0x10) + bytes([1] + [0] * 15) + b"\x00"
    sos = b"\xff\xda" + struct.pack(">HBBBBBB", 8, 1, 1, 0x00, 0, 63, 0)
    return b"\xff\xd8" + dqt + sof0 + dht_dc + dht_ac + sos + scan + b"\xff\xd9"


def main():
    with tempfile.TemporaryDirectory() as d:
        with open(d + "/big.png", "wb") as f:
            f.write(make_png(24000, 24000))
        with open(d + "/big.jpg", "wb") as f:
            f.write(make_jpg(64000, 3000))
        for img in ("big.png", "big.jpg"):
            script = d + "/s.pipe"
            with open(script, "w") as f:
                f.write(f'a = box(1, 1, 1) | mat(texture="{img}")\n')
            r = subprocess.run([PROGRAM, "render", "--fast", "--size", "32x32", "--out", d + "/o.png", script],
                               cwd=d, capture_output=True, text=True, timeout=30)
            assert r.returncode == 1 and "can't read the picture" in r.stderr, (img, r.returncode, r.stderr)
            print("ok  ", img, "rejected cleanly")


if __name__ == "__main__":
    main()
