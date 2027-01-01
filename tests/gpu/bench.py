#!/usr/bin/env python3
"""How long whole pictures take on the card, on the CPU and with another program to compare with.

  bench.py [options] [SCENE ...]        SCENE: a name of upstream's scenes, or ours/NAME, examples/NAME

1920x1080 at 64 samples without the denoiser, or with --as-is as the scenes say,
which is with it for all that do not turn it off: what a user sees. With it the CPU samples in two passes and works
about half as much, so the two tables must not be mixed. The programs take turns, so that a
machine that gets slower meanwhile is so for all of them. The medians are of the whole program's time; in brackets the
fastest and the slowest run. `trace` is the time the card worked, `cpu s` the processor time of the program.

It works in pieces of under a minute, one scene at a time: runs are kept in --work and a scene is done when each
program has --runs of them. Ends with 3 if some are left: the same call goes on. A new build starts from nothing.
For quiet timings give a --via that keeps other work away. Whether the pictures are right is what check.py tests."""
import json, os, re, resource, shlex, statistics, subprocess, sys, time
from pathlib import Path
import check

SCENES = ["still", "room", "house", "rain", "snow", "fur"]
NAMES = {"ours": "ours, card", "up": "upstream, card", "cpu": "ours, CPU"}


def batch(paper):
    """Inside the wrapper: rounds of the programs that still need runs, a line of JSON for each run."""
    p, start = json.loads(Path(paper).read_text()), time.monotonic()
    took = p["took"]
    for who, j in p["jobs"].items():  # so that no program pays for the first reading of its files
        if j["runs"]:
            subprocess.run([*j["cmd"], "--size", "64x36", "--spp", "1", "--out", p["out"]], cwd=p["folder"], capture_output=True, timeout=60)
    ran = False
    while True:
        # Whoever has the most runs to go is next: that makes them take turns, also over several pieces.
        who = max(p["jobs"], key=lambda w: p["jobs"][w]["runs"])
        j = p["jobs"][who]
        # What has not run yet may be long: it begins only early in a piece.
        if not j["runs"] or time.monotonic() - start > (p["seconds"] - took[who] if who in took else 10) and ran:
            return
        j["runs"] -= 1
        ran = True
        before, t = resource.getrusage(resource.RUSAGE_CHILDREN), time.perf_counter()
        r = subprocess.run([*j["cmd"], "--size", p["size"], "--spp", p["spp"], "--out", p["out"]], cwd=p["folder"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        wall, after = time.perf_counter() - t, resource.getrusage(resource.RUSAGE_CHILDREN)
        took[who] = max(took.get(who, 0), wall)
        line = next((l for l in r.stdout.splitlines() if "backend=" in l), "")
        ms = lambda what: float(m[1]) / 1e3 if (m := re.search(rf"\b{what}=([\d.]+)ms", line)) else None
        wrong = r.stdout.strip()[-300:] if r.returncode else "not rendered on the card" if who != "cpu" and "backend=gpu" not in line else ""
        print(json.dumps({"who": who, "wall": wall, "trace": ms("trace"), "before": ms("as"), "error": wrong, "threads": len(os.sched_getaffinity(0)),
                          "cpu": after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime}), flush=True)
        if wrong:
            j["runs"] = 0


def main():
    a = check.options(__doc__)
    a.add_argument("--runs", type=int, default=5, help="runs of each program")
    a.add_argument("--size", default="1920x1080")
    a.add_argument("--spp", default="64")
    a.add_argument("--via", default=os.environ.get("BENCH_VIA", ""), help="what runs all of it, {dir} is the folder (BENCH_VIA)")
    a.add_argument("--as-is", action="store_true", help="the scenes as they are, with the denoiser that is on by default")
    a.add_argument("--threads", type=int, default=os.cpu_count(), help="how many --via leaves to the programs, if it pins them; only runs with so many count")
    a.add_argument("--only", default="ours,up,cpu", help="which programs")
    a.add_argument("--budget", type=float, default=30, help="seconds after which no scene is begun, and for one piece of a scene")
    a.add_argument("--batch", help=check.argparse.SUPPRESS)
    a.add_argument("scenes", nargs="*")
    o = a.parse_args()
    if o.batch:
        return batch(o.batch)
    check.programs(o)
    c, start, left, wrong = check.Check(o), time.monotonic(), [], 0
    folder = c.work / "times"
    folder.mkdir(exist_ok=True)
    print(f"{o.size}, {o.spp} samples, {'scenes as they are (denoiser on by default)' if o.as_is else 'no denoiser'}, {o.threads} threads, medians of {o.runs} runs, seconds\n{'':16}{'':16}{'whole program':28}{'trace':>8}{'before it':>11}{'cpu s':>8}")
    for name in o.scenes or SCENES:
        group, _, scene = name.rpartition("/")
        group = group or "upstream"
        if scene not in c.sets.get(group, ()):
            sys.exit(f"no scene {name}")
        stage = c.work / c.where / group
        jobs, runs, files = {}, {}, {}
        for who in o.only.split(","):
            own = (["--cpu"] if o.cpu_flag else []) if who == "cpu" else shlex.split(o.card)
            files[who] = folder / f"{who}-{group}-{scene}-{o.size}-{o.spp}-{'as-is-' if o.as_is else ''}{c.digest(c.program(who))}.jsonl"
            runs[who] = [json.loads(l) for l in files[who].read_text().splitlines()] if files[who].exists() else []
            runs[who] = [d for d in runs[who] if d.get("threads") == o.threads]
            jobs[who] = {"runs": max(0, o.runs - len(runs[who])), "cmd": [c.program(who), "render", *own, "--frames", "1", f"{scene}.pipe"]}
        if any(j["runs"] for j in jobs.values()) and time.monotonic() - start < o.budget:
            paper = folder / f"batch-{os.getpid()}.json"
            paper.write_text(json.dumps({"jobs": jobs, "folder": str(stage), "size": o.size, "spp": o.spp, "seconds": o.budget, "took": {w: max(d["wall"] for d in r) for w, r in runs.items() if r}, "out": str(folder / f"out-{os.getpid()}.png")}))
            r = subprocess.run([*shlex.split(o.via.replace("{dir}", str(c.work))), sys.executable, str(Path(__file__).resolve()), "--batch", str(paper)],
                               capture_output=True, text=True, errors="replace")
            paper.unlink()
            for l in r.stdout.splitlines():
                if l.startswith("{"):
                    d = json.loads(l)
                    if d["error"]:
                        wrong += 1
                        print(f"FAIL {name}, {NAMES[d['who']]}: {d['error']}")
                        continue
                    if d["threads"] != o.threads:
                        sys.exit(f"the programs had {d['threads']} threads, not {o.threads}: say --threads {d['threads']}")
                    runs[d["who"]].append(d)
                    with files[d["who"]].open("a") as f:
                        f.write(l + "\n")
            if r.returncode:
                print(f"note: {name}: the piece ended with {r.returncode}: {r.stderr.strip()[-300:]}")
        if any(len(r) < o.runs for r in runs.values()):
            left.append(name)
        mid = {who: statistics.median(d["wall"] for d in r) for who, r in runs.items() if r}
        for who, r in runs.items():
            if not r:
                continue
            get = lambda k: [d[k] for d in r if d[k] is not None]
            show = lambda k: f"{statistics.median(get(k)):.2f}" if get(k) else "-"
            times = f"{mid[who]:6.2f} ({min(get('wall')):.2f} to {max(get('wall')):.2f})"
            ratio = f"   ours is {mid[who] / mid['ours']:.2f}x as fast" if who != "ours" and "ours" in mid else ""
            print(f"{name:16}{NAMES[who]:16}{times:28}{show('trace'):>8}{show('before'):>11}{show('cpu'):>8}{ratio}" + (f"   ({len(r)} runs)" if len(r) < o.runs else ""), flush=True)
    if left:
        print(f"left for the next piece: {' '.join(left)}. Call it again.")
        return 3
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
