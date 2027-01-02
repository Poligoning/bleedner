#!/usr/bin/env python3
"""The baked pictures that eval --roblox keeps on disk: run with BLEEDNER=binary. Needs nothing but Python. Each test has a
folder of its own; the user's is never touched."""
import concurrent.futures, os, pathlib, re, shutil, stat, struct, subprocess, sys, tempfile, time, unittest, zlib
BLEEDNER = os.path.realpath(os.environ['BLEEDNER']) if 'BLEEDNER' in os.environ else shutil.which('bleedner')
SRC = pathlib.Path(__file__).resolve().parents[2] / 'src'
HEAD = b'bleedner-baked1\n'
LIMIT = 512 << 20
# Elsewhere a program knows only its path, and keeps nothing in the first seconds after it was put there.
LINUX = sys.platform.startswith('linux')
EXE = '.exe' if BLEEDNER and BLEEDNER.endswith('.exe') else ''
# A part whose pictures are kept raw for a shared sheet, one with UVs of its own (kept as PNGs), one with a glow, and one without pictures.
SCRIPT = '''units("stud")
small = box(2, 2, 2) | move(0, 0, 1) | mat("wood", color="#a8763e")
large = box(16, 1, 9) | unwrap() | move(0, 8, 5) | mat("brick", bump=1)
lit = box(6, 6, 9) | move(20, 0, 5) | mat("windows", lit=0.5, emissive=(1, 0.8, 0.5))
plain = box(1, 1, 1) | move(-5, 0, 1) | mat(color="#808080")
'''


def setUpModule():
    if not LINUX: time.sleep(max(0, min(11, os.stat(BLEEDNER).st_ctime + 11 - time.time())))


def png(path, color, n=16):
    """A picture with a pattern, of one size whatever the colour."""
    rows = b''.join(b'\0' + b''.join(bytes((color[0], color[1], (x * 16) ^ (y * 8) & 255)) for x in range(n)) for y in range(n))
    def chunk(k, d): return struct.pack('>I', len(d)) + k + d + struct.pack('>I', zlib.crc32(k + d))
    path.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', n, n, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(rows, 0)) + chunk(b'IEND', b''))


class Cache(unittest.TestCase):
    def setUp(s):
        t = tempfile.TemporaryDirectory(); s.addCleanup(t.cleanup)
        s.dir = pathlib.Path(t.name); s.kept = s.dir / 'kept'; s.n = 0

    def env(s, **more):
        e = {k: v for k, v in os.environ.items() if k not in ('BLEEDNER_CACHE', 'XDG_CACHE_HOME', 'HOME')}
        e.update({'BLEEDNER_CACHE': str(s.kept)} if not more else more)
        return e

    def run_it(s, *a, binary=None, **env):
        return subprocess.run([binary or BLEEDNER, *a], cwd=s.dir, env=s.env(**env), capture_output=True, text=True, timeout=120)

    def export(s, script=SCRIPT, *more, binary=None, **env):
        """The files that an export writes, and what it says."""
        s.n += 1; d = s.dir / f'o{s.n}'; d.mkdir()
        # Small pictures, as most tests are not about those; `None` for the usual sizes.
        more = [x for x in more if x] if '--texture' in more or None in more else ['--texture', '64', *more]
        (d / 'a.pipe').write_text(script)
        r = subprocess.run([binary or BLEEDNER, 'eval', '--roblox', '--out', 'a.glb', *more, 'a.pipe'], cwd=d, env=s.env(**env), capture_output=True, text=True, timeout=120)
        s.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return (d / 'a.glb').read_bytes(), (d / 'a.luau').read_bytes(), re.sub(r'[\d.]+ ?m?s\b', '', r.stdout), r.stderr

    def another(s, name, text):
        """The program with one other byte in a text of it, as another build would be."""
        raw = pathlib.Path(BLEEDNER).read_bytes(); at = raw.index(b'removed '); p = s.dir / (name + EXE)
        p.write_bytes(raw[:at] + text + raw[at + 1:]); p.chmod(0o755)
        # A Mac runs nothing whose signature is wrong.
        if sys.platform == 'darwin': subprocess.run(['codesign', '-s', '-', '-f', p], check=True, capture_output=True)
        return p

    def settle(s):
        if not LINUX: time.sleep(11)

    def seals(s):
        return {f.read_bytes()[24:56] for f in s.files()}

    def files(s):
        return sorted(s.kept.glob('*')) if s.kept.is_dir() else []

    def used(s, script, *more):
        """How many pictures an export baked anew: files that were not there."""
        old = set(s.files()); s.export(script, *more)
        return len(set(s.files()) - old)

    # -------------------------------------------------------------- the same bytes

    def test_same_bytes_empty_full_and_off(s):
        want = s.export(SCRIPT, '--no-cache', None)
        s.assertEqual(s.files(), [])
        s.assertEqual(s.export(SCRIPT, None), want); s.assertEqual(len(s.files()), 3)
        before = [(f, f.read_bytes(), f.stat().st_ino) for f in s.files()]
        s.assertEqual(s.export(SCRIPT, None), want)
        s.assertEqual([(f, f.read_bytes(), f.stat().st_ino) for f in s.files()], before, 'nothing is written anew')
        for how in ('off', '0'):
            s.assertEqual(s.export(SCRIPT, None, BLEEDNER_CACHE=how, HOME=str(s.dir)), want)
        s.assertFalse((s.dir / '.cache').exists())

    def test_what_is_kept_is_what_is_used(s):
        """A file with another picture and a right checksum shows: so the tests above do read the files."""
        want = s.export()
        for f in s.files():
            d = bytearray(f.read_bytes())
            if struct.unpack_from('<Q', d, 168)[0]:
                at = 240 + struct.unpack_from('<Q', d, 160)[0]
                d[at:at + 3000] = bytes(3000); d[16:24] = struct.pack('<Q', xxh64(d[24:])); f.write_bytes(d)
                s.assertNotEqual(s.export()[0], want[0]); return
        s.fail('no raw picture among the files')

    def test_damaged_files(s):
        want = s.export()
        good = {f: f.read_bytes() for f in s.files()}
        def sealed(d): d = bytearray(d); d[16:24] = struct.pack('<Q', xxh64(d[24:])); return bytes(d)
        def put(d, at, x): d = bytearray(d); struct.pack_into('<Q', d, at, x & (1 << 64) - 1); return sealed(d)
        bad = {'empty': lambda d: b'', 'head only': lambda d: d[:16], 'numbers only': lambda d: d[:240], 'cut': lambda d: d[:-1], 'longer': lambda d: d + b'x',
               'zeros': lambda d: bytes(len(d)), 'one bit': lambda d: d[:len(d) // 2] + bytes([d[len(d) // 2] ^ 1]) + d[len(d) // 2 + 1:], 'other head': lambda d: b'x' + d[1:],
               'huge size': lambda d: put(d, 56, 1 << 62), 'size 0': lambda d: put(d, 56, 0), 'other size': lambda d: put(d, 56, 64), 'kinds': lambda d: put(d, 64, 15), 'no kinds': lambda d: put(d, 64, 0),
               'kinds past 15': lambda d: put(d, 64, 1 << 40), 'own': lambda d: put(d, 72, 1), 'own 2': lambda d: put(d, 72, 2), 'nan': lambda d: put(d, 80, 0x7FF8 << 48), 'infinite': lambda d: put(d, 104, 0x7FF0 << 48),
               'uv nan': lambda d: put(d, 240, 0x7FF8 << 48), 'uv far': lambda d: put(d, 240, 0x7E << 56)}
        for i in range(10):
            bad[f'length {i} huge'] = lambda d, i=i: put(d, 160 + i * 8, (1 << 64) - 1)
            bad[f'length {i} less'] = lambda d, i=i: put(d, 160 + i * 8, struct.unpack_from('<Q', d, 160 + i * 8)[0] - 8)
        # Two lengths that are wrong by as much: the sum stays.
        bad['lengths moved'] = lambda d: put(put(d, 160, struct.unpack_from('<Q', d, 160)[0] + 24), 176, struct.unpack_from('<Q', d, 176)[0] - 24)
        for name, f in bad.items():
            with s.subTest(name):
                for p, d in good.items(): p.write_bytes(f(d))
                s.assertEqual(s.export(), want)
                s.assertEqual({p: p.read_bytes() for p in s.files()}, good, 'the good files are back')

    def test_links_and_odd_things_in_place_of_files(s):
        want = s.export(); names = s.files(); aim = s.dir / 'aim'; aim.write_bytes(b'mine')
        for make in (lambda p: p.symlink_to(aim), lambda p: p.mkdir(), lambda p: os.mkfifo(p), lambda p: p.symlink_to(s.dir / 'nowhere')):
            for p in names:
                if p.is_dir() and not p.is_symlink(): p.rmdir()
                elif p.exists() or p.is_symlink(): p.unlink()
                make(p)
            s.assertEqual(s.export(), want); s.assertEqual(aim.read_bytes(), b'mine'); s.assertFalse((s.dir / 'nowhere').exists())

    # -------------------------------------------------------------- what makes another picture

    def test_only_what_changed_is_baked(s):
        s.assertEqual(s.used(SCRIPT), 3)
        s.assertEqual(s.used(SCRIPT), 0)
        new = SCRIPT.replace('#a8763e', '#a8763f')
        s.assertEqual(s.used(new), 1)
        s.assertEqual(s.export(new), s.export(new, '--no-cache'))
        # Names, comments, and parts without pictures count for nothing.
        s.assertEqual(s.used(SCRIPT.replace('small', 'little').replace('#808080', '#818181') + '# more\n'), 0)

    def test_each_change_of_a_script_is_seen(s):
        """The same at the level of scripts as the test in keep.blood does for each field: a miss, and the right file."""
        part = 'p = box(3, 3, 3) | mat("brick", color="#a05040", color2="#c0b0a0", scale=4, bump=1, roughness=0.8, metallic=0, grime=0.2, dirt=0.1, wear=0.1, vary=0.1)'
        script = 'units("stud")\n' + part + '\n'
        s.assertEqual(s.used(script), 1)
        for old, new in (('3, 3, 3', '3, 3, 3.01'), ('3, 3, 3)', '3, 3, 3) | move(0, 0, 0.01)'), ('3, 3, 3)', '3, 3, 3) | rot(0, 0, 10)'), ('#a05040', '#a05041'), ('#c0b0a0', '#c0b0a1'), ('scale=4', 'scale=4.01'),
                         ('bump=1', 'bump=1.01'), ('roughness=0.8', 'roughness=0.81'), ('metallic=0', 'metallic=0.01'), ('grime=0.2', 'grime=0.21'), ('dirt=0.1', 'dirt=0.11'), ('wear=0.1', 'wear=0.11'),
                         ('vary=0.1', 'vary=0.11'), ('"brick"', '"wood"'), ('"brick"', '"brick", shader="noise"'), ('"stud"', '"m"')):
            with s.subTest(f'{old} -> {new}'):
                other = script.replace(old, new); s.assertNotEqual(other, script)
                want = s.export(other, '--no-cache'); s.assertEqual(s.used(other), 1); s.assertEqual(s.export(other), want)
        for more in (('--texture', '128'), ('--texture', '256'), ('--studs',)):
            with s.subTest(more):
                want = s.export(script, '--no-cache', *more); s.used(script, *more); s.assertEqual(s.export(script, *more), want)
        s.assertEqual(s.used(script, '--texture', '32'), 1)

    def test_a_photo_that_changed(s):
        """Boxed photos are baked. The same path with other bytes, of the same length and time, is another picture."""
        pic = s.dir / 'wall.png'; png(pic, (200, 40))
        script = f'p = box(1, 1, 1) | mat(color="#ffffff", texture="{pic}", tscale=1)\n'
        first = s.export(script, '--no-cache')
        n = s.used(script); s.assertEqual(n, 1, 'a boxed photo is baked'); s.assertEqual(s.export(script), first)
        t, size = pic.stat().st_mtime_ns, pic.stat().st_size
        png(pic, (200, 41)); os.utime(pic, ns=(t, t)); s.assertEqual(pic.stat().st_size, size)
        want = s.export(script, '--no-cache'); s.assertNotEqual(want[0], first[0])
        s.assertEqual(s.used(script), 1); s.assertEqual(s.export(script), want)

    def test_another_program(s):
        """The same program with one other byte takes nothing from the first."""
        want = s.export(); before = {f: f.read_bytes() for f in s.files()}
        programs = [(n, s.another(n, t)) for n, t in (('one', b'R'), ('two', b'S'))]; s.settle()
        for name, p in programs:
            s.assertEqual(s.export(binary=str(p)), want)
            now = {f: f.read_bytes() for f in s.files()}
            s.assertEqual(set(now), set(before)); s.assertTrue(all(now[f][24:56] != before[f][24:56] for f in now), name)
            s.assertEqual({f: d[56:] for f, d in now.items()}, {f: d[56:] for f, d in before.items()})

    def test_a_program_that_is_replaced_while_it_runs(s):
        """Its pictures may not count as those of the one that has its place now."""
        want = s.export(); old = s.another('here', b'R'); new = s.another('new', b'S'); s.settle()
        sealed = []
        for p in (old, new):
            shutil.rmtree(s.kept); s.assertEqual(s.export(binary=p), want); sealed.append(s.seals()); s.assertEqual(len(s.files()), 3)
        for how in ('moved', 'written'):
            shutil.rmtree(s.kept, ignore_errors=True); d = s.dir / how; d.mkdir(); here = d / ('here' + EXE); other = d / ('new' + EXE); shutil.copy(old, here); shutil.copy(new, other); s.settle()
            # It waits for its script, and has long looked where it is.
            r = subprocess.Popen([here, 'eval', '--roblox', '--texture', '64', '--out', 'a.glb', '-'], cwd=d, env=s.env(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            time.sleep(1)
            here.rename(d / ('away' + EXE))
            if how == 'moved': other.rename(here)
            else: shutil.copy(other, here)
            r.communicate(SCRIPT, timeout=60); s.assertEqual(r.returncode, 0)
            s.assertEqual((d / 'a.glb').read_bytes(), want[0]); s.assertFalse(s.seals() & sealed[1])
            s.assertEqual(s.seals(), sealed[0] if LINUX else set())

    @unittest.skipIf(LINUX, 'there the running file itself can be read')
    def test_a_program_that_was_just_put_there(s):
        want = s.export(SCRIPT, '--no-cache'); p = s.another('fresh', b'R'); s.assertEqual(s.export(binary=p), want); s.assertEqual(s.files(), [])
        s.settle(); s.assertEqual(s.export(binary=p), want); s.assertEqual(len(s.files()), 3)

    def test_the_key_names_every_field(s):
        """A new field of a material, a mesh or a photo has to be in keep.blood. (Without it the program does not compile either.)"""
        if not SRC.is_dir(): s.skipTest('no sources here')
        keep = (SRC / 'keep.blood').read_text(); keep = keep[:keep.index('// ------------------------------------------------------------------ tests')]
        ink = keep[keep.index('fn Ink.part('):keep.index('/// That part.')]; photo = keep[keep.index('fn photo('):keep.index('/// The program that runs')]
        mesh = (SRC / 'mesh.blood').read_text()
        def fields(name): return re.findall(r'^    pub (\w+):', re.search(r'^pub struct %s \{(.*?)^\}' % name, mesh, re.S | re.M)[1], re.M)
        # Parts with a skeleton, with layers or with a picture that goes round are not kept at all, and what morph() does is not in the pictures. The atlas is made from the layers.
        left = {'Material': {'name', 'boxes'}, 'Mesh': {'pivot'}, 'More': {'bind', 'form', 'over', 'lay', 'tile', 'under', 'atlas'}, 'Fur': set(), 'Img': set()}
        for name, out in left.items():
            s.assertGreater(len(fields(name)), 4 - 2 * (name == 'More'))
            for f in fields(name):
                s.assertEqual(bool(re.search(r'\.%s\b' % f, photo if name == 'Img' else ink)), f not in out, f'{name}.{f}')

    # -------------------------------------------------------------- the folder

    def test_where_and_whose(s):
        home = s.dir / 'home'; home.mkdir(); old = os.umask(0)
        try:
            s.export(HOME=str(home)); s.export(HOME=str(home), XDG_CACHE_HOME=str(home / 'xdg')); s.export(HOME=str(s.dir / 'h2'), XDG_CACHE_HOME='not/whole')
        finally: os.umask(old)
        all = (home / '.cache/bleedner', home / 'xdg/bleedner', s.dir / 'h2/.cache/bleedner') if LINUX else (home / 'Library/Caches/bleedner', s.dir / 'h2/Library/Caches/bleedner')
        for d in all:
            s.assertEqual(stat.S_IMODE(d.stat().st_mode), 0o700); s.assertEqual(stat.S_IMODE(d.parent.stat().st_mode), 0o700)
            s.assertEqual([stat.S_IMODE(f.stat().st_mode) for f in d.iterdir()], [0o600] * 3)

    def test_nothing_tells_of_the_user(s):
        s.export(SCRIPT.replace('small', 'secretname') + 'group("Hidden", ["secretname"])\n')
        for f in s.files():
            d = f.read_bytes(); s.assertRegex(f.name, r'^[0-9a-f]{64}\.bake$')
            for w in (b'secretname', b'Hidden', b'a.pipe', str(s.dir).encode(), b'wood', b'brick'): s.assertNotIn(w, d)

    def test_no_folder_is_no_error(s):
        want = s.export(SCRIPT, '--no-cache')
        s.assertEqual(s.export(PATH=''), want)
        file = s.dir / 'file'; file.write_text('x'); link = s.dir / 'link'; (s.dir / 'real').mkdir(); link.symlink_to(s.dir / 'real')
        for d in (file, file / 'below', link, '/proc/none', '/dev/null'):
            s.assertEqual(s.export(BLEEDNER_CACHE=str(d)), want, d)
        s.assertEqual(list((s.dir / 'real').iterdir()), [])
        if os.getuid():
            for mode in (0o000, 0o500, 0o300):
                s.kept.mkdir(exist_ok=True); s.kept.chmod(mode)
                try: s.assertEqual(s.export(), want)
                finally: s.kept.chmod(0o700)

    def test_a_full_disk(s):
        """A disk that takes no more than some bytes a file: the limit for files of the shell is as good."""
        want = s.export(SCRIPT, '--no-cache'); s.n += 1; d = s.dir / 'full'; d.mkdir(); (d / 'a.pipe').write_text(SCRIPT)
        # bash counts in KiB: enough for the GLB, which has small pictures, and not for what is kept of the raw ones.
        kib = len(want[0]) // 1024 + 1
        r = subprocess.run(['bash', '-c', f'trap "" XFSZ; ulimit -f {kib}; exec "$0" eval --roblox --texture 64 --out a.glb a.pipe', BLEEDNER], cwd=d, env=s.env(), capture_output=True, text=True)
        s.assertEqual(r.returncode, 0, r.stderr); s.assertEqual((d / 'a.glb').read_bytes(), want[0]); s.assertEqual(r.stderr, want[3])
        s.assertLess(len(s.files()), 3); s.assertEqual([f for f in s.files() if f.suffix != '.bake'], []); s.assertEqual(s.export(), want)

    # -------------------------------------------------------------- the limit

    def fake(s, i, size, used):
        """A file of ours that takes no room, `used` seconds ago."""
        p = s.kept / (f'{i:064x}.bake' if size else f'{i:064x}.{i:016x}.new')
        with open(p, 'wb') as f: f.write(HEAD); f.truncate(size or 1 << 20)
        t = os.stat(s.kept).st_mtime - used; os.utime(p, (t, t)); return p

    def total(s):
        return sum(f.stat().st_size for f in s.files())

    def test_the_limit(s):
        want = s.export(); mine = s.files(); s.assertEqual(len(mine), 3)
        fakes = [s.fake(i, 100 << 20, 10000 - i * 100) for i in range(8)]
        os.utime(mine[0], (1, 1))
        # One that is needed counts as used now; one that is new makes room.
        s.assertEqual(s.export(), want); s.assertGreater(mine[0].stat().st_mtime, 1e9)
        new = SCRIPT.replace('#a8763e', '#a8763f'); s.assertEqual(s.export(new), s.export(new, '--no-cache'))
        s.assertLessEqual(s.total(), LIMIT); s.assertEqual([f.exists() for f in fakes], [False] * 3 + [True] * 5); s.assertTrue(all(f.exists() for f in mine))

    def test_lengths_past_all_bounds(s):
        want = s.export(); fakes = []
        for i in range(4):
            p = s.fake(i, 1 << 20, 10000)
            try: os.truncate(p, (1 << 63) - 4096)
            except OSError: pass  # Not all disks have files so long.
            fakes.append(p)
        s.assertEqual(s.run_it('cache').returncode, 0)
        new = SCRIPT.replace('#a8763e', '#a8763f'); s.assertEqual(s.export(new), s.export(new, '--no-cache')); s.assertEqual(s.export(), want); s.assertLessEqual(s.total(), LIMIT)

    def test_what_a_stopped_run_left(s):
        s.export(); old = s.fake(1, 0, 7200); young = s.fake(2, 0, 60)
        s.export(SCRIPT.replace('#a8763e', '#a8763f')); s.assertFalse(old.exists()); s.assertTrue(young.exists())
        # What others have begun is not taken from them, and then there is no room.
        os.truncate(young, LIMIT); n = len(s.files()); want = s.export(SCRIPT.replace('#a8763e', '#a87640'))
        s.assertEqual(want, s.export(SCRIPT.replace('#a8763e', '#a87640'), '--no-cache')); s.assertTrue(young.exists()); s.assertEqual([f for f in s.files() if f.suffix == '.new'], [young])

    def test_many_at_once(s):
        """Eight runs with pictures of their own beside a folder that is nearly full: right files, and never over the limit."""
        s.kept.mkdir(); [s.fake(i, 50 << 20, 10000 - i) for i in range(10)]
        scripts = [SCRIPT.replace('#a8763e', f'#a876{i:02x}') for i in range(8)]; want = [s.export(x, '--no-cache') for x in scripts]
        over = []
        def one(i):
            d = s.dir / f'm{i}'; d.mkdir(); (d / 'a.pipe').write_text(scripts[i % 8])
            r = subprocess.run([BLEEDNER, 'eval', '--roblox', '--texture', '64', '--out', 'a.glb', 'a.pipe'], cwd=d, env=s.env(), capture_output=True, text=True, timeout=120)
            # What is on the disk counts, not the lengths of files that are about to be filled.
            n = 0
            for f in s.kept.glob('*.bake'):
                try: n += f.stat().st_size
                except FileNotFoundError: pass
            over.append(n); return r.returncode, (d / 'a.glb').read_bytes(), r.stderr
        with concurrent.futures.ThreadPoolExecutor(8) as e: got = list(e.map(one, range(32)))
        for i, g in enumerate(got): s.assertEqual(g, (0, want[i % 8][0], want[i % 8][3]))
        s.assertLessEqual(s.total(), LIMIT); s.assertLessEqual(max(over), LIMIT); s.assertEqual([f for f in s.files() if f.suffix == '.new'], [])

    # -------------------------------------------------------------- bleedner cache

    def test_command(s):
        r = s.run_it('cache'); s.assertEqual(r.returncode, 0); s.assertIn(str(s.kept), r.stdout); s.assertIn(' 0 files', r.stdout); s.assertFalse(s.kept.exists())
        s.export(); r = s.run_it('cache'); s.assertIn(' 3 files', r.stdout); s.assertIn('%.1f MB' % (int(s.total() / 1e5) / 10), r.stdout)
        s.assertIn('BLEEDNER_CACHE', s.run_it('cache', BLEEDNER_CACHE='off').stdout)
        for a in (['--empty'], ['--clear', 'x']): s.assertEqual(s.run_it('cache', *a).returncode, 1)

    def test_clear_takes_only_its_own(s):
        s.export(); mine = s.files(); aim = s.dir / 'aim.bake'; aim.write_bytes(HEAD + b'mine')
        x = '0123456789abcdef' * 4
        others = [s.kept / n for n in ('notes.txt', 'notes.bake', x + '.bake', x[:-1] + 'A.bake', x + '.bake.old', x[1:] + '.new', x + '.new')]
        for p in others: p.write_bytes(HEAD + b'x' if p.name != x + '.bake' else b'not by its head')
        link = s.kept / (x[::-1] + '.bake'); link.symlink_to(aim); sub = s.kept / ('f' * 64 + '.bake'); sub.mkdir(); (sub / mine[0].name).write_bytes(HEAD); begun = s.fake(7, 0, 5)
        r = s.run_it('cache', '--clear'); s.assertEqual(r.returncode, 0); s.assertIn('removed 4 files', r.stdout)
        s.assertEqual([p.exists() for p in mine + [begun]], [False] * 4); s.assertTrue(all(p.exists() for p in others + [aim, sub / mine[0].name])); s.assertTrue(link.is_symlink()); s.assertTrue(s.kept.is_dir())
        real = s.dir / 'real'; s.kept.rename(real); s.kept.symlink_to(real); (real / mine[0].name).write_bytes(HEAD)
        s.run_it('cache', '--clear'); s.assertTrue((real / mine[0].name).exists(), 'a folder that is a link is left alone')


def xxh64(d):
    M = (1 << 64) - 1; A, B, C, D, E = 0x9E3779B185EBCA87, 0xC2B2AE3D27D4EB4F, 0x165667B19E3779F9, 0x85EBCA77C2B2AE63, 0x27D4EB2F165667C5
    rol = lambda x, r: (x << r | x >> 64 - r) & M
    rnd = lambda a, x: rol((a + x * B) & M, 31) * A & M
    n = len(d); i = n // 32 * 32
    if n >= 32:
        a, b, c, e = (A + B) & M, B, 0, -A & M
        for p, q, r, t in struct.iter_unpack('<4Q', bytes(d[:i])):
            a = rnd(a, p); b = rnd(b, q); c = rnd(c, r); e = rnd(e, t)
        h = (rol(a, 1) + rol(b, 7) + rol(c, 12) + rol(e, 18)) & M
        for v in (a, b, c, e): h = ((h ^ rnd(0, v)) * A + D) & M
    else: h = E
    h = (h + n) & M
    while i + 8 <= n: h = (rol(h ^ rnd(0, struct.unpack_from('<Q', d, i)[0]), 27) * A + D) & M; i += 8
    if i + 4 <= n: h = (rol(h ^ struct.unpack_from('<I', d, i)[0] * A & M, 23) * B + C) & M; i += 4
    while i < n: h = rol(h ^ d[i] * E & M, 11) * A & M; i += 1
    h ^= h >> 33; h = h * B & M; h ^= h >> 29; h = h * C & M
    return h ^ h >> 32


if __name__ == '__main__':
    unittest.main(verbosity=1)
