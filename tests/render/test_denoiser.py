#!/usr/bin/env python3
"""render(denoiser=) and --denoiser: Intel Open Image Denoise if it is there, and our own if not or if it breaks.
A stand-in for the library (standin/oidn.c) is built with cc, so nothing of Intel's is needed. OIDN=path/to/libOpenImageDenoise.so.2
tries the real one too. Run: BLEEDNER=path/to/bleedner python3 tests/render/test_denoiser.py"""
import os, re, shutil, struct, subprocess, sys, tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from test_better import pixels

BLEEDNER = os.path.realpath(os.environ.get("BLEEDNER", "bleedner"))
REAL = os.environ.get("OIDN")
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("BLEEDNER", "OIDN", "STANDIN"))}
ROOM = tempfile.TemporaryDirectory(prefix="bleedner-denoiser-")
DIR = Path(ROOM.name)
MAC = sys.platform == "darwin"
NAME = "libOpenImageDenoise.2.dylib" if MAC else "libOpenImageDenoise.so.2"
# A copy of the program, so that the folder beside it is ours.
HOME = DIR / "program"
HOME.mkdir()
shutil.copy(BLEEDNER, HOME / "bleedner")
STANDIN = DIR / "standin.lib"
subprocess.run(["cc", "-O1", "-shared", "-fPIC", "-o", STANDIN, Path(__file__).resolve().parent / "standin/oidn.c"], check=True)
SCENE = """
floor = box(6,6,0.1, z0=-0.1) | mat("f", color=(0.7,0.7,0.7))
ball = sphere(0.5, at=(0,0,0.5)) | mat("b", color=(0.8,0.2,0.1))
%s
light("area", at=(-2,-2,2.5), look=(0,0,0.3), size=1, power=150)
camera((2,-3,1.5), (0,0,0.4), fov=35)
render(size=(96,64), ground=false, exposure=0, tonemap="none", bloom=0%s)
"""


def run(more="", *args, env=None, parts="", fails=False, out="a.png"):
    pipe = DIR / "a.pipe"
    pipe.write_text(SCENE % (parts, more))
    (DIR / out).unlink(missing_ok=True)
    r = subprocess.run([HOME / "bleedner", "render", *args, "--out", DIR / out, pipe], cwd=DIR, env={**ENV, **(env or {})}, capture_output=True, text=True, timeout=120)
    assert (r.returncode != 0) == fails, r.stdout + r.stderr
    who = re.search(r"denoiser=(\S+)", r.stdout)
    return (DIR / out).read_bytes() if (DIR / out).exists() else None, who and who.group(1), r.stderr


def beside(where="lib"):
    """The stand-in in the folder oidn beside the program."""
    shutil.rmtree(HOME / "oidn", ignore_errors=True)
    if where is not None:
        (HOME / "oidn" / where).mkdir(parents=True)
        shutil.copy(STANDIN, HOME / "oidn" / where / NAME)


def test_without_it():
    beside(None)
    own, who, said = run()
    assert who == "own" and "note" not in said
    assert own == run(", denoiser=\"own\"")[0] == run("", "--denoiser", "own")[0]
    # A library where somebody works is not taken.
    for d in (DIR, DIR / "oidn", DIR / "oidn/lib"):
        d.mkdir(exist_ok=True)
        shutil.copy(STANDIN, d / NAME)
    assert run()[:2] == (own, "own")
    shutil.rmtree(DIR / "oidn")
    (DIR / NAME).unlink()


def test_asked_for_and_missing():
    env = {"BLEEDNER_OIDN": str(DIR / "nothing.so")}
    for more, args in ((', denoiser="oidn"', ()), ("", ("--denoiser", "oidn"))):
        png, _, said = run(more, *args, env=env, fails=True)
        assert png is None and "https://github.com/RenderKit/oidn/releases" in said and "--denoiser own" in said


def test_bad_names():
    assert "--denoiser expects auto, own or oidn" in run("", "--denoiser", "intel", fails=True)[2]
    assert "denoiser" in run(', denoiser="intel"', fails=True)[2]


def test_picked_up_beside_the_program():
    beside(None)
    own = pixels(run()[0])
    for where in ("lib", "."):
        beside(where)
        png, who, _ = run()
        assert who == "oidn-2.9.9", where
        # It gives half the light.
        assert sum(pixels(png)) < sum(own) * 0.9
        assert run("", "--denoiser", "own")[1] == "own"
        assert run(', denoiser="own"')[1] == "own" and run(', denoiser="own"', "--denoiser", "auto")[1] == "oidn-2.9.9"
    beside(None)


def test_what_it_never_touches():
    bad = {"STANDIN": "nan", "BLEEDNER_OIDN": str(STANDIN)}
    for more, args in (("", ("--fast",)), (", denoise=false", ()), (", spp=4096", ("--size", "8x8"))):
        png, who, said = run(more, *args, env=bad)
        assert who is None and "Intel" not in said
        assert png == run(more, *args, "--denoiser", "own")[0]
    for name in ("a.glb", "a.stl"):
        pipe = DIR / "a.pipe"
        pipe.write_text(SCENE % ("", ', denoiser="oidn"'))
        r = subprocess.run([HOME / "bleedner", "eval", "--out", DIR / name, pipe], cwd=DIR, env={**ENV, **bad}, capture_output=True, text=True)
        assert r.returncode == 0 and "Intel" not in r.stderr, r.stderr


def test_broken():
    own = run("", "--denoiser", "own")[0]
    for how in ("device", "commit", "filter", "run", "nan", "old"):
        env = {"STANDIN": how, "BLEEDNER_OIDN": str(STANDIN)}
        png, who, said = run(env=env)
        assert (png, who) == (own, "own") and said.count("note: our own denoiser") == 1, how + said
        png, _, said = run("", "--denoiser", "oidn", env=env, fails=True)
        assert png is None and "Intel Open Image Denoise: " in said, how
    # Something that is no library at all, and one without the functions.
    for what in (b"not a library", b""):
        (DIR / "junk").write_bytes(what)
        assert run(env={"BLEEDNER_OIDN": str(DIR / "junk")})[:2] == (own, "own")
    # In a film it is said once.
    _, who, said = run(", frames=5", env={"STANDIN": "nan", "BLEEDNER_OIDN": str(STANDIN)}, out="f.gif")
    assert who == "own" and said.count("note: our own denoiser") == 1, said


def given(more="", parts=""):
    dump = DIR / "dump"
    run(more, env={"BLEEDNER_OIDN": str(STANDIN), "STANDIN_DUMP": str(dump)}, parts=parts)
    b = dump.read_bytes()
    w, h = struct.unpack("2I", b[:8])
    v = struct.unpack(f"{w * h * 9}f", b[8:])
    n = w * h * 3
    return w, h, v[:n], v[n:2 * n], v[2 * n:]


def test_what_it_is_given():
    w, h, color, albedo, normal = given(", spp=64")
    assert (w, h) == (96, 64) and all(x >= 0 for x in color) and all(0 <= x <= 1 for x in albedo) and all(-1.001 <= x <= 1.001 for x in normal)
    # The floor at the bottom left: grey paint, looking up.
    i = (w * (h - 3) + 3) * 3
    assert all(abs(x - 0.448) < 0.02 for x in albedo[i:i + 3]) and normal[i + 2] > 0.99, (albedo[i:i + 3], normal[i:i + 3])
    # Nothing is seen in the corner of a transparent picture, so all of it is black there.
    _, _, color, albedo, normal = given(", spp=64, transparent=true", "del(\"floor\")")
    assert not any(color[:3] + albedo[:3] + normal[:3]) and any(color)
    # Strands have no normals.
    _, _, _, _, normal = given(", spp=8", 'rug = box(1,1,0.1, at=(0,-0.8,0.1)) | mat("r", color=(0.5,0.4,0.2)) | fur(length=0.15)')
    assert all(abs(x) <= 1.001 for x in normal)


def test_threads_and_memory():
    env = {"BLEEDNER_OIDN": str(STANDIN), "STANDIN_TOLD": "1"}
    said = run(", threads=3", env=env)[2]
    assert "standin: numThreads 3\n" in said and 200 <= int(re.search(r"maxMemoryMB (\d+)", said).group(1)) <= 1000


def test_the_real_one():
    if not REAL:
        print("  (OIDN is not set: left out)")
        return
    env = {"BLEEDNER_OIDN": REAL}
    for more in (", spp=16", ", spp=16, transparent=true", ", spp=16, shutter=0.5, frames=1"):
        a, who, _ = run(more + ", threads=2", env=env)
        assert who.startswith("oidn-2.")
        for n in (2, 5, 12):
            assert a == run(f"{more}, threads={n}", env=env)[0], f"{n} threads give another picture{more}"
    best = pixels(run(", spp=3000, denoise=false")[0])
    far = lambda p: (sum((x - y) ** 2 for x, y in zip(pixels(p), best)) / len(best)) ** 0.5
    a, raw = run(", spp=32", env=env)[0], run(", spp=32, denoise=false")[0]
    # Much of what is left in so small a picture is at its edges.
    assert far(a) < far(raw) * 0.75 and abs(sum(pixels(a)) - sum(best)) / len(best) < 0.6, (far(a), far(raw))


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_") and callable(test):
            test()
            print("ok", name)
