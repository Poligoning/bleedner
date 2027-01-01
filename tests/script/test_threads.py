"""Scripts whose work is shared among threads give the same files, messages and errors on any number of cores.

usage: test_threads.py BLEEDNER [OTHER]      with OTHER, a program from before the threads, all is compared with that too
"""
import os, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

HELP = """
_b = box(0.1, 0.02, 0.3)
def leaf(i) = _b | rot(rand(i) * 90, 0, rand(i, seed=2) * 360) | move(rand(i, seed=3) * 9, rand(i, seed=4) * 9, 0)
"""
DEEP = "(" * 60 + "i" + " + 1)" * 60
CASES = {
    "plain": HELP + "a = join([leaf(i) for i in range(4000)])",
    "nested": HELP + "a = join([leaf(i * 40 + j) | scale(1 + j / 40) for i in range(100) for j in range(40)])",
    "nested list": "a = sheet(rows=[[(i, j, sin(i * j) + rand(i * 200 + j)) for i in range(120)] for j in range(120)], t=0.1)",
    "filter": HELP + "a = join([leaf(i) for i in range(6000) if rand(i, seed=9) > 0.5 and i % 7 != 3])",
    "pairs": HELP + "_p = [(i, i * 2) for i in range(4000)]\na = join([leaf(x) | move(0, 0, y / 100) for x, y in _p if x < y])",
    "short item": "_p = [[i] for i in range(4000)]\na = join([box(1, 1, 1, at=(x * 2, 0, 0)) for x, y in _p])",
    "error late": HELP + "a = join([leaf(i) | scale(3900 - i) for i in range(4000)])",
    "two errors": HELP + "def f(i) = leaf(i) | scale(100 - i) if i < 2000 else box(-1, 1, 1)\na = join([f(i) for i in range(4000)])",
    "error in filter": "a = join([box(1, 1, 1) for i in range(5000) if sqrt(i, 2, 3) + sin() > 0])",
    "unknown name": HELP + "a = join([leaf(i) | move(lenght, 0, 0) for i in range(4000)])",
    "unknown keyword": HELP + "a = join([leaf(i) | move(1, 0, 0, w=3) for i in range(4000)])",
    "bad index": "_l = [i for i in range(3000)]\na = join([box(1, 1, 1 + _l[i + 1]) for i in range(3000)])",
    "no list": "_l = [i for i in range(3000)]\na = join([box(1, 1, 1) for x, y in _l])",
    "recursion": "def f(n) = 1 if n < 1 else f(n - 1) + f(n - 2) + f(n - 3)\na = join([box(1, 1, f(i % 5)) for i in range(900)])",
    "endless": "def f(n) = f(n + 1)\na = join([box(1, 1, f(i)) for i in range(5000)])",
    "own box": "def box(a, b, c) = cyl(a, b + c)\na = join([box(1, 1, 1 + rand(i)) | move(3 * i, 0, 0) for i in range(5000)])",
    "own var": HELP + "i = 7\nk = 3\ndef g(k) = leaf(k + i)\na = join([g(j) | move(k, 0, 0) for j in range(4000)])\nb = box(i, k, 1)",
    "caller's var": HELP + "def g() = leaf(j)\ndef h(j, n) = join([g() | move(q, 0, 0) for q in range(n)])\na = h(5, 4000)",
    "part of the scene": HELP + "leafy = box(1, 1, 1)\na = join([leafy | move(i, 0, 0) | rot(i, 0, 0) for i in range(4000)])",
    "part in a branch": HELP + "leafy = box(1, 1, 1)\na = join([leafy | move(i, 0, 0) if i > 9000 else leaf(i) for i in range(4000)])",
    "warnings": HELP + "a = join([leaf(i) | cut(box(1, 1, 1, at=(99, 0, 0))) for i in range(300)])",
    "steps after": HELP + "a = join([leaf(i) for i in range(3000)])\na = a | add(box(1, 1, 1))\na = a | cut(box(0.5, 0.5, 9))",
    "function twice": HELP + "def w(n) = join([leaf(i + n) for i in range(3000)])\na = w(0)\nb = w(1) | mat(\"leaf\")\nc = w(0)",
    "deep": "a = join([box(1, 1, " + DEEP + ") | move(2 * i, 0, 0) for i in range(400)])",
    "deep functions": "".join(f"def f{k}(i) = " + (f"f{k-1}(" if k else "(") + "(" * 50 + "i" + " + 1)" * 50 + ")\n" for k in range(12)) + "a = join([box(1, 1, f11(i)) | move(2 * i, 0, 0) for i in range(400)])",
    "large variable": "_l = [i for i in range(200000)]\na = join([box(1, 1, 1 + _l[i * 3] % 7) | move(i * 2, 0, 0) for i in range(3000)])",
    "log": "a = box(1, 1, 1)\n_x = [print(i) for i in range(300)]",
    "terrain": "a = terrain(40, 40, 6, res=300, seed=4, octaves=7, ridged=0.4, falloff=0.2, flat=(3, 4, 5))",
    "terrain, long": "a = terrain(40, 5, 6, res=600, seed=4)\nb = terrain(5, 40, 3, res=600, seed=2)",
    "terrain, small": "a = terrain(4, 4, 1, res=2)\nb = terrain(4, 4, 1, res=9)",
    "smooth": "a = box(2, 2, 2) | smooth_add(sphere(1.2, at=(1, 0, 1)), r=0.3, voxel_size=0.05)\nb = box(2, 2, 2) | smooth_cut(cyl(0.4, 5), r=0.2, voxel_size=0.06)\nc = box(2, 2, 2) | smooth_intersect(sphere(1.3), r=0.3)",
    "frames": HELP + "a = join([leaf(i) | move(0, 0, sin(t + i)) for i in range(3000)])\nb = join([leaf(i) for i in range(3000)])\ncamera((9, -9, 9), (0, 0, 0))\nrender(size=(64, 48), spp=1, frames=3)",
}

def run(prog, cores, script, folder, tag):
    out = os.path.join(folder, tag + ".glb")
    p = subprocess.run(["taskset", "-c", cores, prog, "eval", "--json", "--out", out, script], capture_output=True, timeout=120)
    told = re.sub(rb'"elapsed_ms":\d+', b"", (p.stdout + p.stderr).replace(out.encode(), b"OUT"))
    return p.returncode, told, open(out, "rb").read() if os.path.exists(out) else None

def case(item):
    name, src = item
    have = sorted(os.sched_getaffinity(0))
    with tempfile.TemporaryDirectory() as d:
        script = os.path.join(d, "s.pipe")
        open(script, "w").write(src + "\n")
        sets = sorted({1, 2, 3, min(7, len(have)), len(have)} & set(range(1, len(have) + 1)))
        got = [run(sys.argv[1], ",".join(map(str, have[:n])), script, d, f"o{n}") for n in sets]
        if len(sys.argv) > 2:
            got.append(run(sys.argv[2], str(have[0]), script, d, "old"))
    same = all(g == got[0] for g in got)
    return name, same, got[0][0], (got[0][1][:110] if got[0][0] else b"")

if __name__ == "__main__":
    bad = 0
    with ThreadPoolExecutor(4) as pool:
        for name, same, code, told in pool.map(case, CASES.items()):
            print("ok  " if same else "BAD ", name, "" if not code else told.decode())
            bad += not same
    print(f"{len(CASES) - bad} of {len(CASES)} the same on any number of cores")
    sys.exit(bad > 0)
