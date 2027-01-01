#!/usr/bin/env bash
# release/windows.sh MINGW [OUT] : bleedner.exe for Windows on x86-64, made on Linux or a Mac, by default ./bleedner.exe in the folder above.
#
# MINGW is an unpacked llvm-mingw (ucrt, for this machine) from https://github.com/mstorsjo/llvm-mingw/releases. Blood asks
# for Microsoft's libraries by name, and gets those of llvm-mingw under these names. BLOOD names another blood. See README.md.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
root=$(dirname "$here")
stop() { printf 'release/windows.sh: %s\n' "$*" >&2; exit 1; }
[ $# -ge 1 ] || stop "the folder of llvm-mingw is missing"
[ -d "$1" ] || stop "there is no folder $1"
mingw=$(cd "$1" && pwd)
out=${2:-$root/bleedner.exe}
case "$out" in /*) ;; *) out=$PWD/$out ;; esac
from=$mingw/x86_64-w64-mingw32/lib
[ -f "$from/libucrt.a" ] && [ -x "$mingw/bin/llvm-lib" ] || stop "$1 is no llvm-mingw"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/lib"
for name in bcrypt kernel32 synchronization ucrt ws2_32; do
    cp "$from/lib$name.a" "$tmp/lib/$name.lib"
done
cp "$from/libmoldname.a" "$tmp/lib/oldnames.lib"
join() {
    local to=$1
    shift
    "$mingw/bin/llvm-lib" -nologo "-out:$tmp/lib/$to.lib" "$@"
}
"$mingw/bin/x86_64-w64-mingw32-clang" -c "$here/windows.s" -o "$tmp/windows.o"
join msvcrt "$from/crt2.o" "$from/libmingw32.a" "$from/libmingwex.a"
join vcruntime "$tmp/windows.o" "$mingw"/lib/clang/*/lib/windows/libclang_rt.builtins-x86_64.a
# Nothing of it is used, but it is asked for.
"$mingw/bin/llvm-ar" rc "$tmp/lib/legacy_stdio_definitions.lib"
cd "$root"
LIB=$tmp/lib "${BLOOD:-blood}" build --release bleedner.main --target windows-x64 -o "$out"
