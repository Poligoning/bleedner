#!/usr/bin/env python3
import itertools, json, math, os, random, subprocess, unittest
BLEEDNER = os.path.realpath(os.environ["BLEEDNER"]) if "BLEEDNER" in os.environ else "bleedner"
CELL = 0.25
AROUND = list(itertools.product((0, 1), repeat=3))


def run(text):
    r = subprocess.run([BLEEDNER, "eval", "--json", "-"], input=text + "\n", capture_output=True, text=True, timeout=60)
    return json.loads(r.stdout.strip().splitlines()[-1])


def step(c, axis, by):
    return tuple(x + by * (i == axis) for i, x in enumerate(c))


def block(lo, hi):
    return set(itertools.product(*map(range, lo, hi)))


def box(lo, hi):
    size = ",".join(str((b - a) * CELL) for a, b in zip(lo, hi))
    middle = ",".join(str((a + b) * CELL / 2) for a, b in zip(lo, hi))
    return f"(box({size}) | move({middle}))"


def joined(cells):
    left = set(cells)
    todo = [left.pop()] if left else []
    while todo:
        c = todo.pop()
        beside = {step(c, a, d) for a in range(3) for d in (-1, 1)} & left
        left -= beside
        todo += beside
    return not left


def solid(cells):
    for v in {tuple(a + b for a, b in zip(c, d)) for c in cells for d in AROUND}:
        here = [tuple(a - b for a, b in zip(v, d)) for d in AROUND]
        full = [c for c in here if c in cells]
        if not joined(full) or not joined([c for c in here if c not in cells]):
            return False
        for axis in range(3):
            for side in (0, 1):
                four = [c for c in full if c[axis] == v[axis] - side]
                if len(four) == 2 and sum(abs(a - b) for a, b in zip(*four)) == 2:
                    return False
    return True


def flat_face(cells, start, axis, way):
    found, todo = {start}, [start]
    while todo:
        c = todo.pop()
        for a in {0, 1, 2} - {axis}:
            for d in (-1, 1):
                n = step(c, a, d)
                if n not in found and n in cells and step(n, axis, way) not in cells:
                    found.add(n)
                    todo.append(n)
    return found


class Faces(unittest.TestCase):
    def shape(s, text, volume, lo=None, hi=None, warned=""):
        r = run(text + "\nprint(volume(a))")
        s.assertTrue(r["ok"], (text, r))
        part = r["parts"]["a"]
        s.assertTrue(part["watertight"], (text, r))
        s.assertAlmostEqual(float(r["log"][-1]) / volume, 1, 6, (text, r))
        for want, got in ((lo, part["bbox_min"]), (hi, part["bbox_max"])):
            for x, y in zip(want or (), got):
                s.assertAlmostEqual(x, y, 3, (text, r))
        if warned is None:
            return part
        said = " ".join(r.get("warnings", []))
        s.assertIn(warned, said, text)
        if not warned:
            s.assertEqual(said, "", text)
        return part

    def error(s, text, *words):
        r = run(text)
        s.assertFalse(r["ok"], text)
        for w in words:
            s.assertIn(w, r["error"], text)

    def test_crate(s):
        crate = "a = box(4,2.4,2) | cut(box(3.5,0.2,1.5) | move(0,-1.2,0)) | extrude(faces(near=(0,-1.1,0)),0.3,scale=0.8)"
        volume = 4 * 2.4 * 2 - 3.5 * 1.5 * 0.1 + 0.3 * 3.5 * 1.5 * (1 + 0.8 + 0.64) / 3
        s.shape(crate, volume, (-2, -1.4, -1), (2, 1.2, 1))
        s.shape(crate + " | bevel(edges(near=(0,-1.2,1)),0.1)", volume - 0.1 ** 2 / 2 * 4)

    def test_wall_with_a_window(s):
        wall = "a = box(4,0.3,3) | cut(box(1.2,1,1.2) | move(-0.6,0,0.1))"
        area = 12 - 1.44
        part = s.shape(wall + " | extrude(faces(facing=front),0.5)", area * 0.8, (-2, -0.65, -1.5), (2, 0.15, 1.5))
        s.assertEqual(part["genus"], 1)
        s.shape(wall + " | extrude(front,0.5)", area * 0.8)
        s.shape(wall + " | extrude(faces(near=(1.5,-9,0)),0.5,scale=0.5)", area * (0.3 + 0.5 * 1.75 / 3))

    def test_a_dimension_changed_before(s):
        for w in (1, 2.5, 6):
            part = f"W = {w}\na = box(W,1,1) | cut(box(0.3,2,0.3))"
            s.shape(part + " | extrude(faces(near=(W/2,0,0)),0.2)", w - 0.09 + 0.2, (-w / 2,), (w / 2 + 0.2,))
            s.shape(part + " | bevel(edges(near=(W/2,0,0.5)),0.1)", w - 0.09 - 0.005)

    def test_pushed_in(s):
        s.shape("a = box(1,1,1) | extrude(top,-0.3)", 0.7, (-0.5, -0.5, -0.5), (0.5, 0.5, 0.2))
        s.shape("a = box(1,1,1) | extrude(top,-0.5,scale=0.5)", 1 - 0.5 * 1.75 / 3)
        dent = "a = box(2,1,2) | add(box(1,0.2,1) | move(0,-0.55,0)) | extrude(faces(near=(0,-0.65,0)),"
        s.shape(dent + "-0.05)", 4.1)
        s.shape(dent + "-0.15)", 4)
        s.shape(dent + "-0.65)", 3.5)
        through = s.shape(dent + "-1.15)", 3)
        s.assertEqual(through["genus"], 1)
        s.shape(dent + "-3)", 3)
        for depth in (-1, -1.5):
            s.error(f"a = box(1,1,1) | extrude(top,{depth})", "nothing is left")
            s.error(f"a = cone(0.2,1,1) | extrude(top,{depth})", "nothing is left")

    def test_out_of_a_pit(s):
        pit = "a = box(2,2,2) | cut(box(1,1,2) | move(0,0,1)) | extrude(faces(near=(0,0,0)),"
        for depth in (0.4, 1, 1.5):
            s.shape(pit + f"{depth})", 7 + depth, hi=(1, 1, max(1, depth)))

    def test_pieces_in_the_way(s):
        above = "a = join(box(2), box(0.5,at=(0,0,2))) | extrude(faces(near=(0,0,1)),"
        for end, volume, pieces in (("2)", 16, 1), ("2,scale=0.5)", 8 + 8 * 1.75 / 3, 1), ("0.5)", 10.125, 2), ("1)", 12 + 0.0625, 1), ("1.25)", 13, 1)):
            s.assertEqual(s.shape(above + end, volume).get("components", 1), pieces, end)
        s.assertEqual(s.shape("a = join(box(2), box(0.5,at=(0,0,1.25))) | extrude(faces(near=(0.9,0,1),facing=up),1)", 12).get("components", 1), 1)
        ring = "a = join(box(4,4,1) | cut(box(2,2,9)), box(0.5,at=({},0,1.5))) | extrude(faces(near=(-1.5,0,0.5)),2)"
        s.shape(ring.format(0), 12 * 3 + 0.125)
        s.shape(ring.format(1.5), 12 * 3)
        hollow = "a = box(4) | cut(box(0.5)) | inset(faces(near=(0,0,2)),0.5,depth=-0.25) | "
        sunk = 64 - 0.125 - 0.25 * (16 + 12 + 9) / 3
        s.shape(hollow + "extrude(faces(near=(0,0,1.75)),-0.5)", sunk - 9 * 0.5)
        s.assertEqual(s.shape(hollow + "extrude(faces(near=(0,0,1.75)),-3)", sunk + 0.125 - 27).get("components", 1), 1)
        shell = "a = box(4) | shell(0.5,open_top=false) | extrude(faces(near=(0,0,{})),{})"
        for near, depth, volume in ((2, -0.25, 33), (2, -1, 25.5), (1.5, -0.25, 34.75), (1.5, 0.25, 39.25), (1.5, 3, 64)):
            s.shape(shell.format(near, depth), volume)

    def test_random_pieces(s):
        for seed in range(60):
            r = random.Random(seed)
            size = [r.randrange(6, 11), r.randrange(6, 11), r.randrange(9, 13)]
            lo, hi = [r.randrange(1, 3), r.randrange(1, 3)], [x - r.randrange(1, 3) for x in size[:2]]
            pit, top, hole = r.random() < 0.5, size[2] - 1, r.randrange(4, size[2] - 2)
            out = block((0, 0, 0), size) - block((*lo, top), (*hi, top + 1)) if pit else block((0, 0, 0), (*size[:2], top)) | block((*lo, top), (*hi, top + 1))
            text = f"box({','.join(str(x * CELL) for x in (*size[:2], top))}) | move({','.join(str(x * CELL / 2) for x in (*size[:2], top))})"
            text = box((0, 0, 0), size) + f" | cut({box((*lo, top), (*hi, top + 1))})" if pit else text + f" | add({box((*lo, top), (*hi, top + 1))})"
            inner = (lo[0] + 1, lo[1] + 1, hole), (hi[0] - 1, hi[1] - 1, hole + 1)
            if block(*inner):
                out, text = out - block(*inner), text + f" | cut({box(*inner)})"
            floor = top + (not pit)
            pieces = [text]
            for _ in range(r.randrange(1, 4)):
                a = r.randrange(size[0] - 1), r.randrange(size[1] - 1), floor + r.randrange(1, 6)
                b = [x + r.randrange(1, 4) for x in a]
                if not out & block([x - 1 for x in a], [x + 1 for x in b]):
                    out, pieces = out | block(a, b), pieces + [box(a, b)]
            depth = r.choice((2, 4, 6, 9, -1, -3, -5, -7))
            tool = (*lo, min(floor, floor + depth)), (*hi, max(floor, floor + depth))
            out = out | block(*tool) if depth > 0 else out - block(*tool)
            if not solid(out):
                continue
            x, y = (lo[0] + 0.5) * CELL, (lo[1] + 0.5) * CELL
            with s.subTest(seed):
                text = f"a = join({', '.join(pieces)}) | extrude(faces(near=({x},{y},{floor * CELL}),facing=up),{depth * CELL})"
                s.shape(text, len(out) * CELL ** 3)
                s.shape(f"a = ({') + ('.join(pieces)}) {'+' if depth > 0 else '-'} {box(*tool)}", len(out) * CELL ** 3, warned=None)

    def test_outer_edge_going_on_as_inner(s):
        part = "a = (box(1,at=(0.5,-0.5,0.5)) + box(2,2,1,at=(0,0,1.5)) - box(1,at=(-0.5,0.5,1.5))) | "
        s.shape(part + "bevel(edges(near=(0,0,0.5)),0.1)", 3.995)
        s.shape(part + "bevel(edges(near=(0,0,1.5)),0.1)", 4.005)
        s.shape(part + "bevel(edges(near=[(0,0,0.5),(0,0,1.5)]),0.1)", 4)

    def test_several(s):
        s.shape("a = box(1,1,1) | extrude(all,0.5)", 4, (-1, -1, -1), (1, 1, 1))
        s.shape("a = box(1,1,1) | extrude(faces(near=[(0,0,9),(9,0,0),(8,0,0)]),0.5)", 2, hi=(1, 0.5, 1))
        s.shape("a = box(1,1,1) | extrude(faces(near=(0.1,0.2,9),count=2),0.5)", 2, hi=(0.5, 1, 1))
        s.shape("a = box(1,1,1) | bevel(edges(near=[(0,-9,9),(0,9,9)]),0.1)", 0.99)
        s.shape("a = box(1,1,1) | bevel(edges(along=z),0.1)", 0.98)
        s.shape("a = box(1,1,1) | inset(faces(near=(0,0,9)),0.1,depth=0.2)", 1 + 0.2 * (1 + 0.8 + 0.64) / 3)

    def test_a_round_edge_is_one(s):
        corner = 32 * math.tan(math.pi / 32)
        flat = math.cos(math.pi / 32)
        plate = 16 - 16 * math.sin(math.pi / 16)
        s.shape("a = box(4,4,1) | cut(cyl(1,9)) | bevel(edges(near=(1,0,0.5)),0.1)", plate - corner * (((flat + 0.1) ** 3 - flat ** 3) / 3 - flat ** 2 * 0.1))
        rod = 16 * math.sin(math.pi / 16) - corner * (flat ** 2 * 0.1 - (flat ** 3 - (flat - 0.1) ** 3) / 3)
        for axis, near in (("z", "(1,0,0.5)"), ("x", "(0.5,1,0)")):
            s.shape(f"a = cyl(1,1,axis={axis}) | bevel(edges(near={near}),0.1)", rod)

    def test_units_and_turns(s):
        for unit, k in (("stud", 1), ("mm", 100), ("m", 0.01)):
            part = f'units("{unit}")\na = box({4 * k},{2 * k},{3 * k}) | rot(0,0,90) | extrude(faces(near=({9 * k},0,0)),{k / 2}) | bevel(edges(near=({1.5 * k},0,{1.5 * k})),{k / 5})'
            s.shape(part, (4 * 2.5 * 3 - 0.02 * 4) * k ** 3)
        s.shape("a = box(1,1,1) | rot(30,0,0) | extrude(faces(facing=(0,-1,2)),0.5)", 1.5)

    def test_nothing_found(s):
        s.error("a = box(1,1,1) | rot(40,0,0) | extrude(faces(facing=up),0.1)", "none faces (0, 0, 1) to within 30 degrees", "40.0 degrees off")
        s.error("a = box(1,1,1) | bevel(edges(along=(1,1,0)),0.1)", "none runs along", "45.0 degrees off")
        s.error("a = sphere(1,segs=64) | bevel(edges(near=(0,0,1)),0.1)", "no edge where its surface turns by 30 degrees")

    def test_says_what_is_not_clear(s):
        s.shape("a = box(1,1,1) | extrude(faces(near=(0,-0.5,0.5)),0.1)", 1.1, warned="as near to 1 more")
        s.shape("a = box(1,1,1) | extrude(faces(near=(0,-0.5,0.5),facing=up),0.1)", 1.1, hi=(0.5, 0.5, 0.6))
        s.shape("a = box(1,1,1) | extrude(faces(near=(0,0,1),count=9),0.1)", 1.6, warned="only 6 fit")

    def test_wrong_kinds(s):
        for call, word in (
            ("extrude(0.1)", "extrude(top, 0.1)"), ("extrude(top)", "'depth' must be a number"), ("extrude(tpo,0.1)", "unknown faces 'tpo'"),
            ("extrude(edges(along=x),0.1)", "the faces come first"), ("extrude(top,0.1,scale=0)", "above 0"), ("bevel(faces(up),0.1)", "bevel(edges("),
            ("bevel(5,0.1)", "the edges come first, then the width"), ('bevel("",0.1)', "unknown edge selector"), ("extrude(faces(facing=5),0.1)", "up, down, left"),
            ("extrude(faces(near=[]),0.1)", "(x, y, z) or a list"), ("extrude(faces(nera=(0,0,1)),0.1)", "did you mean 'near'"),
            ("extrude(faces(count=2),0.1)", "goes with near="), ("faces(up)", "extrude(faces("), ("inset(edges(along=x),0.2)", "the faces come first, then the amount"),
        ):
            s.error("a = box(1,1,1) | " + call, word)

    def test_as_before(s):
        s.shape("a = box(1,1,1) | inset(top,0.2,depth=0.5)", 1 + 0.5 * (1 + 0.6 + 0.36) / 3)
        everywhere = 1 + 6 * 0.2 * (1 + 0.8 + 0.64) / 3
        for given in ('""', "all", "amt=0.1"):
            s.shape(f"a = box(1) | inset({given}{'' if '=' in given else ',0.1'},depth=0.2)", everywhere)
        for given in ("0.1", "(0,0,1)", "box(1)"):
            s.shape(f"a = box(1) | inset({given},0.1,0.2)", everywhere, warned="so all are taken")
        s.error("a = box(1) | inset(tpo,0.1)", "unknown faces 'tpo'")
        s.shape("a = box(1,1,1) | bevel(vertical,0.1)", 0.98)
        s.shape("def extrude(a, k) = a | scale(k)\na = box(1,1,1) | extrude(2)", 8)
        s.shape("edges = 4\nfaces = 6\na = box(edges,1,faces)", 24)
        s.error("a = box(1,1,1) | extrude3d(top,1)", "did you mean 'extrude2d'")

    def test_random_blocks(s):
        for seed in range(60):
            r = random.Random(seed)
            lo = [r.randrange(2, 8) for _ in range(3)]
            hi = [x + r.randrange(4, 7) for x in lo]
            cells, text = block(lo, hi), "a = " + box(lo, hi)
            for _ in range(r.randrange(4)):
                lo = [r.randrange(2, 8) for _ in range(3)]
                hi = [x + r.randrange(2, 7) for x in lo]
                cut = r.random() < 0.5
                new = cells - block(lo, hi) if cut else cells | block(lo, hi)
                if new and new != cells and joined(new) and solid(new):
                    cells, text = new, text + f" | {'cut' if cut else 'add'}({box(lo, hi)})"
            for _ in range(r.randrange(1, 4)):
                c, axis, way = r.choice([(c, a, d) for c in sorted(cells) for a in range(3) for d in (-1, 1) if step(c, a, d) not in cells])
                depth = r.choice((1, 2, 3, 4, -1, -2, -3, -5))
                swept = {step(x, axis, way * (k + 1 if depth > 0 else -k)) for x in flat_face(cells, c, axis, way) for k in range(abs(depth))}
                new = cells | swept if depth > 0 else cells - swept
                if not new or not solid(new):
                    continue
                near = ",".join(str((x + 0.5 + way * (i == axis) / 2) * CELL) for i, x in enumerate(c))
                cells, text = new, text + f" | extrude(faces(near=({near})),{depth * CELL})"
            with s.subTest(seed):
                s.shape(text, len(cells) * CELL ** 3, [min(c[i] for c in cells) * CELL for i in range(3)], [(max(c[i] for c in cells) + 1) * CELL for i in range(3)])

    def test_random_plates(s):
        for seed in range(60):
            r = random.Random(seed)
            x, y, z, d, w, size = r.uniform(3, 6), r.uniform(3, 6), r.uniform(0.6, 2), r.uniform(0.1, 0.9), r.uniform(0.02, 0.1), r.uniform(0.2, 0.5)
            segs, turn = r.choice((16, 24, 32, 48)), r.randrange(90)
            hole = segs / 2 * size ** 2 * math.sin(2 * math.pi / segs)
            a = math.radians(turn)

            def turned(u, v, t):
                return f"({u},{v * math.cos(a) - t * math.sin(a)},{v * math.sin(a) + t * math.cos(a)})"
            text = f"a = box({x},{y},{z}) | cut(cyl({size},9,segs={segs}) | move({x / 5},0,0)) | rot({turn},0,0) | extrude(faces(near={turned(x * 0.49, y * 0.49, z / 2)},facing={turned(0, 0, 1)}),{d})"
            with s.subTest(seed):
                s.shape(text, (x * y - hole) * (z + d))
                s.shape(text + f" | bevel(edges(near={turned(0, -y / 2, z / 2 + d)},along=x),{w})", (x * y - hole) * (z + d) - w * w / 2 * x)


if __name__ == "__main__":
    unittest.main()
