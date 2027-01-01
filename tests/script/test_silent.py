#!/usr/bin/env python3
"""Warnings for what a script says and the model does not show: run with BLEEDNER=binary."""
import os, subprocess, unittest
BLEEDNER = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"


def run(text):
    r = subprocess.run([BLEEDNER, "eval", "-"], input=text + "\n", capture_output=True, text=True, timeout=60)
    return r.returncode == 0, r.stderr + r.stdout


class Silent(unittest.TestCase):
    def test_said(s):
        for line, word in (
            ('a = box(1,1,1) | mat("black_steel")', "takes no colour from its name"), ('a = box(1,1,1) | mat("red_gold")', "takes no colour from its name"),
            ('a = box(1,1,1) | mat("cyan_neon")', "no colour is called cyan"),
            ('a = box(1,1,1) | mat("brick", color=(0.5,0.5,0.5))', 'add shader="brick"'),
            ('a = text3d("A", size=1, h=0.3)', "depth= is how thick"), ('a = text3d("A", 1, height=0.3)', "depth= is how thick"),
        ):
            ok, t = run(line); s.assertTrue(ok, t); s.assertIn("warning: line 1: ", t, line); s.assertIn(word, t, line)

    def test_nothing_to_say(s):
        for line in ('a = box(1,1,1) | mat("steel")', 'a = box(1,1,1) | mat("brushed_steel")', 'a = box(1,1,1) | mat("gold")', 'a = box(1,1,1) | mat("black_steel", color=(0.2,0.2,0.2))',
                     'a = box(1,1,1) | mat("red_plastic")', 'a = box(1,1,1) | mat("dark_steel")', 'a = box(1,1,1) | mat("grey_plastic", metallic=0.6)', 'a = box(1,1,1) | mat("dark_wood")', 'a = box(1,1,1) | mat("brick")', 'a = box(1,1,1) | mat("red_brick")',
                     'a = box(1,1,1) | mat("stone", shader="brick", color=(0.5,0.5,0.5))', 'a = box(1,1,1) | mat("brick", shader="brick", color=(0.5,0.5,0.5))',
                     'a = text3d("A", h=1)', 'a = text3d("A", size=1, depth=0.3)', 'a = text3d("A", h=1, depth=0.3)'):
            ok, t = run(line); s.assertTrue(ok, t); s.assertNotIn("warning", t, line)


if __name__ == "__main__":
    unittest.main()
