#!/usr/bin/env python3
"""load("x.fbx"), skeleton("x.fbx") and clips("x.fbx"): run with BLEEDNER=binary. The files are written here, as text and as binary,
and where their points belong is worked out apart from Bleedner. Names as arguments run only those tests."""
import json, math, os, random, shutil, struct, subprocess, sys, tempfile, unittest, zlib
from concurrent.futures import ThreadPoolExecutor

BLEEDNER = os.path.realpath(os.environ.get('BLEEDNER', 'bleedner'))
os.environ.setdefault('BLEEDNER_CACHE', 'off')
SECOND = 46186158000
ONE = [[float(i == j) for j in range(4)] for i in range(4)]
ORDERS = ('xyz', 'xzy', 'yzx', 'yxz', 'zxy', 'zyx')
CUBE = [(x, y, z) for x in (0, 1) for y in (0, 1) for z in (0, 1)]
SIDES = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]


class Long(int):
    pass


class Ints(list):
    pass


class Longs(list):
    pass


class Floats(list):
    pass


class Raw(bytes):
    pass


def node(name, *props, kids=()):
    return name, props, list(kids)


def prop(p, packed):
    if isinstance(p, bool):
        return b'C' + bytes([p])
    if isinstance(p, Long):
        return b'L' + struct.pack('<q', p)
    if isinstance(p, int):
        return b'I' + struct.pack('<i', p)
    if isinstance(p, float):
        return b'D' + struct.pack('<d', p)
    if isinstance(p, str):
        d = p.encode(); return b'S' + struct.pack('<I', len(d)) + d
    if isinstance(p, Raw):
        return bytes(p)
    if isinstance(p, bytes):
        return b'R' + struct.pack('<I', len(p)) + p
    kind = 'i' if isinstance(p, Ints) else 'l' if isinstance(p, Longs) else 'f' if isinstance(p, Floats) else 'd'
    d = struct.pack('<%d%s' % (len(p), 'q' if kind == 'l' else kind), *p); z = zlib.compress(d) if packed else d
    return kind.encode() + struct.pack('<III', len(p), int(packed), len(z)) + z


def binary(tree, version=7400, packed=True):
    wide = version >= 7500; head = 25 if wide else 13

    def put(n, at):
        name, props, kids = n; name = name.encode(); d = b''.join(prop(p, packed) for p in props); body = name + d; at += head + len(body)
        for k in kids:
            b = put(k, at); body += b; at += len(b)
        if kids:
            body += b'\0' * head; at += head
        return struct.pack('<QQQB' if wide else '<IIIB', at, len(props), len(d), len(name)) + body
    out = b'Kaydara FBX Binary  \0\x1a\0' + struct.pack('<I', version)
    for n in tree:
        out += put(n, len(out))
    return out + b'\0' * head + b'\0' * 160


def text(tree):
    import base64

    def put(n, deep):
        name, props, kids = n; tab = '\t' * deep; bits = []
        for p in props:
            if isinstance(p, bytes):
                bits.append('"%s"' % base64.b64encode(p).decode())
            elif isinstance(p, str):
                own, _, kind = p.partition('\0\x01'); bits.append('"%s"' % (kind + '::' + own if kind else p))
            elif isinstance(p, list):
                if name == 'KeyAttrDataFloat':
                    p = struct.unpack('<%di' % len(p), struct.pack('<%df' % len(p), *p))
                return '%s%s: *%d {\n%s\ta: %s\n%s} \n' % (tab, name, len(p), tab, ',\n'.join(','.join(repr(x) for x in p[i:i + 7]) for i in range(0, len(p), 7)), tab)
            else:
                bits.append(('T' if p else 'F') if isinstance(p, bool) else repr(float(p)) if isinstance(p, float) else str(int(p)))
        return '%s%s: %s%s\n' % (tab, name, ', '.join(bits), ' {\n%s%s}' % (''.join(put(k, deep + 1) for k in kids), tab) if kids else '')
    return ('; FBX 7.4.0 project file\n; ----\n\n' + ''.join(put(n, 0) for n in tree)).encode()


def setting(name, *v):
    return node('P', name, '', '', 'A', *v)


def settings(**more):
    return node('Properties70', kids=[setting(k.replace('__', '|').replace('_', ' '), *(v if isinstance(v, (tuple, list)) else [v])) for k, v in more.items()])


class Scene:
    def __init__(s, axes=(1, 1, 2, 1, 0, 1), unit=1.0, creator='by hand'):
        names = ('UpAxis', 'UpAxisSign', 'FrontAxis', 'FrontAxisSign', 'CoordAxis', 'CoordAxisSign')
        s.things, s.links, s.next, s.creator = [], [], 1000, creator
        s.globals = node('GlobalSettings', kids=[node('Properties70', kids=[setting(n, v) for n, v in zip(names, axes)] + [setting('UnitScaleFactor', float(unit))])])

    def add(s, kind, name, sort, *kids, cls=None):
        s.next += 1; s.things.append(node(kind, Long(s.next), name + '\0\x01' + (cls or kind), sort, kids=kids)); return s.next

    def link(s, a, b, way=None):
        s.links.append(node('C', 'OP' if way else 'OO', Long(a), Long(b), *([way] if way else [])))

    def model(s, name, up=0, sort='Mesh', **more):
        m = s.add('Model', name, sort, node('Version', 232), settings(**more)); s.link(m, up); return m

    def shape(s, model, points=CUBE, faces=SIDES, *more):
        ids = Ints(i if k + 1 < len(f) else -i - 1 for f in faces for k, i in enumerate(f))
        g = s.add('Geometry', '', 'Mesh', node('Vertices', [float(x) for p in points for x in p]), node('PolygonVertexIndex', ids), *more); s.link(g, model); return g

    def tree(s):
        return [node('FBXHeaderExtension', kids=[node('FBXHeaderVersion', 1003)]), node('Creator', s.creator), s.globals, node('Objects', kids=s.things), node('Connections', kids=s.links)]


def layer(kind, field, values, by, index=None, n=0, **more):
    kids = [node('Version', 101), node('Name', more.get('name', '')), node('MappingInformationType', by), node('ReferenceInformationType', 'Direct' if index is None else 'IndexToDirect'), node(field, values)]
    return node('LayerElement' + kind, n, kids=kids + ([] if index is None else [node({'UV': 'UVIndex', 'Normals': 'NormalsIndex'}[field], Ints(index))]))


def mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def product(*ms):
    out = ONE
    for m in ms:
        out = mul(out, m)
    return out


def put(a, p):
    return tuple(a[i][0] * p[0] + a[i][1] * p[1] + a[i][2] * p[2] + a[i][3] for i in range(3))


def shift(p, k=1):
    return [[1, 0, 0, k * p[0]], [0, 1, 0, k * p[1]], [0, 0, 1, k * p[2]], [0, 0, 0, 1]]


def size(p):
    return [[p[0], 0, 0, 0], [0, p[1], 0, 0], [0, 0, p[2], 0], [0, 0, 0, 1]]


def turn(r, order='xyz', back=False):
    out = ONE
    for a in order:
        k = 'xyz'.index(a); c, s = math.cos(math.radians(r[k])), math.sin(math.radians(r[k])); i, j = (k + 1) % 3, (k + 2) % 3
        m = [list(x) for x in ONE]; m[i][i], m[i][j], m[j][i], m[j][j] = c, -s, s, c; out = mul(m, out)
    return [list(x) for x in zip(*out)] if back else out


def metres(p, k=0.01):
    return p[0] * k, -p[2] * k, p[1] * k


def png(shade=90):
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    rows = b''.join(b'\0' + bytes((shade, x * 30, y * 30)[c] for x in range(8) for c in range(3)) for y in range(8))
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 8, 8, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b'')


class Glb:
    def __init__(s, path):
        with open(path, 'rb') as f:
            d = f.read()
        n = struct.unpack_from('<I', d, 12)[0]; s.j, s.bin = json.loads(d[20:20 + n]), d[28 + n:]

    def acc(s, i):
        a = s.j['accessors'][i]; v = s.j['bufferViews'][a['bufferView']]; k = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}[a['type']]
        x = struct.unpack_from('<%d%s' % (k * a['count'], {5121: 'B', 5123: 'H', 5125: 'I', 5126: 'f'}[a['componentType']]), s.bin, v.get('byteOffset', 0) + a.get('byteOffset', 0))
        return [x[i:i + k] for i in range(0, len(x), k)]

    def parts(s):
        out = {}
        for n in s.j['nodes']:
            if 'mesh' in n:
                p = s.j['meshes'][n['mesh']]['primitives'][0]; a = p['attributes']; t = n.get('translation', (0, 0, 0)); ids = [i[0] for i in s.acc(p['indices'])]
                at = [(x + t[0], -(z + t[2]), y + t[1]) for x, y, z in s.acc(a['POSITION'])]; uv = [(u, 1 - v) for u, v in s.acc(a['TEXCOORD_0'])] if 'TEXCOORD_0' in a else [None] * len(at)
                nor = [(x, -z, y) for x, y, z in s.acc(a['NORMAL'])] if 'NORMAL' in a else [None] * len(at)
                out[n['name']] = [(at[i], uv[i], nor[i]) for i in ids], s.j['materials'][p['material']]
        return out


class Fbx(unittest.TestCase):
    def setUp(s):
        s.d = tempfile.mkdtemp(prefix='fbx'); s.addCleanup(shutil.rmtree, s.d)

    def file(s, data, name='a.fbx'):
        os.makedirs(os.path.dirname(s.d + '/' + name) or s.d, exist_ok=True)
        with open(s.d + '/' + name, 'wb') as f:
            f.write(binary(data.tree()) if isinstance(data, Scene) else data)

    def start(s, src, out, *more):
        with open(s.d + '/' + out + '.pipe', 'w') as f:
            f.write(src)
        return subprocess.run([BLEEDNER, 'eval', '--json', *more, '--out', out, out + '.pipe'], cwd=s.d, capture_output=True, text=True, timeout=50)

    def load(s, data=None, name='a.fbx', out='o.glb'):
        if data is not None:
            s.file(data, name)
        r = s.start('load("%s", parts=true)\n' % name, out, '--scene'); s.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        s.warn = json.loads(r.stdout).get('warnings', []); return Glb(s.d + '/' + out).parts()

    def fails(s, data, name='a.fbx'):
        s.file(data, name); r = s.start('load("%s", parts=true)\n' % name, 'o.glb'); s.assertEqual(r.returncode, 1, r.stdout + r.stderr); return json.loads(r.stdout)['error']

    def near(s, got, want, most=1e-5):
        for a, b in ((got, want), (want, got)):
            for p in a:
                s.assertLess(min(math.dist(p, q) for q in b), most, (p, want))

    def outward(s, part):
        at = [c[0] for c in part[0]]
        return sum(at[i][0] * (at[i + 1][1] * at[i + 2][2] - at[i + 1][2] * at[i + 2][1]) + at[i][1] * (at[i + 1][2] * at[i + 2][0] - at[i + 1][0] * at[i + 2][2]) + at[i][2] * (at[i + 1][0] * at[i + 2][1] - at[i + 1][1] * at[i + 2][0]) for i in range(0, len(at), 3)) / 6

    def test_every_way_to_store_it(s):
        j = Scene(); j.shape(j.model('Box', Lcl_Translation=(5.0, 20.0, 3.0), Lcl_Scaling=(100.0, 100.0, 100.0)))
        want = [metres((100 * x + 5, 100 * y + 20, 100 * z + 3)) for x, y, z in CUBE]
        for name, data in (('packed', binary(j.tree())), ('plain', binary(j.tree(), packed=False)), ('wide', binary(j.tree(), 7700)), ('7.5', binary(j.tree(), 7500, False)), ('text', text(j.tree())), ('windows', text(j.tree()).replace(b'\n', b'\r\n'))):
            with s.subTest(name):
                got = s.load(data); s.assertEqual(list(got), ['Box']); s.near([c[0] for c in got['Box'][0]], want); s.assertAlmostEqual(s.outward(got['Box']), 1, 5); s.assertEqual(s.warn, [])

    def test_fbx_6(s):
        old = lambda name, kind, *v: node('Property', name, kind, 'A+', *v)
        mesh = node('Model', 'Box\0\x01Model', 'Mesh', kids=[node('Version', 232), node('Properties60', kids=[old('Lcl Translation', 'Lcl Translation', 5.0, 20.0, 3.0), old('RotationActive', 'bool', 1), old('PreRotation', 'Vector3D', 0.0, 90.0, 0.0)]),
                    node('Vertices', *[100.0 * x for p in CUBE for x in p]), node('PolygonVertexIndex', *[i if k < 3 else -i - 1 for f in SIDES for k, i in enumerate(f)])])
        paint = node('Material', 'Red\0\x01Material', '', kids=[node('Properties60', kids=[old('DiffuseColor', 'ColorRGB', 0.5, 0.25, 0.125)])])
        tree = [node('FBXHeaderExtension', kids=[node('FBXVersion', 6100)]), node('Objects', kids=[mesh, paint]), node('Connections', kids=[node('Connect', 'OO', 'Box\0\x01Model', 'Scene\0\x01Model'), node('Connect', 'OO', 'Red\0\x01Material', 'Box\0\x01Model')])]
        want = [metres(put(mul(shift((5, 20, 3)), turn((0, 90, 0))), [100 * x for x in p])) for p in CUBE]
        for data in (binary(tree, 6100), text(tree)):
            got = s.load(data); s.assertEqual(list(got), ['Box']); s.near([c[0] for c in got['Box'][0]], want); s.near([got['Box'][1]['pbrMetallicRoughness']['baseColorFactor'][:3]], [(0.5, 0.25, 0.125)])

    def test_axes_and_units(s):
        for axes, unit, to in (((1, 1, 2, 1, 0, 1), 1, lambda x, y, z: (x, -z, y)), ((2, 1, 1, -1, 0, 1), 100, lambda x, y, z: (100 * x, 100 * y, 100 * z)), ((1, 1, 2, -1, 0, -1), 2.54, lambda x, y, z: (-2.54 * x, 2.54 * z, 2.54 * y)), ((0, 1, 2, 1, 1, -1), 1, lambda x, y, z: (-y, -z, x))):
            j = Scene(axes, unit); j.shape(j.model('Box'), [(100 * x, 200 * y, 300 * z) for x, y, z in CUBE]); got = s.load(j)['Box']
            s.near([c[0] for c in got[0]], [tuple(v / 100 for v in to(100 * x, 200 * y, 300 * z)) for x, y, z in CUBE]); s.assertGreater(s.outward(got), 0, axes)

    def test_hierarchy_pivots_and_rotation_orders(s):
        v = dict(t=(3, 5, 7), r=(20, 35, -50), s=(1.5, 0.5, 2), pre=(10, -30, 15), post=(25, 5, -12), ro=(1, 2, 3), rp=(4, -1, 2), so=(-2, 1, 1), sp=(1, 3, -2), gt=(0.5, 0.25, -1), gr=(40, 10, 5), gs=(2, 1, 0.5))
        up = mul(shift((-4, 2, 9)), mul(turn((0, 60, 30)), size((2, 2, 2))))
        for k, order in enumerate(ORDERS):
            own = product(shift(v['t']), shift(v['ro']), shift(v['rp']), turn(v['pre']), turn(v['r'], order), turn(v['post'], back=True), shift(v['rp'], -1), shift(v['so']), shift(v['sp']), size(v['s']), shift(v['sp'], -1))
            lay = product(shift(v['gt']), turn(v['gr']), size(v['gs'])); j = Scene(); f = lambda n: tuple(float(x) for x in v[n])
            root = j.model('Root', sort='Null', Lcl_Translation=(-4.0, 2.0, 9.0), Lcl_Rotation=(0.0, 60.0, 30.0), Lcl_Scaling=(2.0, 2.0, 2.0))
            more = dict(RotationActive=1, RotationOrder=k, Lcl_Translation=f('t'), Lcl_Rotation=f('r'), Lcl_Scaling=f('s'), PreRotation=f('pre'), PostRotation=f('post'), RotationOffset=f('ro'), RotationPivot=f('rp'), ScalingOffset=f('so'), ScalingPivot=f('sp'))
            j.shape(j.model('Box', root, GeometricTranslation=f('gt'), GeometricRotation=f('gr'), GeometricScaling=f('gs'), **more)); low = j.model('Low', root, **more); j.shape(j.model('Leaf', low, Lcl_Translation=(1.0, 0.0, 0.0)))
            got = s.load(j); s.near([c[0] for c in got['Box'][0]], [metres(put(product(up, own, lay), p)) for p in CUBE]); s.near([c[0] for c in got['Leaf'][0]], [metres(put(product(up, own, shift((1, 0, 0))), p)) for p in CUBE])

    def test_a_mirrored_part_keeps_its_outside(s):
        j = Scene(); j.shape(j.model('Box', Lcl_Scaling=(-1.0, 1.0, 1.0))); s.assertGreater(s.outward(s.load(j)['Box']), 0)

    def test_uvs_by_every_mapping(s):
        corners = [i for f in SIDES for i in f]; uv = lambda i: (0.1 * i, 1 - 0.07 * i); flat = lambda ids: [x for i in ids for x in uv(i)]; quads = list(range(6))
        for name, values, by, index, want in (('corner', flat(corners), 'ByPolygonVertex', None, lambda c, p: uv(corners[c])), ('corner listed', flat(range(8)), 'ByPolygonVertex', corners, lambda c, p: uv(corners[c])), ('point', flat(range(8)), 'ByVertice', None, lambda c, p: uv(corners[c])),
                                              ('point listed', flat(reversed(range(8))), 'ByVertex', list(reversed(range(8))), lambda c, p: uv(corners[c])), ('polygon', flat(quads), 'ByPolygon', None, lambda c, p: uv(p)), ('all', flat([3]), 'AllSame', None, lambda c, p: uv(3))):
            with s.subTest(name):
                j = Scene(); j.shape(j.model('Box'), [[100 * x for x in p] for p in CUBE], SIDES, layer('UV', 'UV', values, by, index))
                got = {(tuple(round(x, 4) for x in c[0]), tuple(round(x, 4) for x in c[1])) for c in s.load(j)['Box'][0]}; s.assertEqual(got, {(tuple(round(x, 4) for x in metres(CUBE[corners[c]], 1)), tuple(round(x, 4) for x in want(c, c // 4))) for c in range(24)})

    def test_polygons_with_notches(s):
        star = [(math.cos(i * math.pi / 5) * (100 if i % 2 == 0 else 35), math.sin(i * math.pi / 5) * (100 if i % 2 == 0 else 35), 0) for i in range(10)]; dart = [(0, 0, 0), (100, 50, 0), (0, 100, 0), (30, 50, 0)]
        for points in (star, dart):
            n = len(points); uvs = [x for p in points for x in (p[0] / 300 + 0.5, p[1] / 300 + 0.5)]; j = Scene(); j.shape(j.model('Flat'), points, [range(n)], layer('UV', 'UV', uvs, 'ByVertice'))
            got = s.load(j)['Flat'][0]; area = sum(math.dist((0, 0, 0), [(b[i] - a[i]) * (c[k] - a[k]) - (b[k] - a[k]) * (c[i] - a[i]) for i, k in ((1, 2), (2, 0), (0, 1))]) / 2 for a, b, c in ([got[i + k][0] for k in range(3)] for i in range(0, len(got), 3)))
            s.assertAlmostEqual(area, abs(sum(points[i][0] * points[(i + 1) % n][1] - points[i][1] * points[(i + 1) % n][0] for i in range(n))) / 2e4, 5)
            for at, t, _ in got:
                s.near([t], [(at[0] / 3 + 0.5, at[2] / 3 + 0.5)])

    def test_materials_by_polygon(s):
        j = Scene(); m = j.model('Box'); j.shape(m, CUBE, SIDES, node('LayerElementMaterial', 0, kids=[node('MappingInformationType', 'ByPolygon'), node('ReferenceInformationType', 'IndexToDirect'), node('Materials', Ints([0, 1, 0, 1, 1, 1]))]))
        for name, color in (('Red', (0.5, 0.1, 0.1)), ('Blue', (0.1, 0.1, 0.5))):
            j.link(j.add('Material', name, '', settings(DiffuseColor=color, DiffuseFactor=0.5, EmissiveColor=(0.0, 0.0, 0.0))), m)
        got = s.load(j); s.assertEqual({p[1]['name']: len(p[0]) for p in got.values()}, {'Red': 12, 'Blue': 24})
        s.near([p[1]['pbrMetallicRoughness']['baseColorFactor'][:3] for p in got.values()], [(0.25, 0.05, 0.05), (0.05, 0.05, 0.25)])

    def test_vertex_colours(s):
        colour = lambda k: [0.5, 0.0, 0.0, 1.0] if k < 3 else [0.0, 0.0, 1.0, 1.0]; kids = [node('MappingInformationType', 'ByPolygon'), node('ReferenceInformationType', 'Direct'), node('Colors', [x for k in range(6) for x in colour(k)])]
        j = Scene(); j.shape(j.model('Box'), CUBE, SIDES, node('LayerElementColor', 0, kids=kids)); got = s.load(j); s.assertEqual([len(p[0]) for p in got.values()], [18, 18])
        s.near([p[1]['pbrMetallicRoughness']['baseColorFactor'][:3] for p in got.values()], [(0.21404, 0, 0), (0, 0, 1)], 1e-3)

    def test_parent_scale_by_every_inherit_type(s):
        box = lambda got: [round(max(c[0][i] for c in got[0]) - min(c[0][i] for c in got[0]), 4) for i in range(3)]
        for kind, want in ((0, [3, 1, 2]), (1, [2, 1, 3]), (2, [1, 1, 1]), (None, [2, 1, 3])):
            j = Scene(unit=100); up = j.model('Up', sort='Null', Lcl_Scaling=(2.0, 3.0, 1.0)); j.shape(j.model('Box', up, Lcl_Rotation=(0.0, 0.0, 90.0), **({} if kind is None else dict(InheritType=kind)))); s.assertEqual(box(s.load(j)['Box']), want, kind)
        turned = lambda *ms: product(*ms); a, b, c = turn((0, 0, 30)), turn((0, 0, 20)), turn((0, 0, 50)); small, tall = size((2, 3, 1)), size((1, 4, 1))
        for kinds, want in (((0, 0), turned(a, b, c, small, tall)), ((2, 2), turned(a, b, c)), ((0, 2), turned(a, b, c, small)), ((2, 1), turned(a, b, tall, c)), ((2, 0), turned(a, b, c, tall))):
            j = Scene(unit=100); g = j.model('G', sort='Null', Lcl_Scaling=(2.0, 3.0, 1.0), Lcl_Rotation=(0.0, 0.0, 30.0)); m = j.model('M', g, 'Null', Lcl_Scaling=(1.0, 4.0, 1.0), Lcl_Rotation=(0.0, 0.0, 20.0), InheritType=kinds[0]); j.shape(j.model('Box', m, Lcl_Rotation=(0.0, 0.0, 50.0), InheritType=kinds[1]))
            s.near([c[0] for c in s.load(j)['Box'][0]], [metres(put(want, p), 1) for p in CUBE])

    def test_pre_rotation_counts_unless_it_is_switched_off(s):
        for value, on in ((None, True), (1, True), (True, True), (0, False), (False, False)):
            j = Scene(unit=100); j.shape(j.model('Box', PreRotation=(90.0, 0.0, 0.0), **({} if value is None else dict(RotationActive=value)))); want = [metres(put(turn((90, 0, 0)) if on else ONE, p), 1) for p in CUBE]
            for way in (binary, text):
                with s.subTest(value=value, way=way.__name__):
                    s.near([c[0] for c in s.load(way(j.tree()))['Box'][0]], want)
        j = Scene(unit=100); j.shape(j.model('Box', PreRotation=(90.0, 0.0, 0.0))); tree = j.tree(); tree.insert(3, node('Definitions', kids=[node('ObjectType', 'Model', kids=[node('PropertyTemplate', 'FbxNode', kids=[settings(RotationActive=0)])])]))
        s.near([c[0] for c in s.load(binary(tree))['Box'][0]], [metres(p, 1) for p in CUBE])

    def test_a_picture_on_the_line_after_its_comma(s):
        data = text(s.painted('no.png', png()).tree()); k = data.index(b'Content: "'); end = data.index(b'"', k + 10); code = data[k + 10:end]
        for own in (b'Content: , "' + code + b'"', b'Content: ,\n\t\t"' + code + b'"', b'Content: ,\r\n\t\t"' + code[:40] + b'",\r\n\t\t"' + code[40:] + b'"'):
            got = s.load(data[:k] + own + data[end + 1:])['Box']; s.assertIn('baseColorTexture', got[1]['pbrMetallicRoughness']); s.assertEqual(s.picture(), 90)
        got = s.load(data[:k] + b'Content: ,' + data[end + 1:])['Box']; s.assertNotIn('baseColorTexture', got[1]['pbrMetallicRoughness'])

    def picture(s):
        """The shade that png() was given for the picture on the part."""
        g = Glb(s.d + '/o.glb'); v = g.j['bufferViews'][g.j['images'][0]['bufferView']]; d = g.bin[v.get('byteOffset', 0):][:v['byteLength']]; k = d.index(b'IDAT'); return zlib.decompress(d[k + 4:k + 4 + struct.unpack_from('>I', d, k - 4)[0]])[1]

    def test_the_picture_at_the_path_it_says_goes_first(s):
        for path in ('maps/face.png', 'maps\\face.png', 'C:\\work\\maps\\face.png'):
            s.file(png(10), 'face.png'); s.file(png(200), 'maps/face.png'); s.load(s.painted(path)); s.assertEqual(s.picture(), 200, path)
        os.remove(s.d + '/maps/face.png'); s.load(s.painted('maps/face.png')); s.assertEqual(s.picture(), 10)

    def test_opacity(s):
        for more, want in ((dict(Opacity=0.0), 0), (dict(Opacity=0.25), 0.25), (dict(Opacity=1.0), 1), (dict(TransparencyFactor=0.75, TransparentColor=(1.0, 1.0, 1.0)), 0.25), (dict(TransparencyFactor=1.0, TransparentColor=(0.0, 0.0, 0.0)), 1), (dict(TransparencyFactor=1.0), 1)):
            j = Scene(); m = j.model('Box'); j.shape(m); j.link(j.add('Material', 'Clear', '', settings(**more)), m); s.assertAlmostEqual(s.load(j)['Box'][1]['pbrMetallicRoughness']['baseColorFactor'][3], want, 5, more)

    def test_normals_that_are_lost_are_told_once(s):
        for n, told in (((0.6, 0.0, 0.8), 1), ((0.0, 0.0, 1.0), 0)):
            j = Scene(unit=100)
            for name in ('One', 'Two'):
                j.shape(j.model(name, Lcl_Scaling=(1.0, 2.0, 1.0)), [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [range(4)], layer('Normal', 'Normals', list(n) * 4, 'ByPolygonVertex'))
            s.load(j); s.assertEqual(len([w for w in s.warn if 'normals' in w]), told, s.warn)

    def painted(s, path, content=None):
        j = Scene(); m = j.model('Box'); j.shape(m, CUBE, SIDES, layer('UV', 'UV', [x for p in CUBE for x in p[:2]], 'ByVertice')); k = j.add('Material', 'Skin', '', settings(DiffuseColor=(0.2, 0.3, 0.4))); j.link(k, m)
        t = j.add('Texture', 'Map', '', node('FileName', path), node('RelativeFilename', path)); j.link(t, k, 'DiffuseColor'); v = j.add('Video', 'Clip', 'Clip', node('FileName', path), *([node('Content', content)] if content else [])); j.link(v, t); return j

    def test_pictures(s):
        far = 'C:\\Users\\someone\\Desktop\\pack\\Skin Map.png'
        for name, data, where in (('in the file', binary(s.painted(far, png()).tree()), None), ('in a text file', text(s.painted(far, png()).tree()), None), ('beside it', binary(s.painted(far).tree()), 'Skin Map.png'), ('in textures', binary(s.painted('/home/x/Skin Map.png').tree()), 'textures/Skin Map.png'), ('where it says', text(s.painted('maps\\deep\\Skin Map.png').tree()), 'maps/deep/Skin Map.png')):
            with s.subTest(name):
                shutil.rmtree(s.d); os.mkdir(s.d)
                if where:
                    s.file(png(), where)
                got = s.load(data)['Box']; s.assertIn('baseColorTexture', got[1]['pbrMetallicRoughness']); s.assertEqual(got[1]['pbrMetallicRoughness']['baseColorFactor'][:3], [1, 1, 1]); s.assertEqual(s.warn, [])
        shutil.rmtree(s.d); os.mkdir(s.d); got = s.load(s.painted(far))['Box']; s.assertNotIn('baseColorTexture', got[1]['pbrMetallicRoughness']); s.assertIn('pictures of the file are left out', s.warn[0])
        os.mkdir(s.d + '/in'); s.file(png(), 'secret.png'); s.file(s.painted('../secret.png'), 'in/a.fbx'); s.assertNotIn('baseColorTexture', s.load(name='in/a.fbx')['Box'][1]['pbrMetallicRoughness'])

    def test_smoothing(s):
        n = 8; ring = [(math.cos(2 * math.pi * k / n), y, math.sin(2 * math.pi * k / n)) for y in (0, 2) for k in range(n)]; faces = [(k, n + k, n + (k + 1) % n, (k + 1) % n) for k in range(n)]
        for soft in (True, False):
            normals = [x for f in faces for i in f for x in ((ring[i][0], 0, ring[i][2]) if soft else [sum(ring[q][a] for q in (f[0], f[3])) / (2 * math.cos(math.pi / n)) for a in (0,)] + [0.0, (ring[f[0]][2] + ring[f[3]][2]) / (2 * math.cos(math.pi / n))])]
            for name, l in (('normals', layer('Normal', 'Normals', [float(x) for x in normals], 'ByPolygonVertex')), ('groups', layer('Smoothing', 'Smoothing', Ints([1] * n if soft else [1 << k for k in range(n)]), 'ByPolygon'))):
                with s.subTest(name, soft=soft):
                    j = Scene(unit=100); j.shape(j.model('Tube'), ring, faces, l); got = s.load(j)['Tube'][0]
                    off = max(math.degrees(math.acos(min(1, (c[0][0] * c[2][0] + c[0][1] * c[2][1])))) for c in got); s.assertAlmostEqual(off, 0 if soft else 180 / n, 1)

    def test_broken_files_are_refused(s):
        j = Scene(); j.shape(j.model('Box')); whole = binary(j.tree()); s.assertIn('empty, broken or cut short', s.fails(b'')); s.assertIn('no FBX file', s.fails(b'hello')); s.assertIn('7.4', s.fails(whole[:23] + struct.pack('<I', 9000) + whole[27:]))
        def swapped(name, value):
            k = Scene(); k.shape(k.model('Box')); kids = k.things[1][2]; kids[:] = [node(name, value) if x[0] == name else x for x in kids]; return binary(k.tree())
        bomb = lambda n, z, kind=b'd': Raw(kind + struct.pack('<III', n, 1, len(z)) + z)
        for data in (swapped('Vertices', bomb(0xffffffff, zlib.compress(bytes(100)))), swapped('Vertices', bomb(1 << 28, zlib.compress(bytes(1 << 24)))), swapped('PolygonVertexIndex', bomb(1 << 30, zlib.compress(bytes(1 << 22)), b'i')), whole[:len(whole) // 2], text(j.tree())[:600]):
            s.assertIn('broken or cut short', s.fails(data))
        s.assertIn('broken', s.fails(text([node('FBXHeaderExtension')]) + b'A: {' * 100000)); s.assertIn('missing vertex', s.fails(swapped('PolygonVertexIndex', Ints([0, 1, -100]))))
        k = Scene(); a = k.model('A'); b = k.model('B', a); k.link(a, b); k.shape(a); s.fails(k); k = Scene(); a = k.model('A'); k.shape(a, [(float('nan'), 0, 0)] + CUBE[1:]); s.assertIn('finite', s.fails(k))

    def test_damaged_bytes_do_not_crash_it(s):
        j = s.painted('a.png', png()); rig(j); wild = random.Random(5); files = []
        for data in (binary(j.tree()), binary(j.tree(), 7700, False), text(j.tree())):
            for _ in range(60):
                b = bytearray(data); cut = wild.random() < 0.2
                for _ in range(wild.choice((1, 3, 12))):
                    b[wild.randrange(len(b))] = wild.choice((0, 255, wild.randrange(256)))
                files.append(bytes(b[:wild.randrange(len(b))] if cut else b))

        def one(k):
            s.file(files[k], '%d.fbx' % k); return k, s.start('load("%d.fbx", parts=true)\n' % k, '%d.glb' % k)
        with ThreadPoolExecutor(2) as e:
            for k, r in e.map(one, range(len(files))):
                s.assertIn(r.returncode, (0, 1), (k, r.stderr)); json.loads(r.stdout)

    def quick(s, tree, src='load("a.fbx", parts=true)\n', most=30):
        """Files that ask for far more work than is in them: an answer soon, whatever it is."""
        s.file(binary(tree.tree() if isinstance(tree, Scene) else tree))
        with open(s.d + '/a.pipe', 'w') as f:
            f.write(src)
        r = subprocess.run([BLEEDNER, 'eval', '--json', '--out', 'o.glb', 'a.pipe'], cwd=s.d, capture_output=True, text=True, timeout=most); s.assertIn(r.returncode, (0, 1), r.stderr)

    def test_one_mesh_with_very_much_beside_it_for_many_parts(s):
        j = Scene(); g = j.add('Geometry', '', 'Mesh', *[node('q')] * 100000, node('Vertices', [0.0] * 9), node('PolygonVertexIndex', Ints([0, 1, -3])))
        for i in range(10000):
            j.link(g, j.model('m%d' % i))
        s.quick(j)

    def test_long_names_and_settings_for_many_parts(s):
        n = 2000; tri = [(0, 0, 0), (1, 0, 0), (0, 1, 0)]
        j = Scene(); j.shape(j.model('n' * 2000000), tri, [(0, 1, 2)] * n, layer('Material', 'Materials', Ints(range(n)), 'ByPolygon')); m = j.things[0][1][0]
        for i in range(n):
            j.link(j.add('Material', 'M%d' % i, ''), m)
        s.quick(j)
        j = Scene(); g = j.shape(j.model('x'), tri, [(0, 1, 2)])
        for i in range(n):
            j.link(g, j.model('m%d' % i))
        t = j.tree(); t.insert(3, node('Definitions', kids=[node('ObjectType', 'Model', kids=[node('PropertyTemplate', 'FbxNode', kids=[node('Properties70', kids=[node('P', *[True] * 300000)] * 8)])])])); s.quick(t)

    def test_links_without_end(s):
        j = Scene(); m = j.model('Box'); n = 2000; j.shape(m, CUBE[:3], [(0, 1, 2)] * n, layer('Material', 'Materials', Ints(range(n)), 'ByPolygon'), layer('UV', 'UV', [0.5] * 6 * n, 'ByPolygonVertex')); t = j.add('LayeredTexture', 'T', ''); v = j.add('Video', 'V', 'Clip')
        for i in range(60000):
            j.link(v, t)
        for i in range(n):
            a = j.add('Material', 'M%d' % i, ''); j.link(a, m); j.link(t, a, 'DiffuseColor')
        s.quick(j)
        j = Scene(); st = j.add('AnimationStack', 'Take', ''); l = j.add('AnimationLayer', 'L', ''); j.link(l, st); c = j.add('AnimationCurveNode', 'T', ''); j.link(c, l); k = j.add('AnimationCurve', '', '', node('KeyTime', Longs([0])), node('KeyValueFloat', Floats([1.0])))
        for i in range(30000):
            j.link(k, c, 'd|X')
        for i in range(2000):
            j.link(c, j.model('m%d' % i, sort='LimbNode'), 'Lcl Translation')
        s.quick(j, 'r = skeleton("a.fbx")\nbox(1)\n')

    def test_corners_of_a_picture_are_finite(s):
        for x in (math.nan, math.inf, -math.inf, 1e200):
            j = Scene(); j.shape(j.model('Box'), CUBE, SIDES, layer('UV', 'UV', [x, 0.5] * 24, 'ByPolygonVertex')); got = s.load(j)['Box'][0]
            s.assertTrue(all(math.isfinite(v) for c in got for v in c[1] or ()), x)

    def test_other_formats_stay_as_they_are(s):
        s.file(b'v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n', 'a.obj'); got = s.load(name='a.obj'); s.near([c[0] for c in got['a'][0]], [(0, 0, 0), (1, 0, 0), (0, 1, 0)])
        s.file(b'x', 'a.max'); r = s.start('load("a.max")\n', 'o.glb'); s.assertEqual(r.returncode, 1); s.assertIn('unsupported mesh format', r.stdout)


def rig(j, order=0, curved=False):
    """A strip 2 high on two bones, and a clip that turns the upper one by 90 degrees in a second."""
    points = [(x, 0.5 * y, 0) for y in range(5) for x in (-10, 10)]; points = [(x, 100 * y, 0) for x, y, _ in points]; faces = [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(4)]
    low = j.model('Low', sort='LimbNode', Lcl_Translation=(0.0, 10.0, 0.0)); high = j.model('High Bone', low, 'LimbNode', RotationActive=1, RotationOrder=order, PreRotation=(0.0, 30.0, 0.0), Lcl_Translation=(0.0, 90.0, 0.0))
    body = j.model('Strip'); g = j.shape(body, points, faces); skin = j.add('Deformer', '', 'Skin'); j.link(skin, g); flat = lambda m: [float(m[r][c]) for c in range(4) for r in range(4)]
    for bone, at, share in ((low, shift((0, 10, 0)), lambda y: 1 - y / 200), (high, mul(shift((0, 100, 0)), turn((0, 30, 0))), lambda y: y / 200)):
        w = [(i, share(p[1])) for i, p in enumerate(points) if share(p[1]) > 0]; back = mul(turn((0, 30, 0), back=True), shift((0, -100, 0))) if bone == high else shift((0, -10, 0))
        c = j.add('Deformer', '', 'Cluster', node('Indexes', Ints(i for i, _ in w)), node('Weights', [float(x) for _, x in w]), node('Transform', flat(back)), node('TransformLink', flat(at)), cls='SubDeformer'); j.link(c, skin); j.link(bone, c)
    stack = j.add('AnimationStack', 'Armature|Bend', '', node('Properties70', kids=[setting('LocalStart', Long(0)), setting('LocalStop', Long(SECOND))]), cls='AnimStack'); l = j.add('AnimationLayer', 'Base', '', cls='AnimLayer'); j.link(l, stack)
    n = j.add('AnimationCurveNode', 'R', '', settings(d__X=0.0, d__Y=0.0, d__Z=0.0), cls='AnimCurveNode'); j.link(n, l); j.link(n, high, 'Lcl Rotation')
    keys = [node('KeyTime', Longs([0, SECOND])), node('KeyValueFloat', Floats([0.0, 90.0]))]
    if curved:
        keys += [node('KeyAttrFlags', Ints([8 | 0x400])), node('KeyAttrDataFloat', Floats([0.0, 180.0, 0.0, 0.0])), node('KeyAttrRefCount', Ints([2]))]
    j.link(j.add('AnimationCurve', '', '', *keys, cls='AnimCurve'), n, 'd|X')
    still = j.add('AnimationCurveNode', 'S', '', settings(d__X=1.0, d__Y=1.0, d__Z=1.0), cls='AnimCurveNode'); j.link(still, l); j.link(still, low, 'Lcl Scaling'); return points


def elem(j, kind, n=0):
    return [x for x in j.things if x[0] == kind][n]


def keys(j, times, values, flags=4, data=(0.0, 0.0, 0.0, 0.0), second=SECOND):
    elem(j, 'AnimationCurve')[2][:] = [node('KeyTime', Longs(int(t * second) for t in times)), node('KeyValueFloat', Floats(values)), node('KeyAttrFlags', Ints([flags])), node('KeyAttrDataFloat', Floats(data)), node('KeyAttrRefCount', Ints([len(times)]))]


def skinned(j, name, points, faces, bone, n=0):
    """One more mesh, all of it on that bone: 0 is the lower one."""
    m = j.model(name); g = j.shape(m, points, faces); skin = j.add('Deformer', '', 'Skin'); j.link(skin, g); own = [x for x in j.things if x[1][2] == 'Cluster'][bone]
    c = j.add('Deformer', '', 'Cluster', node('Indexes', Ints(range(len(points)))), node('Weights', [1.0] * len(points)), *[k for k in own[2] if k[0].startswith('Transform')], cls='SubDeformer'); j.link(c, skin); j.link(elem(j, 'Model', bone)[1][0], c)


class Rigged(Fbx):
    def moved(s, clip, t, src='a.fbx'):
        """The points of the file at that time, as pictures of it have them: a still of one frame."""
        r = s.start('clips("%s")\nrig = skeleton("%s")\np = motion(rig, "%s", clip=clip)\nload("%s", parts=true) | bind(p)\n' % ((src,) * 4), 'm.glb'); s.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        s.warn = json.loads(r.stdout).get('warnings', []); g = Glb(s.d + '/m.glb'); a = next(a for a in g.j['animations'] if a['name'] == clip); nodes = g.j['nodes']; up = {c: i for i, n in enumerate(nodes) for c in n.get('children', [])}; now = {}
        for c in a['channels']:
            k = a['samplers'][c['sampler']]; ts = [x[0] for x in g.acc(k['input'])]; vs = g.acc(k['output']); i = max([q for q, x in enumerate(ts) if x <= t + 1e-6] or [0]); e = min(i + 1, len(ts) - 1)
            x = 0 if k.get('interpolation') == 'STEP' or e == i else min(1, max(0, (t - ts[i]) / (ts[e] - ts[i]))); turns = c['target']['path'] == 'rotation'; sign = -1 if turns and sum(p * q for p, q in zip(vs[i], vs[e])) < 0 else 1
            v = [p * (1 - x) + q * x * sign for p, q in zip(vs[i], vs[e])]; now.setdefault(c['target']['node'], {})[c['target']['path']] = [q / math.hypot(*v) for q in v] if turns else v

        def world(i):
            n = {**nodes[i], **now.get(i, {})}; x, y, z, w = n.get('rotation', (0, 0, 0, 1)); k = n.get('scale', (1, 1, 1))
            q = [[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y), 0], [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x), 0], [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y), 0], [0, 0, 0, 1]]
            m = product(shift(n.get('translation', (0, 0, 0))), q, size(k)); return mul(world(up[i]), m) if i in up else m
        out = []
        for n in nodes:
            if 'skin' in n:
                k = g.j['skins'][n['skin']]; binds = g.acc(k['inverseBindMatrices']); moves = [mul(world(j), [[m[c * 4 + r] for c in range(4)] for r in range(4)]) for j, m in zip(k['joints'], binds)]; p = g.j['meshes'][n['mesh']]['primitives'][0]['attributes']
                for v, js, ws in zip(g.acc(p['POSITION']), g.acc(p['JOINTS_0']), g.acc(p['WEIGHTS_0'])):
                    full = sum(ws); to = [put(moves[j], v) for j in js]; out.append(tuple(sum(w * q[c] for w, q in zip(ws, to)) / full for c in range(3)))
        s.names = [nodes[j]['name'] for j in g.j['skins'][0]['joints']]; s.clips = [a['name'] for a in g.j['animations']]
        return [(x, -z, y) for x, y, z in out]

    def test_bones_weights_and_clips(s):
        for order, curved, way in ((0, False, binary), (4, True, binary), (0, True, text)):
            with s.subTest(order=order, curved=curved):
                j = Scene(); points = rig(j, order, curved); s.file(way(j.tree()))
                for t in (0, 1 / 3, 1):
                    angle = 90 * (t * t if curved else t); up = product(shift((0, 100, 0)), turn((0, 30, 0)), turn((angle, 0, 0)), turn((0, 30, 0), back=True), shift((0, -100, 0)))
                    want = [tuple(a * (1 - p[1] / 200) + b * p[1] / 200 for a, b in zip(p, put(up, p))) for p in points]; s.near(s.moved('Bend', t), [metres(p) for p in want], 2e-3)
                s.assertEqual(s.names, ['Low', 'High Bone']); s.assertEqual(s.clips, ['Bend']); s.assertEqual(s.warn, [])

    def angle(s, t, src='a.fbx'):
        """How far the upper bone of rig() is turned at that time, which a still of the time shows."""
        r = s.start('rig = skeleton("%s")\np = motion(rig, "%s", t=%r, clip="Bend")\na = box(0.1, at=(0, 0, 1)) | bind(p, "High_Bone")\nb = box(0.1, at=(0, 0, 2)) | bind(p, "High_Bone")\n' % (src, src, t), 'n.glb', '--scene'); s.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        parts = json.loads(r.stdout)['parts']; a, b = ([(x + y) / 2 for x, y in zip(parts[k]['bbox_min'], parts[k]['bbox_max'])] for k in 'ab'); d = [y - x for x, y in zip(a, b)]; return math.degrees(math.atan2(math.hypot(d[0], d[1]), d[2]))

    def bent(s, *more, way=binary, **rest):
        j = Scene(); rig(j); keys(j, *more, **rest); s.file(way(j.tree())); return j

    def length(s):
        r = s.start('clips("a.fbx")\nrig = skeleton("a.fbx")\np = motion(rig, "a.fbx", clip=clip)\nload("a.fbx", parts=true) | bind(p)\n', 'm.glb'); s.assertEqual(r.returncode, 0, r.stdout + r.stderr); return float(json.loads(r.stdout)['log'][0].split(': ')[1].split(' ')[0])

    def test_the_time_base_of_the_header(s):
        for version, base, second in ((1004, 0, 141120000), (1004, 1, 141120000), (1004, 127, SECOND), (1003, 0, SECOND), (1004, None, SECOND)):
            with s.subTest(version=version, base=base):
                j = Scene(); rig(j); keys(j, [0, 1], [0.0, 90.0], second=second); elem(j, 'AnimationStack')[2][0][2][:] = [setting('LocalStart', Long(0)), setting('LocalStop', Long(second))]
                tree = j.tree(); tree[0] = node('FBXHeaderExtension', kids=[node('FBXHeaderVersion', version), node('FBXVersion', 7700)] + ([] if base is None else [node('OtherFlags', kids=[node('TCDefinition', base)])]))
                s.file(binary(tree, 7700)); s.assertAlmostEqual(s.length(), 1, 4); s.assertAlmostEqual(s.angle(0.5), 45, 1)

    def test_slopes_in_text_are_the_bits_of_floats(s):
        s.assertIn(b'1127481344', text([node('KeyAttrDataFloat', Floats([0.0, 180.0, 0.0, 0.0]))]))
        for way in (binary, text):
            s.bent([0, 1], [0.0, 90.0], 1032, (0.0, 180.0, 0.0, 0.0), way=way); s.assertAlmostEqual(s.angle(0.5), 22.5, 1)

    def test_automatic_tangents(s):
        for flags, values, want in ((264, [0.0, 60.0, 90.0], 81.111), (264, [0.0, 60.0, 20.0], 62.963), (264 | 0x2000, [0.0, 60.0, 90.0], 75.556), (264 | 0x4000, [0.0, 60.0, 90.0], 81.111), (264 | 0x4000, [0.0, 60.0, 20.0], 49.63), (264 | 0x1000, [0.0, 60.0, 60.0], 60), (4, [0.0, 60.0, 90.0], 70)):
            s.bent([0, 0.25, 1], values, flags); s.assertAlmostEqual(s.angle(0.5), want, 1, (flags, values))

    def test_held_keys_jump_where_they_should(s):
        for flags, want in ((2, ((0, 0), (0.01, 0), (0.24, 0), (0.26, 60), (0.99, 60), (1, 90))), (258, ((0, 0), (0.01, 60), (0.24, 60), (0.26, 90), (0.99, 90), (1, 90)))):
            s.bent([0, 0.25, 1], [0.0, 60.0, 90.0], flags)
            for t, a in want:
                s.assertAlmostEqual(s.angle(t), a, 1, (flags, t))
        for flags, t, a in ((2, 0.99, 0), (2, 1, 90), (258, 0, 0), (258, 0.01, 90)):
            s.bent([0, 1], [0.0, 90.0], flags); s.assertAlmostEqual(s.angle(t), a, 1, (flags, t))

    def test_a_muted_layer_moves_nothing(s):
        for more, far in ((dict(Mute=0), 50), (dict(Mute=1), 0), (dict(Mute=True), 0), (dict(Weight=0.0), 0)):
            j = Scene(); rig(j); keys(j, [0, 1], [0.0, 90.0]); s.file(j); plain = s.moved('Bend', 0.5); l = j.add('AnimationLayer', 'Extra', '', settings(**more), cls='AnimLayer'); j.link(l, elem(j, 'AnimationStack')[1][0]); n = j.add('AnimationCurveNode', 'T', '', settings(d__X=0.0, d__Y=10.0, d__Z=0.0), cls='AnimCurveNode'); j.link(n, l); j.link(n, elem(j, 'Model')[1][0], 'Lcl Translation')
            j.link(j.add('AnimationCurve', '', '', node('KeyTime', Longs([0, SECOND])), node('KeyValueFloat', Floats([0.0, 100.0])), cls='AnimCurve'), n, 'd|X')
            for way in (binary, text):
                s.file(way(j.tree())); s.near(s.moved('Bend', 0.5), [(x + far / 100, y, z) for x, y, z in plain], 2e-3)

    def test_the_length_of_a_clip_is_that_of_its_stack(s):
        for times in ([0], [0.5], [1], [0, 0.5], [0, 2], [3, 4]):
            s.bent(times, [45.0] * len(times)); s.assertAlmostEqual(s.length(), 1, 4, times); s.assertAlmostEqual(s.angle(0.5), 45, 1)
        j = s.bent([0.5, 2.5], [0.0, 90.0]); elem(j, 'AnimationStack')[2][0][2].clear(); s.file(binary(j.tree())); s.assertAlmostEqual(s.length(), 2, 4)

    def weights(s, got=None):
        g = Glb(s.d + '/m.glb'); out = {}
        for n in g.j['nodes']:
            if 'skin' in n:
                a = g.j['meshes'][n['mesh']]['primitives'][0]['attributes']; names = [g.j['nodes'][k]['name'] for k in g.j['skins'][n['skin']]['joints']]
                out[n['name']] = {(tuple(round(100 * x) for x in p), tuple(sorted((names[j], round(w, 3)) for j, w in zip(js, ws) if w > 0.001))) for p, js, ws in zip(g.acc(a['POSITION']), g.acc(a['JOINTS_0']), g.acc(a['WEIGHTS_0']))}
        return out

    def test_meshes_in_one_place_keep_their_own_weights(s):
        quad = [(-10, 0, 0), (10, 0, 0), (10, 50, 0), (-10, 50, 0)]; strip = [(x, 50 * y, 0) for y in range(5) for x in (-10, 10)]; sides = [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(4)]
        for points, faces in ((quad, [range(4)]), (strip, sides)):
            with s.subTest(len(points)):
                j = Scene(); rig(j); skinned(j, 'Badge', points, faces, 1); skinned(j, 'Tag', points, faces, 0); s.file(j); s.moved('Bend', 0); got = s.weights(); s.assertEqual(sorted(got), ['Badge', 'Strip', 'Tag'])
                s.assertEqual({w for _, w in got['Badge']}, {(('High Bone', 1.0),)}); s.assertEqual({w for _, w in got['Tag']}, {(('Low', 1.0),)}); s.assertEqual({p[1]: dict(w).get('High Bone', 0) for p, w in got['Strip']}, {0: 0, 50: 0.25, 100: 0.5, 150: 0.75, 200: 1})

    def test_a_face_that_lies_otherwise_at_the_bind(s):
        j = Scene(); rig(j); flat = lambda m: [float(m[r][c]) for c in range(4) for r in range(4)]; clusters = [x for x in j.things if x[1][2] == 'Cluster']; low = next(k for k in clusters[0][2] if k[0] == 'Transform')
        skinned(j, 'Patch', [(0, 0, 0), (10, 0, 0), (10, 10, 0), (0, 10, 0)], [range(4)], 0); own = [x for x in j.things if x[1][2] == 'Cluster'][-1]; way = low[1][0]
        own[2][:] = [node('Indexes', Ints([0, 1, 3])), node('Weights', [1.0] * 3), node('Transform', way), *[k for k in own[2] if k[0] == 'TransformLink']]
        high = clusters[1]; c = j.add('Deformer', '', 'Cluster', node('Indexes', Ints([2])), node('Weights', [1.0]), node('Transform', flat(mul(turn((0, 30, 0), back=True), shift((-5, -105, 0))))), next(k for k in high[2] if k[0] == 'TransformLink'), cls='SubDeformer')
        j.link(c, [x for x in j.things if x[1][2] == 'Skin'][-1][1][0]); j.link(elem(j, 'Model', 1)[1][0], c); s.file(j); at = s.moved('Bend', 0); s.assertEqual(sorted(s.weights()), ['Patch', 'Strip']); s.assertLess(min(math.dist(p, (0.05, 0, 0.05)) for p in at), 1e-3)

    def test_bones_under_a_parent_whose_size_changes(s):
        for kind in (0, 2):
            j = Scene(); rig(j); keys(j, [0, 1], [0.0, 90.0]); elem(j, 'Model', 1)[2][1][2].append(setting('InheritType', kind)); n = elem(j, 'AnimationCurveNode', 1)[1][0]
            j.link(j.add('AnimationCurve', '', '', node('KeyTime', Longs([0, SECOND])), node('KeyValueFloat', Floats([1.0, 2.0])), cls='AnimCurve'), n, 'd|Y'); s.file(j); s.assertAlmostEqual(s.angle(0.5), 45, 1, kind); s.assertAlmostEqual(s.angle(1), 90, 1, kind)

    def test_a_plain_load_stays_a_still(s):
        j = Scene(); points = rig(j); got = s.load(j); s.near([c[0] for c in got['Strip'][0]], [metres(p) for p in points]); s.assertNotIn('skins', Glb(s.d + '/o.glb').j)

    def test_a_file_without_a_skin_has_no_skeleton(s):
        j = Scene(); j.shape(j.model('Box')); s.file(j); r = s.start('rig = skeleton("a.fbx")\n', 'o.glb'); s.assertEqual(r.returncode, 1); s.assertIn('no skeleton', r.stdout)


for name in [n for n in dir(Fbx) if n.startswith('test_') and n not in vars(Rigged)]:
    setattr(Rigged, name, None)


if __name__ == '__main__':
    unittest.main()
