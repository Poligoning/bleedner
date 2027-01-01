#!/usr/bin/env python3
"""Small scripts that try to allocate unbounded lists or strings fail with an error instead of crashing."""
import os, subprocess, tempfile

PROGRAM = os.path.realpath(os.environ.get("BLEEDNER", "bleedner"))
CASES = [
    ("linspace", "a = linspace(0, 1, 1e15)\n", "linspace"),
    ("list_double", "def f(n, a) = a if n == 0 else f(n - 1, a + a)\nx = f(24, [1, 2])\na = box(1)\n", "list too long"),
    ("str_double", 'def f(n, s) = s if n == 0 else f(n - 1, s + s)\nx = f(28, "aaaa")\na = box(1)\n', "string too long"),
]


def main():
    with tempfile.TemporaryDirectory() as d:
        for name, src, want in CASES:
            p = os.path.join(d, name + ".pipe")
            with open(p, "w") as f:
                f.write(src)
            r = subprocess.run([PROGRAM, "eval", p], cwd=d, capture_output=True, text=True, timeout=30)
            assert r.returncode == 1 and want in r.stderr, (name, r.returncode, r.stderr)
            print("ok  ", name, r.stderr.strip())


if __name__ == "__main__":
    main()
