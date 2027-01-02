#!/usr/bin/env python3
"""What load() cannot keep of a file, and --out cannot write, is told in one line: run with BLEEDNER=binary. Names as arguments run only those tests."""
import json, os, struct, subprocess, sys, tempfile, unittest, zlib

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import test_fbx as fbx

PROGRAM = os.path.realpath(os.environ.get('BLEEDNER', 'bleedner'))
os.environ.setdefault('BLEEDNER_CACHE', 'off')
POINTS = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)]
FACES = [0, 2, 1, 0, 1, 3, 0, 3, 2, 1, 2, 3]
PNG = b'\x89PNG\r\n\x1a\n' + b''.join(struct.pack('>I', len(d)) + k + d + struct.pack('>I', zlib.crc32(k + d)) for k, d in ((b'IHDR', struct.pack('>2I5B', 2, 2, 8, 2, 0, 0, 0)), (b'IDAT', zlib.compress((b'\0' + b'\x80\x80\xff' * 2) * 2)), (b'IEND', b'')))
FLAT = [(0, 0), (1, 0), (0, 1), (1, 1)]


def prim(targets=0, **more):
    attrs = {'POSITION': POINTS, **more.pop('attrs', {})}
    return {'attrs': attrs, 'targets': targets, **more}


def write(path, nodes, meshes, **more):
    data, views, acc = bytearray(), [], []

    def numbers(rows, kind, code='f'):
        flat = [x for r in rows for x in (r if isinstance(r, tuple) else (r,))]
        data.extend(b'\0' * (-len(data) % 4))
        views.append({'buffer': 0, 'byteOffset': len(data), 'byteLength': len(flat) * (4 if code == 'f' else 2)})
        data.extend(struct.pack('<%d%s' % (len(flat), code), *flat))
        acc.append({'bufferView': len(views) - 1, 'count': len(rows), 'componentType': 5126 if code == 'f' else 5123, 'type': kind})
        return len(acc) - 1
    out = []
    for m in meshes:
        prims = []
        for p in m['primitives']:
            q = {k: v for k, v in p.items() if k not in ('attrs', 'targets', 'faces')}
            q['attributes'] = {k: numbers(v, 'VEC%d' % len(v[0])) for k, v in p['attrs'].items()}
            q['indices'] = numbers(p.get('faces', FACES), 'SCALAR', 'H')
            if p['targets']:
                q['targets'] = [{'POSITION': numbers([(0.1, 0, 0)] * 4, 'VEC3')} for _ in range(p['targets'])]
            prims.append(q)
        out.append({**m, 'primitives': prims})
    below = {c for n in nodes for c in n.get('children', [])}
    data.extend(b'\0' * (-len(data) % 4))
    j = {'asset': {'version': '2.0'}, 'scene': 0, 'scenes': [{'nodes': [i for i in range(len(nodes)) if i not in below]}], 'nodes': nodes, 'meshes': out,
         'accessors': acc, 'bufferViews': views, 'buffers': [{'byteLength': len(data)}], **more}
    text = json.dumps(j).encode()
    text += b' ' * (-len(text) % 4)
    with open(path, 'wb') as f:
        f.write(struct.pack('<4sII', b'glTF', 2, 28 + len(text) + len(data)) + struct.pack('<I4s', len(text), b'JSON') + text + struct.pack('<I4s', len(data), b'BIN\0') + data)


class Lost(unittest.TestCase):
    def setUp(s):
        d = tempfile.TemporaryDirectory(); s.addCleanup(d.cleanup); s.d = d.name

    def run_it(s, src, out='o.glb', *more):
        with open(s.d + '/s.pipe', 'w') as f:
            f.write(src)
        r = subprocess.run([PROGRAM, 'eval', '--scene', *more, '--out', out, 's.pipe'], cwd=s.d, capture_output=True, text=True, timeout=60)
        s.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return [x for x in r.stderr.splitlines() if x.startswith('warning: ')]

    def load(s, nodes, meshes, src='\nload("a.glb", parts=true)\n', **more):
        write(s.d + '/a.glb', nodes, meshes, **more)
        return s.run_it(src)

    def test_all_that_is_left_out_in_one_line(s):
        got = s.load([{'name': 'Sword', 'mesh': 0, 'children': [1, 2], 'extras': {'damage': 5}}, {'name': 'Grip'}, {'name': 'Tip'}],
                     [{'primitives': [prim(4, attrs={'TEXCOORD_0': FLAT, 'TEXCOORD_1': FLAT}, material=0)], 'extras': {'targetNames': ['Smile', 'Blink', 'Aa', 'Oh']}}],
                     materials=[{'name': 'cloth', 'extensions': {'KHR_materials_sheen': {'sheenColorFactor': [1, 0, 0]}}}])
        s.assertEqual(got, ['warning: line 2: load: a.glb: left out: 4 shape keys (Smile, Blink, Aa, ...), a second UV set, 2 empties (Grip, Tip), custom properties (damage), sheen'])

    def test_a_file_that_loses_nothing(s):
        white = {'COLOR_0': [(1.0, 1.0, 1.0)] * 4, 'TEXCOORD_0': FLAT}
        nodes = [{'name': 'root', 'children': [1, 2], 'extras': {}}, {'name': 'A', 'mesh': 0}, {'name': 'B', 'mesh': 1}]
        meshes = [{'primitives': [prim(attrs=white)]}, {'primitives': [prim(material=0)]}]
        plain = [{'name': 'red', 'extensions': {'KHR_materials_sheen': {'sheenColorFactor': [0, 0, 0]}}}]
        s.assertEqual(s.load(nodes, meshes, materials=plain), [])

    def test_bones_are_no_empties_but_a_socket_on_one_is(s):
        got = s.load([{'name': 'Rig', 'children': [1, 4]}, {'name': 'Hips', 'children': [2, 3]}, {'name': 'Hand_end'}, {'name': 'Socket'}, {'name': 'Body', 'mesh': 0}],
                     [{'primitives': [prim()]}], skins=[{'joints': [1]}])
        s.assertEqual(got, ['warning: line 2: load: a.glb: left out: 1 empty (Socket)'])

    def test_parts_on_parts_and_shared_meshes(s):
        got = s.load([{'name': 'House', 'mesh': 0, 'children': [1]}, {'name': 'Hinge', 'children': [2]}, {'name': 'Door', 'mesh': 1}, {'name': 'Door2', 'mesh': 1, 'translation': [3, 0, 0]}],
                     [{'primitives': [prim()]}, {'name': 'Panel', 'primitives': [prim()]}])
        s.assertEqual(got, ['warning: line 2: load: a.glb: left out: which part hangs on which (Door on House); a mesh that several nodes share is copied for each (Panel x2)'])

    def test_vertex_colours(s):
        nodes = [{'name': 'A', 'mesh': 0}]
        two = [{'primitives': [prim(attrs={'COLOR_0': [(1.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)]})]}]
        s.assertEqual(s.load(nodes, two), ['warning: line 2: load: a.glb: vertex colours (A) make a part of each colour, NAME_color1 and so on'])
        s.assertEqual(s.load(nodes, two, 'a = load("a.glb")\n'), ['warning: line 1: load: a.glb: vertex colours (A) become one mean colour: load(..., parts=true) makes a part of each'])
        n = 70
        attrs = {'POSITION': [p for k in range(n) for p in ((k, 0, 0), (k + 0.5, 0, 0), (k, 1, 0))], 'COLOR_0': [(k / n, 1 - k / n, 0.5) for k in range(n) for _ in range(3)]}
        got = s.load(nodes, [{'primitives': [prim(attrs=attrs, faces=list(range(n * 3)))]}])
        s.assertTrue(any('vertex colours (A) are more than 64, so they become one mean colour' in x for x in got), got)

    def test_a_file_loaded_twice_says_it_once(s):
        got = s.load([{'name': 'A', 'mesh': 0}, {'name': 'B', 'mesh': 0, 'translation': [3, 0, 0]}, {'name': 'Tip'}], [{'primitives': [prim()]}], 'a = load("a.glb", part="A")\nb = load("a.glb", part="B")\n')
        s.assertEqual(len(got), 1, got)
        got = s.run_it('clips(go=1)\na = load("a.glb", part="A") | move(0, 0, t)\nb = load("a.glb", part="B") | move(0, 0, t)\n')
        s.assertEqual(len([x for x in got if ': load: ' in x]), 1, got)

    def test_several_materials_in_one_part(s):
        nodes = [{'name': 'Body', 'mesh': 0}, {'name': 'Coat', 'mesh': 1, 'translation': [3, 0, 0]}]
        looks = [{'name': 'red', 'pbrMetallicRoughness': {'baseColorFactor': [1, 0, 0, 1]}}, {'name': 'blue', 'pbrMetallicRoughness': {'baseColorFactor': [0, 0, 1, 1]}}]
        two = [{'primitives': [prim(material=0)]}, {'primitives': [prim(material=1)]}]
        told = ['warning: line 1: load: a.glb: several materials become one, that of Body; load(..., parts=true) keeps each']
        s.assertEqual(s.load(nodes, two, 'a = load("a.glb")\n', materials=looks), told)
        s.assertEqual(s.load(nodes, two, 'a = load("a.glb", part="Coat")\n', materials=looks), [])
        s.assertEqual(s.load(nodes, two, materials=looks), [])
        s.assertEqual(s.load(nodes, [two[0], two[0]], 'a = load("a.glb")\n', materials=looks), [])
        s.assertEqual(s.load([{'name': 'Front\nPanel', 'mesh': 0}, nodes[1]], two, 'a = load("a.glb")\n', materials=looks), [told[0].replace('Body', 'Front Panel')])

    def test_one_part_of_a_file(s):
        red, blue = (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)
        nodes, meshes = [{'name': 'A', 'mesh': 0}, {'name': 'B', 'mesh': 1}], [{'primitives': [prim()]}, {'primitives': [prim(1, attrs={'COLOR_0': [red, red, red, blue]})], 'extras': {'targetNames': ['Smile']}}]
        whole = 'warning: line 1: load: a.glb: left out of the whole file: 1 shape key (Smile)'
        s.assertEqual(s.load(nodes, meshes, 'a = load("a.glb", part="A")\n'), [whole])
        s.assertEqual(s.load(nodes, meshes, 'a = load("a.glb", part="B")\n'), [whole + '; vertex colours (B) become one mean colour: load(..., parts=true) makes a part of each'])

    def test_names_from_the_file_stay_short_and_on_the_line(s):
        got = s.load([{'name': 'A', 'mesh': 0}, {'name': 'x\nerror: y' + 'z' * 500}], [{'primitives': [prim()]}])
        s.assertEqual(len(got), 1, got)
        s.assertLess(len(got[0]), 120)
        s.assertIn('(x error: yzz', got[0])

    def test_fbx(s):
        j = fbx.Scene()
        a = j.model('Sword')
        g = j.shape(a, fbx.CUBE, fbx.SIDES, *[fbx.layer('UV', 'UV', [0.0, 0.0], 'AllSame', n=n) for n in (0, 1)])
        b = j.model('Copy', **{'Lcl Translation': (300.0, 0.0, 0.0)})
        j.link(g, b)
        j.model('Tip', a, 'Null')
        skin = j.add('Deformer', 'Morph', 'BlendShape'); j.link(skin, g)
        for n in ('Smile', 'Blink'):
            j.link(j.add('Deformer', n, 'BlendShapeChannel'), skin)
        with open(s.d + '/a.fbx', 'wb') as f:
            f.write(fbx.binary(j.tree()))
        got = s.run_it('load("a.fbx", parts=true)\n')
        s.assertEqual(len(got), 1, got)
        for x in ('line 1: load: a.fbx: left out: 2 shape keys (Smile, Blink), a second UV set, 1 empty (Tip)', 'is copied for each ('):
            s.assertIn(x, got[0])

    def test_inspect_says_it_too(s):
        write(s.d + '/a.glb', [{'name': 'A', 'mesh': 0}, {'name': 'Tip'}], [{'primitives': [prim()]}])
        r = subprocess.run([PROGRAM, 'inspect', 'a.glb'], cwd=s.d, capture_output=True, text=True, timeout=60)
        s.assertEqual((r.returncode, r.stderr.strip()), (0, 'warning: load: a.glb: left out: 1 empty (Tip)'))

    def test_an_fbx_that_loses_nothing(s):
        j = fbx.Scene()
        top = j.model('Root', 0, 'Null')
        j.shape(j.model('A', top))
        with open(s.d + '/a.fbx', 'wb') as f:
            f.write(fbx.binary(j.tree()))
        s.assertEqual(s.run_it('load("a.fbx", parts=true)\n'), [])

    def test_what_fbx_keeps_of_properties_and_vertex_colours(s):
        j = fbx.Scene()
        a = j.model('A')
        mixed = [c for k in range(24) for c in ((1.0, 0.0, 0.0, 1.0) if k < 12 else (0.0, 0.0, 1.0, 1.0))]
        j.shape(a, fbx.CUBE, fbx.SIDES, fbx.layer('Color', 'Colors', mixed, 'ByPolygonVertex'))
        tree = j.tree()
        model = next(x for kind, _, kids in tree if kind == 'Objects' for x in kids if x[0] == 'Model')
        own = next(x for x in model[2] if x[0] == 'Properties70')
        own[2].extend([fbx.node('P', 'damage', 'int', 'Integer', 'U', 5), fbx.node('P', 'Show', 'bool', '', 'A', 1)])
        with open(s.d + '/a.fbx', 'wb') as f:
            f.write(fbx.binary(tree))
        s.assertEqual(s.run_it('load("a.fbx", parts=true)\n'), ['warning: line 1: load: a.fbx: left out: custom properties (damage); vertex colours (A) make a part of each colour, NAME_color1 and so on'])

    LOOKS = ''.join('p%d = box(1, 1, 1) | move(%d, 0, 0) | mat("w", shader="bricks")\n' % (k, k * 3) for k in range(7))

    def test_patterns_in_a_plain_glb(s):
        s.assertEqual(s.run_it(s.LOOKS), ['warning: o.glb: a flat colour in place of the pattern or picture on p0, p1, p2, p3, p4 and 2 more: for Roblox, --roblox writes them as pictures'])
        s.assertEqual([x for x in s.run_it(s.LOOKS, 'o.glb', '--roblox') if 'flat colour' in x], [])
        with open(s.d + '/o.glb', 'rb') as f:
            d = f.read()
        s.assertIn('images', json.loads(d[20:20 + struct.unpack_from('<I', d, 12)[0]]))

    def test_a_pattern_under_a_normal_map(s):
        with open(s.d + '/n.png', 'wb') as f:
            f.write(PNG)
        for look, told in (('mat("w", shader="bricks", normal_tex="n.png")', 1), ('mat("w", texture="n.png")', 0)):
            s.assertEqual(len([x for x in s.run_it('a = box(1) | unwrap() | %s\n' % look) if 'flat colour' in x]), told, look)

    def test_over_is_told_and_paint_is_not(s):
        got = s.run_it('a = box(1, 1, 1) | mat("red", color="#ff0000") | over("moss", color="#5a5c33", where="top")\n'
                       'b = box(1, 1, 1) | move(3, 0, 0) | mat("w", shader="bricks") | paint(color="#ff0000", at=(3, 0, 0.5), size=0.2)\n')
        s.assertEqual(len(got), 1, got)
        s.assertIn('on a: for Roblox', got[0])

    def test_each_format(s):
        red = 'a = box(1, 1, 1)\nb = box(1, 1, 1) | move(3, 0, 0) | mat("red", color="#ff0000")\n'
        s.assertEqual(s.run_it(red), [])
        s.assertEqual(s.run_it(red, 'o.obj'), ['warning: o.obj: has the shape only, no colours, patterns or pictures of b: write .glb, for Roblox with --roblox'])
        s.assertEqual(s.run_it('a = box(1, 1, 1)\n', 'o.obj'), [])
        for out in ('o.stl', 'o.3mf'):
            s.assertEqual(s.run_it(s.LOOKS, out), [])
        for out in ('o.dae', 'o.usda', 'o.ply'):
            s.assertEqual(len(s.run_it(s.LOOKS, out)), 1)
            s.assertEqual(s.run_it(red, out), [])


if __name__ == '__main__':
    unittest.main()
