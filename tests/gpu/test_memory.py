#!/usr/bin/env python3
"""Does the program's work stay on an AMD card when memory is short?

    BLEEDNER=path/to/bleedner python3 tests/gpu/test_memory.py

Not run by default. It needs an AMD card with HIP, Linux with /sys/class/kfd, clang, and about 15 seconds; no other program may
compute on the card meanwhile.

If the kernel moves ordinary memory that is tied to the card, the driver takes all work of the program off it for 20 to 60 ms.
AMD's runtime ties what it copies in large pieces, so src/gpu.blood copies through a buffer of the driver's own. This test
renders fur while pageout.c pages out some of the program's own memory twice a second, and counts in how many of these moments
the driver's counter evicted_ms rises. Before that buffer it was nearly all of them (52 of 57); with it, 2 of 42."""
import bisect
import glob
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCENE = """body = sphere(0.3, segs=48, at=(0,0,0.34)) | mat("coat", color="#6b5a48") | fur(length=0.09, clump=0.6)
rug = box(1.6, 1.6, 0.02, at=(0,0,0.01)) | mat("wool", color="#7a2f2a") | fur(length=0.03, curl=0.5, density=0.5)
light("area", at=(1.5,-1.6,2.2), look=(0,0,0.3), size=0.8, power=60)
camera((1.1,-2.1,1.0), (0.05,-0.1,0.33), fov=26)
render(size=(1920,1080), spp=128, denoise=false)
"""


def evicted():
    total = 0
    for f in glob.glob("/sys/class/kfd/kfd/proc/*/stats_*/evicted_ms"):
        try:
            total += int(Path(f).read_text())
        except (OSError, ValueError):
            pass  # the process has ended
    return total


def main():
    program = os.environ.get("BLEEDNER")
    if not program or not os.path.isdir("/sys/class/kfd/kfd/proc"):
        sys.exit("needs BLEEDNER=path/to/bleedner, and an AMD card with the kfd driver")
    with tempfile.TemporaryDirectory(prefix="bleedner-memory-") as d:
        d = Path(d)
        subprocess.run([os.environ.get("CLANG", "clang"), "-O2", "-shared", "-fPIC", "-pthread", "-o", d / "pageout.so", HERE / "pageout.c"], check=True)
        (d / "fur.pipe").write_text(SCENE)
        seen, done = [], threading.Event()

        def watch():
            while not done.is_set():
                seen.append((time.monotonic_ns(), evicted()))
                time.sleep(0.005)

        t = threading.Thread(target=watch)
        t.start()
        try:
            r = subprocess.run([os.path.abspath(program), "render", "--gpu", "--out", "a.png", "fur.pipe"], cwd=d, capture_output=True, text=True, timeout=300,
                               env={**os.environ, "LD_PRELOAD": str(d / "pageout.so"), "PAGEOUT_LOG": str(d / "log")})
        finally:
            done.set()
            t.join()
        if r.returncode:
            sys.exit(f"the render failed: {r.stderr or r.stdout}")
        turns = [tuple(map(int, l.split())) for l in (d / "log").read_text().splitlines()]
    times = [s[0] for s in seen]
    hit = 0
    for start, end, _ in turns:
        a, b = max(bisect.bisect_left(times, start) - 1, 0), min(bisect.bisect_right(times, end + 30_000_000), len(seen) - 1)
        hit += seen[b][1] > seen[a][1]
    print(f"{hit} of {len(turns)} page-outs, {sum(t[2] for t in turns) / max(len(turns), 1) / 1e6:.0f} MB each, took the work off the card")
    if len(turns) < 5:
        sys.exit("too few for an answer: the render was too short")
    if hit * 4 > len(turns):
        sys.exit("FAILED: memory is tied to the card")
    print("OK")


if __name__ == "__main__":
    main()
