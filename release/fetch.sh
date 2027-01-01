#!/usr/bin/env bash
# release/fetch.sh NAME DIR : one of the tools that builds need, from its makers' release into DIR, which must not be there yet.
#
#   blood        the compiler of Blood, for this machine (Linux on x86-64, macOS on Apple chips)
#   llvm         clang with lld, the profile tools and the code for graphics cards, for Linux on x86-64
#   llvm-mingw   the libraries for the Windows program, for Linux on x86-64
#
# A file is unpacked only if it has the checksum below. For another version, change the address and the checksum together;
# GitHub shows the checksum beside each file of a release. Blood's version also stands in package.blood.
set -euo pipefail
stop() { printf 'release/fetch.sh: %s\n' "$*" >&2; exit 1; }
[ $# = 2 ] || stop "give a name and a folder"
[ ! -e "$2" ] || stop "$2 is there already"
only=()
case "$1 $(uname -sm)" in
"blood Linux x86_64")
    from=https://github.com/anomalyco/blood/releases/download/v0.0.22/blood-0.0.22-linux-x86_64.tar.gz
    sum=f2189452575967f00d754e8a9c67dc6a915f9d8e8110b65514dcf52547e20b7b
    has=blood
    ;;
"blood Darwin arm64")
    from=https://github.com/anomalyco/blood/releases/download/v0.0.22/blood-0.0.22-macos-arm64.tar.gz
    sum=c25990eff1787df0a1be04a66173f5f46c32d0c9c90766ec3b28a70d6f17d5c4
    has=blood
    ;;
"llvm Linux x86_64")
    # The version that the kernels of 1.0.0 were made with, all but those with ray instructions.
    from=https://github.com/llvm/llvm-project/releases/download/llvmorg-23.1.7/LLVM-23.1.7-Linux-X64.tar.zst
    sum=bfee2ae6c504a25959214f4af7bfaa7e29b4aaef54f98f59daa3385449c5baf0
    has=bin/clang++
    # The rest is over 10 times as much.
    only=(--wildcards '*/bin/clang' '*/bin/clang++' '*/bin/clang-[0-9]*' '*/bin/lld' '*/bin/ld.lld' '*/bin/lld-link' '*/bin/llvm-profdata' '*/bin/llvm-nm' '*/lib/clang/*')
    ;;
"llvm-mingw Linux x86_64")
    from=https://github.com/mstorsjo/llvm-mingw/releases/download/20261215/llvm-mingw-20261215-ucrt-ubuntu-22.04-x86_64.tar.xz
    sum=7f4e94c4c3a22644d55d161c15c3c0cb4aae2373a83af87e460bb8c0af7058be
    has=bin/llvm-lib
    ;;
*) stop "no $1 for $(uname -sm)" ;;
esac
mkdir -p "$(dirname "$2")"
tmp=$(mktemp -d "$2.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
file=$tmp/${from##*/}
curl -fsSL --proto '=https' --proto-redir '=https' --retry 4 --retry-all-errors --connect-timeout 20 -o "$file" "$from"
if command -v sha256sum >/dev/null; then got=$(sha256sum "$file"); else got=$(shasum -a 256 "$file"); fi
[ "${got%% *}" = "$sum" ] || stop "${file##*/} has the checksum ${got%% *}, not $sum"
mkdir "$tmp/out"
case "$file" in
*.zst) zstd -dc --long=31 "$file" | tar -xf - -C "$tmp/out" "${only[@]}" ;;
*) tar -xf "$file" -C "$tmp/out" ;;
esac
# All of them have one folder with everything in it, or nothing above it.
top=$tmp/out
[ -e "$top/$has" ] || for d in "$tmp"/out/*; do [ -e "$d/$has" ] && top=$d; done
[ -e "$top/$has" ] || stop "${file##*/} has no $has"
mv "$top" "$2"
