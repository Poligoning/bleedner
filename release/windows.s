// What Microsoft's libraries have and those of llvm-mingw have not under these names. release/windows.sh uses it.
    .globl _fltused, __chkstk, __CTOR_LIST__, __DTOR_LIST__
    .text
__chkstk:
    jmp ___chkstk_ms
    .section .rdata,"dr"
    .p2align 3
// Lists of functions to call at the start and the end, with none in them.
__CTOR_LIST__:
__DTOR_LIST__:
    .quad -1, 0
// A program that counts with fractions asks for this name.
_fltused:
    .long 1
