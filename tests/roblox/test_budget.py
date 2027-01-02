#!/usr/bin/env python3
"""eval --roblox --budget N: run with BLEEDNER=binary. Test names as arguments run only those."""
import collections, json, math, os, re, struct, subprocess, sys, unittest, zlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_core, test_rig

KATANA = '''units("stud")
_edge = [(-0.14,0),(-0.10,0.035),(0.10,0.035),(0.14,0.02),(0.14,-0.02),(0.10,-0.035),(-0.10,-0.035)]
_path = [(0.35*(z/4.2)**2,0,z) for z in linspace(0,4.2,15)]
blade = sweep(_edge,_path) | cut(box(1,1,1,at=(0.05,0,4.55),rot=(0,35,0))) | mat("steel",color=(0.85,0.88,0.92))
guard = cyl(0.32,0.07,z0=-0.07,segs=24) | bevel(all,0.02) | mat("gold")
grip = cyl(0.11,1.2,z0=-1.27,segs=12) | scale(1.25,0.8,1,origin=(0,0,0)) | mat("fabric",color="#5a1020")
wrap = torus(0.125,0.02) | array(9,(0,0,0.125)) | move(0,0,-1.18) | scale(1.2,0.85,1,origin=(0,0,0)) | mat("fabric",color="#101014")
pommel = cyl(0.13,0.1,z0=-1.36,segs=16) | bevel(all,0.02) | mat("gold")
group("Katana",["blade","guard","grip","wrap","pommel"])
'''
HEAD = '''_skull = sphere(0.5,at=(0,0,1)) | scale(0.92,0.95,1,origin=(0,0,1))
_jaw = cone(0.16,0.4,0.5,at=(0,-0.08,0.66))
head = join(_skull,_jaw,cyl(0.14,0.4,at=(0,0.05,0.35))) | remesh(0.03) | smooth(180) | mat("skin",color="#f2c9a8")
def lock(x,y,z,dx,dy,dz,r) = tube([(x,y,z),(x+dx*0.5,y+dy*0.5,z+dz*0.5+0.06),(x+dx,y+dy,z+dz)],[r,r*0.75,0.005],segs=6)
_a = [lock(0.3*cos(radians(i*30)),0.3*sin(radians(i*30)),1.35,0.45*cos(radians(i*30)),0.45*sin(radians(i*30)),0.12+0.1*(i%2),0.17) for i in range(12)]
_cap = sphere(0.5,at=(0,0.04,1.06)) | cut(box(2,2,1,at=(0,-0.35,0.62)))
hair = join(_a,_cap) | mat("plastic",color="#f0c93a",roughness=0.7)
eyes = sphere(0.09,at=[(-0.19,-0.43,0.98),(0.19,-0.43,0.98)]) | scale(1,0.35,1.5,origin=(0,-0.43,0.98)) | mat("plastic",color="#18304a")
'''


def triangles(p):
    return len(p['idx']) // 3


def pieces(p):
    up = {}

    def top(a):
        while up.setdefault(a, a) != a:
            a = up[a]
        return a
    q, ix = p['local'], p['idx']
    for t in range(0, len(ix), 3):
        a = top(q[ix[t]])
        for c in (1, 2):
            up[top(q[ix[t + c]])] = a
    return len({top(a) for a in list(up)})


class Budget(unittest.TestCase):
    setUp = test_core.Roblox.setUp
    run_bleedner = test_core.Roblox.run_bleedner
    studio = test_core.Roblox.studio

    def example(s, name):
        return test_core.read(os.path.join(HERE, '../../examples/roblox', name + '.pipe'))

    def files(s):
        return [test_core.read(s.d + '/prop' + e, 'rb') for e in ('.glb', '.luau')]

    def pair(s, src, n, *more):
        old = s.run_bleedner(src, *more); s.before = s.log
        new = s.run_bleedner(src, '--budget', str(n), *more)
        s.assertEqual(set(old), set(new))
        for name, p in new.items():
            was = old[name]
            s.assertEqual(test_core.open_edges(p), 0, name)
            s.assertEqual(pieces(p), pieces(was), name)
            s.assertGreater(test_core.volume(p) / test_core.volume(was), 0.85, name)
            a, b = test_core.box(was['pos']), test_core.box(p['pos'])
            size = max(h - l for l, h in zip(*a))
            for x, y in zip(a[0] + a[1], b[0] + b[1]):
                s.assertLess(abs(x - y), 0.02 * size, name)
        return old, new

    def total(s, ps, n):
        got = sum(map(triangles, ps.values()))
        s.assertLessEqual(got, n)
        s.assertTrue(any('collision boxes, %d triangles;' % got in l for l in s.log), s.log)

    @unittest.skipUnless(test_core.LUA, 'needs luajit or lua')
    def test_katana(s):
        old, new = s.pair(KATANA, 2000)
        s.total(new, 2000)
        s.assertEqual(s.mine, [])
        s.assertEqual(pieces(new['wrap']), 9)
        s.assertEqual(new['grip']['idx'], old['grip']['idx'])
        s.assertLess(triangles(new['wrap']), 2000)
        s.assertTrue(any('wrap simplified from 9216 to %d' % triangles(new['wrap']) in l for l in s.log), s.log)
        boxes = lambda log: {l.split()[1]: l.split(', ')[-1] for l in log if 'collision box' in l and ' studs, ' in l}
        s.assertEqual(boxes(s.before), boxes(s.log))
        out = s.studio(new, 1, 0)
        s.assertEqual([l for l in out if l[0] == 'WARN'], [])
        s.assertEqual({l[1] for l in out if l[0] == 'MESH'}, set(new))

    def test_head(s):
        old, new = s.pair(HEAD, 4000)
        s.total(new, 4000)
        s.assertLess(triangles(new['eyes']), 600)
        eye = new['eyes']
        for side in (-1, 1):
            on = [(p, n) for p, n in zip(eye['pos'], eye['nrm']) if p[0] * side > 0]
            lo, hi = test_core.box([p for p, n in on])
            for p, n in on:
                v = [(a - (l + h) / 2) / ((h - l) / 2) ** 2 for a, l, h in zip(p, lo, hi)]
                s.assertGreater(sum(a * b for a, b in zip(v, n)) / math.hypot(*v), 0.85)

    @unittest.skipUnless(test_core.LUA, 'needs luajit or lua')
    def test_character(s):
        new = s.pair(s.example('imp'), 8000)[1]
        s.total(new, 8000)
        g = test_rig.Glb(s.d + '/prop.glb')
        ms = g.meshes()
        s.assertEqual(len(ms), 10)
        for name, m in ms.items():
            s.assertEqual(len(m['share']), len(m['pos']))
            for v in m['share']:
                s.assertAlmostEqual(sum(w for _, w in v), 1, 4, name)
        test_rig.Rig.listing(s, g)
        test_core.write(s.d + '/times', 'idle 0.5\nwalk 0.3\n')
        r = subprocess.run([test_core.LUA, HERE + '/rigged.lua', s.d + '/prop.luau', s.d + '/list', s.d + '/times'], capture_output=True, text=True, timeout=120, env={**os.environ, 'SHAPE': 'one'})
        s.assertEqual(r.returncode, 0, r.stdout[-1000:] + r.stderr)
        s.assertNotIn('WARN', r.stdout); s.assertTrue(r.stdout.splitlines()[-1].startswith('DONE'))

    def test_house_stays(s):
        s.run_bleedner(s.example('house')); a = s.files()
        s.run_bleedner(s.example('house'), '--budget', '5000')
        s.assertEqual(a, s.files())
        s.assertFalse(any('simplified' in l for l in s.log))

    def test_boxes_and_the_floor(s):
        src = 'units("stud")\n' + '\n'.join('b%d = box(0.1,0.1,0.1,at=(%d,0,0))' % (i, i) for i in range(20)) + '\nball = sphere(1,at=(0,5,0))'
        old, new = s.pair(src, 10)
        for i in range(20):
            s.assertEqual(old['b%d' % i]['pos'], new['b%d' % i]['pos'])
        left = sum(map(triangles, new.values()))
        s.assertGreater(triangles(new['ball']), 50)
        s.assertTrue(any('%d triangles are left, over --budget 10' % left in w and 'ball has the most' in w for w in s.mine), s.mine)

    def test_copies_stay_copies(s):
        src = 'units("stud")\n' + '\n'.join('r%d = torus(0.5,0.1,at=(%s,0,0)) | mat("wood")' % (i, i * 1.5) for i in range(6))
        new = s.pair(src, 1500, '--share-meshes')[1]
        s.total(new, 1500)
        s.assertEqual(len({(tuple(p['idx']), tuple(tuple(round(x, 5) for x in q) for q in p['local'])) for p in new.values()}), 1)
        s.assertEqual(len({json.dumps(p['uv']) for p in new.values()}), 1)
        s.assertIn('\nM 1:6;', test_core.read(s.d + '/prop.luau'))

    def test_pictures_fit(s):
        new = s.pair('ball = sphere(0.5) | mat("wood")', 300)[1]['ball']
        s.assertTrue(new['uv'] and all(-1e-5 <= x <= 1.00001 for q in new['uv'] for x in q))
        s.assertIn('baseColorTexture', new['mat']['pbrMetallicRoughness'])

        def chunk(k, d): return struct.pack('>I', len(d)) + k + d + struct.pack('>I', zlib.crc32(k + d))
        with open(s.d + '/t.png', 'wb') as f:
            f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 2, 2, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress((b'\0' + bytes([255, 0, 0, 0, 0, 255])) * 2)) + chunk(b'IEND', b''))
        old, new = s.pair('ball = sphere(0.5) | unwrap() | material("m",texture="t.png",metallic=0)', 700)
        s.total(new, 700)
        known = collections.defaultdict(list)
        for p, t in zip(old['ball']['pos'], old['ball']['uv']):
            known[tuple(round(x, 4) for x in p)].append(t)
        for p, t in zip(new['ball']['pos'], new['ball']['uv']):
            s.assertLess(min(math.dist(t, q) for q in known[tuple(round(x, 4) for x in p)]), 1e-5)

    def test_hint(s):
        s.run_bleedner(KATANA)
        s.assertEqual([l.split()[1] for l in s.log if '--budget' in l], ['wrap'])
        s.assertFalse(any(re.search(r'collision boxes, \d+ triangles', l) for l in s.log))
        s.run_bleedner('units("stud")\nbig = sphere(3,segs=64,rings=64)\nsmall = sphere(0.5)')
        s.assertFalse(any('--budget' in l for l in s.log), s.log)

    def test_errors(s):
        for bad in (['0'], ['-5'], ['many'], ['1.5'], []):
            test_core.write(s.d + '/prop.pipe', 'a = box(1,1,1)')
            r = subprocess.run([test_core.BLEEDNER, 'eval', '--out', 'a.glb', 'prop.pipe', '--budget', *bad], cwd=s.d, capture_output=True, text=True)
            s.assertNotEqual(r.returncode, 0); s.assertIn('--budget needs a whole number above 0', r.stdout + r.stderr)
        subprocess.run([test_core.BLEEDNER, 'eval', '--out', 'a.glb', '--budget', '100', 'prop.pipe'], cwd=s.d, check=True, capture_output=True)
        s.assertTrue(os.path.exists(s.d + '/a.luau'))


if __name__ == '__main__':
    unittest.main()
