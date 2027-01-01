#!/usr/bin/env python3
"""Build the stand-in driver: python3 tests/gpu/standin/build.py OUT.so [--kernels DIR] [--windows]

DIR is the folder with kernels.cpp and include/, gpu/kernels/gpu if not given. The stand-in fits only a Bleedner with
kernels of the same sources. Needs clang and nothing else. --windows makes a DLL, with CLANG=.../x86_64-w64-mingw32-clang++ of llvm-mingw. CLANG names another clang, BLEEDNER_STANDIN_FLAGS adds flags."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
KERNELS = HERE.parents[2] / "gpu/kernels/gpu"
SETS = {"kernels": [], "fur": ["-DBLEEDNER_FUR"], "air": ["-DBLEEDNER_FUR", "-DBLEEDNER_AIR"]}  # as in gpu/build.py


def build(out, kernels=KERNELS, windows=False):
    clang = os.environ.get("CLANG", "clang++")
    flags = ["-std=c++17", "-O3", *([] if windows else ["-fPIC"]), "-fvisibility=hidden", "-pthread", *os.environ.get("BLEEDNER_STANDIN_FLAGS", "").split()]
    out = Path(out).resolve()
    queues = ["-DBLEEDNER_STREAM"] if (Path(kernels) / "../stream/stream.cpp").exists() else []
    with tempfile.TemporaryDirectory() as d, ThreadPoolExecutor() as pool:
        def one(name, source, *more):
            subprocess.run([clang, *flags, *more, "-c", HERE / source, "-o", f"{d}/{name}.o"], check=True)
        waits = [pool.submit(one, "driver", "driver.cpp", "-Wall", "-Wextra")]
        waits += [pool.submit(one, name + rays, "set.cpp", f"-I{kernels}", f"-I{kernels}/include", f"-DSET=standin_{name}{rays}", "-DCALLED=inline",
                              "-Wno-unknown-attributes", "-fno-strict-aliasing", "-fno-math-errno", *more, *(queues if name != "kernels" else []), *(["-DBLEEDNER_RAYS"] if rays else []))
                  for rays in ("", "_rays") for name, more in SETS.items()]
        if "BLEEDNER_FROST" in (Path(kernels) / "../metal/shaders/Intersect.metal").read_text():
            waits += [pool.submit(one, name + rays, "set.cpp", f"-I{kernels}", f"-I{kernels}/include", f"-DSET=standin_{name}{rays}", "-DCALLED=inline",
                                  "-Wno-unknown-attributes", "-fno-strict-aliasing", "-fno-math-errno", "-DBLEEDNER_FROST", *more, *(["-DBLEEDNER_RAYS"] if rays else []))
                      for rays in ("", "_rays") for name, more in (("frost", []), ("frostair", [*SETS["air"], *queues]))]
        if (Path(kernels) / "../metal/shaders/Rich.metal").exists():
            waits += [pool.submit(one, name + rays, "set.cpp", f"-I{kernels}", f"-I{kernels}/include", f"-DSET=standin_{name}{rays}", "-DCALLED=inline",
                                  "-Wno-unknown-attributes", "-fno-strict-aliasing", "-fno-math-errno", "-DBLEEDNER_LOOKS", *more, *(["-DBLEEDNER_RAYS"] if rays else []))
                      for rays in ("", "_rays") for name, more in (("looks", []), ("looksair", [*SETS["air"], "-DBLEEDNER_FROST", *queues]))]
            waits += [pool.submit(one, "drawlook", "draw.cpp", f"-I{kernels}", f"-I{kernels}/include", "-DSET=standin_drawlook", "-DCALLED=inline", "-DBLEEDNER_LOOKS",
                                  "-Wno-unknown-attributes", "-fno-strict-aliasing", "-fno-math-errno")]
        if "BLEEDNER_BETTER" in (Path(kernels) / "../metal/shaders/Random.metal").read_text():
            waits += [pool.submit(one, "better" + rays, "set.cpp", f"-I{kernels}", f"-I{kernels}/include", f"-DSET=standin_better{rays}", "-DCALLED=inline",
                                  "-Wno-unknown-attributes", "-fno-strict-aliasing", "-fno-math-errno", "-DBLEEDNER_BETTER", *(["-DBLEEDNER_RAYS"] if rays else []))
                      for rays in ("", "_rays")]
        if queues and "BLEEDNER_SPLIT" in (Path(kernels) / "../stream/stream.cpp").read_text() + (Path(kernels) / "../stream/stream.h").read_text():
            waits += [pool.submit(one, "split", "set.cpp", f"-I{kernels}", f"-I{kernels}/include", "-DSET=standin_split", "-DCALLED=inline",
                                  "-Wno-unknown-attributes", "-fno-strict-aliasing", "-fno-math-errno", "-DBLEEDNER_SPLIT", *queues)]
        if (Path(kernels) / "optix.h").exists():
            strands = ["-DBLEEDNER_FUR"]
            split = ["-DBLEEDNER_SPLIT", *queues]
            waits += [pool.submit(one, "optix_" + name, "optix_set.cpp", f"-I{kernels}", f"-I{kernels}/include", f"-I{HERE}", f"-DSET=standin_optix_{name}", "-DCALLED=inline",
                                  "-Wno-unknown-attributes", "-fno-strict-aliasing", "-fno-math-errno", "-DBLEEDNER_OPTIX", *more)
                      for name, more in (("kernels", []), ("better", ["-DBLEEDNER_BETTER"]), ("fur", strands), ("air", [*strands, "-DBLEEDNER_AIR"]),
                                         ("split", split), ("around", [*split, "-DBLEEDNER_AROUND"]))]
        if (Path(kernels) / "../draw/draw.cpp").exists():
            waits += [pool.submit(one, "draw", "draw.cpp", f"-I{kernels}", f"-I{kernels}/include", "-DCALLED=inline", "-Wno-unknown-attributes",
                                  "-fno-strict-aliasing", "-fno-math-errno")]
        for w in waits:
            w.result()
        # Into place in one step: another run may have the old one open.
        subprocess.run([clang, "-shared", "-pthread", *(["-static"] if windows else ["-static-libstdc++"]), *Path(d).glob("*.o"), "-o", f"{out}.new", *([] if windows else ["-ldl", "-lm"])], check=True)
        os.replace(f"{out}.new", out)
    return out


if __name__ == "__main__":
    args = sys.argv[1:]
    kernels = KERNELS
    if "--kernels" in args:
        i = args.index("--kernels")
        kernels = Path(args[i + 1]).resolve()
        del args[i:i + 2]
    windows = "--windows" in args
    if windows:
        args.remove("--windows")
    if len(args) != 1:
        sys.exit(__doc__)
    try:
        print(build(args[0], kernels, windows))
    except (OSError, subprocess.CalledProcessError) as e:
        sys.exit(f"stand-in: {e}")
