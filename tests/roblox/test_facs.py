import json, os, pathlib, re, shutil, struct, subprocess, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from test_rig import BLEEDNER, LUA, STUD, Glb, dist, inv, mul, put, sub
NAMES = set('''ChinRaiser ChinRaiserUpperLip Corrugator EyesLookDown EyesLookLeft EyesLookRight EyesLookUp FlatPucker Funneler JawDrop JawLeft JawRight LeftBrowLowerer LeftCheekPuff LeftCheekRaiser LeftDimpler LeftEyeClosed
LeftEyeUpperLidRaiser LeftInnerBrowRaiser LeftLipCornerDown LeftLipCornerPuller LeftLipStretcher LeftLowerLipDepressor LeftNoseWrinkler LeftOuterBrowRaiser LeftUpperLipRaiser LipPresser LipsTogether LowerLipSuck MouthLeft MouthRight
Pucker RightBrowLowerer RightCheekPuff RightCheekRaiser RightDimpler RightEyeClosed RightEyeUpperLidRaiser RightInnerBrowRaiser RightLipCornerDown RightLipCornerPuller RightLipStretcher RightLowerLipDepressor RightNoseWrinkler
RightOuterBrowRaiser RightUpperLipRaiser TongueDown TongueOut TongueUp UpperLipSuck'''.split())
REQUIRED = set('''LeftEyeClosed RightEyeClosed EyesLookDown JawDrop Pucker LeftLipCornerPuller RightLipCornerPuller ChinRaiser ChinRaiserUpperLip LeftCheekRaiser RightCheekRaiser LeftInnerBrowRaiser RightInnerBrowRaiser
LeftLipCornerDown RightLipCornerDown LeftLowerLipDepressor RightLowerLipDepressor'''.split())
SHAPES = '''head = sphere(0.5, segs=32, rings=24, at=(0,0,0.5)) | morph("JawDrop", [((0,-0.45,0.25),(0,0,-0.1),0.2)], %s) | morph("blink", [((0.18,-0.42,0.65),(0,0,-0.06),0.17),((-0.18,-0.42,0.65),(0,0,-0.06),0.17)], %s)%s | mat("skin", color=(0.9,0.6,0.5))
lip = box(0.3,0.05,0.05,at=(0,-0.48,0.28)) | bevel(all,0.01) | morph("JawDrop", box(0.2,0.05,0.16,at=(0,-0.48,0.24)) | bevel(all,0.01), %s)%s | mat("lips", color=(0.7,0.2,0.2))
hat = cone(0.4,0.02,0.4,z0=0.95)%s | mat("fabric", color=(0.2,0.3,0.7))
'''
ALONE = 'units("stud")\n' + SHAPES % (0, 0, '', 0, '', '')
BOUND = 'units("stud")\nclips(talk=1)\nrig = skeleton([("hips",(0,0,-2),(0,0,-1),0),("head",(0,0,0),(0,0,1),"hips")])\np = pose(rig, head=(0,0,20*sin(2*pi*t)))\nopen = keys(t,[(0,0),(0.5,1),(1,0)])\n' + SHAPES % ('open', 0, ' | bind(p,"head")', 'open', ' | bind(p,"head")', ' | bind(p,"head")') + 'chest = box(1,0.5,1.2,at=(0,0,-1.4)) | bind(p,"hips")\n'
PERSON = 'clips("idle")\nrig = skeleton("person",1.7)\np = cycle(rig,clip)\nperson(p, wear=["shirt"], hair="buzz", detail=0)\n'
MORE = '''
local seen = {}
local face = top:FindFirstChild("Face")
if face then
  for k in pairs(modules) do modules[k] = nil end
  server = false
  local body = top:FindFirstChildWhichIsA("AnimationController")
  local playing_tracks = {}
  function M.GetPlayingAnimationTracks() return playing_tracks end
  local step = signal(); services.RunService.PreSimulation = step
  math.random = function() return 1 end
  run(top.FaceMover)
  local Face = require(face)
  local control = found[#found]:FindFirstChildWhichIsA("FaceControls")
  local function show(what)
    for _, d in ipairs(top:GetDescendants()) do
      if d._c == "Bone" and d.Name:match("^Face_") and not control then print("FACE", what, d.Name, nums(file:Inverse() * d.Parent.WorldCFrame * d.CFrame * (rawget(d._v, "Transform") or CFrame.new()))) end
    end
    if control then for k, v in pairs(control._v) do if type(v) == "number" and v > 0.001 then print("CONTROL", what, k, v) end end end
  end
  local function run_for(s) for _ = 1, math.floor(s * 60 + 0.5) do step.fire(1 / 60) end end
  run_for(1); show("rest")
  for name in POSES:gmatch("%S+") do Face.set(name, 1); run_for(0.02); show(name); Face.set(name) end
  Face.blink(); run_for(0.08); show("blinking"); run_for(0.3); show("blinked")
  playing_tracks = { { Animation = { Name = "talk" }, TimePosition = 0.5, WeightCurrent = 1 } }; run_for(0.05); show("clip"); playing_tracks = {}
  top:SetAttribute("Talk", "aaaa"); run_for(0.2); show("talking"); run_for(1); show("silent")
  top:SetAttribute("Look", "happy"); run_for(1); show("happy"); Face.look("neutral"); run_for(2); show("neutral")
  top:SetAttribute("Look", "hapy")
  server = true; rawset(top, "_s", {}); Face.talk("hi"); print("SAID1", "[" .. top:GetAttribute("Talk") .. "]"); Face.talk("hi"); print("SAID2", "[" .. top:GetAttribute("Talk") .. "]")
end
print("DONE"'''


@unittest.skipUnless(LUA, 'needs lua')
class Faces(unittest.TestCase):
    def setUp(s):
        s.d = tempfile.mkdtemp(prefix='facs'); s.addCleanup(shutil.rmtree, s.d)

    def made(s, src, out='guy.glb', *more):
        with open(s.d + '/guy.pipe', 'w') as f:
            f.write(src)
        r = subprocess.run([BLEEDNER, 'eval', '--json', *more, '--out', out, 'guy.pipe'], cwd=s.d, capture_output=True, text=True, timeout=120)
        s.assertEqual(r.returncode, 0, r.stdout + r.stderr); j = json.loads(r.stdout)
        s.warn, s.log = ' | '.join(j.get('warnings', [])), ' | '.join(j.get('log', []))
        return Glb(s.d + '/' + out)

    def poses(s, g):
        node, = [n for n in g.nodes if 'extras' in n]; x = node['extras']; n = len(x) - 1
        s.assertEqual(sorted(x), sorted(['RootFaceJoint'] + ['Frame%d' % i for i in range(n)]))
        return node, x['RootFaceJoint'], [x['Frame%d' % i] for i in range(n)]

    def at(s, g, frame, step=1):
        loc = {}
        for c in g.j['animations'][0]['channels']:
            m = g.j['animations'][0]['samplers'][c['sampler']]; loc.setdefault(c['target']['node'], {})[c['target']['path']] = g.acc(m['output'])[frame]
        known = {}

        def world(i):
            if i not in known:
                v = loc.get(i, {}); x, y, z, w = v.get('rotation', (0, 0, 0, 1)); s.assertAlmostEqual(x * x + y * y + z * z + w * w, 1, 4)
                own = ([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)], [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)], [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]], list(v.get('translation', g.nodes[i].get('translation', (0, 0, 0)))))
                known[i] = mul(world(g.up[i]), own) if i in g.up else own
            return known[i]
        js = g.j['skins'][0]['joints']; move = {g.nodes[i]['name']: mul(world(i), inv(g.world(i))) for i in js}
        m = s.head(g)
        return [[sum(w * q[k] for w, q in zip([w for _, w in v], [put(move[n], p) for n, _ in v])) for k in range(3)] for p, v in zip(m['pos'][::step], m['share'][::step])]

    def head(s, g):
        if getattr(g, 'face', None) is None: g.face = g.meshes()['Head_Geo']
        return g.face

    def check_file(s, g):
        node, root, names = s.poses(g)
        s.assertEqual(node['name'], 'Head_Geo'); s.assertNotEqual(g.j['meshes'][node['mesh']]['name'], node['name']); s.assertEqual(len(g.j['meshes'][node['mesh']]['primitives']), 1)
        s.assertEqual(names[0], 'Neutral'); s.assertEqual(len(set(names)), len(names)); s.assertLessEqual(set(names[1:]), NAMES); s.assertEqual(names[1:], sorted(names[1:]))
        js = [g.nodes[i]['name'] for i in g.j['skins'][0]['joints']]; s.assertEqual(len(set(js)), len(js))
        face = [n for n in js if n in g.named and g.nodes[g.up.get(g.named[n], 0)]['name'] == root]; s.assertTrue(0 < len(face) < 50, len(face))
        a, = g.j['animations']; s.assertEqual({g.nodes[c['target']['node']]['name'] for c in a['channels']}, set(face) | {root})
        for m in a['samplers']:
            t = g.acc(m['input']); s.assertEqual(len(t), len(names)); s.assertTrue(all(abs((x[0] if isinstance(x, (list, tuple)) else x) - i / 24) < 1e-6 for i, x in enumerate(t)))
        m = g.meshes()['Head_Geo']; s.assertLessEqual(m['tris'], 20000); s.assertTrue(m['tex'] and m['uv'])
        s.assertTrue(all(len(v) <= 4 and abs(sum(w for _, w in v) - 1) < 1e-4 and min(w for _, w in v) > 0 for v in m['share']))
        used = {n for v in m['share'] for n, _ in v}; s.assertLessEqual(set(face), used); s.assertNotIn(js[0], used); s.assertNotIn(root, used)
        still = s.at(g, 0); s.assertLess(max(dist(a, b) for a, b in zip(still, m['pos'])), 1e-5)
        for i, n in enumerate(names[1:], 1):
            s.assertGreater(max(dist(a, b) for a, b in zip(s.at(g, i, 5), m['pos'][::5])), 0.004, n)
        return names

    def compare(s, g, plain, k):
        names = s.check_file(g); neutral = s.at(g, 0); near = {}
        for i, p in enumerate(neutral):
            near.setdefault(tuple(round(x, 3) for x in p), []).append(i)
        for shape, poses in (('JawDrop', ['JawDrop']), ('blink', ['LeftEyeClosed', 'RightEyeClosed'])):
            at = [s.at(g, names.index(n)) for n in poses]; hit = 0; worst = 0
            for n in plain.nodes:
                if 'mesh' not in n: continue
                m = plain.j['meshes'][n['mesh']]; of = m.get('extras', {}).get('targetNames', [])
                if shape not in of: continue
                pr = m['primitives'][0]; d = plain.acc(pr['targets'][of.index(shape)]['POSITION']); o = plain.world(plain.named[n['name']])[1] if 'skin' not in n else [0, 0, 0]
                for p, v in zip(plain.acc(pr['attributes']['POSITION']), d):
                    some = near.get(tuple(round((a + b) * k, 3) for a, b in zip(p, o)), [])
                    if some:
                        hit += 1; worst = max(worst, min(dist([sum(a[i][q] - neutral[i][q] for a in at) for q in range(3)], [x * k for x in v]) for i in some))
            s.assertGreater(hit, 300); s.assertLess(worst, 0.01, shape)

    def test_shapes_become_poses(s):
        plain = s.made(BOUND, 'plain.glb'); g = s.made(BOUND, 'guy.glb', '--roblox'); s.compare(g, plain, 1)
        s.assertEqual(sorted(g.meshes()), ['Head_Geo', 'chest', 'hat'])
        s.assertEqual(s.poses(g)[2], ['Neutral', 'JawDrop', 'LeftEyeClosed', 'RightEyeClosed'])
        s.assertIn('Marketplace', s.log); s.assertIn('ChinRaiser', s.log); s.assertNotIn('cannot', s.warn)

    def test_left_is_the_left_of_the_figure(s):
        g = s.made(BOUND, 'guy.glb', '--roblox'); names = s.poses(g)[2]; rest = s.at(g, 0)
        for n, side in (('LeftEyeClosed', 1), ('RightEyeClosed', -1)):
            moved = [p for p, q in zip(rest, s.at(g, names.index(n))) if dist(p, q) > 0.004]
            s.assertGreater(len(moved), 5); s.assertTrue(all(p[0] * side > 0 for p in moved))

    def test_head_alone(s):
        g = s.made(ALONE, 'guy.glb', '--roblox'); s.check_file(g); s.assertEqual(sorted(g.meshes()), ['Head_Geo', 'hat'])
        half = s.made('units("stud")\n' + SHAPES % (0.5, 1, '', 0.5, '', ''), 'half.glb', '--roblox')
        s.assertLess(max(dist(a, b) for a, b in zip(s.at(g, 0), s.at(half, 0))), 1e-5)
        still = s.made(ALONE, 'still.glb', '--roblox', '--no-rig'); s.assertNotIn('skins', still.j); s.assertIn('head', still.meshes())

    def test_people_have_it(s):
        g = s.made(PERSON, 'guy.glb', '--roblox'); names = s.check_file(g); s.assertLessEqual(REQUIRED, set(names)); s.assertNotIn('Marketplace', s.log)
        ms = g.meshes(); s.assertIn('skin', ms); s.assertIn('hair', ms); s.assertNotIn('lips', ms); rest = s.at(g, 0); low = min(p[1] for p in rest); high = max(p[1] for p in rest)
        jaw = [b[1] - a[1] for a, b in zip(rest, s.at(g, names.index('JawDrop')))]; s.assertLess(min(jaw), -0.05); s.assertLess(max(jaw), 0.03)
        smile = [b[1] - a[1] for a, b in zip(rest, s.at(g, names.index('LeftLipCornerPuller')))]; s.assertGreater(max(smile), 0.02)
        a = {}
        for p, v in zip(ms['skin']['pos'], ms['skin']['share']): a.setdefault(tuple(p), []).append(sorted(v))
        seam = [(sorted(v), a[tuple(p)]) for p, v in zip(ms['Head_Geo']['pos'], ms['Head_Geo']['share']) if tuple(p) in a]
        s.assertGreater(len(seam), 10); s.assertTrue(all(any([n for n, _ in v] == [n for n, _ in u] and all(abs(x - y) < 1e-5 for (_, x), (_, y) in zip(v, u)) for u in b) for v, b in seam))

    def test_faceless_has_none(s):
        src = BOUND.replace('"JawDrop"', '"bulge"').replace('"blink"', '"swell"'); g = s.made(src, 'guy.glb', '--roblox')
        s.assertNotIn('animations', g.j); s.assertFalse(any('extras' in n for n in g.nodes)); s.assertIn('head_part', g.meshes())
        text = pathlib.Path(s.d, 'guy.luau').read_text(); s.assertNotIn('FaceControls', text); s.assertNotIn('\nD ', text)

    def test_messages(s):
        s.made(BOUND.replace('"blink"', '"squint"'), 'guy.glb', '--roblox'); s.assertIn('cannot blink', s.warn); s.assertIn('squint', s.log); s.assertNotIn('cannot talk', s.warn)
        s.made(BOUND.replace('"JawDrop"', '"Pucker"'), 'guy.glb', '--roblox'); s.assertIn('cannot talk', s.warn)
        s.made(BOUND.replace('segs=32, rings=24', 'segs=200, rings=120'), 'guy.glb', '--roblox'); s.assertIn('stays still', s.warn)
        g = s.made('a = sphere(1) | morph("JawDrop", [((0,-1,0),(0,0,1e30),1)], 0)\n', 'guy.glb', '--roblox'); s.assertIn('over 100 studs', s.warn); s.assertNotIn('animations', g.j)

    def test_same_bytes_each_time(s):
        read = lambda n: pathlib.Path(s.d, n).read_bytes()
        s.made(BOUND, 'a.glb', '--roblox'); s.made(BOUND, 'b.glb', '--roblox'); s.assertEqual(read('a.glb'), read('b.glb')); s.assertEqual(read('a.luau').count(b'\nE '), 3)

    def studio(s, g, controls, more=MORE, **env):
        node, root, names = s.poses(g); ms = g.meshes(); js = g.j['skins'][0]['joints']; used = {n for m in ms.values() for v in m['share'] for n, w in v}
        with open(s.d + '/list', 'w') as f:
            for name, m in ms.items():
                lo, hi = [min(p[i] for p in m['pos']) for i in range(3)], [max(p[i] for p in m['pos']) for i in range(3)]
                print('MESH', name, *[b - a for a, b in zip(lo, hi)], *[(a + b) / 2 for a, b in zip(lo, hi)], int(m['tex']), file=f)
            for i in js:
                n = g.nodes[i]['name']
                if not (controls and (n == root or g.nodes[g.up[i]]['name'] == root)):
                    print('BONE', n, g.nodes[g.up[i]]['name'] if g.up[i] in js else '-', *g.world(i)[1], int(n in used or n == root), file=f)
        with open(s.d + '/times', 'w') as f:
            f.write('%s 0.0\n' % re.search(rb'\nK (\S+)', pathlib.Path(s.d, 'guy.luau').read_bytes())[1].decode())
        lua = pathlib.Path(HERE, 'rigged.lua').read_text()
        for a, b in (('Vector3 = { new = vec }', 'V.__eq = function(a, b) return a.X == b.X and a.Y == b.Y and a.Z == b.Z end\nVector3 = { new = vec }'), ('Bone = { CFrame = ANY }', 'Bone = { CFrame = ANY, Transform = ANY }, FaceControls = { %s }' % ', '.join(n + ' = 0' for n in sorted(NAMES))), ('print("DONE"', 'local POSES = "%s"' % ' '.join(names[1:]) + more),
                     ('open_ = false\nlocal text', ('do local c = make("FaceControls"); c.Parent = found[#found] end\n' if controls else '') + 'open_ = false\nlocal text')):
            s.assertEqual(lua.count(a), 1, a); lua = lua.replace(a, b)
        with open(s.d + '/face.lua', 'w') as f:
            f.write(lua)
        r = subprocess.run([LUA, s.d + '/face.lua', s.d + '/guy.luau', s.d + '/list', s.d + '/times'], capture_output=True, text=True, timeout=60, env={**os.environ, **env})
        s.assertEqual(r.returncode, 0, r.stdout[-1500:] + r.stderr); s.assertIn('\nDONE', r.stdout); s.out = r.stdout
        rows = [l.split('\t') for l in r.stdout.splitlines()]; out = {}
        for w in rows:
            if w[0] == 'CONTROL': out.setdefault(w[1], {})[w[2]] = float(w[3])
            if w[0] == 'FACE': out.setdefault(w[1], {})[w[2]] = [float(x) for x in w[3].split()]
        return names[1:], out

    def test_script_with_facecontrols(s):
        names, at = s.studio(s.made(BOUND, 'guy.glb', '--roblox'), True)
        for n in names:
            s.assertEqual(at[n], {n: 1}, n)
        s.assertNotIn('rest', at); s.assertEqual(set(at['blinking']), {'LeftEyeClosed', 'RightEyeClosed'}); s.assertGreater(at['blinking']['LeftEyeClosed'], 0.9); s.assertNotIn('blinked', at)
        s.assertAlmostEqual(at['clip']['JawDrop'], 1, 2); s.assertGreater(at['talking']['JawDrop'], 0.5); s.assertNotIn('silent', at); s.assertNotIn('neutral', at)
        s.assertIn('no look hapy', s.out); s.assertIn('SAID1\t[hi]', s.out); s.assertIn('SAID2\t[hi ]', s.out); s.assertNotIn('made no FaceControls', s.out)

    def test_clips_move_the_face(s):
        g = s.made(PERSON.replace('clips("idle")', 'clips(talk=1)').replace('cycle(rig,clip)', 'pose(rig, jaw=-17*sin(pi*t), lid_l=-32*(t>0.4)*(t<0.6), eye_r=(0,0,0))'), 'guy.glb', '--roblox')
        names, at = s.studio(g, True); s.assertAlmostEqual(at['clip']['JawDrop'], 1, 1); s.assertAlmostEqual(at['clip']['LeftEyeClosed'], 1, 1); s.assertNotIn('RightEyeClosed', at['clip']); s.assertNotIn('rest', at)

    def test_own_shape_goes_first(s):
        src = PERSON.replace('person(p, ', 'person(p, smile=0, '); g = s.made(src + 'skin = body(rig, "skin", detail=0) | morph("JawDrop", [((0,-0.1,1.5),(0,0,-0.03),0.06)], 0) | bind(p)\n', 'guy.glb', '--roblox'); names = s.check_file(g)
        move = [b[1] - a[1] for a, b in zip(s.at(g, 0), s.at(g, names.index('JawDrop')))]; s.assertLess(abs(min(move) + 0.03 / STUD), 0.03)

    def test_the_joined_head_keeps_the_limit(s):
        big = BOUND.replace('segs=32, rings=24', 'segs=144, rings=82')
        for more in (['--roblox-decimate'], ['--budget', '40000']):
            g = s.made(big, 'guy.glb', '--roblox', *more); m = g.meshes()['Head_Geo']; s.assertLessEqual(m['tris'], 20000, more); s.assertGreater(m['tris'], 15000, more)
            s.assertEqual(s.check_file(g), ['Neutral', 'JawDrop', 'LeftEyeClosed', 'RightEyeClosed']); s.assertRegex(s.log, r'head simplified from 23328 to \d+')
        g = s.made(big, 'guy.glb', '--roblox'); s.assertNotIn('animations', g.j); s.assertIn('stays still', s.warn); s.assertTrue(all(m['tris'] <= 20000 for m in g.meshes().values()))

    def test_a_head_that_cannot_be_simpler_stays_still(s):
        cubes = 'head = join([box(0.02,0.02,0.02,at=(0.03*(i%40),0.03*((i//40)%5),0.03*(i//200))) for i in range(2000)]) | morph("JawDrop", [((0.5,0,0),(0,0,-0.1),0.4)], 0) | bind(p,"head")\n'
        g = s.made(BOUND.split('head = sphere')[0] + cubes, 'guy.glb', '--roblox', '--budget', '22000'); s.assertIn('stays still', s.warn); s.assertNotIn('animations', g.j); s.assertNotIn('Head_Geo', g.meshes()); s.assertTrue(all(m['tris'] <= 20000 for m in g.meshes().values()))

    def test_parts_named_as_the_scripts(s):
        for name in ('Face', 'FaceMover', 'Clips', 'Animations', 'Animate', 'PlayOnce'):
            g = s.made(ALONE.replace('hat =', name + ' ='), 'guy.glb', '--roblox'); s.assertEqual(sorted(g.meshes()), sorted(['Head_Geo', name + '_part'])); names, at = s.studio(g, True); s.assertEqual(at['JawDrop'], {'JawDrop': 1}, name)

    def test_head_that_streams_in_late(s):
        late = MORE.replace('run(top.FaceMover)', 'local link = top.Face:FindFirstChild("Head"); local real = link.Value; link._v.Value = nil; run(top.FaceMover); for _ = 1, 5 do step.fire(1 / 60) end; link._v.Value = real')
        for controls in (True, False):
            s.assertEqual(late.count('link._v.Value = real'), 1); names, at = s.studio(s.made(BOUND, 'guy.glb', '--roblox'), controls, late)
            if controls: s.assertEqual(at['JawDrop'], {'JawDrop': 1})
            else: s.assertGreater(max(dist(a[:3], at['rest'][n][:3]) for n, a in at['JawDrop'].items()), 0.05)

    def test_frames_without_a_clip_name(s):
        g = s.made(BOUND.replace('clips(talk=1)\n', ''), 'guy.glb', '--roblox', '--frames', '25', '--fps', '24'); text = pathlib.Path(s.d, 'guy.luau').read_text()
        curve = re.search(r'\[\[guy JawDrop ([\d. ]+);', text); s.assertTrue(curve); v = [float(x) for x in curve[1].split()]; s.assertEqual(max(v[1::2]), 1); s.assertAlmostEqual(v[::2][v[1::2].index(1)], 0.5, 2)
        names, at = s.studio(g, True, MORE.replace('Name = "talk"', 'Name = "guy"')); s.assertAlmostEqual(at['clip']['JawDrop'], 1, 2)

    def test_sides_are_those_of_the_head(s):
        blink = 'head = sphere(0.5,at=(%s,0,0.5)) | morph("blink", [((%s,-0.42,0.65),(0,0,-0.06),0.17),((%s,-0.42,0.65),(0,0,-0.06),0.17)], 0)'
        bound = 'clips("idle")\nrig = skeleton([("hips",(3,0,-2),(3,0,-1),0),("head",(3,0,0),(3,0,1),"hips")])\np = pose(rig)\n'
        for x, before, after in ((0, '', ''), (3, '', ''), (-2, '', ''), (3, bound, ' | bind(p,"head")')):
            g = s.made('units("stud")\n' + before + blink % (x, x + 0.18, x - 0.18) + after + '\n', 'guy.glb', '--roblox'); names = s.poses(g)[2]; s.assertEqual(names, ['Neutral', 'LeftEyeClosed', 'RightEyeClosed'], x); rest = s.at(g, 0)
            for i, side in ((1, 1), (2, -1)):
                moved = [p for p, q in zip(rest, s.at(g, i)) if dist(p, q) > 0.004]; s.assertGreater(len(moved), 3); s.assertTrue(all((p[0] - x) * side > 0 for p in moved), x)

    def test_joints_in_one_place(s):
        g = s.made('units("stud")\nclips("idle")\nrig = skeleton([("hips",(0,0,-2),(0,0,-1),0),("head",(0,0,0),(0,0,1),"hips")])\np = pose(rig)\nmouth = box(1) | morph("JawDrop", box(1,at=(0,0,-0.1)),0) | bind(p,"head")\n', 'guy.glb', '--roblox')
        names, at = s.studio(g, False); s.assertAlmostEqual(dist(at['JawDrop']['Face_1'][:3], at['rest']['Face_1'][:3]), 0.1, 3)

    BONES = '''units("stud")
clips(talk=1)
rig = skeleton([("hips",(0,0,-2),(0,0,-1),0),("head",(0,0,0),(0,0,1),"hips"),("lid_%s",(%s0.15,-0.2,0.6),(%s0.15,-0.3,0.6),"head"),("jaw",(0,0,0.3),(0,-0.3,0.2),"head")])
p = pose(rig, jaw=-17*sin(pi*t), lid_%s=%s*sin(pi*t))
head = sphere(0.5,at=(0,0,0.5)) | bind(p,"head")
lip = box(0.3,0.05,0.05,at=(0,-0.48,0.28)) | bind(p,"jaw")
lid = box(0.15,0.05,0.05,at=(%s0.15,-0.45,0.6)) | bind(p,"lid_%s")
'''

    def lid(s, side, turn):
        sign, name = ('', 'Left') if side == 'l' else ('-', 'Right'); g = s.made(s.BONES % (side, sign, sign, side, turn, sign, side), 'guy.glb', '--roblox'); return name, *s.studio(g, True)

    def test_one_lid_is_enough_on_either_side(s):
        for side in 'lr':
            name, names, at = s.lid(side, -32); s.assertLessEqual({'JawDrop', name + 'EyeClosed', name + 'EyeUpperLidRaiser'}, set(names)); s.assertEqual(set(at['clip']), {'JawDrop', name + 'EyeClosed'})

    def test_raised_lid_in_a_clip(s):
        name, names, at = s.lid('l', 9); s.assertEqual(set(at['clip']), {'JawDrop', name + 'EyeUpperLidRaiser'}); s.assertAlmostEqual(at['clip'][name + 'EyeUpperLidRaiser'], 1, 1)

    def test_the_log_names_what_is_in_the_file(s):
        g = s.made(ALONE, 'guy.glb', '--roblox'); s.assertNotIn('head_part', s.log); s.assertIn('made of head, lip', s.log); s.assertEqual({m for m in re.findall(r'roblox: (\S+) \S+ x \S+ x \S+ studs', s.log)}, set(g.meshes()))
        s.made(ALONE.replace('hat =', 'Root ='), 'guy.glb', '--roblox'); s.assertIn('Root is named Root_part', s.log)

    def test_script_looks(s):
        names, at = s.studio(s.made(PERSON, 'guy.glb', '--roblox'), True)
        s.assertGreater(at['happy']['LeftLipCornerPuller'], 0.95); s.assertGreater(at['happy']['RightLipCornerPuller'], 0.95); s.assertNotIn('JawDrop', at['happy'])

    def test_script_without_facecontrols(s):
        g = s.made(BOUND, 'guy.glb', '--roblox'); _, _, all_names = s.poses(g)
        for env in ({}, dict(BONETURN='1', TURN='90'), dict(SHAPE='each', RUNS='2', JOINED='1'), dict(SHAPE='flat', HUMANOID='1')):
            names, at = s.studio(g, False, **env); s.assertIn('made no FaceControls', s.out)
            for i, n in enumerate(all_names):
                moved = {}
                for c in g.j['animations'][0]['channels']:
                    if c['target']['path'] == 'translation': moved[g.nodes[c['target']['node']]['name']] = sub(*[g.acc(g.j['animations'][0]['samplers'][c['sampler']]['output'])[k] for k in (i, 0)])
                here = at['rest' if i == 0 else n]; rest = at['rest']; s.assertGreater(len(here), 3)
                for bone, v in here.items():
                    s.assertLess(dist(sub(v[:3], rest[bone][:3]), moved[bone]), 0.003, (n, bone))


if __name__ == '__main__':
    unittest.main()
