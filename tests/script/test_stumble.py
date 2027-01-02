#!/usr/bin/env python3
"""Tests for first-try agent stumbles, no silent wrong meanings, and bleedner motion weapon recovery.
Run with BLEEDNER=binary."""
import hashlib, json, os, random, subprocess, tempfile, unittest
from concurrent.futures import ThreadPoolExecutor

B = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"


def ev(text, *args):
    r = subprocess.run([B, "eval", *args, "-"], input=text + "\n", capture_output=True, text=True, timeout=60)
    return r.returncode == 0, r.stdout, r.stderr


def ev_json(text):
    ok, out, err = ev(text, "--json")
    try:
        return ok, json.loads(out), err
    except Exception:
        return ok, {"raw": out}, err


class Stumble(unittest.TestCase):
    def test_origin_modes_and_rejection(s):
        ok, d, _ = ev_json('a = box(1,1,1, at=(2,0,0)) | rot(0,0,45, origin="center")')
        s.assertTrue(ok, d)
        lo = d["parts"]["a"]["bbox_min"]
        hi = d["parts"]["a"]["bbox_max"]
        s.assertAlmostEqual(lo[0], 2.0 - 0.7071, delta=0.01)
        s.assertAlmostEqual(hi[0], 2.0 + 0.7071, delta=0.01)
        s.assertAlmostEqual(lo[1], -0.7071, delta=0.01)
        s.assertAlmostEqual(hi[1], 0.7071, delta=0.01)

        ok2, d2, _ = ev_json('a = box(1,1,1, z0=0) | scale(2, origin="base")')
        s.assertTrue(ok2, d2)
        s.assertAlmostEqual(d2["parts"]["a"]["bbox_min"][2], 0.0, delta=1e-4)
        s.assertAlmostEqual(d2["parts"]["a"]["bbox_max"][2], 2.0, delta=1e-4)

        ok3, d3, _ = ev_json('a = box(1,1,1, at=(2,0,0)) | rot(0,0,45, origin="origin")')
        s.assertTrue(ok3, d3)
        s.assertAlmostEqual(d3["parts"]["a"]["bbox_min"][0], 0.7071, delta=0.01)

        for bad in ('rot(0,0,45, origin="nope")', 'rot(0,0,45, origin=5)', 'scale(2, origin="nope")'):
            okb, db, _ = ev_json('a = box(1,1,1, at=(2,0,0)) | ' + bad)
            s.assertFalse(okb, bad)
            s.assertIn("origin", db.get("error", ""), bad)

    def test_box_and_center(s):
        ok, d, _ = ev_json('a = cube([6, 4, 2], center=True)')
        s.assertTrue(ok, d)
        s.assertAlmostEqual(d["parts"]["a"]["volume"], 48.0, delta=1e-3)

        ok2, d2, _ = ev_json('a = box(size=(2, 3, 4))')
        s.assertTrue(ok2, d2)
        s.assertAlmostEqual(d2["parts"]["a"]["volume"], 24.0, delta=1e-3)

        ok3, d3, _ = ev_json('a = box(size=3)')
        s.assertTrue(ok3, d3)
        s.assertAlmostEqual(d3["parts"]["a"]["volume"], 27.0, delta=1e-3)

        ok4, d4, _ = ev_json('a = cylinder(r=1, h=2, center=True)')
        s.assertTrue(ok4, d4)
        ok5, d5, _ = ev_json('a = box(1, center=(3, 0, 0))')
        s.assertTrue(ok5, d5)
        s.assertAlmostEqual(d5["parts"]["a"]["bbox_min"][0], 2.5, delta=1e-3)

        ok6, d6, _ = ev_json('a = cube(1, center=False)')
        s.assertFalse(ok6)
        s.assertIn("z0=0", d6.get("error", ""))

        ok7, d7, _ = ev_json('a = box(length=1, width=2, height=3)')
        s.assertFalse(ok7)
        s.assertIn("sx, sy, sz", d7.get("error", ""))

    def test_bevel_mirror_shell_prism_cone_fog_color(s):
        for op in ("bevel(0.05)", "fillet(0.05)", "chamfer(0.05)"):
            ok, d, _ = ev_json("a = box(1,1,1) | " + op)
            s.assertTrue(ok, (op, d))
        okb, db, _ = ev_json("a = box(1,1,1) | bevel(5, 0.1)")
        s.assertFalse(okb)
        s.assertIn("the edges come first", db.get("error", ""))

        okm, dm, _ = ev_json("a = box(1,1,1, at=(2,0,0)) | mirror(x, keep=false)")
        s.assertTrue(okm, dm)
        s.assertAlmostEqual(dm["parts"]["a"]["bbox_max"][0], -1.5, delta=1e-3)

        oks, ds, _ = ev_json("a = cone(0.2, 0.08, 0.3) | shell(0.01, open_bottom=true)")
        s.assertTrue(oks, ds)
        s.assertTrue(ds["parts"]["a"]["watertight"])
        oksb, dsb, _ = ev_json("a = box(1,1,1) | shell(0.05, open_top=true, open_bottom=true)")
        s.assertFalse(oksb)
        s.assertIn("open_bottom", dsb.get("error", ""))

        okp1, dp1, _ = ev_json("a = prism(3, 1, 2)")
        s.assertTrue(okp1, dp1)
        s.assertEqual(dp1["parts"]["a"]["faces"], 5)
        okp2, dp2, _ = ev_json("a = prism([(0,0),(1,0),(0,1)], 2)")
        s.assertTrue(okp2, dp2)
        s.assertAlmostEqual(dp2["parts"]["a"]["volume"], 1.0, delta=1e-3)

        okc1, dc1, _ = ev_json("a = cylinder(r1=0.2, r2=0.1, h=0.5)")
        okc2, dc2, _ = ev_json("a = cone(r1=0.2, r2=0.1, h=0.5)")
        okc3, dc3, _ = ev_json("a = cone(r0=0.2, r1=0.1, h=0.5)")
        s.assertTrue(okc1 and okc2 and okc3)
        s.assertAlmostEqual(dc1["parts"]["a"]["volume"], dc3["parts"]["a"]["volume"], delta=1e-4)
        s.assertAlmostEqual(dc2["parts"]["a"]["volume"], dc3["parts"]["a"]["volume"], delta=1e-4)

        for script in (
            "a = box(1)\nfog(density=0.05, height=6)",
            "a = revolve([(0,0),(0.5,0),(0.5,1),(0,1)], degrees=180)",
            'a = box(1) | mat("plastic", color=(0.5,0.5,0.5), metalness=0.8)',
            'a = box(1) | color("#ff3344")',
            'a = box(1) | mat("iron")',
            'a = box(1) | mat("silver")',
            'a = box(1) | mat("bronze")',
            'a = box(1) | mat("titanium")',
        ):
            ok, d, _ = ev_json(script)
            s.assertTrue(ok, (script, d))
            s.assertEqual(d.get("warnings", []), [], (script, d))

    def test_surface_color_255_and_shader_warn_and_hints(s):
        for bad in ('a = box(1) | mat("plastic", color=(220, 40, 40))', 'a = box(1) | color(220, 40, 40)'):
            ok, d, _ = ev_json(bad)
            s.assertFalse(ok, bad)
            s.assertIn("not to 255", d.get("error", ""), bad)
            s.assertIn("0.86", d.get("error", ""), bad)

        for fine in ('(1.05, 0.5, 0.5)', '(-0.01, 0.5, 0.5)'):  # a random tint may go a little past the ends
            s.assertTrue(ev_json('a = box(1) | mat("plastic", color=%s)' % fine)[0], fine)
        okw, dw, _ = ev_json("a = box(1)\nworld(color=(6, 7, 9), strength=1)")
        s.assertTrue(okw, dw)

        for src_p in ('a = box(1) | mat("panels")', 'a = box(1) | mat("panels", color="#4d5948", grime=0.4)'):
            okp, dp, _ = ev_json(src_p)
            s.assertTrue(okp, dp)
            s.assertTrue(any('shader="panels"' in w for w in dp.get("warnings", [])), (src_p, dp))
        # Plain coloured materials named after a shader (without grime=/plank=) stay silent as in base14
        okq, dq, _ = ev_json('a = box(1) | mat("paper", color=(0.93, 0.91, 0.85), roughness=0.8)')
        s.assertTrue(okq, dq)
        s.assertEqual(dq.get("warnings", []), [], dq)

        for bad, want in (
            ('a = box(1) | at([(0,0,0),(1,0,0)])', "move(x,y,z)"),
            ('a = vec3(1, 2, 3)', "tuples"),
            ('a = capsule(1, 2)', "tube("),
            ('a = pyramid(1, 2)', "cone("),
        ):
            ok, d, _ = ev_json(bad)
            s.assertFalse(ok, bad)
            s.assertIn(want, d.get("error", ""), (bad, d))

    def test_clips_still_png(s):
        script = 'clips("idle", "walk")\nrig = skeleton("biped", 1.7)\np = cycle(rig, clip)\nbody = box(0.3, 0.2, 1.5, z0=0.05) | bind(p)\n'
        with tempfile.TemporaryDirectory() as d:
            out_png = os.path.join(d, "still.png")
            r = subprocess.run([B, "eval", "--fast", "--preview", "--frames", "1", "--render", out_png, "-"], input=script, capture_output=True, text=True, timeout=60)
            s.assertEqual(r.returncode, 0, r.stderr + r.stdout)
            s.assertTrue(os.path.exists(out_png), os.listdir(d))
            s.assertFalse(os.path.exists(os.path.join(d, "still_0000.png")), os.listdir(d))

    def test_motion_keeps_weapon_on_errors_and_plan_whole(s):
        base = (
            'clips(slash=0.9)\nrig = skeleton("biped", 1.7)\n'
            'p = pose(rig, arm_r=(-120*sin(pi*t/0.9), 0, 0))\n'
        )
        s1 = base + 'bad = box(1) | nope() | bind(p, "head")\nsword = box(0.02, 0.04, 0.9, z0=0.1) | hold(p, "r")\n'
        r1 = subprocess.run([B, "motion", "--clip", "slash", "-"], input=s1, capture_output=True, text=True, timeout=60)
        s.assertEqual(r1.returncode, 0, r1.stderr)
        s.assertIn("some parts were left out", r1.stdout)
        s.assertIn("tip of sword", r1.stdout)
        r1h = subprocess.run([B, "motion", "--clip", "slash", "--how", "tip", "--times", "0.3", "-"], input=s1, capture_output=True, text=True, timeout=60)
        s.assertEqual(r1h.returncode, 0, r1h.stderr)
        s.assertIn("HOW to move tip", r1h.stdout)

        s2 = base + 'body = box(0.3, 0.2, 1.4, z0=0.1) | bind(p)\nsword = box(0.02, 0.04, 0.9, z0=0.1) | nope() | hold(p, "r")\n'
        r2 = subprocess.run([B, "motion", "--clip", "slash", "--how", "tip", "--times", "0.3", "-"], input=s2, capture_output=True, text=True, timeout=60)
        s.assertNotEqual(r2.returncode, 0)
        s.assertIn("nope", r2.stderr + r2.stdout)

        s3 = (
            'clips(slash=0.9)\nrig = skeleton("biped", 1.7)\n'
            'p = pose(rig, arm_r=(-120*sin(pi*t/0.9), 0, 0))\n'
            'hat = sphere(0.1, at=(0,0,1.75)) | bind(p, "head")\n'
            'p = pose(p, head=(10*size_x(hat), 0, 0))\n'
            'body = box(0.3, 0.2, 1.4, z0=0.1) | bind(p)\n'
            'sword = box(0.02, 0.04, 0.9, z0=0.1) | hold(p, "r")\n'
        )
        r3 = subprocess.run([B, "motion", "--clip", "slash", "-"], input=s3, capture_output=True, text=True, timeout=60)
        s.assertEqual(r3.returncode, 0, r3.stderr)
        s.assertIn("tip of sword", r3.stdout)
        r3h = subprocess.run([B, "motion", "--clip", "slash", "--how", "tip", "--times", "0.3", "-"], input=s3, capture_output=True, text=True, timeout=60)
        s.assertEqual(r3h.returncode, 0, r3h.stderr)
        s.assertIn("HOW to move tip", r3h.stdout)

    def test_fuzz_240_random_and_odd_inputs(s):
        rng = random.Random(20270102)
        cases = []
        for i in range(40):
            sx, sy, sz = rng.uniform(0.05, 50.0), rng.uniform(0.05, 50.0), rng.uniform(0.05, 50.0)
            cases.append((True, f"a = box([{sx:.3f}, {sy:.3f}, {sz:.3f}], center=True)"))
            cases.append((True, f"a = box(size=({sx:.3f}, {sy:.3f}, {sz:.3f}))"))
        for i in range(30):
            r1, r2, h = rng.uniform(0.05, 5.0), rng.uniform(0.0, 5.0), rng.uniform(0.1, 10.0)
            cases.append((True, f"a = cylinder(r1={r1:.3f}, r2={r2:.3f}, h={h:.3f})"))
            cases.append((True, f"a = cone(r1={r1:.3f}, r2={r2:.3f}, h={h:.3f})"))
        for i in range(30):
            ang = rng.uniform(-360.0, 360.0)
            orig = rng.choice(['"center"', '"base"', '"origin"', f"({rng.uniform(-5,5):.2f},{rng.uniform(-5,5):.2f},{rng.uniform(-5,5):.2f})"])
            cases.append((True, f"a = box(1,2,3, at=(1,2,3)) | rot(0,0,{ang:.2f}, origin={orig})"))
        for i in range(30):
            n = rng.randint(3, 12)
            r = rng.uniform(0.1, 3.0)
            h = rng.uniform(0.1, 5.0)
            cases.append((True, f"a = prism({n}, {r:.3f}, {h:.3f}) | bevel({min(r,h)*0.05:.4f}) | mirror(x, keep=false)"))
        bad_inputs = [
            "a = box([])", "a = box([1, 2])", "a = box([1, 2, 3, 4])", "a = box([0, 1, 1])", "a = box([-1, 1, 1])",
            "a = box([1e309, 1, 1])", "a = box(size=0)", "a = box(size=-5)", "a = box(size=[])", "a = box(size=(1,2))",
            "a = box(1, size=2)", "a = box(length=2, width=3, height=4)", "a = cube(1, center=False)", "a = cube(1, center=0)",
            'a = box(1) | rot(0,0,45, origin="bad")', "a = box(1) | rot(0,0,45, origin=[])", "a = box(1) | rot(0,0,45, origin=(1e309,0,0))",
            'a = box(1) | scale(2, origin="bad")', "a = box(1) | scale(2, origin=123)",
            "a = cylinder(r1=-1, r2=1, h=1)", "a = cylinder(r1=0, r2=0, h=1)", "a = cylinder(r1=1, r2=-0.5, h=1)",
            'a = cylinder(r1="x", r2=1, h=1)', "a = cone(r1=1, r2=1e309, h=1)",
            'a = box(1) | mat("plastic", color=(255, 0, 0))',
            "a = box(1) | color(255, 128, 0)", 'a = box(1) | color("#zzzzzz")',
            "a = box(1) | shell(0.05, open_top=true, open_bottom=true)", "a = box(1) | bevel(-0.1)",
            "a = prism(3, 1e309, 1)", "a = prism(3, 1, 1e309)", "a = prism(\"bad\", 1)", "a = box(1) | rot(0,0,45, origin=(1,2))",
            "a = box(1) | at((1,0,0))", 'a = box(1) | mat("plastic", color=(200, 100, 50))',
        ]
        for b in bad_inputs:
            cases.append((False, b))
        s.assertGreaterEqual(len(cases), 200)

        def run_one(item):
            want, src = item
            ok, d, err = ev_json(src)
            return want, src, ok, d, err

        with ThreadPoolExecutor(4) as ex:
            for want, src, ok, d, err in ex.map(run_one, cases):
                s.assertEqual(ok, want, f"src={src!r} ok={ok} d={d} err={err}")
                if not want:
                    s.assertTrue(bool(d.get("error")), f"missing error message for {src!r}")

    def test_multithread_determinism(s):
        src = (
            'a = cube([1.2, 0.8, 0.6], center=True) | bevel(0.04) | rot(0, 0, 30, origin="center") | mat("iron")\n'
            'b = cone(r1=0.3, r2=0.1, h=0.4, at=(1.5, 0, 0)) | shell(0.02, open_bottom=true) | mat("silver")\n'
            'c = prism(6, 0.25, 0.5, at=(-1.5, 0, 0)) | mirror(x, keep=false) | color("#3366cc")\n'
        )
        hashes = []
        for threads in (1, 4):
            with tempfile.TemporaryDirectory() as d:
                out = os.path.join(d, "m.glb")
                r = subprocess.run([B, "eval", "--scene", "--out", out, "-"], input=src + f"render(threads={threads})\n", capture_output=True, text=True, timeout=60)
                s.assertEqual(r.returncode, 0, r.stderr + r.stdout)
                with open(out, "rb") as fp:
                    hashes.append(hashlib.sha256(fp.read()).hexdigest())
        s.assertEqual(hashes[0], hashes[1])


if __name__ == "__main__":
    unittest.main()
