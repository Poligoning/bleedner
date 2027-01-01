#!/usr/bin/env python3
"""The card's pictures against the CPU's and against those of another program.

  check.py [options] [SCENE ...]        without names: the scenes of --set (upstream, ours, examples, ways or all)

Compares
480x270 at 64 samples without the denoiser, and the same limits: noise under 13 of 255, squares of 15 pixels that
differ by less than 1.5 and brightness within 2 %. On top of it alpha is compared, and ours with upstream's card
picture: with the same kernels the noise is the same too, so a picture that passes but is 3 dB further from the CPU
than upstream's is marked `worse`.

It works in pieces: after --budget seconds it stops, says what is left and ends with 3. The same call goes on, as
every picture is kept in --work until its program or its scene changes. Ends with 0 if all is right, 1 if not.
Pictures of wrong and worse scenes are in WORK/wrong: CPU, ours, upstream's, and the difference eight times over.

Programs that need a wrapper (a sandbox, a lock): --card-via and --cpu-via, {dir} is the folder to run in.
Needs numpy. Linux."""
import argparse, hashlib, io, json, math, os, re, shlex, shutil, struct, subprocess, sys, threading, time, zlib
from pathlib import Path
import numpy as np
try:
    from PIL import Image
except ImportError:
    Image = None

HERE = Path(__file__).resolve().parent
UPSTREAM = "cut still lamp sky image photo room glass water house flag blur fur rain snow".split()
SIZE, SPP = "480x270", "64"
NOISE, AREAS, BRIGHT, WORSE = 13.0, 1.5, 0.02, 3.0


# ---- pictures

def decode(data):
    """A PNG of 8 bits, as an array of height x width x 4."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    if Image:
        with Image.open(io.BytesIO(data)) as im:
            if im.mode in ("RGB", "RGBA", "L", "LA"):
                return np.asarray(im.convert("RGBA"))
    at, body, palette = 8, b"", None
    while at < len(data):
        n, kind = struct.unpack_from(">I4s", data, at)
        part = data[at + 8:at + 8 + n]
        at += n + 12
        if kind == b"IHDR":
            w, h, depth, colour, _, _, lace = struct.unpack(">IIBBBBB", part)
        elif kind == b"IDAT":
            body += part
    ways = {0: 1, 2: 3, 4: 2, 6: 4}
    if depth != 8 or lace or colour not in ways:
        raise ValueError(f"a PNG of a kind that Bleedner does not write: {depth} bits, colour type {colour}")
    k = ways[colour]
    raw = np.frombuffer(zlib.decompress(body), np.uint8).reshape(h, 1 + w * k)
    out = np.zeros((h, w * k), np.uint8)
    above = np.zeros(w * k, np.uint8)
    for y in range(h):
        how, line = raw[y, 0], raw[y, 1:]
        if how == 0:
            now = line.copy()
        elif how == 1:
            now = np.cumsum(line.reshape(w, k), axis=0, dtype=np.uint8).reshape(-1)
        elif how == 2:
            now = line + above
        else:
            now = bytearray(line.tobytes())
            up = above.tolist()
            for i in range(w * k):
                a = now[i - k] if i >= k else 0
                b = up[i]
                if how == 3:
                    add = (a + b) >> 1
                else:
                    c = up[i - k] if i >= k else 0
                    pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                    add = a if pa <= pb and pa <= pc else b if pb <= pc else c
                now[i] = (now[i] + add) & 255
            now = np.frombuffer(bytes(now), np.uint8)
        out[y] = above = now
    p = out.reshape(h, w, k)
    if k < 3:
        p = np.concatenate([p[..., :1]] * 3 + [p[..., 1:]], axis=2)
    if p.shape[2] == 3:
        p = np.concatenate([p, np.full((h, w, 1), 255, np.uint8)], axis=2)
    return p


def encode(p):
    h, w, k = p.shape
    raw = np.concatenate([np.zeros((h, 1), np.uint8), p.astype(np.uint8).reshape(h, w * k)], axis=1).tobytes()
    part = lambda kind, d: struct.pack(">I", len(d)) + kind + d + struct.pack(">I", zlib.crc32(kind + d))
    return (b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, {3: 2, 4: 6}[k], 0, 0, 0))
            + part(b"IDAT", zlib.compress(raw, 6)) + part(b"IEND", b""))


def blocks(p, side=15):
    h, w, k = p.shape
    h, w = h // side * side, w // side * side
    return p[:h, :w].reshape(h // side, side, w // side, side, k).mean(axis=(1, 3))


def rms(d):
    return float(np.sqrt(np.mean(d * d))) if d.size else 0.0


def compare(a, b):
    """How b differs from a. `ok` by upstream's limits, for the colours and for alpha."""
    if a.shape != b.shape:
        return {"ok": False, "same": False, "db": 0.0, "why": f"sizes differ: {a.shape[1]}x{a.shape[0]} and {b.shape[1]}x{b.shape[0]}"}
    x, y = a.astype(np.float64), b.astype(np.float64)
    off = rms(x[..., :3] - y[..., :3])
    area = blocks(y) - blocks(x)
    wide = rms(area[..., :3])
    ratio = max(y[..., :3].sum(), 1.0) / max(x[..., :3].sum(), 1.0)
    alpha, alphas = rms(x[..., 3] - y[..., 3]), rms(area[..., 3])
    far = np.abs(area).max(axis=2)
    j, i = np.unravel_index(far.argmax(), far.shape) if far.size else (0, 0)
    why = [t for t, bad in ((f"noise {off:.1f}", off >= NOISE), (f"areas {wide:.2f}", wide >= AREAS), (f"brightness x{ratio:.4f}", abs(ratio - 1) >= BRIGHT),
                            (f"alpha {alpha:.1f}", alpha >= NOISE), (f"areas of alpha {alphas:.2f}", alphas >= AREAS)) if bad]
    return {"ok": not why, "same": bool((a == b).all()), "db": 20 * math.log10(255 / max(off, 1e-3)), "ratio": ratio, "areas": wide, "alpha": alpha,
            "worst": float(far.max()) if far.size else 0.0, "at": [int(i) * 15 + 7, int(j) * 15 + 7], "why": ", ".join(why)}


def numbers(c):
    if "ratio" not in c:
        return c["why"]
    s = f"{c['db']:5.1f} dB, x{c['ratio']:.4f}, areas {c['areas']:.2f}, worst {c['worst']:.1f} at {c['at'][0]},{c['at'][1]}"
    return s + (f", alpha {c['alpha']:.2f}" if c["alpha"] else "")


def sheet(pictures):
    """CPU, ours, upstream's and the difference of ours in one row, over a grey board where it is transparent."""
    def flat(p):
        a = p[..., 3:].astype(float) / 255
        board = 96 + 48 * ((np.indices(p.shape[:2]).sum(axis=0) // 8 % 2)[..., None])
        return p[..., :3] * a + board * (1 - a)
    first = pictures[0]
    row = [flat(p) if p is not None and p.shape == first.shape else np.zeros(first.shape[:2] + (3,)) for p in pictures]
    if pictures[1] is not None and pictures[1].shape == first.shape:
        d = np.abs(first.astype(float) - pictures[1])
        row.append(np.clip(8 * np.maximum(d[..., :3], d[..., 3:]), 0, 255))
    return encode(np.concatenate(row, axis=1))


# ---- the scenes

def waves():
    """The normal map of upstream's flag.pipe, as its build.py makes it."""
    line = [math.cos(math.pi * i / 4) * 0.35 for i in range(16)]
    long = [[math.sqrt(1 + x * x + y * y) for x in line] for y in line]
    return b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y 16 +X 16\n" + bytes(
        v for j, y in enumerate(line) for i, x in enumerate(line) for v in (*(int((c / long[j][i] + 1) * 128) for c in (-x, -y, 0.99)), 128))


def textures(to):
    """Pictures for our scenes, too large to keep."""
    if (to / "holes.png").exists():
        return
    y, x = np.mgrid[0:2048, 0:4096]
    tile = ((x // 256 + y // 256) % 2)[..., None]
    fine = ((x // 4 + y // 4) % 2)[..., None]
    base = np.stack([x * 255 // 4096, y * 255 // 2048, (x + y) // 24 % 256], axis=2)
    fresh(to / "big.png", encode((base * (0.4 + 0.6 * tile) * (0.7 + 0.3 * fine)).astype(np.uint8)))
    y, x = np.mgrid[0:16, 0:8192]
    fresh(to / "long.png", encode(np.stack([128 + 127 * np.sin(x / 40), 60 + y * 12, 128 + 127 * np.cos(x / 97)], axis=2).astype(np.uint8)))
    y, x = np.mgrid[0:1024, 0:1024]
    n = np.stack([0.4 * np.cos(x / 20), 0.4 * np.sin(y / 20), np.ones(x.shape)], axis=2)
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    fresh(to / "normal.png", encode((n * 127.5 + 127.5).astype(np.uint8)))
    fresh(to / "dot.png", encode(np.array([[[200, 80, 40]]], np.uint8)))
    y, x = np.mgrid[-128:128, -128:128]
    hole = np.where(x * x + y * y < 80 * 80, 0, 255)
    fresh(to / "holes.png", encode(np.stack([x + 128, np.full(x.shape, 150), y + 128, hole], axis=2).astype(np.uint8)))


def many():
    """900 parts with a material each: the tables of parts and materials."""
    line = lambda i: (f"p{i} = box(0.08, at=({-1.45 + 0.1 * (i % 30):.2f},{-1.45 + 0.1 * (i // 30):.2f},{0.04 + 0.03 * math.sin(i):.4f})) | mat(color=({i % 7 / 7:.2f},{i % 11 / 11:.2f},"
                      f"{i % 13 / 13:.2f}), roughness={i % 10 / 10}, metallic={i % 2})\n")
    return ("".join(map(line, range(900))) + 'light("area", at=(-1.5,-2.5,3), look=(0,0,0), size=1, power=200)\n'
            "camera((0.5,-3,2.2), (0,-0.1,0), fov=38)\nrender(denoise=false, size=(480,270), spp=64)\n").encode()


def photos(to):
    """Pictures in place of those that the examples want from the net: not what they show, but as large and as many."""
    wanted = {n for f in to.glob("*.pipe") for n in re.findall(r'"([^"\n]*\.hdr)"', f.read_text())}
    for name in sorted(wanted):
        sky, number = "photoreal" in name, zlib.crc32(name.encode())
        # The scripts name them by the root of the source or by their own folder.
        for path in {to / name, to / "textures" / Path(name).name, to / "examples/textures" / Path(name).name}:
            if path.exists() or sky and path != to / name:
                continue
            h, w = (512, 1024) if sky else (1024, 1024)
            y, x = np.mgrid[0:h, 0:w]
            a, b = 1 + number % 5, 2 + number // 5 % 7
            wave = 0.5 + 0.25 * np.sin(2 * np.pi * (a * x / w + b * y / h)) + 0.2 * np.sin(2 * np.pi * 16 * x / w) * np.sin(2 * np.pi * 16 * y / h)
            rgb = np.stack([wave * k for k in ((0.6, 0.7, 0.9) if sky else (0.7, 0.55, 0.4))], axis=2)
            if sky:
                rgb[(x - 300) ** 2 + (y - 120) ** 2 < 60] = 400.0
            big = rgb.max(axis=2)
            e = np.floor(np.log2(big)) + 1
            data = np.concatenate([rgb / (2.0 ** e)[..., None] * 256, (e + 128)[..., None]], axis=2).clip(0, 255).astype(np.uint8)
            path.parent.mkdir(parents=True, exist_ok=True)
            fresh(path, f"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y {h} +X {w}\n".encode() + data.tobytes())


def fresh(path, data):
    """Writes a file whole or not at all, and only if it is another."""
    if not path.exists() or path.read_bytes() != data:
        part = path.with_name(f"{path.name}.{os.getpid()}.part")
        part.write_bytes(data)
        part.replace(path)


def plain(text):
    """The scene without the denoiser, unless it asks for it by name."""
    if re.search(r"\bdenoise\s*=", text):
        return text
    text, n = re.subn(r"(?m)^(render|photo)\((?=\s*\))", r"\1(denoise=false", text)
    text, m = re.subn(r"(?m)^(render|photo)\((?=\s*[^\s)d])", r"\1(denoise=false, ", text)
    return text if n + m else text + "\nrender(denoise=false)\n"


class Check:
    def __init__(self, o):
        self.o, self.start = o, time.monotonic()
        self.work = Path(o.work).resolve()
        self.pictures = self.work / "pictures"
        self.where = "stage-as-is" if o.as_is else "stage"
        for d in (self.pictures, self.work / "wrong"):
            d.mkdir(parents=True, exist_ok=True)
        # A file for each picture, so that several checks can run beside each other.
        self.known = {f.stem: json.loads(f.read_text()) for f in self.pictures.glob("*.json")}
        self.hashes, self.sets, self.wants = {}, {}, {}
        up = Path(o.upstream)
        self.stage("upstream", up / "tools/gpu/scenes", {"waves.hdr": waves()})
        self.stage("ours", HERE / "scenes", {"many.pipe": many()})
        textures(self.work / self.where / "ours")
        self.stage("examples", up / "examples", {})
        photos(self.work / self.where / "examples")

    def stage(self, name, source, more):
        """Copies a folder of scenes, as they change a little and sandboxes may not see the original."""
        to = self.work / self.where / name
        to.mkdir(parents=True, exist_ok=True)
        if not source.is_dir():
            sys.exit(f"no folder {source}: --upstream is the folder that has the test scenes")
        names = []
        for f in sorted(source.iterdir()):
            if f.suffix == ".pipe":
                fresh(to / f.name, f.read_bytes() if self.o.as_is else plain(f.read_text()).encode())
                names.append(f.stem)
            elif f.is_dir():
                shutil.copytree(f, to / f.name, dirs_exist_ok=True)
            else:
                fresh(to / f.name, f.read_bytes())
        for f, data in more.items():
            fresh(to / f, data)
            if f.endswith(".pipe"):
                names.append(Path(f).stem)
        self.sets[name] = [n for n in UPSTREAM if n in names] if name == "upstream" else names

    def scenery(self, folder, name):
        """What a scene is made of: its text and the pictures and models beside it."""
        if folder not in self.hashes:
            files = sorted(f for f in folder.rglob("*") if f.is_file() and f.suffix not in (".pipe", ".part"))
            self.hashes[folder] = "".join(f"{f.name} {f.stat().st_size} {zlib.crc32(f.read_bytes())}\n" for f in files).encode()
        return hashlib.sha256((folder / f"{name}.pipe").read_bytes() + self.hashes[folder]).hexdigest()[:16]

    def digest(self, path):
        path = str(path)
        if path not in self.hashes:
            # The kernels are a file of their own, beside the program or where BLEEDNER_GPU_KERNELS says.
            kernels = Path(os.environ.get("BLEEDNER_GPU_KERNELS") or Path(path).with_name("bleedner-gpu.kernels"))
            data = Path(path).read_bytes() + (kernels.read_bytes() if kernels.is_file() and path == self.o.bin else b"")
            self.hashes[path] = hashlib.sha256(data).hexdigest()[:16]
        return self.hashes[path]

    def program(self, who):
        return {"ours": self.o.bin, "up": self.o.ref, "cpu": self.o.cpu}[who]

    def picture(self, who, group, name, size=SIZE, spp=SPP, tag="", env=None, args=None, out=None):
        """The entry of a picture that is there, else None, and it is put on the list of those to make."""
        folder = self.work / "stage" / group
        better = self.o.better and who != "up"  # upstream has no such option
        key = f"{who}-{group}-{name}{'-' + tag if tag else ''}{'-better' if better else ''}"
        what = f"{self.digest(self.program(who))} {self.scenery(folder, name)} {size} {spp}" + "".join(f" {k}={v}" for k, v in sorted((env or {}).items())) + (" --better" if better else "")
        old, out = self.known.get(key), out or self.pictures / f"{key}.png"
        if old and (m := re.match(r"did not end within (\d+) s", old["error"])) and int(m[1]) < self.o.limit:
            old = None  # with more time it may
        if old and old["what"] == what and not (self.o.again and who == "ours" and old["when"] < self.o.began):
            return None if self.asking else old | {"file": out}
        own = (["--cpu"] if self.o.cpu_flag else []) if who == "cpu" else shlex.split(self.o.card)
        own = own + ["--better"] * better
        args = args or ["render", "--frames", "1", "--out", str(out), f"{name}.pipe"]
        self.wants[key] = {"key": key, "who": who, "what": what, "folder": str(folder), "out": str(out), "log": str(self.pictures / f"{key}.txt"), "env": env or {},
                           "limit": self.o.limit, "cmd": [self.program(who), *args, *own, "--size", size, "--spp", spp]}
        return None

    def make(self):
        """Makes what is on the list, the CPU's pictures beside the card's, as long as there is time."""
        def lane(jobs, via, hold):
            while jobs and time.monotonic() - self.start < self.o.budget:
                left = self.o.budget - (time.monotonic() - self.start)
                paper = self.work / f"batch-{os.getpid()}-{jobs[0]['key']}.json"
                paper.write_text(json.dumps({"jobs": jobs, "seconds": min(hold, left)}))
                cmd = [*shlex.split(via.replace("{dir}", str(self.work))), sys.executable, str(Path(__file__).resolve()), "--batch", str(paper)]
                r = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
                done = [json.loads(l) for l in r.stdout.splitlines() if l.startswith("{")]
                paper.unlink()
                for d in done:
                    key = d.pop("key")
                    self.known[key] = d
                    fresh(self.pictures / f"{key}.json", json.dumps(d).encode())
                if not done:
                    # The wrapper stopped it, or did not start it: that is no fault of the picture, unless it comes again.
                    print(f"note: no picture came back from {cmd[0]} ({r.returncode}) at {jobs[0]['key']}: {(r.stderr or r.stdout).strip()[-300:]}", flush=True)
                    return
                jobs = jobs[len(done):]
        wants = sorted(self.wants.values(), key=lambda w: w["who"] != "ours")
        lanes = [threading.Thread(target=lane, args=a) for a in (([w for w in wants if w["who"] == "cpu"], self.o.cpu_via, 30),
                                                                ([w for w in wants if w["who"] != "cpu"], self.o.card_via, 15))]
        for t in lanes:
            t.start()
        for t in lanes:
            t.join()

    def scene(self, group, name, size=None, spp=SPP, tag=""):
        """(verdict, line) of a scene, or None if it has to wait for the next piece."""
        size = size or self.o.size
        tag = tag or (size if size != SIZE else "")
        env = dict(e.split("=", 1) for e in self.o.env)
        mine = "-".join(filter(None, [tag, *self.o.env]))
        cpu = self.picture("cpu", group, name, size, spp, tag)
        if cpu and cpu["error"]:
            return "skip", f"the CPU makes no picture: {cpu['error']}"
        up = self.picture("up", group, name, size, spp, tag)
        ours = self.picture("ours", group, name, size, spp, mine, env)
        if not (cpu and up and ours):
            return None
        kept = self.work / "wrong" / f"{group}-{name}{'-' + mine if mine else ''}.png"
        kept.unlink(missing_ok=True)
        if ours["error"]:
            return "wrong", ours["error"]
        a, b = decode(cpu["file"].read_bytes()), decode(ours["file"].read_bytes())
        c = None if up["error"] else decode(up["file"].read_bytes())
        mine, theirs = compare(a, b), compare(a, c) if c is not None else None
        line = numbers(mine) + " | upstream's " + (up["error"] if theirs is None else "same as ours" if (c.shape == b.shape and (c == b).all()) else f"{theirs['db']:.1f} dB, worst {theirs.get('worst', 0):.1f}")
        if "left" in ours:
            if "left" not in up:
                return "wrong", f"left to the CPU, but not by upstream: {ours['left']}"
            return ("same", "left to the CPU, as upstream does") if mine["same"] else ("wrong", "left to the CPU, but not the CPU's picture: " + line)
        verdict = "same" if mine["same"] else "within" if mine["ok"] else "wrong"
        if verdict == "wrong":
            line = mine["why"] + ": " + line + ("" if theirs is None or theirs["ok"] else " (upstream's is wrong too)")
        elif theirs is not None and "left" not in up and mine["db"] < min(theirs["db"], 60) - WORSE:
            verdict = "worse"
        if verdict in ("wrong", "worse"):
            kept.write_bytes(sheet([a, b, c]))
            line += f" -> {kept}"
        return verdict, line

    def ways(self, name):
        """The same bytes when the work is done in another way."""
        first = self.picture("ours", "upstream", "room")
        if name == "batch":
            out = self.work / "many"
            out.mkdir(exist_ok=True)
            second = self.picture("ours", "upstream", "room", tag="batch", out=out / "room.png",
                                  args=["eval", "--ext", "png", "--out-dir", str(out), "still.pipe", "room.pipe", "lamp.pipe", "cut.pipe"])
        else:
            second = self.picture("ours", "upstream", "room", tag=name, env={"BLEEDNER_GPU_SLICE": "10"} if name == "slices" else None)
        if not (first and second):
            return None
        for p in (first, second):
            if p["error"]:
                return "wrong", p["error"]
        a, b = decode(first["file"].read_bytes()), decode(second["file"].read_bytes())
        return ("same", "the same picture") if a.shape == b.shape and (a == b).all() else ("wrong", "not the same picture: " + numbers(compare(a, b)))

    def all(self):
        jobs = []
        for g in ("upstream", "ours", "examples"):
            if self.o.set in (g, "all") or self.o.scenes:
                jobs += [(g, n, lambda g=g, n=n: self.scene(g, n)) for n in self.sets[g]]
        if self.o.set in ("ways", "all") or self.o.scenes:
            jobs.append(("ways", "large", lambda: self.scene("upstream", "cut", "3840x2160", "4", "large")))
            jobs += [("ways", n, lambda n=n: self.ways(n)) for n in ("again", "slices", "batch")]
        if self.o.scenes:
            unknown = [s for s in self.o.scenes if not any(s in (n, f"{g}/{n}") for g, n, _ in jobs)]
            if unknown:
                sys.exit(f"no scene {', '.join(unknown)}")
            jobs = [j for j in jobs if j[1] in self.o.scenes or f"{j[0]}/{j[1]}" in self.o.scenes]
        self.asking = True
        for _, _, job in jobs:
            job()
        self.asking = False
        self.make()
        count, waiting, results = {}, [], {}
        for g, n, job in jobs:
            got = job()
            if got is None:
                waiting.append(f"{g}/{n}")
                continue
            verdict, line = got
            count[verdict] = count.get(verdict, 0) + 1
            results[f"{g}/{n}"] = {"verdict": verdict, "line": line}
            if not (self.o.quiet and verdict in ("same", "within")):
                print(f"{verdict:6} {g}/{n:20} {line}", flush=True)
        (self.work / f"results-{self.o.set if not self.o.scenes else 'named'}.json").write_text(json.dumps(results, indent=1))
        print(", ".join(f"{n} {v}" for v, n in sorted(count.items())) + f" of {len(jobs)}, {time.monotonic() - self.start:.0f} s")
        if waiting:
            print(f"left for the next piece: {len(waiting)} ({' '.join(waiting[:6])}{' ...' if len(waiting) > 6 else ''}). Call it again.")
            return 3
        return 1 if count.get("wrong") or count.get("worse") else 0


def batch(paper):
    """Inside the wrapper: renders one after the other until the time is over, a line of JSON for each."""
    paper, start = json.loads(Path(paper).read_text()), time.monotonic()
    for i, j in enumerate(paper["jobs"]):
        if i and time.monotonic() - start > paper["seconds"]:
            break
        # Under another name until it is whole: another check may be reading the picture that was there.
        out, t = Path(j["out"]), time.monotonic()
        part = out.with_name(f"part-{os.getpid()}-{out.name}") if str(out) in j["cmd"] else out
        part.unlink(missing_ok=True)
        try:
            r = subprocess.run([str(part) if a == str(out) else a for a in j["cmd"]], cwd=j["folder"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
                               env={**os.environ, "BLEEDNER_GPU_TIMES": "1", **j["env"]}, timeout=j["limit"])
            said, code = r.stdout, r.returncode
        except subprocess.TimeoutExpired as e:
            said, code = (e.stdout or b"").decode("utf-8", "replace") if isinstance(e.stdout, bytes) else e.stdout or "", None
        Path(j["log"]).write_text(said)
        line = next((l for l in said.splitlines() if "backend=" in l), "")
        new = {"key": j["key"], "what": j["what"], "when": time.time(), "seconds": round(time.monotonic() - t, 2), "line": line.strip(), "error": ""}
        if code is None:
            new["error"] = f"did not end within {j['limit']} s"
        elif code or not part.exists():
            new["error"] = f"ended with {code}: " + (next((l for l in said.splitlines() if "error" in l.lower()), "") or said.strip()[-200:])
        elif j["who"] != "cpu" and "backend=gpu" not in said:
            new["left"] = next((l for l in said.splitlines() if "on the CPU" in l), "not rendered on the card, and it does not say why")
        if part != out and part.exists():
            part.replace(out)
        print(json.dumps(new), flush=True)


def self_test():
    """The comparison finds what it has to find. Needs no card and no Bleedner."""
    rng = np.random.default_rng(1)
    a = np.concatenate([rng.integers(40, 200, (270, 480, 3)), np.full((270, 480, 1), 255)], axis=2).astype(np.uint8)
    assert (decode(encode(a)) == a).all() and compare(a, a)["same"]
    noisy = a.copy()
    noisy[..., :3] = np.clip(a[..., :3] + rng.normal(0, 5, a[..., :3].shape), 0, 255)
    assert compare(a, noisy)["ok"] and not compare(a, noisy)["same"]
    for what, change in {"brighter": lambda p: np.clip(p * [1.03, 1.03, 1.03, 1], 0, 255), "a white square": lambda p: put(p, 40, 40, 60, 255),
                         "alpha": lambda p: put(p, 40, 40, 60, 0, 3), "upside down": lambda p: p[::-1], "smaller": lambda p: p[:-1]}.items():
        assert not compare(a, change(a.astype(float)).astype(np.uint8))["ok"], what
    assert plain("a\nrender(size=1)\n") == "a\nrender(denoise=false, size=1)\n" and "denoise=false)" in plain("p = box(1)\n")
    assert plain("render(denoise=true)") == "render(denoise=true)" and plain("render()\n") == "render(denoise=false)\n"
    print("the comparison is right")


def put(p, x, y, side, value, channel=slice(0, 3)):
    p = p.copy()
    p[y:y + side, x:x + side, channel] = value
    return p


def options(text):
    a = argparse.ArgumentParser(description=text, formatter_class=argparse.RawDescriptionHelpFormatter)
    e = os.environ.get
    a.add_argument("--bin", default=e("BLEEDNER", "bleedner"), help="the program to check (BLEEDNER)")
    a.add_argument("--ref", default=e("REFERENCE_GPU", "reference"), help="the program to compare with (REFERENCE_GPU)")
    a.add_argument("--cpu", help="the program for the CPU's pictures, else --bin without --card")
    a.add_argument("--cpu-flag", action="store_true", help="that program needs --cpu")
    a.add_argument("--card", default="--gpu", help="the options that choose the card, for example '--device 1'")
    a.add_argument("--upstream", default=e("REFERENCE_SOURCE", "."), help="the folder that has the test scenes (REFERENCE_SOURCE)")
    a.add_argument("--work", default="gpu-check", help="the folder for pictures and state")
    a.add_argument("--card-via", default=e("CARD_VIA", ""), help="what runs programs that use the card (CARD_VIA)")
    a.add_argument("--cpu-via", default=e("CPU_VIA", ""), help="what runs the others (CPU_VIA)")
    a.add_argument("--limit", type=int, default=60, help="seconds for one picture")
    return a


def programs(o):
    o.cpu = o.cpu or o.bin
    for k in ("bin", "ref", "cpu"):
        path = shutil.which(getattr(o, k))
        if not path:
            sys.exit(f"no program {getattr(o, k)}")
        setattr(o, k, os.path.abspath(path))


def main():
    a = options(__doc__)
    a.add_argument("--set", default="upstream", choices=["upstream", "ours", "examples", "ways", "all"])
    a.add_argument("--budget", type=float, default=50, help="seconds after which no picture is begun")
    a.add_argument("--size", default=SIZE, help="of the pictures, but for those of the set `ways`")
    a.add_argument("--env", action="append", default=[], metavar="NAME=VALUE", help="a setting for --bin only, for example BLEEDNER_GPU_QUEUES=1")
    a.add_argument("--better", action="store_true", help="the pictures of --bin and of the CPU with --better")
    a.add_argument("--again", action="store_true", help="make the pictures of --bin again; not in pieces")
    a.add_argument("--quiet", action="store_true", help="only what is not right")
    a.add_argument("--self-test", action="store_true")
    a.add_argument("scenes", nargs="*")
    a.add_argument("--batch", help=argparse.SUPPRESS)
    a.set_defaults(as_is=False)
    o = a.parse_args()
    if o.batch:
        return batch(o.batch)
    if o.self_test:
        return self_test()
    o.began = time.time()
    programs(o)
    return Check(o).all()


if __name__ == "__main__":
    sys.exit(main())
