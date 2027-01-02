#!/usr/bin/env python3
"""eval --roblox: run with BLEEDNER=binary. CHECK_GLB=path of upstream's bench/check_glb.py adds its checks. Needs luajit or
lua for the tests of the Studio script. Test names as arguments run only those."""
import collections, json, math, os, re, shutil, struct, subprocess, sys, tempfile, unittest, zlib
BLEEDNER = os.environ.get('BLEEDNER', 'bleedner')
os.environ.setdefault('BLEEDNER_CACHE', 'off')  # Else the tests fill the folder of who runs them; test_cache.py is for that.
HERE = os.path.dirname(os.path.abspath(__file__))
LUA = shutil.which('luajit') or shutil.which('lua')
STUD = 0.28


def read(path, how='r'):
    with open(path, how) as f:
        return f.read()


def write(path, text):
    with open(path, 'w') as f:
        f.write(text)


class Glb:
    def __init__(s, path):
        d = read(path, 'rb')
        n = struct.unpack_from('<I', d, 12)[0]
        s.j = json.loads(d[20:20 + n])
        s.bin = d[28 + n:]

    def acc(s, i):
        a = s.j['accessors'][i]; v = s.j['bufferViews'][a['bufferView']]
        k = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3}[a['type']]; c = {5123: 'H', 5125: 'I', 5126: 'f'}[a['componentType']]
        x = struct.unpack_from('<%d%s' % (k * a['count'], c), s.bin, v.get('byteOffset', 0))
        return x if k == 1 else [x[i:i + k] for i in range(0, len(x), k)]

    def parts(s):
        """name -> dict(at, group, pos, nrm, uv, idx, mat), points in the file's space"""
        out = {}

        def walk(i, at, path):
            n = s.j['nodes'][i]; t = n.get('translation', [0, 0, 0]); at = [a + b for a, b in zip(at, t)]
            if 'mesh' in n:
                p = s.j['meshes'][n['mesh']]['primitives']; assert len(p) == 1; p = p[0]; at_ = p['attributes']
                out[n['name']] = dict(at=at, group='/'.join(path), local=s.acc(at_['POSITION']), nrm=s.acc(at_['NORMAL']), idx=s.acc(p['indices']),
                                      uv=s.acc(at_['TEXCOORD_0']) if 'TEXCOORD_0' in at_ else None, mat=s.j['materials'][p['material']])
                out[n['name']]['pos'] = [tuple(a + b for a, b in zip(q, at)) for q in out[n['name']]['local']]
            for c in n.get('children', []):
                walk(c, at, path + [n['name']])
        for r in s.j['scenes'][0]['nodes']:
            walk(r, [0, 0, 0], [])
        return out


def box(ps):
    return [min(p[k] for p in ps) for k in range(3)], [max(p[k] for p in ps) for k in range(3)]


def open_edges(p):
    n = collections.Counter(); q = p['local']; ix = p['idx']
    for t in range(0, len(ix), 3):
        for a, b in ((0, 1), (1, 2), (2, 0)):
            a, b = q[ix[t + a]], q[ix[t + b]]
            if a != b:
                n[a, b] += 1; n[b, a] -= 1
    return sum(abs(v) for v in n.values()) // 2


def volume(p):
    q, ix = p['pos'], p['idx']; v = 0
    for t in range(0, len(ix), 3):
        a, b, c = q[ix[t]], q[ix[t + 1]], q[ix[t + 2]]
        v += a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0]) + a[2] * (b[0] * c[1] - b[1] * c[0])
    return v / 6


class Roblox(unittest.TestCase):
    def setUp(s):
        s.d = tempfile.mkdtemp(prefix='roblox'); s.addCleanup(shutil.rmtree, s.d)

    def run_bleedner(s, src, *more, out='prop.glb', fail=False):
        write(s.d + '/prop.pipe', src)
        r = subprocess.run([BLEEDNER, 'eval', '--json', '--roblox', '--out', out, *more, 'prop.pipe'], cwd=s.d, capture_output=True, text=True, timeout=120)
        s.assertEqual(r.returncode != 0, fail, r.stdout + r.stderr)
        j = json.loads(r.stdout)
        s.warn, s.log = j.get('warnings', []), j.get('log', [])
        s.mine = [w for w in s.warn if w.startswith('roblox:')]
        if fail:
            return j
        if out.endswith('.glb'):
            c = os.environ.get('CHECK_GLB')
            if c:
                k = subprocess.run([sys.executable, c, s.d + '/' + out], capture_output=True, text=True)
                s.assertEqual(k.returncode, 0, k.stdout + k.stderr)
            s.glb = Glb(s.d + '/' + out)
            return s.glb.parts()

    def test_scale_and_axes(s):
        p = s.run_bleedner('b = box(2.8,1.4,0.7) | move(0,0,0.35)')['b']
        lo, hi = box(p['pos'])
        for a, b in zip([h - l for l, h in zip(lo, hi)], (10, 2.5, 5)):
            s.assertAlmostEqual(a, b, 4)
        s.assertAlmostEqual(lo[1], 0, 5)
        s.assertEqual(open_edges(p), 0); s.assertGreater(volume(p), 0)
        s.assertTrue(any('10.00 x 2.50 x 5.00 studs' in l for l in s.log), s.log)
        s.assertEqual(s.mine, [])

    def test_studs_and_units(s):
        for src, more, want in (('b = box(4,4,4)', ['--studs'], 4), ('units("cm")\nb = box(28,28,28)', [], 1), ('units("cm")\nb = box(28,28,28)', ['--studs'], 28)):
            lo, hi = box(s.run_bleedner(src, *more)['b']['pos'])
            s.assertAlmostEqual(hi[0] - lo[0], want, 4)

    def test_split_one_shell(s):
        ps = s.run_bleedner('ball = sphere(1,segs=300,rings=150)', '--collide', '0')
        s.assertGreater(len(ps), 3)
        s.assertEqual(sorted(ps), sorted('ball_%d' % (i + 1) for i in range(len(ps))))
        r = 1 / STUD
        for n, p in ps.items():
            s.assertLessEqual(len(p['idx']) // 3, 20000)
            s.assertEqual(open_edges(p), 0, n)
            s.assertGreater(volume(p), 0)
        s.assertAlmostEqual(sum(map(volume, ps.values())) / (4 / 3 * math.pi * r ** 3), 1, 2)
        # Normals on the round side are those of the whole, also at the cuts.
        c = [sum(x) / 2 for x in zip(*box([q for p in ps.values() for q in p['pos']]))]
        bad = 0
        for p in ps.values():
            on = [0] * len(p['pos'])
            for i, (q, m) in enumerate(zip(p['pos'], p['nrm'])):
                v = [a - b for a, b in zip(q, c)]; l = math.sqrt(sum(a * a for a in v))
                dot = sum(a * b for a, b in zip(v, m)) / l
                flat = max(abs(a) for a in m) > 0.99999
                bad += l > r * 0.999 and dot < 0.999 and not flat
        s.assertEqual(bad, 0)
        s.assertTrue(any('split from' in l and 'triangles' in l for l in s.log), s.log)

    def test_split_with_hollow_and_bore(s):
        ps = s.run_bleedner('a = torus(1,0.4,segs=260,rings=130) | cut(cylinder(0.15,3,segs=64) | move(1,0,0))', '--collide', '0')
        s.assertGreater(len(ps), 2)
        for n, p in ps.items():
            s.assertEqual(open_edges(p), 0, n); s.assertGreater(volume(p), 0); s.assertLessEqual(len(p['idx']) // 3, 20000)

    def test_split_shells_keep_whole(s):
        src = 'a = sphere(0.3,segs=100,rings=60) | array(6,(1,0,0))'
        ps = s.run_bleedner(src, '--collide', '0')
        tris = sum(len(p['idx']) // 3 for p in ps.values())
        s.assertGreater(len(ps), 1)
        want = int(re.search(r'([\d]+) triangles, split from (\d+)', ' '.join(s.log)).group(2))
        s.assertEqual(tris, want)  # nothing was cut
        for p in ps.values():
            s.assertEqual(open_edges(p), 0)

    def test_decimate(s):
        ps = s.run_bleedner('ball = sphere(1,segs=300,rings=150)', '--roblox-decimate', '--collide', '0')
        s.assertEqual(list(ps), ['ball']); s.assertLessEqual(len(ps['ball']['idx']) // 3, 20000)
        s.assertTrue(any('simplified from' in l for l in s.log), s.log)

    def test_names(s):
        ps = s.run_bleedner('wheel_1 = sphere(1,segs=300,rings=150)\nwheel = sphere(1,segs=300,rings=150)\nwheel_node = box(1,1,1)\ngroup("the car/wheels",["wheel_1","wheel_node"],pivot=(1,0,0))', '--collide', '0')
        low = [n.lower() for n in ps]
        s.assertEqual(len(low), len(set(low)))
        for n in ps:
            s.assertRegex(n, r'^[A-Za-z0-9_]+$'); s.assertNotRegex(n, '_node$')
        s.assertEqual({p['group'] for p in ps.values()}, {'', 'the_car/wheels'})

    def test_group_pivot(s):
        ps = s.run_bleedner('door = box(1,0.1,2) | move(0.5,0,1)\nknob = sphere(0.05) | move(0.9,0.1,1)\ngroup("door_set",["door","knob"],pivot=(0,0,1))')
        n = [x for x in s.glb.j['nodes'] if x['name'] == 'door_set'][0]
        for a, b in zip(n['translation'], (0, 1 / STUD, 0)):
            s.assertAlmostEqual(a, b, 5)
        s.assertEqual({p['group'] for p in ps.values()}, {'door_set'})
        s.assertAlmostEqual(box(ps['door']['pos'])[0][0], 0, 4)

    def test_warnings(s):
        cases = {
            'a = plane(1,1,t=0)': 'no thickness', 'a = mesh([(0,0,0),(1,0,0),(0,1,0),(0,0,1)],[(0,2,1),(0,1,3),(1,2,3)])': 'closed|no thickness',
            'a = box(1,1,0.005)': 'studs thick'
        }
        for src, want in cases.items():
            s.run_bleedner(src, '--collide', '0'); s.assertTrue(any(re.search(want, w) for w in s.mine), (src, s.warn))

    def test_errors(s):
        s.assertIn('.glb or .obj', s.run_bleedner('a = box(1,1,1)', out='p.stl', fail=True)['error'])
        s.assertIn('--collide', s.run_bleedner('a = box(1,1,1)', '--collide', 'x', fail=True)['error'])

    def test_too_long(s):
        """What Roblox does not take is an error and writes nothing, but with --no-strict."""
        src = 'units("stud")\na = box(2050,1,1)'
        s.assertIn('2048', s.run_bleedner(src, fail=True)['error'])
        s.run_bleedner(src, '--no-strict'); s.assertTrue(any('2048' in w for w in s.warn), s.warn)
        s.run_bleedner('units("stud")\na = box(2048,1,1)')

    def test_back_again(s):
        """A file for Roblox that is loaded and written again keeps its sizes, places and pivots."""
        first = 'units("stud")\nbase = box(3,2,2,z0=0)\nlid = box(3.1,2.1,0.36,z0=2) | pivot((0,1,2))\nfar = box(1,1,1,at=(5,0,0.5)) | pivot((0,0,0))'
        want = s.run_bleedner(first); shutil.copy(s.d + '/prop.glb', s.d + '/first.glb')
        load = 'load("%s/first.glb",parts=true)' % s.d
        for head in ('units("stud")\n', ''):
            got = s.run_bleedner(head + load)
            s.assertEqual(set(got), set(want))
            for n in want:
                for a, b in zip(sum(map(list, (want[n]['at'], *box(want[n]['pos']))), []), sum(map(list, (got[n]['at'], *box(got[n]['pos']))), [])):
                    s.assertAlmostEqual(a, b, 4, n)
            s.assertEqual([w for w in s.warn if 'load' in w or 'studs' in w], [])
        s.run_bleedner('a = load("%s/first.glb",part="lid")' % s.d); s.assertTrue(any('units("stud")' in w for w in s.warn), s.warn)

    def test_texture(s):
        for more, side in (([], 256), (['--texture', '64'], 64)):
            p = s.run_bleedner('a = box(1,1,1) | material("oak",shader="wood",color=(0.4,0.2,0.1),color2=(0.2,0.1,0.05))', *more)['a']
            im = s.glb.j['images'][0]; v = s.glb.j['bufferViews'][im['bufferView']]
            b = s.glb.bin[v['byteOffset']:v['byteOffset'] + v['byteLength']]
            s.assertEqual((b[:4], struct.unpack('>II', b[16:24])), (b'\x89PNG', (side, side)))
            s.assertTrue(p['uv'] and all(-1e-5 <= x <= 1.00001 for q in p['uv'] for x in q))
        s.assertIn('--texture', s.run_bleedner('a = box(1,1,1)', '--texture', '5', fail=True)['error'])

    def test_photo(s):
        raw = b''.join(b'\0' + bytes([255, 0, 0, 0, 0, 255]) for _ in range(2))
        def chunk(k, d): return struct.pack('>I', len(d)) + k + d + struct.pack('>I', zlib.crc32(k + d))
        with open(s.d + '/t.png', 'wb') as f:
            f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 2, 2, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))
        p = s.run_bleedner('a = box(1,1,1) | unwrap() | material("m",texture="t.png",metallic=0)')['a']
        s.assertIn('baseColorTexture', p['mat']['pbrMetallicRoughness'])
        v = s.glb.j['bufferViews'][s.glb.j['images'][0]['bufferView']]; b = s.glb.bin[v['byteOffset']:v['byteOffset'] + v['byteLength']]
        s.assertEqual(struct.unpack('>II', b[16:24]), (2, 2))
        p = s.run_bleedner('a = box(1,1,1) | material("m",texture="t.png")')['a']  # boxed on: baked
        s.assertIn('baseColorTexture', p['mat']['pbrMetallicRoughness'])

    def test_obj(s):
        s.run_bleedner('a = box(2.8,1.4,0.7) | move(0,0,0.35)\nb = sphere(0.28) | move(0,0,1.4)', out='prop.obj')
        t = read(s.d + '/prop.obj')
        s.assertEqual(re.findall('^o (.*)', t, re.M), ['a', 'b'])
        v = [tuple(map(float, l.split()[1:])) for l in t.splitlines() if l.startswith('v ')]
        lo, hi = box(v)
        for a, b in zip(lo + hi, (-5, 0, -2.5, 5, 6, 2.5)):
            s.assertAlmostEqual(a, b, 3)
        ix = [int(x.split('/')[0]) for l in t.splitlines() if l.startswith('f ') for x in l.split()[1:]]
        s.assertEqual((min(ix), max(ix)), (1, len(v)))
        s.assertTrue(os.path.exists(s.d + '/prop.luau'))

    def test_plain_eval_has_none(s):
        write(s.d + '/x.pipe', 'a = box(1,1,1)')
        subprocess.run([BLEEDNER, 'eval', '--out', 'x.glb', 'x.pipe'], cwd=s.d, check=True, capture_output=True)
        s.assertFalse(os.path.exists(s.d + '/x.luau'))

    # ---- the script for Studio, in studio.lua

    def studio(s, parts, scale, turn, baked=False, runs=2, **env):
        rows = []
        for n, p in parts.items():
            lo, hi = box(p['pos'])
            rows.append(' '.join([n, p['group'] or '-', '1' if 'baseColorTexture' in p['mat']['pbrMetallicRoughness'] else '0'] + ['%.7f' % (h - l) for l, h in zip(lo, hi)] + ['%.7f' % ((h + l) / 2) for l, h in zip(lo, hi)]))
        write(s.d + '/parts.txt', '\n'.join(rows) + '\n')
        r = subprocess.run([LUA, HERE + '/studio.lua', s.d + '/prop.luau', s.d + '/parts.txt', str(scale), str(turn), '01'[baked], str(runs)], capture_output=True, text=True, env={**os.environ, **env})
        s.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return [l.split() for l in r.stdout.splitlines()]

    LOOKS = '''lamp = sphere(0.2) | move(0,0,2.5) | material("lamp",color=(1,0.2,0.1),emissive=(1,0.2,0.1),emission_strength=4)
pane = box(1,0.02,1) | move(2,0,1) | material("pane",color=(0.9,0.95,1),transmission=1,roughness=0)
bar = box(0.2,0.2,2) | move(-1,0.4,1) | material("bar",color=(0.5,0.5,0.5),metallic=1,roughness=0.2)
wall = box(3,0.3,0.6) | move(0.5,1,0.3) | material("wall",color=(0.2159,0.2159,0.2159))
group("shop",["pane","bar"],pivot=(1,0,0))
'''

    @unittest.skipUnless(LUA, 'needs luajit or lua')
    def test_script(s):
        ps = s.run_bleedner(s.LOOKS)
        for scale, turn, baked in ((1, 0, False), (0.28, 137, False), (3.5714286, 90, True), (1, 180, True), (0.5, 270, True), (1, 90, False)):
            out = s.studio(ps, scale, turn, baked)
            s.assertEqual([l for l in out if l[0] == 'WARN'], [])
            mesh = {l[1]: l[2:] for l in out if l[0] == 'MESH'}
            s.assertEqual(set(mesh), set(ps))
            s.assertEqual([l[1] for l in out if l[0] == 'FOLDER'], ['BleednerCollision'])  # one, after two runs
            s.assertEqual(out[-1][1:3], ['2', '0'])
            f = [l[1] for l in out if l[0] == 'MESH'][0]
            c0 = [(a + b) / 2 for a, b in zip(*box(ps[f]['pos']))]
            for n, m in mesh.items():
                lo, hi = box(ps[n]['pos']); at = [(a + b) / 2 - c for a, b, c in zip(lo, hi, c0)]
                size = [h - l for l, h in zip(lo, hi)]
                if baked and turn % 180:
                    size = size[::-1]
                for a, b in zip(m[:6], size + at):
                    s.assertAlmostEqual(float(a), b, 2, (n, scale, turn, baked))
                for a, b, c in zip(m[6:9], ps[n]['at'], c0):
                    s.assertAlmostEqual(float(a), b - c, 2, (n, 'pivot', scale, turn, baked))
                s.assertEqual(m[-2:], ['true', 'false'])
            s.assertEqual(mesh['lamp'][10], 'Neon'); s.assertEqual(mesh['pane'][10], 'Glass'); s.assertEqual(mesh['bar'][10], 'Metal')
            s.assertGreater(float(mesh['pane'][11]), 0.4)
            s.assertEqual(mesh['wall'][9], '373737')  # color= is sRGB already
            s.assertAlmostEqual(ps['wall']['mat']['pbrMetallicRoughness']['baseColorFactor'][0], 0.0382, 3)
            boxes = [l[1:] for l in out if l[0] == 'BOX']
            s.assertGreaterEqual(len(boxes), 4)
            # Every box stays inside the box of its part, whatever the turn.
            for b in boxes:
                p = ps[b[0][:-4]]; lo, hi = box(p['pos']); v = list(map(float, b[1:16])); 
                for k in range(3):
                    r = sum(abs(v[6 + 3 * i + k]) * v[i] / 2 for i in range(3))
                    s.assertGreater(v[3 + k] + c0[k] - r, lo[k] - 0.02); s.assertLess(v[3 + k] + c0[k] + r, hi[k] + 0.02)
                s.assertEqual(b[16:], ['1', 'true'])
            shop = [l for l in out if l[0] == 'MODEL' and l[1] == 'shop'][0]
            for a, b, c in zip(shop[2:], (1 / STUD, 0, 0), c0):
                s.assertAlmostEqual(float(a), b - c, 2)

    @unittest.skipUnless(LUA, 'needs luajit or lua')
    def test_script_when_lines_are_joined(s):
        ps = s.run_bleedner(s.LOOKS)
        t = read(s.d + '/prop.luau'); s.assertNotRegex(t, r'--(?!\[\[)')
        write(s.d + '/prop.luau', t.replace('\n', ' '))
        s.assertEqual(s.studio(ps, 1, 0)[-1][1], '2')

    @unittest.skipUnless(LUA, 'needs luajit or lua')
    def test_script_twice_when_one_inner_model_has_all(s):
        for src in ('a = box(1,1,1)', 'a = box(1,1,1)\nb = box(1,1,1) | move(3,0,0)\ngroup("g",["a","b"])'):
            out = s.studio(s.run_bleedner(src), 1, 0, runs=3)
            s.assertEqual(sum(l[0] == 'FOLDER' for l in out), 1, out)

    @unittest.skipUnless(LUA, 'needs luajit or lua')
    def test_script_finds_nothing(s):
        s.run_bleedner('a = box(1,1,1)'); write(s.d + '/parts.txt', 'zzz - 0 1 1 1 0 0 0\n')
        r = subprocess.run([LUA, HERE + '/studio.lua', s.d + '/prop.luau', s.d + '/parts.txt', '1', '0', '0', '1'], capture_output=True, text=True)
        s.assertNotEqual(r.returncode, 0); s.assertIn('Import the file first', r.stderr)

    @unittest.skipUnless(LUA, 'needs luajit or lua')
    def test_script_in_a_command_bar_that_records(s):
        ps = s.run_bleedner(s.LOOKS)
        a, b = s.studio(ps, 0.28, 40), s.studio(ps, 0.28, 40, BETA='1')
        s.assertEqual(a[:-1], b[:-1]); s.assertEqual(b[-1][1:3], ['0', '0'])
        r = subprocess.run([LUA, HERE + '/studio.lua', s.d + '/prop.luau', s.d + '/parts.txt', '1', '0', '0', '1'], capture_output=True, text=True, env={**os.environ, 'PLAYING': '1'})
        s.assertIn('stop the playtest', r.stderr)

    # ---- lights

    def lights(s, src, *more, turns=((1, 0, False), (0.28, 137, False), (1, 90, True), (2, 270, True))):
        """What the script makes of a scene, the same for each way it may come in: kind, part, place and way in the file, the rest"""
        ps = s.run_bleedner(src, *more); got = None
        for scale, turn, baked in turns:
            out = s.studio(ps, scale, turn, baked, runs=3)  # three runs, one set of lights
            c0 = [(a + b) / 2 for a, b in zip(*box(ps[[l[1] for l in out if l[0] == 'MESH'][0]]['pos']))]
            now = [(l[1], l[2], [float(x) + c for x, c in zip(l[3:6], c0)], [float(x) for x in l[6:9]], l[9], float(l[10]), float(l[11]), float(l[12])) for l in out if l[0] == 'LIGHT']
            now.sort(key=lambda l: (l[1], [round(x, 1) for x in l[2]]))
            for a, b in zip(got or now, now):
                s.assertEqual(a[:2] + a[4:], b[:2] + b[4:])
                for x, y in zip(a[2] + a[3], b[2] + b[3]):
                    s.assertAlmostEqual(x, y, 1, (scale, turn, baked))
            s.assertEqual(len(got or now), len(now)); got = got or now
        return got

    @unittest.skipUnless(LUA, 'needs luajit or lua')
    def test_lamp(s):
        src = 'units("cm")\npole = cylinder(5,300) | move(0,0,150)\nbulb = sphere(20) | move(0,0,320) | material("b",color=(1,1,1),emissive=(1,0.5,0.25),emission=6)'
        (l,) = s.lights(src)
        s.assertEqual(l[:2], ('PointLight', 'bulb'))
        for a, b in zip(l[2], (0, 320 / 28, 0)): s.assertAlmostEqual(a, b, 1)
        s.assertEqual(l[4][:2], 'FF'); s.assertGreater(l[4][2:4], l[4][4:6])
        s.assertTrue(1 <= l[5] <= 5 and 8 <= l[6] <= 60, l)
        s.assertEqual(s.lights(src, '--no-lights'), []); s.assertNotIn('\nL ', s.luau())
        s.assertEqual(s.lights('a = box(1,1,1) | material("a",color=(1,1,1),emissive=(1,1,1),emission=0.2)'), [])

    @unittest.skipUnless(LUA, 'needs luajit or lua')
    def test_light_of_the_script(s):
        # A point light in the bulb takes the place of the bulb's own; a spot in a shade; the studio's light is no lamp.
        src = '''bulb = sphere(0.05) | move(0,0,1) | material("b",color=(1,1,1),emissive=(1,1,1),emission=4)
shade = cone(0.3,0.1,0.3) | cut(cone(0.28,0.08,0.4)) | move(3,0,2)
light("point",at=(0,0,1.02),power=20,color=(0,1,0))
light("spot",at=(3,0,2),dir=(1,0,-1),power=50,angle=70)
light("point",at=(5,5,5),power=500)
light("area",at=(-3,-3,4),look=(0,0,0),power=300,size=1)
light("sun",dir=(0,0,-1),power=2)
'''
        a, b = s.lights(src)
        s.assertEqual((a[0], a[1], a[4]), ('PointLight', 'bulb', '00FF00'))
        s.assertAlmostEqual(a[2][1], 1.02 / STUD, 1)
        s.assertEqual((b[0], b[1], b[7]), ('SpotLight', 'shade', 70))
        for x, y in zip(b[3], (0.7071, -0.7071, 0)): s.assertAlmostEqual(x, y, 2)
        s.assertTrue(any('2 light()s are at no lamp' in l for l in s.log), s.log)

    @unittest.skipUnless(LUA, 'needs luajit or lua')
    def test_panels(s):
        # A screen on a wall lights away from it, a panel under a ceiling down, and one in the open all round.
        glow = ' | material("g",color=(1,1,1),emissive=(0.5,0.7,1),emission=3)'
        src = 'units("stud")\nwall_1 = box(20,1,10) | move(0,0,5)\nroom = box(20,20,1) | move(0,-10,10.5)\nscreen = box(6,0.2,3) | move(0,-0.7,5)' + glow + '\npanel = box(4,4,0.2) | move(0,-10,9.8)' + glow + '\nboard = box(4,0.2,2) | move(60,60,1)' + glow
        got = {l[1]: l for l in s.lights(src)}
        s.assertEqual({k: v[0] for k, v in got.items()}, {'screen': 'SurfaceLight', 'panel': 'SurfaceLight', 'board': 'PointLight'})
        for n, want in (('screen', (0, 0, 1)), ('panel', (0, -1, 0))):
            for x, y in zip(got[n][3], want): s.assertAlmostEqual(x, y, 2, n)

    @unittest.skipUnless(LUA, 'needs luajit or lua')
    def test_many_lights(s):
        m = ' | material("g",color=(1,1,1),emissive=(1,1,1),emission=%s)'
        src = 'units("stud")\n' + '\n'.join('a%d = sphere(%s) | move(%d,0,0)' % (i, 0.5 + i * 0.05, i * 20) + m % 2 for i in range(20))
        got = s.lights(src, turns=((1, 0, False),))
        s.assertEqual({l[1] for l in got}, {'a%d' % i for i in range(4, 20)})  # the brightest
        s.assertTrue(any('4 more parts or places' in l for l in s.log), s.log)
        # Lamps joined to one part are lamps still, and the letters of a sign one light.
        got = s.lights('units("stud")\na = sphere(0.5) | array(3,(20,0,0))' + m % 2, turns=((1, 0, False), (1, 90, True)))
        s.assertEqual([round(l[2][0]) for l in got], [0, 20, 40])
        s.assertEqual(len(s.lights('units("stud")\na = text3d("MARKET",2,0.3)' + m % 2, turns=((1, 0, False),))), 1)

    def luau(s):
        return read(s.d + '/prop.luau')

    @unittest.skipUnless(LUA, 'needs luajit or lua')
    def test_long_script(s):
        src = '\n'.join('p%d = box(1,1,1) | rot(10,20,%d) | move(%d,0,0)' % (i, i % 90, i * 3) for i in range(3000))
        s.run_bleedner(src); n = len(s.luau())
        s.assertGreater(n, 50000); s.assertTrue(any('ModuleScript named prop' in l for l in s.log), n)
        # The line at its top runs it from there, with loadstring and without.
        line = [l for l in s.luau().splitlines() if l.startswith('local s = game')][0]
        for has in ('loadstring', 'nil'):
            t = '''local ran = 0
local text = "return true"
local module = { Source = text }; module.Clone = function() return module end
local env = { game = { GetService = function(_, n) assert(n == "ServerStorage"); return { prop = module } end }, pcall = pcall,
  loadstring = %s and function(t) assert(t == text); return function() ran = ran + 1 end end, require = function(m) assert(m == module); ran = ran + 1 end }
local f = assert(loadfile(arg[1])); setfenv(f, env)(); print(ran)''' % has
            write(s.d + '/line.lua', line); write(s.d + '/t.lua', t)
            r = subprocess.run([LUA, s.d + '/t.lua', s.d + '/line.lua'], capture_output=True, text=True)
            s.assertEqual(r.stdout.strip(), '1', r.stderr)

    @unittest.skipUnless(LUA, 'needs luajit or lua')
    def test_script_with_split_part(s):
        ps = s.run_bleedner('ball = sphere(1,segs=300,rings=150) | move(3,0,1)')
        out = s.studio(ps, 0.28, 33)
        s.assertEqual(sum(l[0] == 'MESH' for l in out), len(ps))
        s.assertEqual([l for l in out if l[0] == 'WARN'], [])

    def test_many_parts(s):
        # One line that says what to do instead, for many copies and for many parts of any kind.
        at = 'units("stud")\nc = box(1,1,2) | bevel(all,0.1)\ninst(c,at=[(3*i,0,0) for i in range(%d)],name="p")'
        s.run_bleedner(at % 150); s.assertFalse(any('MeshParts' in w for w in s.mine), s.mine)
        s.run_bleedner(at % 250); (w,) = [w for w in s.mine if 'MeshParts' in w]
        s.assertIn('249 of them copies of others', w); s.assertIn('export each kind once', w)
        s.run_bleedner('[inst(box(1,1,1+i*0.01),at=[(3*i,0,0)],name="q"+str(i)) for i in range(1000)]', '--collide', '0')
        (w,) = [w for w in s.mine if 'MeshParts' in w]; s.assertIn('1000 MeshParts are many', w)
    @unittest.skipUnless(LUA, 'needs luajit or lua')
    def test_boxes_in_the_script(s):
        # The script packs the boxes; in Studio they are those that collision() shows, to a hundredth of a stud.
        cases = {
            'wall': 'wall(20,miter=both,door=0,window=[-6.5,6.5])', 'long wall': 'wall(300,h=30,window=[-100,7.3,80])', 'house top': 'roof(24,18,7)',
            'stairs': 'stairs(5,11,15)', 'crown': 'icosphere(4.5,2) | rot(0,0,33) | scale(1.13)', 'turned box': 'box(3,1,2) | rot(20,30,40)',
            'tall': 'fence(20,end=true) | rot(0,0,17)', 'box': 'box(4,2,60)', 'legs': 'box(6,4,0.4,z0=3) | add(box(0.4,0.4,3,z0=0),at=[(x,y,0) for x in (-2.5,2.5) for y in (-1.5,1.5)])',
        }
        for name, part in cases.items():
            src = 'units("stud")\n_p = ' + part + '\na = _p | move(31.7,-12.3,4.1)\n'
            ps = s.run_bleedner(src + 'c = collision(a,16)\n'); c = ps['c']; want = []
            for i in range(0, len(c['idx']), 36):
                q = [c['pos'][k] for k in c['idx'][i:i + 36]]; want.append(box(q) + ([sum(p[k] for p in q) / 36 for k in range(3)],))
            ps = s.run_bleedner(src); out = s.studio(ps, 0.5, 137)
            c0 = [(l + h) / 2 for l, h in zip(*box(ps['a']['pos']))]
            got = [list(map(float, l[2:17])) for l in out if l[0] == 'BOX']
            s.assertEqual(len(got), len(want), name)
            for b in got:
                r = [sum(abs(b[6 + 3 * i + k]) * b[i] / 2 for i in range(3)) for k in range(3)]; m = [b[3 + k] + c0[k] for k in range(3)]
                far = lambda w: max(max(abs(m[k] - r[k] - w[0][k]), abs(m[k] + r[k] - w[1][k])) for k in range(3))
                w = min(want, key=far); s.assertLess(far(w), 0.0101, name); want.remove(w)

    def test_thin_panes_far_apart(s):
        pane = 'box(0.08,3,3,at=[(x,0,5) for x in %s])'
        cases = {
            'two': (pane % '(-17,17)', 2), 'three': (pane % '(-17,0,17)', 3), 'thick': ('box(2,3,3,at=[(-17,0,5),(17,0,5)])', 2),
            'hall': ('box(0.3,20,10,at=[(x,0,5) for x in (-60,60)]) | add(box(0.5,0.5,1,at=[(-58+2*i,0,0.5) for i in range(59)]))', 2),
        }
        for name, (part, n) in cases.items():
            c = s.run_bleedner('units("stud")\n_p = ' + part + '\nc = collision(_p,64)\n')['c']
            s.assertEqual(len(c['idx']) // 36, n, name)
            for i in range(0, len(c['idx']), 36):
                lo, hi = box([c['pos'][k] for k in c['idx'][i:i + 36]]); s.assertLess(min(h - l for l, h in zip(lo, hi)), 2.01, name)

    @unittest.skipUnless(LUA, 'needs luajit or lua')
    def test_short_script(s):
        # Copies cost a place each, not their boxes again. Names, places and pivots of a run are those of its parts.
        src = 'units("stud")\nw = wall(20,miter=both,door=0,window=[-6.5,6.5])\ninst(w,at=[(30*(i%%20),30*(i//20),1.25*(i%%3)) for i in range(%d)],name="w")\nw_7b = box(1,1,1) | move(-9,0,0)\nw_007 = box(1,2,1) | move(-9,9,0)\nw_900 = box(2,1,1) | move(-9,18,0)\n'
        s.run_bleedner(src % 100); a = len(s.luau()); ps = s.run_bleedner(src % 300); b = len(s.luau())
        s.assertLess((b - a) / 200, 25)
        out = s.studio(ps, 1, 0); s.assertEqual([l for l in out if l[0] == 'WARN'], [])
        first = [l[1] for l in out if l[0] == 'MESH'][0]; c0 = [(x + y) / 2 for x, y in zip(*box(ps[first]['pos']))]
        for l in out:
            if l[0] == 'MESH':
                for x, y, c in zip(l[8:11], ps[l[1]]['at'], c0): s.assertAlmostEqual(float(x), y - c, 2, l[1])
    @unittest.skipUnless(LUA, 'needs luajit or lua')
    def test_long_lists_of_names(s):
        # Of many parts without their pictures the script names ten and counts the others.
        for n in (12, 40):
            ps = s.run_bleedner('inst(box(1,1,1) | mat("wood"),at=[(3*i,0,0) for i in range(%d)],name="q")' % n)
            for p in ps.values(): p['mat']['pbrMetallicRoughness'].pop('baseColorTexture', None)
            (w,) = [' '.join(l) for l in s.studio(ps, 1, 0, runs=1) if l[0] == 'WARN']
            s.assertEqual((w.count('q_'), 'and 30 more' in w), (12, False) if n == 12 else (10, True), w)

    @unittest.skipUnless(LUA, 'needs luajit or lua')
    def test_share_meshes(s):
        # Off unless asked for. With it copies get the mesh and pictures of the first, and stay where and as large as they are.
        src = """units("stud")
_c = box(2,2,2) | bevel(all,0.2) | mat("oak",shader="wood",color=(0.4,0.2,0.1),color2=(0.2,0.1,0.05))
inst(_c,at=[(5*i,0,3*i) for i in range(6)],name="crate")
other = box(2,2,2) | move(0,9,0)
twin = box(2,2,2) | bevel(all,0.3) | move(0,18,0)
big = _c | scale(2) | move(0,30,0)
"""
        ps = s.run_bleedner(src); s.assertNotIn('ApplyMesh', s.luau())
        ids = lambda out: {l[1]: l[2:] for l in out if l[0] == 'ID'}
        rest = lambda out: [l for l in out if l[0] not in ('ID',) and 'copies' not in l]
        for env in ({}, {'SURFACE': '1'}):
            for scale, turn, baked in ((1, 0, False), (0.28, 137, False), (2, 90, True)):
                s.run_bleedner(src); plain = s.studio(ps, scale, turn, baked, **env); s.assertEqual(len({v[0] for v in ids(plain).values()}), len(ps))
                s.run_bleedner(src, '--share-meshes'); out = s.studio(ps, scale, turn, baked, **env); got = ids(out)
                s.assertEqual({tuple(got['crate_%d' % i]) for i in range(6)}, {tuple(got['crate_0'])})
                s.assertEqual(len({got[n][0] for n in ('crate_0', 'other', 'twin', 'big')}), 4)
                s.assertEqual(rest(plain), rest(out)); s.assertTrue(any('5' in l and 'copies' in l for l in out), out)
        out = s.studio(ps, 1, 0, NO_APPLY='1'); s.assertTrue(any(l[0] == 'WARN' and 'keep' in l for l in out), out)
        kinds = ('MESH', 'BOX', 'MODEL', 'DONE')
        s.assertEqual([l for l in out if l[0] in kinds], [l for l in s.studio(ps, 1, 0) if l[0] in kinds])
        s.assertEqual(len({v[0] for v in ids(out).values()}), len(ps))


if __name__ == '__main__':
    unittest.main()
