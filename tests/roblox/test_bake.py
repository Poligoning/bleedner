#!/usr/bin/env python3
"""The pictures that eval --roblox makes of procedural materials: run with BLEEDNER=binary. Needs NumPy and Pillow."""
import io, json, os, pathlib, struct, subprocess, tempfile, unittest
import numpy as np
from PIL import Image
BLEEDNER = os.path.realpath(os.environ['BLEEDNER']) if 'BLEEDNER' in os.environ else 'bleedner'
os.environ.setdefault('BLEEDNER_CACHE', 'off')  # Else the tests fill the folder of who runs them; test_cache.py is for that.
CUT = 'p = box(1.1, 0.8, 0.9) - box(0.4, 2, 0.4, at=[0.1, 0, 0.2]) - cylinder(0.2, 3, at=[-0.3, 0, 0.1])'
SHAPES = {'box': 'p = box(1, 0.8, 0.9)', 'cylinder': 'p = cylinder(0.45, 1)', 'cuts': CUT, 'turned': CUT + ' | rot(20, 30, 40)'}


def bake(script, *more):
    """The one mesh of a script."""
    return scene(script, *more)[0]


def scene(script, *more):
    """Each mesh of a script: name, material, points, normals, UVs, triangles, pictures by what for; and the file."""
    with tempfile.TemporaryDirectory() as d:
        pathlib.Path(d, 'a.pipe').write_text(script + '\n')
        r = subprocess.run([BLEEDNER, 'eval', '--roblox', '--out', 'a.glb', *more, 'a.pipe'], cwd=d, capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        raw = pathlib.Path(d, 'a.glb').read_bytes()
    n = struct.unpack_from('<I', raw, 12)[0]; j = json.loads(raw[20:20 + n]); b = raw[28 + n:]
    def acc(i, t, k):
        a = j['accessors'][i]; v = j['bufferViews'][a['bufferView']]
        return np.frombuffer(b, t, a['count'] * k, v.get('byteOffset', 0) + a.get('byteOffset', 0)).reshape(-1, k)
    def pic(t):
        if t is None: return None
        v = j['bufferViews'][j['images'][j['textures'][t['index']]['source']]['bufferView']]
        return np.asarray(Image.open(io.BytesIO(b[v['byteOffset']:][:v['byteLength']])).convert('RGB')).astype(float)
    out = []
    for mesh in j['meshes']:
        p = mesh['primitives'][0]; at = p['attributes']; m = j['materials'][p['material']]; pbr = m['pbrMetallicRoughness']
        ix = acc(p['indices'], {5123: '<u2', 5125: '<u4'}[j['accessors'][p['indices']]['componentType']], 1).reshape(-1, 3).astype(int)
        out.append(dict(name=mesh['name'], mat=m, pos=acc(at['POSITION'], '<f4', 3), nrm=acc(at['NORMAL'], '<f4', 3), tri=ix, raw=raw, images=len(j.get('images', [])),
                        uv=acc(at['TEXCOORD_0'], '<f4', 2) if 'TEXCOORD_0' in at else None,
                        color=pic(pbr.get('baseColorTexture')), both=pic(pbr.get('metallicRoughnessTexture')), normal=pic(m.get('normalTexture'))))
    return out


def linear(c):
    c = c / 255
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def cover(g, n):
    """How deep each texel lies in the triangles of g, in their smallest weight (below 0: outside)."""
    best = np.full((n, n), -1.0); y, x = np.mgrid[0:n, 0:n] + 0.5
    for t in g['tri']:
        a, b, c = g['uv'][t] * n; d = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if abs(d) < 1e-9: continue
        u = ((x - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (y - a[1])) / d; v = ((b[0] - a[0]) * (y - a[1]) - (x - a[0]) * (b[1] - a[1])) / d
        best = np.maximum(best, np.minimum(np.minimum(u, v), 1 - u - v))
    return best


class Bake(unittest.TestCase):
    def test_normals_follow_the_height(self):
        """Noise from black to white shows its height as colour. The slopes of that along the picture, u right and v up, are
        what an OpenGL normal map has to say, on every piece however it is turned."""
        for name, s in SHAPES.items():
            for size in ('512',):
                g = bake(s + ' | mat("k", color=(0,0,0), color2=(1,1,1), shader="noise", scale=2, bump=40)', '--texture', size)
                n = g['color'].shape[0]; self.assertEqual(n, int(size)); h = linear(g['color'][..., 0])
                a, b, c = (g['pos'][g['tri'][:, k]] for k in range(3)); p, q, r = (g['uv'][g['tri'][:, k]] * n for k in range(3))
                wide = np.linalg.norm(np.cross(b - a, c - a), axis=1).sum() / abs((q - p)[:, 0] * (r - p)[:, 1] - (q - p)[:, 1] * (r - p)[:, 0]).sum()
                texel = wide ** 0.5 * 0.28  # studs to metres
                gx = np.gradient(h, axis=1) / texel; gy = -np.gradient(h, axis=0) / texel
                q = cover(g, n); inner = q > 0.02
                m = g['normal'] / 127.5 - 128 / 127.5; mx, my = m[..., 0] / m[..., 2], m[..., 1] / m[..., 2]
                k = 40 * 0.02
                # In fours: one step of the 8 bits of height is about as much as it changes from texel to texel.
                four = lambda x: x.reshape(n // 4, 4, n // 4, 4)
                inner = four(inner).all((1, 3))
                for got, want in ((mx, -k * gx), (my, -k * gy)):
                    got, want = four(got).mean((1, 3))[inner], four(want).mean((1, 3))[inner]
                    self.assertGreater(np.corrcoef(got, want)[0, 1], 0.97, name)
                    self.assertAlmostEqual((got * want).sum() / (want * want).sum(), 1, delta=0.06, msg=name)

    def test_uvs_and_filling(self):
        for name, s in SHAPES.items():
            g = bake(s + ' | mat("brick", bump=1)', '--texture', '256')
            self.assertGreaterEqual(g['uv'].min(), 1 / 256, name); self.assertLessEqual(g['uv'].max(), 1 - 1 / 256, name)
            # Nothing is left black, and the smaller copies have no colour that the part has not.
            q = cover(g, 256) >= 0; on = g['color'][q]
            self.assertGreaterEqual(g['color'].min(), on.min() - 1)
            small = g['color'].reshape(32, 8, 32, 8, 3).mean((1, 3))
            self.assertTrue((small >= on.min(0) - 1).all() and (small <= on.max(0) + 1).all(), name)

    def test_size_by_studs_and_pattern(self):
        for metres, want in ((1, 256), (2.5, 512), (5, 1024)):
            # As many as the size allows for what is fine, and fewer for what is soft.
            fine = f'p = box({metres}, 0.3, 0.3) | mat("k", color=(1,1,1), color2=(0,0,0), shader="checker", scale=20)'
            self.assertEqual(bake(fine)['color'].shape[0], want)
            soft = f'p = box({metres}, 0.3, 0.3) | mat("k", color=(1,1,1), color2=(0,0,0), shader="gradient")'
            self.assertLessEqual(bake(soft)['color'].shape[0], want // 2)

    def test_parts_share_sheets(self):
        many = '\n'.join(f'p{i} = box(1, 0.5, {0.5 + i * 0.05}, at=[{i * 2}, 0, 0]) | mat("k", color=({i * 0.1},0.5,0.2), color2=(0,0,0), shader="checker", scale=9)' for i in range(9))
        g = scene(many, '--scene'); self.assertEqual(len(g), 9); self.assertEqual(g[0]['images'], 1)
        n = g[0]['color'].shape[0]; self.assertLessEqual(n, 1024); q = np.zeros((n, n), int)
        for i, p in enumerate(g):
            on = cover(p, n) > 0.01; q += on
            # Each finds its own colours there.
            c = linear(p['color'][on]); self.assertAlmostEqual(c[:, 0].max(), linear(np.array(round(i * 0.1 * 255))), delta=0.02)
        self.assertEqual(q.max(), 1)

    def test_copies_are_made_once(self):
        one = 'a = box(1, 0.5, 0.4) | mat("k", color=(1,1,1), color2=(0,0,0), shader="noise", scale=6)\n'
        g = scene(one + 'inst(a, at=[(2,0,0),(4,1,0),(6,0,2)], name="b")\nc = a | rot(0,0,90) | move(0,3,0)', '--scene')
        self.assertEqual(g[0]['images'], 1); self.assertGreaterEqual(len(g), 4)
        for p in g[1:]:
            self.assertTrue(np.allclose(sorted(map(tuple, p['uv'])), sorted(map(tuple, g[0]['uv'])), atol=1e-6))
        # Dirt goes by the place, so copies differ.
        g = scene('a = box(2, 2, 2) | mat("concrete", grime=1)\nb = a | move(5,0,0)', '--scene')
        self.assertFalse(np.allclose(sorted(map(tuple, g[0]['uv'])), sorted(map(tuple, g[1]['uv']))) and g[0]['images'] == 1)

    def test_same_bytes(self):
        s = CUT + ' | mat("marble", wear=0.5)\nrender(threads=%d)'
        a = [bake(s % t, '--texture', '256')['raw'] for t in (1, 8, 8)]
        self.assertEqual(a[0], a[1]); self.assertEqual(a[1], a[2])

    def test_flat_maps_are_left_out(self):
        for m in ('mat("k", color=(0.2,0.5,0.7))', 'mat("plastic", color=(0.2,0.5,0.7))', 'mat("steel")'):
            g = bake(f'p = box(1,1,1) | {m}')
            self.assertIsNone(g['color']); self.assertIsNone(g['normal']); self.assertIsNone(g['both'])
        g = bake('p = box(1,1,1) | mat("k", color=(1,0,0), color2=(0,0,1), shader="checker", metallic=0.25, roughness=0.4)')
        self.assertIsNone(g['normal']); self.assertIsNone(g['both'])
        p = g['mat']['pbrMetallicRoughness']
        self.assertAlmostEqual(p['metallicFactor'], 0.25, 3); self.assertAlmostEqual(p['roughnessFactor'], 0.4, 3)
        self.assertEqual(p.get('baseColorFactor', [1, 1, 1, 1]), [1, 1, 1, 1])
        # Red and blue as they are, with no light on them.
        for c in ((255, 0, 0), (0, 0, 255)):
            self.assertTrue((g['color'] == c).all(2).any())

    def test_wear_changes_the_gloss(self):
        g = bake('p = box(1,1,1) | mat("k", color=(0.5,0.5,0.5), roughness=0.3, metallic=1, wear=1)', '--texture', '512')
        self.assertIsNotNone(g['both']); r = g['both'][..., 1]
        self.assertGreater(r.max() - r.min(), 20); self.assertGreaterEqual(r.min(), 0.3 * 255 - 1)
        self.assertTrue((g['both'][..., 2] == 255).all())

    def test_uvs_that_overlap_are_made_anew(self):
        obj = 'v 0 0 0\nv 1 0 0\nv 0 1 0\nv 0 0 1\nvt 0 0\nvt 1 0\nvt 0 1\nf 1/1 3/2 2/3\nf 1/1 2/2 4/3\nf 2/1 3/2 4/3\nf 3/1 1/2 4/3\n'
        with tempfile.TemporaryDirectory() as d:
            pathlib.Path(d, 't.obj').write_text(obj)
            g = bake(f'p = load("{d}/t.obj") | mat("oak")', '--texture', '256')
        q = np.zeros((256, 256), int); y, x = np.mgrid[0:256, 0:256] + 0.5
        for t in g['tri']:
            one = dict(tri=[t], uv=g['uv']); q += cover(one, 256) > 0.01
        self.assertEqual(q.max(), 1)


if __name__ == '__main__':
    unittest.main()
