#!/usr/bin/env python3
"""eval --roblox and --r15 for characters. Run with BLEEDNER=binary, and LUA=lua or luajit if none is in the PATH.
The clips go through the script for Studio into KeyframeSequences, which rigged.lua plays by rules of its own; the joints and the
skin must then be where the plain .glb of the same script has them, which another part of Bleedner writes. Names as arguments run only those tests."""
import json, math, os, shutil, struct, subprocess, sys, tempfile, unittest
BLEEDNER = os.environ.get('BLEEDNER', 'bleedner')
os.environ.setdefault('BLEEDNER_CACHE', 'off')
HERE = os.path.dirname(os.path.abspath(__file__))
LUA = os.environ.get('LUA') or shutil.which('luajit') or shutil.which('lua')
STUD = 0.28
WORST = {}

BIPED = '''clips("idle", "walk", "attack", lie_down=1, once=["lie_down"])
rig = skeleton("biped", 1.4, names="humanoid", root=true, add=[("tail",(0,0.1,0.7),(0,0.5,0.6),"hips"), ("grip",(-0.44,-0.02,0.76),(-0.44,-0.2,0.76),"hand_r","socket")])
p = cycle(rig, clip) if clip!="lie_down" else pose(rig, hips=(90*ease(t),0,30*ease(t)), move=(0,0.1*t,-0.5*ease(t)), thigh_l=40*t, arm_r=(0,70*t,20*t))
p = jiggle(p, ["tail"], stiffness=3, damping=0.4)
def both(m) = m | mirror(x)
_b = join(both(tube([(0.07,0,0.73),(0.073,0,0.4),(0.076,0.008,0.06)],[0.08,0.06,0.05])), tube([(0,0,0.68),(0,0,1.16)],[0.14,0.13]),
  both(tube([(0.06,0,1.12),(0.147,0,1.14),(0.315,0.005,0.946),(0.438,-0.014,0.782)],[0.06,0.055,0.05,0.045])), sphere(0.13, at=(0,0,1.3)), tube([(0,0.05,0.7),(0,0.5,0.6)],[0.07,0.03])) | remesh(0.03)
body = _b | bind(p) | mat("wood")
head = sphere(0.14, at=(0,0,1.3)) | bind(p, "head") | mat("plastic", color=(0.8,0.2,0.1))
stone = box(1,1,0.1, at=(0,0,-0.05)) | mat("stone")
'''
QUAD = '''units("stud")
clips("walk")
rig = skeleton("quadruped", 3)
p = cycle(rig, clip)
_leg = [tube([(x,y,2.9),(x,y,1.5),(x,y,0.1)],[0.4,0.3,0.25]) for x in (-0.5,0.5) for y in (-1.3,1.3)]
body = join(tube([(0,-1.8,3),(0,1.8,3)],[0.8,0.8]), _leg) | remesh(0.2) | bind(p) | mat("plastic")
'''


# ---------------------------------------------------------------- small matrices: (rotation by rows, place)
def mul(a, b):
    R, p = a; S, q = b
    return [[sum(R[i][k] * S[k][j] for k in range(3)) for j in range(3)] for i in range(3)], [sum(R[i][k] * q[k] for k in range(3)) + p[i] for i in range(3)]


def inv(a):
    R, p = a; T = [[R[j][i] for j in range(3)] for i in range(3)]
    return T, [-sum(T[i][k] * p[k] for k in range(3)) for i in range(3)]


def put(a, v):
    return [sum(a[0][i][k] * v[k] for k in range(3)) + a[1][i] for i in range(3)]


def quat(q):
    x, y, z, w = q
    return [[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)], [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)], [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]]


def dist(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def sub(a, b):
    return [x - y for x, y in zip(a, b)]


def unit(a):
    l = math.sqrt(sum(x * x for x in a)); return [x / l for x in a]


class Glb:
    def __init__(s, path):
        with open(path, 'rb') as f:
            d = f.read()
        n = struct.unpack_from('<I', d, 12)[0]; s.j = json.loads(d[20:20 + n]); s.bin = d[28 + n:]; s.nodes = s.j['nodes']
        s.up = {c: i for i, n in enumerate(s.nodes) for c in n.get('children', [])}
        s.named = {n['name']: i for i, n in enumerate(s.nodes)}

    def acc(s, i):
        a = s.j['accessors'][i]; v = s.j['bufferViews'][a['bufferView']]
        k = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}[a['type']]; c = {5121: 'B', 5123: 'H', 5125: 'I', 5126: 'f'}[a['componentType']]
        x = struct.unpack_from('<%d%s' % (k * a['count'], c), s.bin, v.get('byteOffset', 0))
        return list(x) if k == 1 else [x[i:i + k] for i in range(0, len(x), k)]

    def clip(s, name):
        """node -> path -> (times, values)"""
        a = next(a for a in s.j['animations'] if a['name'] == name); out = {}
        for c in a['channels']:
            m = a['samplers'][c['sampler']]
            out.setdefault(c['target']['node'], {})[c['target']['path']] = s.acc(m['input']), s.acc(m['output'])
        return out

    def world(s, i, clip=None, t=0, known=None):
        known = {} if known is None else known
        if i not in known:
            n = s.nodes[i]; q, p, k = n.get('rotation', [0, 0, 0, 1]), n.get('translation', [0, 0, 0]), n.get('scale', [1, 1, 1])[0]
            for path, (ts, vs) in (clip or {}).get(i, {}).items():
                j = max([j for j, x in enumerate(ts) if x <= t + 1e-9] or [0]); v = vs[j]
                if j + 1 < len(ts) and t > ts[j]:
                    x = (t - ts[j]) / (ts[j + 1] - ts[j]); w = vs[j + 1]
                    if path == 'rotation' and sum(a * b for a, b in zip(v, w)) < 0:
                        w = [-a for a in w]
                    v = [a + (b - a) * x for a, b in zip(v, w)]
                if path == 'rotation':
                    q = v
                else:
                    p = v
            own = quat(unit(q)), list(p)
            if k != 1:
                assert i not in s.up
                known[i] = own  # the node that only makes metres: the test wants the script's own numbers
            else:
                known[i] = mul(s.world(s.up[i], clip, t, known), own) if i in s.up else own
        return known[i]

    def meshes(s):
        """name -> dict(pos, joints by name, weights, tris, uv)"""
        out = {}
        for i, n in enumerate(s.nodes):
            if 'mesh' in n:
                p, = s.j['meshes'][n['mesh']]['primitives']; a = p['attributes']; m = dict(at=s.world(i)[1], pos=s.acc(a['POSITION']), tris=s.j['accessors'][p['indices']]['count'] // 3, uv='TEXCOORD_0' in a, tex='baseColorTexture' in s.j['materials'][p['material']]['pbrMetallicRoughness'])
                if 'skin' in n:
                    js = s.j['skins'][n['skin']]['joints']
                    m['share'] = [[(s.nodes[js[j]]['name'], w) for j, w in zip(q, v) if w > 0] for q, v in zip(s.acc(a['JOINTS_0']), s.acc(a['WEIGHTS_0']))]
                out[n['name']] = m
        return out


def frame(f):
    p, x, y, z = f[:3], f[3:6], f[6:9], f[9:12]
    return [[x[i], y[i], z[i]] for i in range(3)], list(p)


def skin(share, p, moves):
    o = [0, 0, 0]
    for name, w in share:
        q = put(moves[name], p); o = [a + b * w for a, b in zip(o, q)]
    return o


@unittest.skipUnless(LUA, 'needs lua')
class Rig(unittest.TestCase):
    def setUp(s):
        s.d = tempfile.mkdtemp(prefix='rig'); s.addCleanup(shutil.rmtree, s.d)

    def run_(s, src, out, *more, fail=False, name='guy.pipe'):
        with open(s.d + '/' + name, 'w') as f:
            f.write(src)
        r = subprocess.run([BLEEDNER, 'eval', '--json', *more, '--out', out, name], cwd=s.d, capture_output=True, text=True, timeout=120)
        s.assertEqual(r.returncode != 0, fail, r.stdout + r.stderr); j = json.loads(r.stdout)
        if fail:
            return j['error']
        s.warn, s.log = [w for w in j.get('warnings', []) if w.startswith('roblox:')], [w for w in j.get('log', []) if w.startswith('roblox:')]
        return s.d + '/' + out

    def both(s, src, *more):
        plain = Glb(s.run_(src, 'plain.glb')); mine = Glb(s.run_(src, 'guy.glb', '--roblox', *more))
        return plain, mine

    def listing(s, g, k=1):
        ms = g.meshes(); used = {n for m in ms.values() for v in m['share'] for n, w in v}
        with open(s.d + '/list', 'w') as f:
            for name, m in ms.items():
                lo, hi = [min(p[i] for p in m['pos']) for i in range(3)], [max(p[i] for p in m['pos']) for i in range(3)]
                print('MESH', name, *[b - a for a, b in zip(lo, hi)], *[(a + b) / 2 for a, b in zip(lo, hi)], int(m['tex']), file=f)
            js = g.j['skins'][0]['joints']
            for i in js:
                print('BONE', g.nodes[i]['name'], g.nodes[g.up[i]]['name'] if g.up[i] in js else '-', *g.world(i)[1], int(g.nodes[i]['name'] in used), file=f)

    def studio(s, lua, times, **env):
        with open(s.d + '/times', 'w') as f:
            f.writelines('%s %.6f\n' % t for t in times)
        r = subprocess.run([LUA, HERE + '/rigged.lua', s.d + '/' + lua, s.d + '/list', s.d + '/times'], capture_output=True, text=True, timeout=120, env={**os.environ, **env})
        s.assertEqual(r.returncode, 0, r.stdout[-1500:] + r.stderr)
        rows = [l.split() for l in r.stdout.splitlines()]; s.assertEqual(rows[-1][0], 'DONE', r.stdout[-1000:])
        s.out = r.stdout; s.rows = rows
        at = {}
        for w in rows:
            if w[0] == 'AT':
                at.setdefault((w[1], float(w[2])), {}).setdefault(w[3], frame([float(x) for x in w[4:16]]) + (frame([float(x) for x in w[16:28]]) if len(w) > 16 else ()))
        return at

    def times(s, plain):
        out = []
        for a in plain.j['animations']:
            end = max(plain.acc(m['input'])[-1] for m in a['samplers'])
            out += [(a['name'], round(end * i / 7 + (0.011 if 0 < i < 7 else 0), 6)) for i in range(8)]
        return out

    def compare(s, plain, mine, at, k, what, most=0.02):
        """The joints, and points of the skin, in studs."""
        ms = mine.meshes(); worst = worst_skin = 0.0; n = 0
        for (clip, t), bones in at.items():
            c = plain.clip(clip); known, rest = {}, {}; here, there = {}, {}
            for name, (R, p, R0, p0) in bones.items():
                here[name] = mul((R, p), inv((R0, p0)))
                i = plain.named.get(name)
                if i is None:
                    s.assertIn(name, ('root', 'Root')); continue
                W = plain.world(i, c, t, known); W0 = plain.world(i, None, 0, rest)
                worst = max(worst, dist(p, [x * k for x in W[1]])); n += 1
                there[name] = mul((W[0], [x * k for x in W[1]]), inv((W0[0], [x * k for x in W0[1]])))
            for m in ms.values():
                for i in range(0, len(m['pos']), max(1, len(m['pos']) // 60)):
                    worst_skin = max(worst_skin, dist(skin(m['share'][i], m['pos'][i], here), skin(m['share'][i], m['pos'][i], there)))
        WORST[what] = (worst, worst_skin); s.assertGreater(n, 50)
        s.assertLess(worst, most, what); s.assertLess(worst_skin, most, what)

    def test_biped_in_every_shape(s):
        plain, mine = s.both(BIPED); k = 1 / STUD; s.listing(mine); times = s.times(plain)
        s.assertFalse(mine.j.get('animations')); s.assertTrue(any('left out' in w and 'stone' in w for w in s.warn), s.warn)
        for shape in ('one', 'flat', 'root', 'each'):
            for more in ({}, dict(BONETURN='1', TURN='180'), dict(KEEP='1', TURN='37', HUMANOID='1'), dict(SCALE='3.5', BONETURN='1', RUNS='2')):
                at = s.studio('guy.luau', times, SHAPE=shape, **more)
                s.compare(plain, mine, at, k, '%s %s' % (shape, more))
                for w in s.rows:
                    if w[0] == 'MESH':
                        s.assertEqual(w[2:5], ['false', 'false', '1'], w)
                s.assertNotIn('WARN', s.out)
                s.assertIn('Grip' if any('Grip' in b for b in next(iter(at.values()))) else 'grip', next(iter(at.values())))

    def test_root_part_stands_and_faces(s):
        _, mine = s.both(BIPED); s.listing(mine); ms = mine.meshes()
        low = min(p[1] for m in ms.values() for p in m['pos']); high = max(p[1] for m in ms.values() for p in m['pos'])
        for human in ('0', '1'):
            s.studio('guy.luau', [('idle', 0)], HUMANOID=human, TURN='90')
            r = next(w for w in s.rows if w[0] == 'ROOT'); v = [float(x) for x in r[1:16]]; R, p = frame(v)
            hip = float(r[17]); lift = max(0, hip)
            s.assertAlmostEqual(p[1] - v[13] / 2 - lift, low, 3); s.assertAlmostEqual(p[1] + v[13] / 2, high, 3)
            s.assertLess(dist([-R[i][2] for i in range(3)], [0, 0, 1]), 1e-4)  # LookVector is where the figure looks: +z in the file
            s.assertEqual((r[16], hip > 0), ('false' if human == '1' else 'true', human == '1'))

    def test_clips(s):
        plain, mine = s.both(BIPED); s.listing(mine); s.studio('guy.luau', [('idle', 0)], RUNS='2')
        got = {w[1]: w[2:] for w in s.rows if w[0] == 'CLIP'}
        s.assertEqual(sorted(got), ['attack', 'idle', 'lie_down', 'walk'])
        want = dict(idle=('true', 'Idle', 'false'), walk=('true', 'Movement', 'false'), attack=('false', 'Action', 'false'), lie_down=('false', 'Action', 'true'))
        for n, (loop, prio, stay) in want.items():
            s.assertEqual((got[n][0], got[n][1], got[n][5]), (loop, 'AnimationPriority.' + prio, stay), n)
            end = max(plain.acc(m['input'])[-1] for a in plain.j['animations'] if a['name'] == n for m in a['samplers'])
            s.assertAlmostEqual(float(got[n][2]), end + (1 if stay == 'true' else 0), 3)
        s.assertGreater(float(got['walk'][4]), 1)
        plays = [w[1:] for w in s.rows if w[0] in ('PLAY', 'STOP')]
        s.assertEqual([w[0] for w in plays], ['idle', 'idle', 'walk', 'walk', 'idle', 'attack', 'attack'][:len(plays)], plays)
        s.assertEqual(s.out.count('SAID\tattack\t[]') + s.out.count('SAID\tidle\t[]'), 2, s.out[-400:])

    def test_file(s):
        plain, mine = s.both(BIPED); ms, ps = mine.meshes(), plain.meshes(); s.assertEqual(sorted(ms), ['body', 'head_part'])
        root = mine.j['skins'][0]['joints'][0]; s.assertEqual(mine.world(root)[1], [0, 0, 0])
        for m in ms.values():
            s.assertEqual(m['at'], [0, 0, 0])
            s.assertFalse(any(n == mine.nodes[root]['name'] for v in m['share'] for n, w in v))
            s.assertTrue(all(abs(sum(w for n, w in v) - 1) < 1e-5 and len(v) < 5 for v in m['share']))
        s.assertTrue(ms['body']['tex'] and ms['body']['uv']); s.assertFalse(ms['head_part']['tex'])
        # The same weights at the same places as in the plain file.
        for a, b in (('body', 'body'), ('head_part', 'head')):
            at = {}
            for p, v in zip(ps[b]['pos'], ps[b]['share']):
                at.setdefault(tuple(round((x + o) / STUD, 2) for x, o in zip(p, ps[b]['at'])), []).append(v)
            hit = 0
            for p, v in zip(ms[a]['pos'], ms[a]['share']):
                near = at.get(tuple(round(x, 2) for x in p))
                if near:
                    hit += 1; s.assertTrue(any(dict(v).keys() == dict(u).keys() and all(abs(dict(v)[n] - dict(u)[n]) < 1e-5 for n in dict(v)) for u in near))
            s.assertGreater(hit, len(ms[a]['pos']) * 0.8)
        for i, m in zip(mine.j['skins'][0]['joints'], mine.acc(mine.j['skins'][0]['inverseBindMatrices'])):
            s.assertLess(dist(mine.world(i)[1], [-x for x in m[12:15]]), 1e-5)

    def test_quadruped(s):
        plain, mine = s.both(QUAD); s.listing(mine); at = s.studio('guy.luau', s.times(plain), SHAPE='one')
        s.compare(plain, mine, at, 1, 'quadruped')

    def test_split_and_decimate(s):
        src = BIPED.replace('remesh(0.03)', 'remesh(0.008)'); plain, mine = s.both(src, '--texture', '64'); ms = mine.meshes()
        s.assertIn('body_1', ms); s.assertTrue(all(m['tris'] <= 20000 for m in ms.values())); s.listing(mine)
        s.compare(plain, mine, s.studio('guy.luau', [('walk', 0.3), ('attack', 0.5)]), 1 / STUD, 'split')
        # Corners on both sides of the split have the same bones, so that no gap opens.
        a = {p: sorted(v) for p, v in zip(ms['body_1']['pos'], ms['body_1']['share'])}
        both = [(a[p], sorted(v)) for p, v in zip(ms['body_2']['pos'], ms['body_2']['share']) if p in a]
        s.assertGreater(len(both), 10); s.assertTrue(all(x == y for x, y in both))
        few = Glb(s.run_(src, 'few.glb', '--roblox-decimate', '--texture', '64')).meshes(); s.assertLessEqual(few['body']['tris'], 20000)
        s.assertEqual(len(few['body']['share']), len(few['body']['pos']))

    def test_without(s):
        g = Glb(s.run_(BIPED, 'guy.glb', '--roblox', '--no-rig')); s.assertNotIn('skins', g.j); s.assertTrue(any('motion are left out' in w for w in s.warn))
        still = BIPED.split('\n', 1)[1].replace('cycle(rig, clip) if clip!="lie_down" else pose(rig, hips=(90*ease(t),0,30*ease(t)), move=(0,0.1*t,-0.5*ease(t)), thigh_l=40*t, arm_r=(0,70*t,20*t))', 'pose(rig, arm_l=20)').replace('p = jiggle', 'q = jiggle')
        g = Glb(s.run_(still, 'guy.glb', '--roblox')); s.assertNotIn('skins', g.j); s.assertTrue(any('no clips' in w for w in s.warn), s.warn)

    def test_a_stiff_part_has_no_point_twice(s):
        g = Glb(s.run_('units("stud")\nclips(nod=1)\nrig = skeleton([("low",(0,0,0),(0,0,2),0),("top",(0,0,2),(0,0,4),"low")])\np = pose(rig, top=(40*t,0,0))\n'
                       'horn = cyl(0.5, 1, 48) | smooth(40) | move(0,0,3) | bind(p, "top") | mat("clay", color=(0.5,0.3,0.2))\n', 'o.glb', '--roblox'))
        points = [(*at, *(round(x, 4) for x in n)) for m in g.j['meshes'] for q in m['primitives'] for at, n in zip(*(g.acc(q['attributes'][k]) for k in ('POSITION', 'NORMAL')))]
        s.assertGreater(len(points), 90); s.assertEqual(len(points), len(set(points)))

    def test_two_files_are_the_same(s):
        s.run_(BIPED, 'a.glb', '--roblox', '--out', 'b.glb'); read = lambda n: open(s.d + '/' + n, 'rb').read()
        s.assertEqual(read('a.glb'), read('b.glb'))
        s.assertEqual(read('a.luau').count(b'\nK '), 4); s.assertEqual(read('b.luau').count(b'\nK '), 4)

    def test_warnings(s):
        s.both(BIPED.replace('cycle(rig, clip) if', 'cycle(rig, clip, travel=true) if')); s.assertTrue(any('walk walks' in w for w in s.warn), s.warn)
        two = BIPED + 'q = pose(skeleton("bird", 1), head=20*t)\nbird = sphere(0.1, at=(0,0,0.5)) | bind(q)\n'
        s.both(two); s.assertTrue(any('another skeleton' in w and 'bird' in w for w in s.warn), s.warn)
        s.assertIn('.luau', s.run_(BIPED, 'guy.glb', '--r15', fail=True)); s.assertIn('part that moves', s.run_(BIPED.split('p = jiggle')[0] + 'a = box(1)', 'x.luau', '--r15', fail=True))

    # ------------------------------------------------------------ R15
    LIMBS = [('LeftUpperArm', 'LeftLowerArm', 'arm_l', 'forearm_l'), ('LeftLowerArm', 'LeftHand', 'forearm_l', 'hand_l'), ('RightUpperArm', 'RightLowerArm', 'arm_r', 'forearm_r'), ('RightLowerArm', 'RightHand', 'forearm_r', 'hand_r'),
             ('LeftUpperLeg', 'LeftLowerLeg', 'thigh_l', 'shin_l'), ('LeftLowerLeg', 'LeftFoot', 'shin_l', 'foot_l'), ('RightUpperLeg', 'RightLowerLeg', 'thigh_r', 'shin_r'), ('RightLowerLeg', 'RightFoot', 'shin_r', 'foot_r')]

    def rig15(s, g=None):
        """An R15 whose limbs hang straight down: as long as those of `g`, or as in Roblox's blocky reference character."""
        # parent, and the joint seen from the parent's; the root joint is 1 stud under the middle of HumanoidRootPart
        at = dict(LowerTorso=('HumanoidRootPart', 0, -1, 0), UpperTorso=('LowerTorso', 0, 0.34, 0), Head=('UpperTorso', 0, 1.611, 0), LeftUpperArm=('UpperTorso', -1, 1.611, 0), LeftLowerArm=('LeftUpperArm', 0, -0.92, 0), LeftHand=('LeftLowerArm', 0, -0.762, 0),
                  RightUpperArm=('UpperTorso', 1, 1.611, 0), RightLowerArm=('RightUpperArm', 0, -0.92, 0), RightHand=('RightLowerArm', 0, -0.762, 0), LeftUpperLeg=('LowerTorso', -0.481, 0.035, 0), LeftLowerLeg=('LeftUpperLeg', 0, -0.845, 0), LeftFoot=('LeftLowerLeg', 0, -0.953, 0),
                  RightUpperLeg=('LowerTorso', 0.481, 0.035, 0), RightLowerLeg=('RightUpperLeg', 0, -0.845, 0), RightFoot=('RightLowerLeg', 0, -0.953, 0))
        if g:
            for a, b, x, y in s.LIMBS:
                at[b] = (a, 0, -dist(g.world(g.named[x])[1], g.world(g.named[y])[1]) / STUD, 0)
        with open(s.d + '/list', 'w') as f:
            for n, v in at.items():
                print('PART', n, *v, file=f)

    def test_r15(s):
        src = BIPED.replace('"attack", ', '"attack", "wave", "jump", "turn", ').replace(', names="humanoid", root=true', ', root=true'); plain = Glb(s.run_(src, 'plain.glb')); s.run_(src, 'moves.luau', '--r15')
        times = s.times(plain); flip = lambda v: [-v[0], v[1], -v[2]]
        for joint in ('Motor6D', 'AnimationConstraint'):
            s.rig15(plain); at = s.studio('moves.luau', times, R15=joint, TURN='50', RUNS='2', JOINED='1'); worst = turn = 0
            for (clip, t), parts in at.items():
                c = plain.clip(clip); known = {}; W = lambda n: plain.world(plain.named[n], c, t, known)
                for a, b, x, y in s.LIMBS:
                    worst = max(worst, dist(sub(parts[b][1], parts[a][1]), [v / STUD for v in flip(sub(W(y)[1], W(x)[1]))]))
                for part, bone in (('LowerTorso', 'hips'), ('UpperTorso', 'chest'), ('Head', 'head'), ('LeftFoot', 'foot_l'), ('RightFoot', 'foot_r')):
                    R, Q = parts[part][0], W(bone)[0]
                    for axis in ([1, 0, 0], [0, 1, 0], [0, 0, 1]):
                        turn = max(turn, dist(put((R, [0] * 3), flip(axis)), flip(put((Q, [0] * 3), axis))))
            WORST['r15 limbs ' + joint] = (worst, turn); s.assertLess(worst, 0.02); s.assertLess(turn, 0.01)
        s.assertEqual([w[1] for w in s.rows if w[0] == 'PLAY'], ['attack', 'idle'])
        s.assertEqual(s.out.count('CLIP'), 7)

    def test_r15_feet_stay_on_the_ground(s):
        """On Roblox's own proportions the lower ankle is as high over its rest as ours, in scale."""
        src = BIPED.replace(', names="humanoid", root=true', ''); plain = Glb(s.run_(src, 'plain.glb')); s.run_(src, 'moves.luau', '--r15'); s.rig15(); times = [t for t in s.times(plain) if t[0] != 'lie_down']
        at = s.studio('moves.luau', times, R15='Motor6D'); rest = lambda n: plain.world(plain.named[n])[1][1]; scale = (0.845 + 0.953) / (rest('hips') - rest('foot_l')); worst = 0
        for (clip, t), parts in at.items():
            c = plain.clip(clip); known = {}; ours = min(plain.world(plain.named[n], c, t, known)[1][1] - rest(n) for n in ('foot_l', 'foot_r')) * scale
            theirs = min(parts[n][1][1] - (-1 + 0.035 - 0.845 - 0.953) for n in ('LeftFoot', 'RightFoot')); worst = max(worst, abs(ours - theirs))
        WORST['r15 lower ankle'] = (worst, 0); s.assertLess(worst, 0.08)

    def test_r15_upper(s):
        src = BIPED.replace('"attack", ', '"attack_upper", ').replace(', names="humanoid", root=true', ''); s.run_(src, 'moves.luau', '--r15'); s.rig15()
        at = s.studio('moves.luau', [('attack_upper', 0.4)], R15='Motor6D'); p = next(iter(at.values()))
        for n in ('LowerTorso', 'LeftUpperLeg', 'RightFoot'):
            s.assertLess(max(dist(a, b) for a, b in zip(p[n][0], [[1, 0, 0], [0, 1, 0], [0, 0, 1]])), 1e-6)
        s.assertGreater(dist(p['RightHand'][1], [1, 1 - 0.1 - 0.9, 0]), 0.3)

    def test_r15_wrong_body(s):
        s.assertIn('skeleton("biped")', s.run_(QUAD, 'x.luau', '--r15', fail=True))

    def test_live_game_needs_numbers(s):
        s.run_(QUAD, 'guy.glb', '--roblox'); s.listing(Glb(s.d + '/guy.glb'))
        s.studio('guy.luau', [('walk', 0)], LIVE='1'); s.assertIn('Publish it to Roblox', s.out)


if __name__ == '__main__':
    r = unittest.main(exit=False)
    for k, v in sorted(WORST.items()):
        print('%-75s joints %.4f  skin %.4f studs' % (k, *v))
    sys.exit(not r.result.wasSuccessful())
