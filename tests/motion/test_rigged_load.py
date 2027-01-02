#!/usr/bin/env python3
"""skeleton("x.glb"), clips("x.glb"), motion(rig, "x.glb") and load("x.glb", parts=true) | bind(p): a rigged file goes in and comes out rigged.
Run with BLEEDNER=binary, and LUA=lua or luajit if none is in the PATH. The sources are written here, and the skin of source and result is
worked out by the rules of glTF, apart from Bleedner. Names as arguments run only those tests."""
import json, math, os, random, shutil, struct, subprocess, sys, tempfile, unittest
BLEEDNER = os.environ.get('BLEEDNER', 'bleedner')
os.environ.setdefault('BLEEDNER_CACHE', 'off')
HERE = os.path.dirname(os.path.abspath(__file__))
LUA = os.environ.get('LUA') or shutil.which('luajit') or shutil.which('lua')
SHORT = 'clips("hero.glb")\nrig = skeleton("hero.glb")\np = motion(rig, "hero.glb", clip=clip)\nload("hero.glb", parts=true) | bind(p)\n'
LETTER = {5120: 'b', 5121: 'B', 5122: 'h', 5123: 'H', 5125: 'I', 5126: 'f'}
FULL = {5120: 127, 5121: 255, 5122: 32767, 5123: 65535}
WIDE = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}
ONE = [[float(i == j) for j in range(4)] for i in range(4)]


def mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def put(a, p):
    return [a[i][0] * p[0] + a[i][1] * p[1] + a[i][2] * p[2] + a[i][3] for i in range(3)]


def inv(a):
    m = [list(r) + list(o) for r, o in zip(a, ONE)]
    for i in range(4):
        k = max(range(i, 4), key=lambda r: abs(m[r][i])); m[i], m[k] = m[k], m[i]
        m[i] = [x / m[i][i] for x in m[i]]
        for r in range(4):
            if r != i:
                f = m[r][i]; m[r] = [x - f * y for x, y in zip(m[r], m[i])]
    return [r[4:] for r in m]


def quat(axis, angle):
    n = math.sqrt(sum(x * x for x in axis)); h = math.radians(angle) / 2
    return [x / n * math.sin(h) for x in axis] + [math.cos(h)]


def trs(t=(0, 0, 0), r=(0, 0, 0, 1), s=(1, 1, 1)):
    n = math.sqrt(sum(a * a for a in r)); x, y, z, w = [a / n for a in r]
    m = [[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)], [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)], [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]]
    return [[m[i][j] * s[j] for j in range(3)] + [t[i]] for i in range(3)] + [[0, 0, 0, 1]]


class Source:
    def __init__(s):
        s.bin = b''; s.j = dict(asset=dict(version='2.0'), scene=0, scenes=[dict(nodes=[0])], nodes=[], meshes=[], skins=[], animations=[], accessors=[], bufferViews=[],
                                materials=[dict(name=n, pbrMetallicRoughness=dict(baseColorFactor=c)) for n, c in (('red', [0.8, 0.1, 0.1, 1]), ('blue', [0.1, 0.2, 0.8, 1]))])

    def acc(s, rows, kind, letter=5126, scaled=False):
        flat = [x for r in rows for x in (r if isinstance(r, (list, tuple)) else [r])]
        if scaled:
            flat = [round(x * FULL[letter]) for x in flat]
        d = struct.pack('<%d%s' % (len(flat), LETTER[letter]), *flat); d += b'\0' * (-len(d) % 4)
        s.j['bufferViews'].append(dict(buffer=0, byteOffset=len(s.bin), byteLength=len(d))); s.bin += d
        a = dict(bufferView=len(s.j['bufferViews']) - 1, componentType=letter, count=len(rows), type=kind)
        if scaled:
            a['normalized'] = True
        if kind == 'VEC3':
            a['min'], a['max'] = [min(r[i] for r in rows) for i in range(3)], [max(r[i] for r in rows) for i in range(3)]
        s.j['accessors'].append(a); return len(s.j['accessors']) - 1

    def node(s, name, t=None, r=None, k=None, kids=(), **more):
        n = dict(name=name, **more)
        for key, v in (('translation', t), ('rotation', r), ('scale', k), ('children', list(kids))):
            if v:
                n[key] = list(v)
        s.j['nodes'].append(n); return len(s.j['nodes']) - 1

    def skin(s, joints, binds):
        s.j['skins'].append(dict(joints=joints, inverseBindMatrices=s.acc([[m[i][j] for j in range(4) for i in range(4)] for m in binds], 'MAT4'))); return len(s.j['skins']) - 1

    def mesh(s, name, pos, tris, share=None, letter=5121, weights=5126, mat=0, n=4):
        a = dict(POSITION=s.acc(pos, 'VEC3'))
        for set_ in range((n + 3) // 4 if share else 0):
            rows = [(v + [(0, 0.0)] * n)[set_ * 4:set_ * 4 + 4] for v in share]
            a['JOINTS_%d' % set_] = s.acc([[j for j, w in r] for r in rows], 'VEC4', letter)
            a['WEIGHTS_%d' % set_] = s.acc([[w for j, w in r] for r in rows], 'VEC4', weights, weights != 5126)
        s.j['meshes'].append(dict(name=name, primitives=[dict(attributes=a, material=mat, indices=s.acc([i for t in tris for i in t], 'SCALAR', 5123))])); return len(s.j['meshes']) - 1

    def clip(s, name, tracks):
        a = dict(name=name, channels=[], samplers=[])
        for node, path, times, values, how in tracks:
            a['channels'].append(dict(sampler=len(a['samplers']), target=dict(node=node, path=path)))
            a['samplers'].append(dict(input=s.acc(times, 'SCALAR'), output=s.acc(values, 'VEC4' if path == 'rotation' else 'VEC3'), interpolation=how))
        s.j['animations'].append(a)

    def bytes(s):
        j = {k: v for k, v in s.j.items() if v != []}; j['buffers'] = [dict(byteLength=len(s.bin))]
        t = json.dumps(j).encode(); t += b' ' * (-len(t) % 4)
        return struct.pack('<4sII', b'glTF', 2, 28 + len(t) + len(s.bin)) + struct.pack('<I4s', len(t), b'JSON') + t + struct.pack('<I4s', len(s.bin), b'BIN\0') + s.bin


class Glb:
    def __init__(s, path):
        with open(path, 'rb') as f:
            d = f.read()
        n = struct.unpack_from('<I', d, 12)[0]; s.j = json.loads(d[20:20 + n]); s.bin = d[28 + n:]; s.nodes = s.j['nodes']
        s.up = {c: i for i, n in enumerate(s.nodes) for c in n.get('children', [])}; s.names = [n.get('name') for n in s.nodes]
        s.clips = [a['name'] for a in s.j.get('animations', [])]

    def acc(s, i):
        a = s.j['accessors'][i]; v = s.j['bufferViews'][a['bufferView']]; k = WIDE[a['type']]
        x = struct.unpack_from('<%d%s' % (k * a['count'], LETTER[a['componentType']]), s.bin, v.get('byteOffset', 0) + a.get('byteOffset', 0))
        if a.get('normalized'):
            x = [max(-1, y / FULL[a['componentType']]) for y in x]
        return list(x) if k == 1 else [list(x[i:i + k]) for i in range(0, len(x), k)]

    def clip(s, name):
        return [(c['target']['node'], c['target']['path'], m.get('interpolation', 'LINEAR'), s.acc(m['input']), s.acc(m['output'])) for a in s.j['animations'] if a['name'] == name for c in a['channels'] for m in [a['samplers'][c['sampler']]]]

    def last(s, name):
        return max(c[3][-1] for c in s.clip(name))

    def pose(s, name=None, t=0):
        moved = {}
        for node, path, how, ts, vs in s.clip(name) if name else []:
            i = max([k for k, x in enumerate(ts) if x <= t + 1e-6] or [0]); e = min(i + 1, len(ts) - 1); h = ts[e] - ts[i]; x = min(1, max(0, (t - ts[i]) / h)) if h else 0
            if how == 'STEP':
                v = vs[i]
            elif how == 'CUBICSPLINE':
                v = [(2 * x ** 3 - 3 * x * x + 1) * a + (x ** 3 - 2 * x * x + x) * h * o + (3 * x * x - 2 * x ** 3) * b + (x ** 3 - x * x) * h * u for a, o, b, u in zip(vs[3 * i + 1], vs[3 * i + 2], vs[3 * e + 1], vs[3 * e])]
            else:
                a, b = vs[i], vs[e]; f, g = 1 - x, x
                if path == 'rotation':
                    d = sum(p * q for p, q in zip(a, b)); b = [-q for q in b] if d < 0 else b; q = math.acos(min(1, abs(d)))
                    if q > 1e-3:
                        f, g = math.sin((1 - x) * q) / math.sin(q), math.sin(x * q) / math.sin(q)
                v = [f * p + g * q for p, q in zip(a, b)]
            moved.setdefault(node, {})[path] = v
        world = {}

        def at(i):
            if i not in world:
                n = {**s.nodes[i], **moved.get(i, {})}
                own = [[n['matrix'][j * 4 + k] for j in range(4)] for k in range(4)] if 'matrix' in n else trs(n.get('translation', (0, 0, 0)), n.get('rotation', (0, 0, 0, 1)), n.get('scale', (1, 1, 1)))
                world[i] = mul(at(s.up[i]), own) if i in s.up else own
            return world[i]
        return [at(i) for i in range(len(s.nodes))]

    def points(s, name=None, t=0, only=None):
        world = s.pose(name, t); out = []
        for i, n in enumerate(s.nodes):
            if 'mesh' not in n or (only and n['name'] not in only):
                continue
            for p in s.j['meshes'][n['mesh']]['primitives']:
                a = p['attributes']; pos = s.acc(a['POSITION'])
                if 'skin' not in n:
                    out += [put(world[i], v) for v in pos]; continue
                k = s.j['skins'][n['skin']]; moves = [mul(world[j], [[m[c * 4 + r] for c in range(4)] for r in range(4)]) for j, m in zip(k['joints'], s.acc(k['inverseBindMatrices']))]
                shares = [[] for _ in pos]
                for q in range(2):
                    if 'JOINTS_%d' % q in a:
                        for v, js, ws in zip(shares, s.acc(a['JOINTS_%d' % q]), s.acc(a['WEIGHTS_%d' % q])):
                            v += [(j, w) for j, w in zip(js, ws) if w > 0]
                for v, share in zip(pos, shares):
                    whole = sum(w for j, w in share); to = [put(moves[j], v) for j, w in share]
                    out.append([sum(w * o[c] for (j, w), o in zip(share, to)) / whole for c in range(3)])
        return out

    def bones(s):
        return [s.names[j] for j in s.j['skins'][0]['joints']]


def size(ps):
    return math.dist([min(p[i] for p in ps) for i in range(3)], [max(p[i] for p in ps) for i in range(3)])


def apart(a, b):
    return max(max(min(math.dist(p, q) for q in y) for p in x) for x, y in ((a, b), (b, a)))


def tube(wide, low=0.0, high=1.8, around=9, rings=9):
    pos = [[wide * (1 + 0.3 * math.sin(a + i) + 0.05 * k) * math.cos(a), low + (high - low) * i / (rings - 1), wide * (1 + 0.2 * math.cos(2 * a + i)) * math.sin(a)] for i in range(rings) for k in range(around) for a in [2 * math.pi * k / around]]
    ring = lambda i, k: i * around + k % around
    tris = [t for i in range(rings - 1) for k in range(around) for t in ((ring(i, k), ring(i + 1, k), ring(i + 1, k + 1)), (ring(i, k), ring(i + 1, k + 1), ring(i, k + 1)))]
    last = (rings - 1) * around
    return pos, tris + [(0, k, k + 1) for k in range(1, around - 1)] + [(last, last + k + 1, last + k) for k in range(1, around - 1)]


def hero(k=0.01, lie=-90, letters=((5121, 5121), (5123, 5123)), names=('Armature', 'Hip.Bone', 'Helper', 'Mid Bone', 'Top', 'Arm.L'), rest=25, clips=True, bodies=True):
    """A root node that lies and is scaled, a node between two bones that is none, a rest that is not the bind pose, and a second skin with the bones in another order and matrices of its own."""
    s = Source(); u = 1 / k; turn = lambda a, d: quat(a, d)
    root, hips, helper, mid, top, arm = range(6)
    s.node(names[0], r=turn((1, 0, 0), lie), k=(k, k, k), kids=[1]); s.node(names[1], r=turn((0, 1, 0), rest), t=(0, 0, 0.1 * u), kids=[2, 5])
    s.node(names[2], t=(0, 0, 0.3 * u), r=turn((0, 1, 1), 30), k=(2, 2, 2), kids=[3]); s.node(names[3], t=(0, 0.05 * u, 0.1 * u), r=turn((1, 0, 0), -rest), kids=[4])
    s.node(names[4], t=(0, 0, 0.2 * u), r=turn((0, 0, 1), rest)); s.node(names[5], t=(0.1 * u, 0, 0.6 * u), r=turn((1, 1, 0), rest))
    lay = trs(r=turn((1, 0, 0), lie), s=(k, k, k)); places = {hips: (0, 0, 0.1), mid: (0, 0, 0.6), top: (0, 0, 1.2), arm: (0.1, 0, 0.9)}; turns = {hips: ((0, 0, 1), 10), mid: ((1, 0, 0), 20), top: ((0, 1, 0), -30), arm: ((1, 1, 1), 40)}
    bind = {j: mul(lay, trs([x * u for x in p], turn(*turns[j]), (1, 1, 1) if j in (hips, arm) else (2, 2, 2))) for j, p in places.items()}

    def share(p, order):
        y = max(0.0, min(1.0, p[1] / 1.8)); side = max(0.0, p[0]) * 0.8; w = {hips: max(0.0, 1 - 2 * y), mid: 1 - abs(2 * y - 1), top: max(0.0, 2 * y - 1), arm: side}
        whole = sum(w.values()); return [(order.index(j), x / whole) for j, x in w.items() if x > 0]
    if bodies:
        pos, tris = tube(0.25); order = [hips, mid, top, arm]
        body = s.mesh('Body', pos, tris, [share(p, order) for p in pos], *letters[0]); s.skin(order, [inv(bind[j]) for j in order])
        pos, tris = tube(0.34, 0.5, 1.1); order = [arm, top, mid, hips]; big = trs((0, 1, 0), turn((0, 1, 0), 90), (0.5, 0.5, 0.5))
        coat = s.mesh('Coat', [put(inv(big), p) for p in pos], tris, [share(p, order) for p in pos], *letters[1], mat=1); s.skin(order, [mul(inv(bind[j]), big) for j in order])
        s.j['scenes'][0]['nodes'] += [s.node('Body', mesh=body, skin=0), s.node('Coat', t=(3, 4, 5), mesh=coat, skin=1)]
    if clips:
        q = lambda *ds: [turn(a, d) for a, d in ds]; X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
        s.clip('Wave', [(hips, 'rotation', [0, 0.3, 1], q((Y, 25), (Z, 60), (Y, 25)), 'LINEAR'), (hips, 'translation', [0, 0.5, 1], [(0, 0, 0.1 * u), (0.1 * u, 0, 0.3 * u), (0, 0, 0.1 * u)], 'LINEAR'), (top, 'rotation', [0, 0.6, 1], q((Z, 25), (X, 80), (Z, 25)), 'LINEAR'), (arm, 'rotation', [0.2, 0.8], q((X, 10), (Y, 90)), 'LINEAR')])
        s.clip('Snap Up', [(mid, 'rotation', [0, 0.2, 0.5], q((X, 0), (Y, 50), (X, 70)), 'STEP'), (top, 'translation', [0, 0.3], [(0, 0, 0.2 * u), (0, 0, 0.3 * u)], 'STEP')])
        flat = lambda vs, m: [x for v in vs for x in (m, v, m)]
        s.clip('Curl', [(mid, 'rotation', [0, 0.7, 1.5], flat(q((X, 0), (X, 60), (Z, 30)), [0.4, 0, 0.3, 0]), 'CUBICSPLINE'), (hips, 'translation', [0, 1.5], flat([(0, 0, 0.1 * u), (0, 0.2 * u, 0.4 * u)], [0.3 * u, 0, 0]), 'CUBICSPLINE'), (helper, 'rotation', [0, 1.5], q(((0, 1, 1), 30), (Z, 50)), 'LINEAR')])
    return s


class Rigged(unittest.TestCase):
    def setUp(s):
        s.d = tempfile.mkdtemp(prefix='rigged'); s.addCleanup(shutil.rmtree, s.d)

    def file(s, source, name='hero.glb'):
        with open(s.d + '/' + name, 'wb') as f:
            f.write(source if isinstance(source, bytes) else source.bytes())
        return s.d + '/' + name

    def read(s, name):
        with open(s.d + '/' + name, 'rb') as f:
            return f.read()

    def run_(s, src, out='out.glb', *more, fail=False):
        with open(s.d + '/guy.pipe', 'w') as f:
            f.write(src)
        r = subprocess.run([BLEEDNER, 'eval', '--json', *more, '--out', out, 'guy.pipe'], cwd=s.d, capture_output=True, text=True, timeout=120)
        s.assertEqual(r.returncode, 1 if fail else 0, r.stdout + r.stderr); j = json.loads(r.stdout)
        if fail:
            return j['error']
        s.warn = j.get('warnings', []); return Glb(s.d + '/' + out)

    def same(s, source, got, only=None, mine=None, most=1e-3, steps=6):
        a = Glb(source) if isinstance(source, str) else source; whole = size(a.points()); worst = 0
        s.assertEqual(sorted(a.clips), sorted(c for c in got.clips if c in a.clips))
        for c in a.clips:
            s.assertAlmostEqual(a.last(c), got.last(c), 4)
            for i in range(steps):
                t = round(a.last(c) * 30 * i / (steps - 1)) / 30; far = apart(a.points(c, t, only), got.points(c, t, mine or only)) / whole
                s.assertLess(far, most, '%s at %.3f' % (c, t)); worst = max(worst, far)
        return worst

    def test_everything_at_once(s):
        src = s.file(hero()); got = s.run_(SHORT); s.same(src, got); s.assertEqual(s.warn, [])
        s.assertEqual(sorted(got.bones()), ['Arm.L', 'Hip.Bone', 'Mid Bone', 'Top']); s.assertEqual(got.clips, ['Wave', 'Snap Up', 'Curl'])
        up = lambda n: got.names[got.up[got.names.index(n)]]
        s.assertEqual([up(n) for n in ('Mid Bone', 'Top', 'Arm.L')], ['Hip.Bone', 'Mid Bone', 'Hip.Bone'])
        s.assertEqual(sorted(got.j['materials'][p['material']]['name'] for m in got.j['meshes'] for p in m['primitives']), ['blue', 'red'])

    def test_other_ways_to_store_it(s):
        for letters in (((5121, 5126), (5123, 5126)), ((5123, 5121), (5121, 5123))):
            src = s.file(hero(k=1, lie=0, letters=letters, rest=0)); s.same(src, s.run_(SHORT)); s.assertEqual(s.warn, [])
        j = hero(); n = j.j['nodes'][0]; m = trs(r=n.pop('rotation'), s=n.pop('scale')); n['matrix'] = [m[i][k] for k in range(4) for i in range(4)]
        s.same(s.file(j), s.run_(SHORT))


    def test_a_plain_load_stays_a_still(s):
        s.file(hero()); got = s.run_('a = load("hero.glb")\n')
        s.assertNotIn('skins', got.j); s.assertNotIn('animations', got.j); s.assertEqual(len(s.warn), 1); s.assertIn('several materials become one, that of Body', s.warn[0])
        got = s.run_('load("hero.glb", parts=true)\n', 'out.glb', '--scene'); s.assertNotIn('skins', got.j); s.assertEqual([n['name'] for n in got.nodes if 'mesh' in n], ['Body', 'Coat'])
        got = s.run_('clips(run="hero.glb")\nrig = skeleton("biped", 1.7)\np = pose(rig, arm_l=90*t)\na = box(0.1) | bind(p, "hand_l")\n')
        s.assertEqual(got.clips, ['run']); s.assertAlmostEqual(got.last('run'), 1, 4)

    def test_add_and_replace(s):
        src = s.file(hero()); a = Glb(src)
        got = s.run_('clips("hero.glb", nod=1, Curl=0.5)\nrig = skeleton("hero.glb")\np = motion(rig, "hero.glb", clip=clip) if clip != "nod" and clip != "Curl" else pose(rig, Top=40*t)\n'
                     'load("hero.glb", parts=true) | bind(p)\nBody = load("hero.glb", part="Body") | mat("steel") | bind(p)\nhat = box(0.2, at=(0,0,1.9)) | bind(p, "Top")\n')
        s.assertEqual(sorted(got.clips), ['Curl', 'Snap Up', 'Wave', 'nod']); s.assertAlmostEqual(got.last('Curl'), 0.5, 4); s.assertAlmostEqual(got.last('Wave'), 1, 4)
        mats = {got.j['meshes'][n['mesh']]['primitives'][0]['material'] for n in got.nodes if n['name'] in ('Body',) and 'mesh' in n}; s.assertNotEqual([got.j['materials'][m]['name'] for m in mats], ['red'])
        k = a.j['skins'][0]; top = k['joints'].index(4); m = a.acc(k['inverseBindMatrices'])[top]; undo = [[m[c * 4 + r] for c in range(4)] for r in range(4)]
        box = [[x, y, z] for x in (-0.1, 0.1) for y in (1.8, 2.0) for z in (-0.1, 0.1)]
        for c, t in (('Wave', 0.2), ('Wave', 0.6), ('Snap Up', 0.4)):
            move = mul(a.pose(c, t)[4], undo); s.assertLess(apart([put(move, p) for p in box], got.points(c, t, ('hat',))), 2e-3, c)
            s.assertLess(apart(a.points(c, t, ('Body',)), got.points(c, t, ('Body',))), 2e-3, c)

    def test_cut_and_bevelled_before_it_is_bound(s):
        src = s.file(hero()); a = Glb(src); head = SHORT[:SHORT.index('load(')]
        for change, most in ((' | bevel(all, 0.004)', 0.02), (' - box(0.4, 0.4, 0.4, at=(0.25, 0, 0.9))', 1e-3), (' | remesh(0.03)', 0.05)):
            got = s.run_(head + 'Body = load("hero.glb", part="Body")%s | bind(p)\n' % change); here, there = got.points('Wave', 0.6), a.points('Wave', 0.6, ('Body',))
            far = sorted(min(math.dist(p, x) for x in here) for p in there); s.assertLess(far[len(far) * 2 // 3], most, change)
            if change[1] == '|':
                s.assertLess(far[-1], most * 2, change)
            edges = {}
            for n in got.nodes:
                if 'mesh' in n:
                    q = got.j['meshes'][n['mesh']]['primitives'][0]; ids = [tuple(round(x, 4) for x in p) for p in here]; t = got.acc(q['indices'])
                    for i in range(0, len(t), 3):
                        for x, y in ((0, 1), (1, 2), (2, 0)):
                            x, y = ids[t[i + x]], ids[t[i + y]]; edges[x, y] = edges.get((x, y), 0) + 1
            s.assertLess(sum(1 for x, y in edges if x != y and (y, x) not in edges), len(edges) * 0.01, change)
        for change in ('move(1, 0, 0)', 'scale(3)'):
            s.assertIn('bind() it where load() puts it', s.run_(head + 'Body = load("hero.glb", part="Body") | %s | bind(p)\n' % change, fail=True))

    def test_what_is_left_out_is_said_once(s):
        j = hero(); clip = j.j['animations'][0]
        clip['channels'].append(dict(sampler=len(clip['samplers']), target=dict(node=4, path='scale'))); clip['samplers'].append(dict(input=j.acc([0, 1], 'SCALAR'), output=j.acc([(1, 1, 1), (1.5, 1, 1)], 'VEC3')))
        pos, tris = tube(0.1); n = j.mesh('Many', pos, tris, [[(i % 4, 0.2), ((i + 1) % 4, 0.2), ((i + 2) % 4, 0.2), ((i + 3) % 4, 0.2), (i % 2, 0.15), (2, 0.05)] for i in range(len(pos))], n=8)
        j.j['meshes'][n]['primitives'][0]['targets'] = [dict(POSITION=j.acc(pos, 'VEC3'))]; j.j['scenes'][0]['nodes'].append(j.node('Many', mesh=n, skin=0))
        src = s.file(j); got = s.run_(SHORT); s.assertEqual(len(s.warn), 1, s.warn); w = s.warn[0]
        for word in ('hero.glb', 'shape keys', "size of bone 'Top'", '4 bones'):
            s.assertIn(word, w)
        for c, t in (('Snap Up', 0.3), ('Curl', 1)):
            s.assertLess(apart(Glb(src).points(c, t, ('Body', 'Coat')), got.points(c, t, ('Body', 'Coat'))), 2e-3)

    def test_points_in_one_place_with_other_weights(s):
        j = hero(bodies=False); order = [1, 3, 4, 5]; u = 100
        flat = lambda y: [[-0.2, 0.9, -0.2], [0.2, 0.9, -0.2], [0.2, 0.9, 0.2], [-0.2, 0.9, 0.2], [-0.2, y, -0.2], [0.2, y, -0.2], [0.2, y, 0.2], [-0.2, y, 0.2]]
        cube = [(0, 1, 2), (0, 2, 3), (4, 6, 5), (4, 7, 6), (0, 5, 1), (0, 4, 5), (1, 6, 2), (1, 5, 6), (2, 7, 3), (2, 6, 7), (3, 4, 0), (3, 7, 4)]
        full = hero(); m = full.j['skins'][0]['inverseBindMatrices']; a = full.j['accessors'][m]; v = full.j['bufferViews'][a['bufferView']]; x = struct.unpack_from('<64f', full.bin, v['byteOffset'])
        j.j['skins'].append(dict(joints=order, inverseBindMatrices=j.acc([x[i:i + 16] for i in range(0, 64, 16)], 'MAT4')))
        lips = j.mesh('Lips', flat(0.5) + flat(1.3), [(a, c, b) for a, b, c in cube] + [(a + 8, b + 8, c + 8) for a, b, c in cube], [[(0, 1.0)]] * 8 + [[(2, 1.0)]] * 8)
        j.j['scenes'][0]['nodes'].append(j.node('Lips', mesh=lips, skin=0)); src = s.file(j); s.same(src, s.run_(SHORT))

    def test_still_things_in_the_file(s):
        j = hero(); pos, tris = tube(0.05, 0, 0.3); small = [[x * 100 for x in p] for p in pos]
        j.j['nodes'][4]['children'] = [j.node('Sword', t=(0, 0, 10), mesh=j.mesh('Sword', small, tris))]; j.j['scenes'][0]['nodes'].append(j.node('Stone', t=(2, 0, 0), mesh=j.mesh('Stone', pos, tris)))
        src = s.file(j); got = s.run_(SHORT, 'out.glb', '--scene'); s.same(src, got); s.assertEqual(len(s.warn), 1); s.assertIn("'Stone' hangs on no bone", s.warn[0])
        s.assertNotIn('skin', got.nodes[got.names.index('Stone')]); s.assertIn('skin', got.nodes[got.names.index('Sword')])

    def test_bones_that_answer_to_our_names(s):
        j = Source(); at = dict(Hips=(None, (0, 0.95, 0)), Spine=('Hips', (0, 0.1, 0)), Spine1=('Spine', (0, 0.12, 0)), Spine2=('Spine1', (0, 0.13, 0)), Neck=('Spine2', (0, 0.18, 0)), Head=('Neck', (0, 0.1, 0.02)), HeadTop_End=('Head', (0, 0.2, 0)))
        for side, k in (('Left', 1), ('Right', -1)):
            at.update({side + 'Shoulder': ('Spine2', (0.06 * k, 0.1, 0)), side + 'Arm': (side + 'Shoulder', (0.12 * k, 0, 0)), side + 'ForeArm': (side + 'Arm', (0.27 * k, 0, 0)), side + 'Hand': (side + 'ForeArm', (0.26 * k, 0, 0)),
                       side + 'UpLeg': ('Hips', (0.1 * k, -0.05, 0)), side + 'Leg': (side + 'UpLeg', (0, -0.42, 0)), side + 'Foot': (side + 'Leg', (0, -0.4, 0)), side + 'ToeBase': (side + 'Foot', (0, -0.06, 0.12))})
        number = {}; place = {}
        for n, (up, t) in at.items():
            number[n] = j.node('mixamorig:' + n, t=t); place[n] = [a + b for a, b in zip(place[up], t)] if up else list(t)
            if up:
                j.j['nodes'][number[up]].setdefault('children', []).append(number[n])
        order = list(at); pos, tris, share = [], [], []
        for i, n in enumerate(order):
            p, f = tube(0.05, -0.04, 0.04, 5, 2); tris += [[x + len(pos) for x in y] for y in f]; pos += [[a + b for a, b in zip(q, place[n])] for q in p]; share += [[(i, 1.0)]] * len(p)
        j.skin([number[n] for n in order], [trs([-x for x in place[n]]) for n in order]); j.j['scenes'][0]['nodes'].append(j.node('Guy', mesh=j.mesh('Guy', pos, tris, share), skin=0))
        j.clip('Lift', [(number['LeftArm'], 'rotation', [0, 1], [quat((0, 0, 1), 0), quat((0, 0, 1), -60)], 'LINEAR')]); src = s.file(j, 'mix.glb')
        s.file(hero())
        text = 'clips("mix.glb", "walk", nod=1, once=["nod"])\nrig = skeleton("mix.glb")\np = motion(rig, "mix.glb", clip=clip) if clip == "Lift" else cycle(rig, "walk") if clip == "walk" else pose(rig, arm_l=(0,60*t,0))\nload("mix.glb", parts=true) | bind(p)\n'
        got = s.run_(text); s.same(src, got); s.assertEqual(s.warn, []); s.assertIn('mixamorig:LeftArm', got.bones()); s.assertEqual(sorted(got.clips), ['Lift', 'nod', 'walk'])
        foot = [got.pose('walk', got.last('walk') * i / 8)[got.names.index('mixamorig:LeftFoot')] for i in range(8)]; ahead = [m[2][3] for m in foot]; s.assertGreater(max(ahead) - min(ahead), 0.3); s.assertLess(max(abs(m[0][3]) for m in foot), 0.3)
        hand = [got.pose('nod', t)[got.names.index('mixamorig:LeftHand')][1][3] for t in (0, 1)]; s.assertGreater(abs(hand[1] - hand[0]), 0.3)
        got = s.run_(text.replace('skeleton("mix.glb")', 'skeleton("mix.glb", names="unreal")')); s.assertIn('upperarm_l', got.bones())

    def test_many_bones(s):
        j = Source(); n = 150; pos, tris = tube(0.03, 0.001, 0.015, 5, 2); every, all_, share = [], [], []
        for i in range(n):
            j.node('b%d' % i, t=(0, 0.02, 0) if i else None, kids=[i + 1] if i + 1 < 60 else [])
        for i in range(60, n):
            j.j['nodes'][i % 60].setdefault('children', []).append(i); j.j['nodes'][i]['translation'] = [0.3 * (i // 60), 0, 0]
        where = lambda i: [0.0, 0.02 * i, 0.0] if i < 60 else [0.3 * (i // 60), 0.02 * (i % 60), 0.0]
        for i in range(n):
            p = [[a + b for a, b in zip(q, where(i))] for q in pos]; all_ += [[x + len(every) for x in t] for t in tris]; every += p; share += [[(i, 1.0)]] * len(p)
        j.skin(list(range(n)), [trs([-x for x in where(i)]) for i in range(n)]); j.j['scenes'][0]['nodes'].append(j.node('Worm', mesh=j.mesh('Worm', every, all_, share), skin=0))
        j.clip('Bend', [(5, 'rotation', [0, 1], [quat((0, 0, 1), 0), quat((0, 0, 1), 60)], 'LINEAR')]); src = s.file(j); got = s.run_(SHORT)
        s.assertEqual(len(s.warn), 1, s.warn); s.assertIn('at most 120 bones', s.warn[0]); s.assertLessEqual(len(got.bones()), 120); s.assertLess(apart(Glb(src).points('Bend', 1), got.points('Bend', 1)), 2e-3)

    def test_bones_side_by_side(s):
        j = Source(); pos, tris = tube(0.03, 0.001, 0.015, 5, 2); n = 130; every, all_, share = [], [], []
        for i in range(n):
            p = [[a[0] + 0.1 * (i % 13), a[1] + 0.1 * (i // 13), a[2]] for a in pos]; j.node('c%d' % i, t=(0.1 * (i % 13), 0.1 * (i // 13), 0)); all_ += [[x + len(every) for x in t] for t in tris]; every += p; share += [[(i, 1.0)]] * len(p)
        j.skin(list(range(n)), [trs((-0.1 * (i % 13), -0.1 * (i // 13), 0)) for i in range(n)]); j.j['scenes'][0]['nodes'] = list(range(n)) + [j.node('Net', mesh=j.mesh('Net', every, all_, share), skin=0)]
        src = s.file(j); got = s.run_('rig = skeleton("hero.glb")\nload("hero.glb", parts=true) | bind(rig)\n'); s.assertIn('10 small ones go with those next to them', s.warn[0]); s.assertLess(apart(Glb(src).points(), got.points()), 1e-4)

    def test_a_gltf_with_its_numbers_in_another_file(s):
        j = hero(); s.file(j); s.run_(SHORT); one = s.read('out.glb'); text = {k: v for k, v in j.j.items() if v != []}; text['buffers'] = [dict(byteLength=len(j.bin), uri='numbers.bin')]
        s.file(j.bin, 'numbers.bin'); s.file(json.dumps(text).encode(), 'hero.gltf'); s.run_(SHORT.replace('.glb', '.gltf')); s.assertEqual(s.read('out.glb'), one)

    def test_wrong_files(s):
        def spoilt(how):
            j = hero(); how(j); s.file(j); return s.run_(SHORT, fail=True)
        acc = lambda j, i, f: struct.unpack_from(f, j.bin, j.j['bufferViews'][j.j['accessors'][i]['bufferView']]['byteOffset'])

        def write(j, i, at, f, *v):
            b = bytearray(j.bin); struct.pack_into(f, b, j.j['bufferViews'][j.j['accessors'][i]['bufferView']]['byteOffset'] + at, *v); j.bin = bytes(b)
        part = lambda j, k=0: j.j['meshes'][k]['primitives'][0]['attributes']; nan = float('nan')
        for name, how in dict(
                circle=lambda j: j.j['nodes'][4].update(children=[1]), itself=lambda j: j.j['nodes'][4].update(children=[4]), two_above=lambda j: j.j['nodes'][0].update(children=[1, 4]),
                no_child=lambda j: j.j['nodes'][4].update(children=[99]), no_joint=lambda j: j.j['skins'][0]['joints'].__setitem__(1, 99), no_joints=lambda j: j.j['skins'][0].update(joints=[]),
                no_skin=lambda j: j.j['nodes'][6].update(skin=9), bone_number=lambda j: write(j, part(j)['JOINTS_0'], 4, '<B', 77), wide_bone_number=lambda j: write(j, part(j, 1)['JOINTS_0'], 8, '<H', 65535),
                few_weights=lambda j: j.j['accessors'][part(j)['WEIGHTS_0']].update(count=5), weight_nan=lambda j: part(j).update(WEIGHTS_0=j.acc([[nan, 0, 0, 0]] * 81, 'VEC4')), no_weight_accessor=lambda j: part(j).update(WEIGHTS_0=999),
                bind_nan=lambda j: write(j, j.j['skins'][0]['inverseBindMatrices'], 0, '<f', nan), bind_flat=lambda j: write(j, j.j['skins'][0]['inverseBindMatrices'], 0, '<16f', *[0.0] * 16), few_binds=lambda j: j.j['accessors'][j.j['skins'][0]['inverseBindMatrices']].update(count=2),
                turn_nan=lambda j: write(j, j.j['animations'][0]['samplers'][0]['output'], 0, '<f', nan), time_nan=lambda j: write(j, j.j['animations'][0]['samplers'][0]['input'], 4, '<f', nan), time_back=lambda j: write(j, j.j['animations'][0]['samplers'][0]['input'], 4, '<f', 5.0),
                no_node=lambda j: j.j['animations'][0]['channels'][0]['target'].update(node=99), no_sampler=lambda j: j.j['animations'][0]['channels'][0].update(sampler=99), few_values=lambda j: j.j['accessors'][j.j['animations'][0]['samplers'][0]['output']].update(count=1)).items():
            with s.subTest(name):
                e = spoilt(how); s.assertIn('skeleton: hero.glb: ', e)
        s.file(hero()); e = s.run_(SHORT + 'a = = 1\n', fail=True); s.assertTrue(e.startswith('line 5') and '\n' not in e, e)
        for line, word in (('skeleton("hero.glb", 2)', 'leave size= out'), ('motion(skeleton("hero.glb"), "hero.glb", clip="Run")', 'only Wave Snap Up Curl'), ('bind(box(1), skeleton("hero.glb"), "Nope")', "no bone 'Nope'")):
            s.assertIn(word, s.run_('a = %s\n' % line, fail=True))
        j = Source(); pos, tris = tube(0.2); j.node('a', mesh=j.mesh('a', pos, tris)); s.file(j); s.assertIn('no skeleton', s.run_('rig = skeleton("hero.glb")\n', fail=True))

    def test_spoilt_bytes(s):
        whole = hero().bytes(); start = 20 + struct.unpack_from('<I', whole, 12)[0]; dice = random.Random(5)
        for i in range(40):
            b = bytearray(whole)
            for _ in range(dice.choice((1, 4, 40))):
                k = dice.randrange(20, len(b)) if i % 2 else dice.randrange(start + 8, len(b)); b[k] = dice.randrange(256)
            s.file(bytes(b))
            with open(s.d + '/guy.pipe', 'w') as f:
                f.write(SHORT)
            r = subprocess.run([BLEEDNER, 'eval', '--out', 'out.glb', 'guy.pipe'], cwd=s.d, capture_output=True, text=True, errors='replace', timeout=60)
            s.assertIn(r.returncode, (0, 1), r.stderr[-800:]); s.assertNotIn('trap', r.stderr + r.stdout)

    @unittest.skipUnless(LUA, 'needs lua')
    def test_roblox(s):
        src = s.file(hero()); plain = s.run_(SHORT, 'plain.glb'); s.same(src, plain); s.run_(SHORT, 'guy.glb', '--roblox')
        sys.path.insert(0, os.path.join(HERE, '..', 'roblox')); import test_rig
        k = test_rig.Rig('test_file'); k.d = s.d; a, b = test_rig.Glb(s.d + '/plain.glb'), test_rig.Glb(s.d + '/guy.glb'); s.assertIn('Mid Bone', b.named); said = s.warn
        for g in (a, b):
            for n in g.nodes + g.j.get('animations', []):
                n['name'] = n['name'].replace(' ', '_')
            g.named = {n['name']: i for i, n in enumerate(g.nodes)}
        k.listing(b); s.assertEqual(said, [])
        for shape in ('one', 'each'):
            k.compare(a, b, k.studio('guy.luau', k.times(a), SHAPE=shape, BONETURN='1', TURN='37'), 1 / test_rig.STUD, 'loaded ' + shape)


if __name__ == '__main__':
    unittest.main(verbosity=1)
