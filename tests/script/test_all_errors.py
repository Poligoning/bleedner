#!/usr/bin/env python3
"""All errors of a script at once: run with BLEEDNER=binary."""
import json, os, re, subprocess, tempfile, unittest
BLEEDNER = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"


def run(text, *more, cwd=None):
    r = subprocess.run([BLEEDNER, "eval", *more, "-"], input=text, capture_output=True, text=True, timeout=60, cwd=cwd)
    return r.returncode, r.stdout, r.stderr


def lines(text):
    """The line of each error."""
    code, out, err = run(text)
    assert code == 1 and not out, (code, out, err)
    return [int(re.match(r"error: line (\d+)", e).group(1)) for e in err.splitlines()], err


class AllErrors(unittest.TestCase):
    def test_each_line_by_itself(s):
        n, e = lines('a = bx(1,1,1)\nb = box(1,1,1) | bevl(all, 0.1)\nok = box(1,1,1)\nc = ok | mat("gold", colour=3)\nd = ok | fillet(al, 0.1)\n')
        s.assertEqual(n, [1, 2, 4, 5])
        for w in ("'box'", "'bevel'", "'color'", "'al'"):
            s.assertIn(w, e)

    def test_nothing_that_only_follows(s):
        n, e = lines('a = bx(1)\nb = a | move(1,0,0)\nc = a + b\nd = [a | move(i,0,0) for i in range(3)]\ngroup("g", ["a"])\ndef f(x) = x + a\ne = f(box(1,1,1))\nprint(len(a), bbox(b))\n')
        s.assertEqual(n, [1], e)
        n, e = lines('p = skeleton("person")\nperson(p, wear=["hat"])\nshirt = shirt | mat("gold")\nload("nix.glb", parts=true)\nlid = lid | move(0,0,1)\n'); s.assertEqual(n, [2, 4], e)
        # But what is wrong beside it is told, and a name that is set anew is good again.
        s.assertEqual(lines('a = bx(1)\nb = a | bevel(al, 0.1)\nc = a | movee(1)\na = box(1,1,1)\nd = a | spin(3)\n')[0], [1, 2, 3, 5])

    def test_what_a_failed_line_had_taken(s):
        head = 'def g(p) = p | mat("gold")\n_b = box(1)\nb = box(2)\n'
        for line, other in (("b = g(b) | bevl(3)", 0), ("b = b | move(1,0,0) | bevl(3)", 0), ("b = g(_b) | cut(b) | bevl(3)", 0), ("b = join([g(b) for i in range(1)]) | bevl(3)", 0), ('b = g(b) | mat("gold", colr=3) | bevl(3)', 1)):
            code, out, err = run(head + line + "\n"); s.assertEqual(err.count("error:"), 1 + other, (line, err)); s.assertIn("'bevel'", err); s.assertNotIn("must be a mesh", err)
        s.assertEqual(lines(head + 'c = 3\nd = g(c)\ne = b | bevl(3)\n')[0], [1, 6])

    def test_lines_that_cannot_be_read(s):
        n, e = lines('a = box(1,1\nb = bx(1,1,1)\nfor i in range(3):\n  c = box(i,1,1)\nd = c | move(1,0,0)\ne = nix(2)\n')
        s.assertEqual(n[1:], [2, 3, 6], e); s.assertIn("missing ')'", e.splitlines()[0])
        n, e = lines('a = "open\nb = box(1,1,1) | smoth(3)\nc = a\n'); s.assertEqual(n[1:], [2], e); s.assertIn("unterminated", e)

    def test_the_first_is_as_ever(s):
        # Who reads one line, or "error" in the JSON, finds what a run stops at.
        t = 'a = box(1,1,1)\nb = bx(1)\nc = by(1)\n'
        code, out, err = run(t, "--json"); j = json.loads(out); s.assertEqual(code, 1)
        s.assertTrue(j["error"].startswith("line 2 col 5: unknown function 'bx'")); s.assertEqual(j["errors"][0], j["error"]); s.assertEqual(len(j["errors"]), 2)
        s.assertNotIn("errors", json.loads(run("b = bx(1)\n", "--json")[1]))

    def test_the_same_once(s):
        code, out, err = run("def f(a) = box(a,1,1) | bevl(all,0.1)\n" + "".join(f"p{i} = f({i+1})\n" for i in range(5))); s.assertEqual(err.count("error:"), 1, err)

    def test_files(s):
        with tempfile.TemporaryDirectory() as d:
            code, out, err = run('a = load("nix.stl")\nb = load("nox.glb")\nc = a | bevl(all,1)\n', cwd=d)
            s.assertEqual(code, 1)
            for w in ("line 1", "nix.stl", "line 2", "nox.glb", "bevl"):
                s.assertIn(w, err)
            code, out, err = run('c = bx(1)\na = load("nix.stl")\n', cwd=d); s.assertIn("nix.stl", err); s.assertEqual(err.count("error:"), 2, err)

    def test_many_and_odd_ones_end(s):
        code, out, err = run("".join(f"p{i} = w{i}x({i})\n" for i in range(60))); s.assertEqual(code, 1); s.assertLessEqual(err.count("error:"), 21); s.assertIn("there are more", err)
        for t in ("(", ")", "'", "|", "def", "def f(", "a =", "a = (((((", "= 1", "def f(x) = f(x)\na = f(1)\nb = bx(1)\n", "a = b = c", "\x00", "a = 1 2\n" * 50, '"\n' * 31, "é = 1\nb = bx(1)", "[" * 400, "remove(\"a\")\nx = bx(1)\ny = by(1)"):
            code, out, err = run(t + "\n"); s.assertIn(code, (0, 1), t[:20]); s.assertNotIn("panick", err, t[:20])


if __name__ == "__main__":
    unittest.main()
