#!/usr/bin/env python3
"""bleedner motion: what a clip does to its skeleton, in words. Run with BLEEDNER=binary."""
import os, re, subprocess, tempfile, unittest
from concurrent.futures import ThreadPoolExecutor
B = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"
RIG = 'clips(a=1, once=["a"])\nrig = skeleton("biped", 1.7)\n'
SWORD = 'h = bone(rig, "hand_r")\nsword = box(0.03,0.9,0.05) | move(h[0],h[1]-0.45,h[2]) | bind(p, "hand_r")\n'
BODY = 'skin = sphere(0.1, at=(0,0,1)) | bind(p)\n'


def tell(text, *more, old=None, good=True):
    with tempfile.TemporaryDirectory() as d:
        args = [B, "motion", os.path.join(d, "a.pipe"), *more]
        for name, t in (("a.pipe", text), ("old.pipe", old)):
            if t is not None:
                with open(os.path.join(d, name), "w") as f:
                    f.write(t)
        if old is not None:
            args += ["--since", os.path.join(d, "old.pipe")]
        r = subprocess.run(args, capture_output=True, text=True, timeout=60)
    if good and r.returncode:
        raise AssertionError(r.stderr)
    return r.stdout if good else r.stderr


def part(out, name):
    """The lines under a heading."""
    m = re.search(r"^%s.*\n((?:  .*\n)*)" % name, out, re.M)
    return m.group(1) if m else ""


class Feel(unittest.TestCase):
    def test_no_alarm_on_ready_made_motions(s):
        biped = "walk run idle crouch climb swim sit fall dance jump turn wave attack hit pickup sitdown die"
        jobs = [(k, m, x) for k, ms in (("biped", biped), ("person", biped), ("quadruped", "walk run idle"), ("bird", "flap glide")) for m in ms.split()
                for x in (("", ",travel=true") if m in ("walk", "run", "crouch", "swim") else ("",))]
        def one(j):
            k, m, x = j
            return j, tell(f'clips("{m}")\nrig = skeleton("{k}",1.7)\np = cycle(rig,clip{x})\n' + ("person(p)\n" if k == "person" else BODY))
        with ThreadPoolExecutor(3) as ex:
            for j, out in ex.map(one, jobs):
                with s.subTest(j):
                    s.assertIn("TROUBLES none found", out)

    def test_where_and_when(s):
        out = tell(RIG + 'p = pose(rig, arm_r=(keys(t,[(0,0),(0.4,0),(0.6,-170),(1,-170)]),0,0))\n' + BODY)
        s.assertRegex(out, r"0\.50 s  hand_r fastest"); s.assertRegex(part(out, "MOMENTS"), r"hand_r \(.*\) above the head")
        s.assertIn("hardly move: ", out); s.assertNotRegex(part(out, "MOMENTS"), "hand_l")
        out = tell(RIG + 'p = pose(rig, arm_r=-90*t)\n' + BODY, "--times", "0.25,0.5"); s.assertEqual(re.findall(r"^  (\d\.\d\d) s", out, re.M), ["0.25", "0.50"])

    def test_changes(s):
        old = RIG + 'p = pose(rig, arm_r=(-90*t,0,0), head=10*t)\n' + BODY
        out = part(tell(old.replace("-90*t", "-120*t"), old=old), "CHANGED")
        s.assertRegex(out, r"hand_r: up to 0\.\d\d away from before, at 1\.00 s"); s.assertRegex(out, r"arm_r by up to 30 degrees")
        s.assertRegex(out, r"same to the number: .*foot_l, foot_r"); s.assertNotIn("foot_l:", out)
        s.assertIn("the same as before to the number", tell(old, old=old))
        s.assertIn("lasts 2.00 s, was 1.00 s", tell(old.replace("a=1", "a=2"), old=old))
        s.assertIn("no comparison", tell(old, old="clips(a=1)\np = nope(1)\n"))
        out = tell(old.replace("head=10*t)", "head=10*t, move=(0,0,-0.2))"), old=old); s.assertRegex(out, r"new trouble: foot_[lr] is 0\.20 under the ground"); s.assertIn("its own joints are the same", out)

    def test_troubles(s):
        for what, pose in {
            r"foot_l slides 0\.30": "pose(rig, move=(0,-0.3*t,0))",
            r"foot_l is 0\.10 under the ground": "pose(rig, move=(0,0,-0.1*t))",
            r"knee of shin_l is bent the wrong way": "pose(rig, thigh_l=(30,0,0), shin_l=(-70*t,0,0))",
            r"arm_r turns 1[0-9][0-9] degrees within one frame": "pose(rig, arm_r=(0 if t<0.5 else -150,0,0))",
            r"reach\(\) of hand_r \(line 3\) is \d\.\d+ short": 'reach(pose(rig, head=t), "hand_r", (-0.3,-2*t,1.3))',
            r"out of balance": 'reach(reach(pose(rig, move=(0,-0.35*min(1,t*4),-0.15)), "foot_l", (0.09,0.01,0.08)), "foot_r", (-0.09,0.01,0.08))',
        }.items():
            with s.subTest(what):
                s.assertRegex(part(tell(RIG + "p = " + pose + "\n" + BODY), "TROUBLES"), what)
        s.assertRegex(tell('clips(a=1)\nrig = skeleton("biped", 1.7)\np = pose(rig, arm_l=-40*t)\n' + BODY), r"repeats, and jumps there: hand_l by 0\.\d+")
        cut = RIG + 'p = pose(rig, hand_r=(0,0,90*t), arm_r=(0,30,0))\n' + SWORD
        s.assertRegex(part(tell(cut), "TROUBLES"), r"sword goes through (thigh_r|thigh_l|hips) at")
        s.assertNotIn("goes through", tell(cut.replace("90*t", "-20*t")))

    def test_reach_of_another_clip_is_not_told(s):
        t = 'clips(a=1, b=1)\nrig = skeleton("biped", 1.7)\nq = reach(rig, "hand_r", (-0.3,-3,1.3))\np = q if clip=="b" else pose(rig, head=t)\n' + BODY
        s.assertNotIn("reach()", tell(t, "--clip", "a")); s.assertIn("reach() of hand_r", tell(t, "--clip", "b"))

    def test_how(s):
        """What it says of a joint is what pose() does."""
        t = RIG + "p = pose(rig, chest=(0,0,30*t), arm_r=(-80*t,20,0))\n"
        out = tell(t + BODY, "--how", "hand_r", "--times", "0.5"); s.assertIn("forearm_r: (10,0,0)", out); s.assertIn("hips: ", out)
        line = [l for l in out.splitlines() if l.startswith("  arm_r:")][0]; said = re.search(r"\(10,0,0\) (\d\.\d\d) (up|down)", line)
        def z(x):
            m = re.search(r"hand_r \(.*?,.*?,(.*?)\)", tell(t + f"p = pose(p, arm_r=({x},0,0))\n" + BODY, "--times", "0.5")); return float(m.group(1))
        s.assertAlmostEqual(z(10) - z(0), float(said.group(1)) * (1 if said.group(2) == "up" else -1), delta=0.011)
        s.assertIn("takes a bone", tell(t + BODY, "--how", "nose", good=False))

    def test_goals(s):
        move = 'p = pose(rig, arm_r=(keys(t,[(0,0),(0.4,0),(0.6,-170),(1,-170)]),0,0))\n'
        def goal(g, want, **k):
            with s.subTest(g):
                got = part(tell(f"# goal: {g}\n" + RIG + move + SWORD, **k), "GOALS"); s.assertIn(want + ": " + g, got)
        for g in ("hand_r fastest at 0.5", "tip fastest at 0.5", "foot_l planted", "foot_l planted 0 to 0.9", "hand_r above head at 0.8", "hand_r below chest at 0.1", "hand_l still", "hand_r still 0.7 to 1", "balanced", "hand_r ahead chest by 0.3 at 0.5"):
            goal(g, "holds")
        for g in ("hand_r fastest at 0.3", "hand_r above head at 0.2", "hand_r still", "loop closes", "hand_r at (0,0,0) at 0.5", "foot_l above head", "hand_r fastest at 7"):
            goal(g, "BROKE")
        for g in ("it has weight", "legs unchanged"):
            goal(g, "look yourself")
        old = RIG + move + SWORD
        goal("legs unchanged", "holds", old=old); goal("arms unchanged", "BROKE", old=old.replace("-170", "-160"))
        two = "# goal b: hand_r still\n# goal a: hand_r fastest at 0.5; loop closes\n" + RIG + move + SWORD
        out = part(tell(two), "GOALS"); s.assertEqual(len(out.splitlines()), 2, out)

    def test_other_skeletons(s):
        own = 'clips(a=1)\nrig = skeleton([("trunk",(0,0,1),(0,0,2),0),("tentacle",0,(0,-1,2.2),"trunk"),("tentacle2",0,(0,-2,2.2),"tentacle"),("leg_l",(0.3,0,1),(0.4,0,0),"trunk")])\n'
        out = tell(own + 'p = pose(rig, tentacle=40*sin(2*pi*t))\n' + BODY); s.assertIn("tentacle2 turns round", out); s.assertIn("TROUBLES none", out)
        s.assertIn("tail2 turns round", tell('clips(a=1)\nrig = skeleton("quadruped", 1)\np = pose(rig, tail=(0,0,40*sin(2*pi*t)))\n' + BODY))
        # No part, more than one skeleton, a part that the pose needs, functions.
        s.assertIn("hand_r fast", tell(RIG + "p = pose(rig, arm_r=-90*t)\n"))
        two = RIG + 'p = pose(rig, arm_r=-90*t)\nq = pose(rig, arm_l=-90*t)\na = box(1) | bind(p)\nb = box(1) | bind(q)\n'
        s.assertIn("hand_l fast", tell(two, "--of", "b")); s.assertIn("hand_r fast", tell(two, "--of", "a"))
        s.assertIn("hand_r fast", tell(RIG + 'a = box(1,1,1)\np = pose(rig, arm_r=-90*t*size_x(a))\ndef on(m, b) = m | bind(p, b)\nc = a | on("head")\n'))
        s.assertIn("a film", tell('render(frames=30, fps=30)\nrig = skeleton("biped",1.7)\np = pose(rig, arm_r=-90*t)\n' + BODY))
        s.assertIn("hand_r fast", tell('units("stud")\n' + RIG.replace("1.7", "5.5") + "p = pose(rig, arm_r=-90*t)\n" + BODY))

    def test_rig_of_a_file(s):
        with tempfile.TemporaryDirectory() as d:
            subprocess.run([B, "eval", "-", "-q", "--out", d + "/w.glb"], input='clips("walk")\nrig = skeleton("biped",1.7)\np = cycle(rig,clip)\nb = box(0.3,0.3,1.5,z0=0) | bind(p)\n', text=True, check=True, timeout=60)
            with open(d + "/a.pipe", "w") as f:
                f.write('clips("w.glb")\nrig = skeleton("w.glb")\np = motion(rig, "w.glb", clip=clip)\nload("w.glb", parts=true) | bind(p)\n')
            r = subprocess.run([B, "motion", "a.pipe"], cwd=d, capture_output=True, text=True, timeout=60)
        s.assertEqual(r.returncode, 0, r.stderr); s.assertIn("the ground goes by under the feet", r.stdout); s.assertIn("TROUBLES none", r.stdout); s.assertNotIn("_half", r.stdout); s.assertNotIn("not looked at", r.stdout)

    def test_hold(s):
        """A weapon that hold() puts into a fist is one thing, and its tip is followed, also in the left hand and on another bone."""
        for hand, bone in (('"r"', "hand_r"), ('hand="l"', "hand_l")):
            text = RIG + 'p = pose(rig, arm_r=-90*t, arm_l=-90*t)\nskin = box(0.2,0.2,1.5,z0=0) | bind(p)\nblade = box(0.02,0.05,0.9,z0=0.1) | hold(p,%s)\ngrip = cyl(0.02,0.2) | hold(p,%s) | mat("wood")\n' % (hand, hand)
            out = tell("# goal a: tip ahead hips at 0.5\n" + text); s.assertIn("tip of blade", out); s.assertNotIn("grip", out); s.assertIn("holds: tip ahead", out)
            s.assertIn(bone + ":", tell(text, "--how", "tip", "--times", "0.2"))

    def test_errors(s):
        for text, more, word in ((RIG + "p = nope(1)\n" + BODY, (), "line 3"), (RIG + "p = pose(rig, head=t)\n" + BODY, ("--clip", "zzz"), "there are: a"), ("a = box(1)\n", (), "no motion"), ('clips(a=1)\na = box(1)\n', (), "skeleton"),
                                 ('clips(a=1,b=1)\np = pose(skeleton("biped",1), head=t)\n' + BODY, (), "which clip"), (RIG + "p = pose(rig, head=t)\n" + BODY, ("--times", "9"), "lasts"), ("", ("--nope", "1"), "no --nope")):
            with s.subTest(word):
                s.assertIn(word, tell(text, *more, good=False))

    def test_goals_change_no_file(s):
        text = RIG + 'p = pose(rig, arm_r=-90*t)\nskin = box(0.2,0.2,1.5,z0=0) | bind(p)\n'
        got = []
        with tempfile.TemporaryDirectory() as d:
            for t in (text, "# goal a: hand_r fastest at 0.3; legs unchanged\n" + text):
                subprocess.run([B, "eval", "-", "-q", "--out", d + "/a.glb"], input=t, text=True, check=True, timeout=60)
                with open(d + "/a.glb", "rb") as f:
                    got.append(f.read())
        s.assertEqual(*got)


if __name__ == "__main__":
    unittest.main()
