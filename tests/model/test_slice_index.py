#!/usr/bin/env python3
"""Chained indexing through a list slice stored in a variable works like a literal slice."""
import os, subprocess, tempfile

PROGRAM = os.path.realpath(os.environ.get("BLEEDNER", "bleedner"))


def main():
    with tempfile.TemporaryDirectory() as d:
        p = d + "/s.pipe"
        with open(p, "w") as f:
            f.write(
                "xs = [[1, 2], [3, 4], [5, 6]]\n"
                "s = [1, 3]\n"
                "t = [0, 1]\n"
                "print(xs[s][0][1])\n"
                "print(xs[s][t][0][0])\n"
                "a = box(1)\n"
            )
        r = subprocess.run([PROGRAM, "eval", p], cwd=d, capture_output=True, text=True, timeout=30)
        assert r.returncode == 0, (r.returncode, r.stdout, r.stderr)
        lines = [ln.strip() for ln in r.stdout.splitlines()]
        assert "4" in lines and "3" in lines, r.stdout
        print("ok   slice variable chained index")


if __name__ == "__main__":
    main()
