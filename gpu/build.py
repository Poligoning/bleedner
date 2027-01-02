#!/usr/bin/env python3
"""Compile the kernels for graphics cards into one file, bleedner-gpu.kernels, which `bleedner render --gpu` reads from the
folder of the program. Needs Python and clang with lld (tried: clang 23, and the 24 of ROCm 10.2), no Rust,
no ROCm, no CUDA, no card.

    python3 gpu/build.py                         every kind of card, to bleedner-gpu.kernels in the folder above
    python3 gpu/build.py --arch gfx1100 -o FILE  for some kinds only ("gfx1100 gfx1030 ptx")
                                                 ptx is for NVIDIA cards, with the programs for OptiX
    python3 gpu/build.py --arch apple            for a Mac, where this is what is made without --arch too. Needs no clang
    python3 gpu/build.py --testers               bleedner-gpu-testers.kernels: the ray instruction for kinds where nobody has
                                                 run it yet, for BLEEDNER_GPU_KERNELS and their owners to try
    python3 gpu/build.py --check FILE            is this file whole, and is everything in it as it has to be?
    python3 gpu/build.py --verify FILE           and is it what this clang makes, for every kind by its own name?
    python3 gpu/build.py --unpack FILE SET KIND OUT   one code from it, as the driver gets it

--kernels DIR takes the kernels from another folder with gpu/, draw/ and metal/, --jobs N compiles with N at once.
--no-rays leaves the ray instructions out, for tests.
Before the file is written, every code in it is compared with one compiled for that kind by its own name. --quick leaves
this out, for trials only; it saves half of the time.
CLANG names another clang than clang++. CLANG_RAYS names one for the kinds with ray instructions only. It is not needed:
that of ROCm 10.2 makes fur 5 % faster there and water 7 % slower. The same sources and the same clang and liblzma give
the same bytes, whatever the folder. liblzma is what xz comes with; without it the file gets about twice as large.

The format of the file:

    head, 32 bytes      "BLEEDNR\\0", then six numbers: format, ABI, entries, length of the file,
                        CRC-32 of the first 24 bytes and the entries, 0
    entry, 52 bytes     set and kind, 8 bytes each, filled up with 0; then nine numbers: EF_AMDGPU_MACH, place, packed
                        size, size, CRC-32 of the packed bytes, CRC-32 of the code, entry of the near code, size
                        again, children of a node in the tree that it reads (2, or 4 for AMD's ray instruction)
    data                of each entry; kinds with the same code share it. First how many parts, then how long each is packed, then they: each
                        LZMA without a head (lc, lp and pb 2). All parts unpack to the same number of bytes, a multiple of 64, but the last

Numbers have 32 bits, little end first. If the entry names a near code (it is 0xffffffff otherwise), each part was packed as if that
stood before it, so that one has to be unpacked first. The kind apple has the text of the kernels, which macOS
compiles, and a 0 behind it. In AMD code byte 48 is then set to the number of the kind and the kind's name
put after "amdgcn-amd-amdhsa--". PTX ends with the 0 that CUDA wants.
"""
import argparse
import ctypes
import ctypes.util
import lzma
import os
import re
import struct
import subprocess
import sys
import tempfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAGIC = b"BLEEDNR\0"
# Which kernels belong to which program: the same number as ABI in src/gpu.blood, which takes no file with another. Raise it in both
# with every change of what they agree on (`Job`, the blobs, the names of the kernels), and also whenever the kernels' pictures
# change, so that card and CPU never differ without a message because of an old file.
ABI = 17
FORMAT = 3
MOST = 512  # entries that the program takes: LIST_MOST in src/gpu.blood
JOB = 496
NONE = 0xffffffff
TARGET = b"amdgcn-amd-amdhsa--"

# Every kind of AMD card from Vega on that ROCm has cards for: RDNA 2 is gfx103x, RDNA 3 gfx110x, RDNA 4 gfx120x. The
# first of a line is compiled. The others have the same instructions, registers and faults (LLVM's AMDGPU.td), so
# their file differs in name and number alone; --verify compares. The number is EF_AMDGPU_MACH in LLVM's ELF.h.
AMD = [dict(gfx900=0x2c, gfx902=0x2d, gfx904=0x2e, gfx909=0x31, gfx90c=0x32), dict(gfx906=0x2f), dict(gfx908=0x30), dict(gfx90a=0x3f),
       dict(gfx942=0x4c), dict(gfx1010=0x33, gfx1011=0x34, gfx1012=0x35, gfx1013=0x42),
       dict(gfx1030=0x36, gfx1031=0x37, gfx1032=0x38, gfx1033=0x39, gfx1034=0x3e, gfx1035=0x3d, gfx1036=0x45),
       dict(gfx1100=0x41), dict(gfx1101=0x46), dict(gfx1102=0x47), dict(gfx1103=0x44), dict(gfx1150=0x43, gfx1152=0x55, gfx1153=0x58),
       dict(gfx1151=0x4a), dict(gfx1200=0x48, gfx1201=0x4e)]
# Kinds whose kernels test boxes with the card's ray instruction: gfx1100, where they ran, and gfx1101, which has the same
# instructions but for the order or register of a few.
RAYS = {"gfx1100", "gfx1101"}
# Kinds that have it too, but nobody has run it there: for a file of its own (--testers). RDNA 4 is not among them, as its
# nodes may have another format.
TESTERS = {k for line in AMD for k in line if k.startswith(("gfx103", "gfx110", "gfx115"))} - RAYS
RAYFLAGS = ["-DBLEEDNER_RAYS", "-funroll-loops"]
# Clang 24 puts the step of a path into the kernel with weather by itself. Clang 23 needs this for it: snow 14 % faster,
# rain 25 %. Only tried with the ray instruction.
RAYAIR = ["-DBLEEDNER_INLINE"]
# The sets with strands also have kernels that keep the paths in queues (kernels/stream). Without strands those are slower.
STREAM = ["-DBLEEDNER_STREAM"]
# Beside which code another is packed: that of the same set for a near kind, or that of a near set for the same kind. So for one code at most
# three are unpacked. Measured with every pair: the best choice for each alone would save another 4 %.
NEAR = dict(gfx900="gfx906", gfx904="gfx906", gfx908="gfx906", gfx1010="gfx1030", gfx1101="gfx1100", gfx1103="gfx1102", gfx1151="gfx1150", gfx1200="gfx1150")
NEARSET = dict(better="kernels", frost="kernels", looks="kernels", fur="air", frostair="air", looksair="air", drawlook="draw", inline="kernels", split="kernels",
               last="kernels", around="split")
PARTS = 4  # of each code, which are unpacked side by side

FLAGS = ["-std=c++17", "-I../gpu/include", "-O3", "-Wall", "-Wno-unknown-attributes", "-Wno-unused-function",
         "-fno-strict-aliasing", "-fno-math-errno",
         # No name of a file in the result, so that the folder does not matter.
         "-fuse-cuid=none"]
# Unrolled and copied into every caller, the patterns alone make megabytes. So those two are called, and loops stay
# loops. The step of a path is called too: inlined, its lanes lost the point where they meet, and water took twice as
# long. Simple scenes gain 10 to 20 % by it, so NVIDIA cards have a set with it for those.
CARD = ["--cuda-device-only", "-nogpulib", "-nogpuinc", "-fno-unroll-loops", "-ffp-contract=fast",
        "-DCALLED=__attribute__((__noinline__)) inline", "-mllvm", "-inline-threshold=20000"]
SETS = {"kernels": [], "fur": ["-DBLEEDNER_FUR"], "air": ["-DBLEEDNER_FUR", "-DBLEEDNER_AIR"]}
# The kernels that draw `--fast` (kernels/draw), with another job. Unrolled loops took a frame from 20 to 17 ms (RX 7900 GRE).
DRAW = {"draw": ["-funroll-loops"], "drawlook": ["-funroll-loops", "-DBLEEDNER_LOOKS"]}
DRAWJOB = 512
# gfx904 has an instruction for numbers of 16 bits, v_fma_mix, that gfx900 has not: clang makes another code of this set.
APART = {("draw", "gfx904"): "gfx900", ("drawlook", "gfx904"): "gfx900"}
# The plain set for `render --better`, which picks samples with more care. As a branch in the plain set it cost that 2 to 11 %.
BETTER = {"better": ["-DBLEEDNER_BETTER"]}
# Frosted glass, which spreads light: plain scenes, and those with fur or weather. In the other sets it cost every scene 6 to 12 %.
FROST = {"frost": ["-DBLEEDNER_FROST"], "frostair": ["-DBLEEDNER_FUR", "-DBLEEDNER_AIR", "-DBLEEDNER_FROST"]}
# Patterns with a colour and a relief of their own and materials that lie over others (shaders/Rich.metal): plain scenes, and those with fur, weather
# or frosted glass. Scenes that have none of these keep their kernels, word for word.
LOOKS = {"looks": ["-DBLEEDNER_LOOKS"], "looksair": ["-DBLEEDNER_FUR", "-DBLEEDNER_AIR", "-DBLEEDNER_FROST", "-DBLEEDNER_LOOKS"]}
INLINE = {"inline": ["-DBLEEDNER_INLINE"]}  # for NVIDIA only
# Division and square root to the last bit cost several times more on a card, and no picture needs them.
NVIDIA = ["-fgpu-flush-denormals-to-zero", "-mllvm", "-nvptx-prec-divf32=0"]
# What traces on NVIDIA's ray hardware: programs for OptiX (kernels/gpu/optix.h), which the driver compiles. All such cards are sm_75 or
# later. `last` is what is left for CUDA then, in one set for all, so that no kernel is compiled that is not used.
OPTIX = ["-DBLEEDNER_OPTIX"]
OPTIXSETS = ["kernels", "better", "fur", "air", "split", "around"]  # not those for frosted glass: such scenes stay with CUDA
# The path tracer in pieces for scenes without strands, for NVIDIA only: CUDA shades, and OptiX only walks, or CUDA does that too.
SPLIT = {"split": ["-DBLEEDNER_SPLIT", "-DBLEEDNER_STREAM"]}
# The same for OptiX, which shades too: for materials that look around them while they are shaded. The driver takes longer to compile it.
AROUND = {"around": ["-DBLEEDNER_SPLIT", "-DBLEEDNER_STREAM", "-DBLEEDNER_AROUND"]}
LAST = {"last": ["-DBLEEDNER_LAST", "-DBLEEDNER_FUR", "-DBLEEDNER_AIR"]}
# Apple's chips: macOS compiles the text of the kernels itself. Weather and --fast are for the CPU there.
APPLE = "apple"
MAC = {"kernels": [], "fur": ["-DBLEEDNER_FUR"], "better": ["-DBLEEDNER_BETTER"],
       "frost": ["-DBLEEDNER_FROST"], "frostair": ["-DBLEEDNER_FUR", "-DBLEEDNER_FROST"],
       "looks": ["-DBLEEDNER_LOOKS"], "looksair": ["-DBLEEDNER_FUR", "-DBLEEDNER_FROST", "-DBLEEDNER_LOOKS"]}
NAMES = ["bleedner_trace", "bleedner_prepare", "bleedner_paint", "bleedner_filter", "bleedner_resolve", "bleedner_bloom_start", "bleedner_bloom_pass", "bleedner_finish", "bleedner_moment"]
UNEVEN = ["bleedner_need", "bleedner_soften", "bleedner_deal", "bleedner_gather"]  # for the second pass; Macs have none
AIR = ["bleedner_flakes", "bleedner_strew", "bleedner_fall"]
QUEUES = ["bleedner_stream_start", "bleedner_stream_near", "bleedner_stream_shade", "bleedner_stream_dark"]


PENS = ["draw_1_clear", "draw_2_sort", "draw_3_pixels", "draw_4_maps", "draw_5_small", "draw_6_note", "draw_7_box", "draw_8_net",
        "draw_9_paint", "draw_things_", "draw_alone_", "draw_join_", "draw_whole_", "draw_keep_", "draw_count_",
        "draw_meter_", "draw_bright_", "draw_blur_", "draw_finish_"]


STRANDS = ("fur", "air", "frostair", "looksair")


def names(which):
    if which in DRAW:
        return set(PENS)
    if which == "last":
        return {*NAMES[1:], *AIR[1:], *UNEVEN}
    if which == "split":
        return {*NAMES[1:], *QUEUES, *UNEVEN}
    trace = {"fur": "bleedner_trace_fur", "air": "bleedner_trace_air", "frostair": "bleedner_trace_air", "looksair": "bleedner_trace_air"}.get(which, "bleedner_trace")
    return {trace, *NAMES[1:], *(AIR if which in ("air", "frostair", "looksair") else []), *(UNEVEN if which not in STRANDS else [])}


def programs(which):
    """What a set has for OptiX."""
    if which in ("split", "around"):
        return {"__raygen__near", "__raygen__dark", "__anyhit__light", *(["__raygen__shade"] if which == "around" else [])}
    return {"__raygen__trace", "__anyhit__light", *(["__intersection__strand", "__intersection__shade"] if which in ("fur", "air") else []),
            *(["__raygen__flakes"] if which == "air" else [])}


def rays(which, kind):
    return kind in RAYS and which not in DRAW


def queues(which, kind):
    return which in STRANDS and kind != "optix"


def near_of(which, kind, codes):
    """The set and kind of `codes` beside which this code is packed, or None."""
    if kind == APPLE:  # they differ in a line or two
        return ("kernels", kind) if which != "kernels" and ("kernels", kind) in codes else None
    sets = NEARSET | (dict(fur="kernels", air="kernels") if kind == "optix" else {})
    for near in ((which, NEAR.get(kind)), (sets.get(which), kind)):
        if near in codes:
            return near
    return None


def joined(path):
    """A text with all that it includes from files beside it, as Metal finds no files."""
    lines = []
    for line in path.read_text().splitlines(True):
        m = re.match(r'#include "(.*)"', line)
        # A comment alone in its line is only for who reads the files.
        lines += [joined(path.parent / m[1])] if m else [] if re.match(r"#pragma once|\s*//", line) else [line]
    return "".join(lines)


def compiled(folder, which, kind, out, extra=()):
    """The code of a set for a kind of card. PTX for sm_52 (2014) runs on every later card: the driver compiles it."""
    if kind == APPLE:
        text = "".join(f"#define {d[2:]}\n" for d in [*MAC[which], *extra]) + joined(folder / "metal/kernels.metal")
        sound(which, kind, text.encode() + b"\0")
        return text.encode() + b"\0"
    if kind == "ptx":
        how = ["-x", "cuda", *FLAGS, *CARD, *NVIDIA, "--cuda-gpu-arch=sm_52", "-S"]
    elif kind == "optix":
        how = ["-x", "cuda", *FLAGS, *CARD, *NVIDIA, "--cuda-gpu-arch=sm_75", *OPTIX, "-S"]
    else:
        # Code object version 4 is read by ROCm 4.5 and everything after it.
        how = ["-x", "hip", *FLAGS, *CARD, f"--offload-arch={kind}", "-mcode-object-version=4",
               "-fno-hip-fp32-correctly-rounded-divide-sqrt", "--no-gpu-bundle-output"]
    clang = rays(which, kind) and os.environ.get("CLANG_RAYS") or os.environ.get("CLANG") or "clang++"
    r = subprocess.run([clang, *how, *{**SETS, **INLINE, **DRAW, **BETTER, **FROST, **LOOKS, **LAST, **SPLIT, **AROUND}[which], *(RAYFLAGS if rays(which, kind) else []), *(RAYAIR if rays(which, kind) and which in ("air", "frostair", "looksair") else []),
           *(STREAM if queues(which, kind) else []), *extra, "draw.cpp" if which in DRAW else "kernels.cpp", "-o", out],
                       cwd=folder / ("draw" if which in DRAW else "gpu"), capture_output=True, text=True)
    if r.stderr:
        print(f"{which} {kind}:\n{r.stderr}", file=sys.stderr)
    if r.returncode:
        raise ValueError(f"{which} for {kind} does not compile")
    code = Path(out).read_bytes()
    code = code + b"\0" if kind in ("ptx", "optix") else spread(named(code, kind), kind)
    sound(which, kind, code)
    return code


def named(code, kind):
    """The code with the kind's name as clang 18 wrote it, amdgcn-amd-amdhsa--gfx1100, and as ROCm's libraries have it.
    Later clangs write amdgcn-amd-amdhsa-unknown-gfx1100, or amdgpu11.00-amd-... The name is in the note with the
    metadata (MessagePack), which gets shorter by that. Nothing of the code itself moves."""
    place, = struct.unpack_from("<Q", code, 40)
    parts, = struct.unpack_from("<Q", code, 32)
    for i in range(struct.unpack_from("<H", code, 60)[0]):
        line = place + 64 * i
        kindof, _, _, at, size = struct.unpack_from("<IQQQQ", code, line + 4)
        if kindof == 7 and code[at:at + 20] == struct.pack("<I", 7) + code[at + 4:at + 8] + struct.pack("<I", 32) + b"AMDGPU\0\0":
            break
    else:
        raise ValueError(f"{kind}: no note with metadata")
    long, = struct.unpack_from("<I", code, at + 4)
    note = code[at + 20:at + 20 + long]
    found = list(re.finditer(rb"\xadamdhsa\.target(?:\xd9(.)|([\xa0-\xbf]))(?=amd)", note, re.S))
    if len(found) != 1 or 20 + (long + 3) // 4 * 4 != size:
        raise ValueError(f"{kind}: the metadata is not as expected")
    m, name = found[0], TARGET + kind.encode()
    end = m.end() + (m[1][0] if m[1] else m[2][0] - 0xa0)
    if not note[m.end():end].endswith(b"-" + kind.encode()) or len(name) > 31:
        raise ValueError(f"{kind}: the code is for {note[m.end():end]}")
    note = note[:m.start()] + b"\xadamdhsa.target" + bytes([0xa0 + len(name)]) + name + note[end:]
    new = 20 + (len(note) + 3) // 4 * 4
    if new > size:
        raise ValueError(f"{kind}: no room for the name")
    code = bytearray(code)
    struct.pack_into("<I", code, at + 4, len(note))
    code[at + 20:at + size] = note.ljust(size - 20, b"\0")
    struct.pack_into("<Q", code, line + 32, new)
    for i in range(struct.unpack_from("<H", code, 56)[0]):
        part = parts + 56 * i
        if struct.unpack_from("<I", code, part)[0] == 4 and struct.unpack_from("<Q", code, part + 8)[0] == at:  # PT_NOTE
            struct.pack_into("<QQ", code, part + 32, new, new)
    return bytes(code)


def packed_number(n):
    """A number as MessagePack has it."""
    return struct.pack(">BH", 0xcd, n) if n > 255 else struct.pack("BB", 0xcc, n) if n > 127 else bytes([n])


def noted(code, name):
    """Where the metadata say how much memory a lane of the kernel with this symbol needs. The names of a kernel's entries are
    in order of the alphabet, so its symbol comes after its memory."""
    key, symbol = b".private_segment_fixed_size", b".symbol" + bytes([0xa0 + len(name)] if len(name) < 32 else [0xd9, len(name)]) + name
    end = code.find(symbol)
    at = code.rfind(key, 0, end) if end >= 0 else -1
    if at < 0:
        raise ValueError(f"{name.decode()}: no memory in the metadata")
    return at + len(key)


def spread(code, kind):
    """The code with 16 bytes more of memory a lane for each kernel that would use a multiple of 64. A wave of 32 lanes then
    has whole 4 KiB (or 2 KiB), so the stacks of all waves fall on the same places of the cache, and that also slows the kernels
    that follow in the queue. Measured on gfx1100 by this number alone: 1520 to 1536 made fur in the queues 1.4 times as
    long, 1600 1.08 times. Any change to the kernels can hit it by chance. Kinds with waves of 64 lanes (gfx9) are left as they are."""
    if kind.startswith("gfx9"):
        return code
    code = bytearray(code)
    place, = struct.unpack_from("<Q", code, 40)
    size, count = struct.unpack_from("<HH", code, 58)
    sections = [struct.unpack_from("<IIQQQQIIQQ", code, place + i * size) for i in range(count)]
    table = next(s for s in sections if s[1] == 11)  # SHT_DYNSYM
    strings = sections[table[6]]
    for at in range(table[4] + 24, table[4] + table[5], 24):
        name, _, _, section, value, _ = struct.unpack_from("<IBBHQQ", code, at)
        name = bytes(code[strings[4] + name:code.index(b"\0", strings[4] + name)])
        if not name.endswith(b".kd") or not section:
            continue
        d = sections[section][4] + value - sections[section][3]
        has, = struct.unpack_from("<I", code, d + 4)
        if has == 0 or has % 64:
            continue
        note, old, new = noted(code, name), packed_number(has), packed_number(has + 16)
        if code[note:note + len(old)] != old or len(new) != len(old):
            raise ValueError(f"{name.decode()} for {kind}: the metadata does not have its {has} bytes of memory")
        struct.pack_into("<I", code, d + 4, has + 16)
        code[note:note + len(old)] = new
    return bytes(code)


def sound(which, kind, code):
    """Raises an error unless `code` has all kernels of the set and asks for nothing that a driver would have to add."""
    def need(so, what):
        if not so:
            raise ValueError(f"{which} for {kind}: {what}")
    # A file may be from before the queues: the program does without them. But all or none.
    more = {f"{q}_{'fur' if which == 'fur' else 'air'}" for q in QUEUES} if which in STRANDS else set()
    job = DRAWJOB if which in DRAW else JOB
    if kind == "optix":
        text = code[:-1].decode()
        need(code[-1] == 0, "no 0 at the end")
        need(set(re.findall(r"\.entry (\w+)\(\)", text)) == programs(which), "it has not the programs that it should")
        need(re.search(rf"\.visible \.const \.align 16 \.b8 bleedner_job\[{job}\]", text), "it does not take its job")
        need(".target sm_75" in text and not re.search(r"^\s*\.extern", text, re.M), "it needs something from outside")
        return
    if kind == "ptx":
        text = code[:-1].decode()
        need(code[-1] == 0, "no 0 at the end")
        entries = dict(re.findall(r"\.entry (\w+)\(\s*\.param \.align \d+ \.b8 \w+\[(\d+)\]", text))
        need(set(entries) in (names(which), names(which) | more), f"the kernels are {sorted(entries)}")
        need(set(entries.values()) == {str(job)}, "a kernel does not take its job")
        need(".target sm_52" in text and not re.search(r"^\s*\.extern", text, re.M), "it needs something from outside")
        return
    if kind == APPLE:
        text = code[:-1].decode("ascii")
        need(code[-1] == 0 and "\0" not in text, "no 0 at the end")
        need(not re.search(r'#include "', text), "a file is not in it")
        need(set(re.findall(r"^EACH(?:_ROW)?\((\w+),", text, re.M)) == set(NAMES), "not all kernels")
        return
    number = next((k[kind] for k in AMD if kind in k), None)
    need(code[:8] == b"\x7fELF\x02\x01\x01\x40" and code[8] == 2, "not an AMD code object of version 4")
    need(number is None or code[48] == number, "the number of another kind")
    need(code.count(TARGET + kind.encode()) == 1, "the name of another kind")
    place, = struct.unpack_from("<Q", code, 40)
    size, count = struct.unpack_from("<HH", code, 58)
    sections = [struct.unpack_from("<IIQQQQIIQQ", code, place + i * size) for i in range(count)]
    table = next(s for s in sections if s[1] == 11)  # SHT_DYNSYM
    strings = sections[table[6]]
    found = {}
    for at in range(table[4] + 24, table[4] + table[5], 24):
        name, _, _, section, value, _ = struct.unpack_from("<IBBHQQ", code, at)
        name = code[strings[4] + name:code.index(b"\0", strings[4] + name)].decode()
        need(section != 0, f"{name} is missing")
        if name.endswith(".kd"):
            s = sections[section]
            found[name[:-3]] = code[s[4] + value - s[3]:][:64]
    need(set(found) in (names(which), names(which) | more), f"the kernels are {sorted(found)}")
    for name, d in found.items():
        shared, stack, arguments = struct.unpack_from("<III", d)
        note = noted(code, name.encode() + b".kd")
        need(code[note:].startswith(packed_number(stack)), f"{name} has {stack} bytes of memory a lane, and another number in the metadata")
        # What `spread` is there for.
        need(kind.startswith("gfx9") or stack == 0 or stack % 64, f"{name} has {stack} bytes of memory a lane, a multiple of 64")
        # Arguments of the compiler's own would come after the Job. A stack of unknown size would need the driver's guess.
        need(arguments == job, f"{name} takes {arguments} bytes")
        need(shared <= 32768, f"{name} wants {shared} bytes for its group")  # what every card has
        need(not struct.unpack_from("<H", d, 56)[0] >> 11 & 1, f"{name} has a stack of unknown size")


class Lzma:
    """LZMA with a text that both sides have, which Python's own module cannot do. None of it is there if the system has no liblzma."""
    class Options(ctypes.Structure):  # lzma_options_lzma in lzma/lzma12.h
        _fields_ = [("dict_size", ctypes.c_uint32), ("preset", ctypes.c_char_p), ("preset_size", ctypes.c_uint32), ("lc", ctypes.c_uint32),
                    ("lp", ctypes.c_uint32), ("pb", ctypes.c_uint32), ("more", ctypes.c_uint32 * 12), ("enums", ctypes.c_int * 4), ("pointers", ctypes.c_void_p * 2)]

    class Filter(ctypes.Structure):
        _fields_ = [("id", ctypes.c_uint64), ("options", ctypes.c_void_p)]

    def __init__(self):
        name = ctypes.util.find_library("lzma")
        self.lib = ctypes.CDLL(name) if name else None

    def run(self, way, data, near, room):
        o = self.Options()
        if self.lib.lzma_lzma_preset(ctypes.byref(o), ctypes.c_uint32(9 | 1 << 31)):
            raise ValueError("liblzma does not know the preset")
        o.dict_size, o.lc, o.lp, o.pb, o.preset, o.preset_size = 1 << 24, 2, 2, 2, near or None, len(near)
        chain = (self.Filter * 2)(self.Filter(0x4000000000000001, ctypes.cast(ctypes.pointer(o), ctypes.c_void_p)), self.Filter(2 ** 64 - 1, None))
        out, at, used, size = ctypes.create_string_buffer(room + 1), ctypes.c_size_t(0), ctypes.c_size_t(0), ctypes.c_size_t
        if way == "pack":
            code = self.lib.lzma_raw_buffer_encode(chain, None, data, size(len(data)), out, ctypes.byref(at), size(room))
        else:
            # It may say that there is more: the mark at the end, for which there is no room.
            code = self.lib.lzma_raw_buffer_decode(chain, None, data, ctypes.byref(used), size(len(data)), out, ctypes.byref(at), size(room))
        if way == "pack" and code:
            raise ValueError(f"liblzma cannot pack: {code}")
        return out.raw[:at.value]


LZMA = Lzma()
ALONE = [dict(id=lzma.FILTER_LZMA1, preset=9 | lzma.PRESET_EXTREME, dict_size=1 << 24, lc=2, lp=2, pb=2)]


def each_part(size):
    """How long the parts of a code are."""
    return (size // PARTS + 63) // 64 * 64


def packed(code, near=b""):
    step = each_part(len(code))
    parts = [code[i:i + step] for i in range(0, len(code), step)]
    small = [LZMA.run("pack", p, near, 2 * len(p) + 4096) if near else lzma.compress(p, format=lzma.FORMAT_RAW, filters=ALONE) for p in parts]
    return struct.pack(f"<{1 + len(small)}I", len(small), *map(len, small)) + b"".join(small)


def unpacked(data, size, near=b""):
    many, = struct.unpack_from("<I", data)
    if not 1 <= many <= 16 or 4 + 4 * many > len(data):
        raise ValueError("the packed code is damaged")
    step, at, code = (size // many + 63) // 64 * 64, 4 + 4 * many, b""
    for n in struct.unpack_from(f"<{many}I", data, 4):
        room = min(step, size - len(code))
        code += LZMA.run("unpack", data[at:at + n], near, room) if near else lzma.LZMADecompressor(lzma.FORMAT_RAW, filters=ALONE).decompress(data[at:at + n], room)
        at += n
    if len(code) != size or at != len(data):
        raise ValueError("the packed code is damaged")
    return code


def renamed(code, kind, number):
    """The code of the first kind of a line for another one of it."""
    if kind in ("ptx", "optix", APPLE):
        return code
    code = bytearray(code)
    code[48] = number
    at = code.index(TARGET) + len(TARGET)
    code[at:at + len(kind)] = kind.encode()
    return bytes(code)


def bundle(codes, jobs=8):
    """The file. `codes` has for every set and first kind its code."""
    lines = {next(iter(k)): k for k in AMD} | {"ptx": dict(ptx=0), "optix": dict(optix=0), APPLE: {APPLE: 0}}
    numbers = {k: n for line in AMD for k, n in line.items()}
    lines = {(s, k): {k: numbers[k]} if (s, k) in APART else {n: v for n, v in lines[k].items() if (s, n) not in APART} for s, k in codes}
    index, body = [], b""
    names = [(which, name) for which, kind in codes for name in lines[which, kind]]
    start = 32 + 52 * len(names)
    near = {key: near_of(*key, codes) if LZMA.lib else None for key in codes}
    with ThreadPoolExecutor(jobs) as pool:
        ready = dict(zip(codes, pool.map(lambda key: packed(codes[key], codes[near[key]] if near[key] else b""), codes)))
    for (which, kind), code in codes.items():
        base, small = near[which, kind], ready[which, kind]
        for name, number in lines[which, kind].items():
            index += [struct.pack("<8s8s9I", which.encode(), name.encode(), number, start + len(body), len(small), len(code), zlib.crc32(small),
                                  zlib.crc32(renamed(code, name, number)), names.index(base) if base else NONE, len(code), 4 if rays(which, kind) else 2)]
        body += small
    if len(index) > MOST:
        raise ValueError(f"{len(index)} entries, and the program takes {MOST}: raise MOST here and LIST_MOST in src/gpu.blood")
    head, index = MAGIC + struct.pack("<4I", FORMAT, ABI, len(index), start + len(body)), b"".join(index)
    return head + struct.pack("<2I", zlib.crc32(head + index), 0) + index + body


def codes(file):
    """Every code of a file by set and kind, or an error: what src/gpu.blood does with the one it needs."""
    if len(file) < 32 or file[:8] != MAGIC:
        raise ValueError("not a file of kernels")
    form, abi, n, length, crc, spare = struct.unpack_from("<6I", file, 8)
    if form != FORMAT or abi != ABI:
        raise ValueError(f"format {form}, ABI {abi}; this is for {FORMAT} and {ABI}")
    if spare or length != len(file) or 32 + 52 * n > length or crc != zlib.crc32(file[:24] + file[32:32 + 52 * n]):
        raise ValueError("the file is damaged")
    entries = [struct.unpack_from("<8s8s9I", file, 32 + 52 * i) for i in range(n)]
    raws = {}

    def raw(e, deep=0):
        if e[3] not in raws:
            small = file[e[3]:e[3] + e[4]]
            if len(small) != e[4] or zlib.crc32(small) != e[6] or e[8] != NONE and (e[8] >= n or deep > 2):
                raise ValueError("the packed code is damaged")
            if e[8] != NONE and not LZMA.lib:
                raise ValueError("to unpack this file takes liblzma, which comes with xz")
            raws[e[3]] = unpacked(small, e[5], raw(entries[e[8]], deep + 1) if e[8] != NONE else b"")
        return raws[e[3]]
    made = {}
    for e in entries:
        which, kind = (w.rstrip(b"\0").decode() for w in e[:2])
        code = renamed(raw(e), kind, e[2])
        if len(code) != e[5] or e[9] != e[5] or zlib.crc32(code) != e[7]:
            raise ValueError(f"{which} for {kind} is damaged")
        made[which, kind] = code
    return made


def wanted(kinds):
    """Every set and kind that a file for these kinds has to have."""
    sets = [*SETS, *DRAW, *BETTER, *FROST, *LOOKS]
    more = [*INLINE, *LAST, *SPLIT]
    return [(s, k) for k in kinds for s in (MAC if k == APPLE else [*sets, *more] if k == "ptx" else sets)] + [(s, "optix") for s in OPTIXSETS if "ptx" in kinds]


def build(folder, todo, jobs, extra=()):
    with tempfile.TemporaryDirectory(prefix="bleedner-kernels-") as tmp, ThreadPoolExecutor(jobs) as pool:
        waits = {(s, k): pool.submit(compiled, folder, s, k, f"{tmp}/{s}.{k}", extra) for s, k in dict.fromkeys(todo)}
        return {key: w.result() for key, w in waits.items()}


def compare(file, todo, folder, jobs, extra=(), known={}):
    """Unpacks every code of the finished file as the program does, and raises an error unless the file has just those of
    `todo`, each with all its kernels and the number of its kind, and each to the byte what clang makes for that kind by
    its own name. `known` has codes that were compiled so already."""
    made = codes(file)
    if set(made) != set(todo):
        raise ValueError(f"the file has not what it should: {sorted(set(made) ^ set(todo))}")
    for (which, kind), code in made.items():
        sound(which, kind, code)
    fresh = {**build(folder, [key for key in todo if key not in known], jobs, extra), **known}
    wrong = [f"{which} for {kind}" for which, kind in todo if made[which, kind] != fresh[which, kind]]
    if wrong:
        raise ValueError(f"not what clang makes for that kind by its own name: {', '.join(wrong)}")
    for which in dict.fromkeys(s for s, _ in todo):
        print(f"checked {which}: {' '.join(k for s, k in todo if s == which)}")
    print(f"all {len(todo)} codes are to the byte what clang makes for each kind by its own name")


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--arch")
    a.add_argument("-o", dest="out", type=Path)
    a.add_argument("--kernels", type=Path, default=HERE / "kernels")
    a.add_argument("--jobs", type=int, default=min(os.cpu_count() or 1, 8))
    a.add_argument("--testers", action="store_true")
    a.add_argument("--quick", action="store_true")
    a.add_argument("--no-rays", action="store_true")
    a.add_argument("--flags", default="", help="more flags for clang, for trials")
    a.add_argument("--check", type=Path)
    a.add_argument("--verify", type=Path)
    a.add_argument("--unpack", nargs=4)
    o = a.parse_args()
    if o.unpack:
        file, which, kind, out = o.unpack
        Path(out).write_bytes(codes(Path(file).read_bytes())[which, kind])
        return
    if o.check or o.verify:
        path = o.check or o.verify
        file = path.read_bytes()
        made = codes(file)
        # What this file has with ray instructions.
        entries = [struct.unpack_from("<8s8s9I", file, 32 + 52 * i) for i in range(struct.unpack_from("<I", file, 16)[0])]
        RAYS.clear()
        RAYS.update(e[1].rstrip(b"\0").decode() for e in entries if e[10] == 4)
        for (which, kind), code in made.items():
            sound(which, kind, code)
        print(f"{path}: {len(made)} codes for {len({k for _, k in made})} kinds are whole")
        if o.verify:
            compare(file, list(made), o.kernels, o.jobs, o.flags.split())
        return
    firsts = [next(iter(k)) for k in AMD] + ["ptx"]
    if o.testers:
        RAYS.clear()
        RAYS.update(TESTERS)
        firsts = [k for k in firsts if k in TESTERS]
    if o.no_rays:
        RAYS.clear()
    o.out = o.out or HERE.parent / ("bleedner-gpu-testers.kernels" if o.testers else "bleedner-gpu.kernels")
    kinds = o.arch.split() if o.arch is not None else [APPLE] if sys.platform == "darwin" and not o.testers else firsts
    firsts = [*firsts, *([] if o.testers else [APPLE])]
    if not kinds or not set(kinds) <= set(firsts):
        sys.exit(f"--arch takes some of: {' '.join(firsts)}")
    firsts, extra = [k for k in firsts if k in kinds], o.flags.split()
    made = build(o.kernels, wanted(firsts) + [key for key, first in APART.items() if first in firsts], o.jobs, extra)
    file = bundle(made, o.jobs)
    if o.quick:
        codes(file)
        print("NOT compared with the code of each kind: not for a release")
    else:
        lines = {next(iter(k)): k for k in AMD} | {"ptx": ["ptx"], APPLE: [APPLE]}
        compare(file, wanted([k for first in firsts for k in lines[first]]), o.kernels, o.jobs, extra, made)
    # In one step, so that a program that starts now finds the old file or the new one, and only when all is right.
    fresh = o.out.with_name(o.out.name + ".new")
    fresh.write_bytes(file)
    fresh.replace(o.out)
    print(f"{o.out}: {len(file)} bytes, {len(made)} codes")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, StopIteration, zlib.error, struct.error) as error:
        sys.exit(f"GPU build failed: {error}")
