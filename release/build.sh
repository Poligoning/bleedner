#!/usr/bin/env bash
# release/build.sh [OUT] : the release build of bleedner, by default to ./bleedner in the folder above. See README.md.
#
# Builds three times: to count what runs often (PGO), to see which functions small jobs need, and the program itself.
# BLOOD, CLANG and LLD name other tools than blood, clang and ld.lld. KEEP=DIR keeps the files made on the way.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$(dirname "$here")
out=$(realpath -m "${1:-$root/bleedner}")
# Every picture is baked here, and the folder of the one who builds stays as it is.
export BLEEDNER_CACHE=off
say() { printf '%s\n' "$*" >&2; }
stop() { say "release/build.sh: $*"; exit 1; }
[ "$(uname -sm)" = "Linux x86_64" ] || stop "for Linux on x86-64 only; the plain build in the README works elsewhere"
tool() { command -v "$1" || stop "$1 is missing"; }
blood=$(tool "${BLOOD:-blood}")
clang=$(tool "${CLANG:-clang}")
lld=$(tool "${LLD:-ld.lld}")
# The profile is read by the LLVM that wrote it.
profdata=$("$clang" -print-prog-name=llvm-profdata)
profdata=$(tool "$profdata")
nm=$("$clang" -print-prog-name=llvm-nm)
nm=$(tool "$nm")
if [ -n "${KEEP:-}" ]; then
    mkdir -p "$KEEP"
    tmp=$(cd "$KEEP" && pwd)
    rm -rf "$tmp/raw" "$tmp/files"
else
    tmp=$(mktemp -d)
    trap 'rm -rf "$tmp"' EXIT
fi
mkdir -p "$tmp/raw" "$tmp/files"

# build OUT FLAGS... : the documented build and some flags
build() {
    local to=$1
    shift
    (cd "$root" && "$blood" build --release --lto=full "$@" bleedner.main -o "$to") >"$tmp/blood.log" 2>&1 || {
        cat "$tmp/blood.log" >&2
        stop "the build failed"
    }
}

# tools NAME WORDS... : a compiler for blood, whose linker also gets WORDS. With NAME "names" the program keeps the names
# of its functions. Blood takes the ld.lld beside a compiler that is called clang.
tools() {
    local dir=$tmp/$1 name=$1
    shift
    mkdir -p "$dir"
    printf '#!/usr/bin/env bash\nexec %q "$@"\n' "$clang" >"$dir/clang"
    {
        echo '#!/usr/bin/env bash'
        echo 'words=()'
        if [ "$name" = names ]; then
            echo 'for w in "$@"; do case "$w" in -s | --strip-all) ;; *) words+=("$w") ;; esac; done'
        else
            echo 'words=("$@")'
        fi
        printf 'exec %q "${words[@]}"' "$lld"
        [ $# = 0 ] || printf ' %q' "$@"
        echo
    } >"$dir/ld.lld"
    chmod +x "$dir/clang" "$dir/ld.lld"
    echo "$dir/clang"
}

# job ARGS... : one run of the program that counts. Every one has to work.
job() {
    "$tmp/counting" "$@" >"$tmp/job.log" 2>&1 || {
        tail -n 20 "$tmp/job.log" >&2
        stop "this training run failed: bleedner $*"
    }
}

train() {
    local t=$here/train f
    cd "$tmp/files"
    export LLVM_PROFILE_FILE="$tmp/raw/%4m.profraw"
    job version
    job spec
    # Models, and every kind of report.
    for f in "$t"/{part,table,shapes,cuts,many,film}.pipe; do
        job eval --out a.glb "$f"
        job eval --json --scene --out a.glb "$f"
    done
    job eval --full --scene --draw a.svg "$t/part.pipe"
    job eval --out-dir . --ext obj --ext stl --variant "x=1" --variant "x=2" "$t/batch.pipe"
    # Large files, written and read.
    job eval --out big.stl --out big.obj --out big.glb "$t/big.pipe"
    for f in big.stl big.obj big.glb; do
        job convert "$f" b.glb b.3mf b.ply
    done
    job inspect --json big.stl
    # Pictures: traced, drawn, with a picture on a part, moving, of bodies that fall.
    job render --size 256x256 --spp 8 --out pic.png "$t/table.pipe"
    sed 's/{pic}/pic.png/' "$t/room.pipe" >room.pipe
    job render --size 480x360 --spp 24 --out a.png room.pipe
    job render --fast --size 1280x720 --out a.png room.pipe
    job eval --scene --out a.glb room.pipe
    for f in "$root"/tests/gpu/scenes/*.pipe; do
        # Not those that want a file from the tests.
        grep -qE '_tex=|texture=|hdri=|load\(' "$f" && continue
        job render --size 128x96 --spp 6 --out a.png "$f"
    done
    for f in "$t/film.pipe" "$t/falling.pipe"; do
        job render --fast --out a.gif "$f"
        job eval --scene --out a.glb "$f"
    done
    job render --frames 3 --size 128x96 --spp 4 --out a.png "$t/falling.pipe"
    # For Roblox: baked pictures, collision boxes and pieces.
    for f in "$root"/examples/roblox/{crate,house,lamp_post}.pipe; do
        job eval --roblox --out a.glb "$f"
    done
    cd "$root"
}

# order PROGRAM : the functions of small jobs, in the order of their first use
order() {
    local t=$here/train f i=0
    "$clang" -O2 -o "$tmp/order" "$here/order.c"
    "$nm" -n "$1" >"$tmp/names.txt"
    printf 'a = box(1)\n' >"$tmp/files/box.pipe"
    cd "$tmp/files"
    # The smallest first: what it needs should lie together.
    for f in box.pipe "$t"/{table,part,film,shapes}.pipe; do
        i=$((i + 1))
        "$tmp/order" "$tmp/names.txt" "$1" eval --out "o$i.glb" "$f" >"$tmp/first$i.txt" &
    done
    "$tmp/order" "$tmp/names.txt" "$1" version >"$tmp/first0.txt" &
    for f in $(jobs -p); do wait "$f" || stop "the functions of a small job could not be listed (is ptrace allowed?)"; done
    cat "$tmp/first1.txt" "$tmp/first0.txt" "$tmp"/first[2-9].txt | awk '!seen[$0]++' >"$tmp/order.txt"
    cd "$root"
}

say "1/3 counting what runs often"
BLOOD_CC=$(tools plain) build "$tmp/counting" --pgo "generate=$tmp/raw"
start=$SECONDS
train
say "    trained in $((SECONDS - start)) s"
"$profdata" merge -o "$tmp/bleedner.profdata" "$tmp"/raw/*.profraw
say "2/3 looking which functions small jobs need"
BLOOD_CC=$(tools names) build "$tmp/named" --pgo "use=$tmp/bleedner.profdata"
[ -n "$("$nm" "$tmp/named" 2>/dev/null | head -n 1)" ] || stop "blood did not use the linker of release/build.sh"
order "$tmp/named"
[ "$(wc -l <"$tmp/order.txt")" -gt 100 ] || stop "too few functions were seen"
say "    $(wc -l <"$tmp/order.txt") functions"
say "3/3 the program"
BLOOD_CC=$(tools ordered --symbol-ordering-file="$tmp/order.txt" --no-warn-symbol-ordering) build "$tmp/bleedner" --pgo "use=$tmp/bleedner.profdata"
"$tmp/bleedner" eval --out "$tmp/files/last.glb" "$here/train/table.pipe" >/dev/null 2>&1 || stop "the program does not run"
# Into its place in one step, also while an old one runs.
mkdir -p "$(dirname "$out")"
cp "$tmp/bleedner" "$out.new"
mv -f "$out.new" "$out"
say "made $out ($(stat -c %s "$out") bytes)"
