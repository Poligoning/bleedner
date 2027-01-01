// What driver.cpp takes from Linux, for the stand-in as a DLL (build.py --windows). Only as much as it uses.
#pragma once
#include <windows.h>

#include <fcntl.h>
#include <io.h>
#include <malloc.h>
#include <process.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define O_CLOEXEC (O_NOINHERIT | O_BINARY)
#define aligned_alloc(align, bytes) _aligned_malloc(bytes, align)
#define release_memory _aligned_free
enum { PROT_NONE = 0, PROT_READ = 1, PROT_WRITE = 2, MAP_PRIVATE = 0, MAP_ANONYMOUS = 0 };
#define MAP_FAILED nullptr

static void pause() { Sleep(INFINITE); }
static void *mmap(void *, size_t bytes, int, int, int, int) { return VirtualAlloc(nullptr, bytes, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE); }
static int munmap(void *p, size_t) { return VirtualFree(p, 0, MEM_RELEASE) ? 0 : -1; }
static int mprotect(void *p, size_t bytes, int how) {
    DWORD before;
    return VirtualProtect(p, bytes, how ? PAGE_READWRITE : PAGE_NOACCESS, &before) ? 0 : -1;
}
static ssize_t own_path(char *to, size_t room) {
    DWORD n = GetModuleFileNameA(nullptr, to, (DWORD)room);
    for (DWORD i = 0; i < n; ++i) if (to[i] == '\\') to[i] = '/';
    return n;
}

// Takes a function out of this library's own list, so that GetProcAddress does not find it. False if it has none of this name.
static bool forget_one(const char *name) {
    HMODULE me;
    GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT, (const char *)forget_one, &me);
    char *base = (char *)me;
    auto *head = (IMAGE_NT_HEADERS *)(base + ((IMAGE_DOS_HEADER *)base)->e_lfanew);
    auto *list = (IMAGE_EXPORT_DIRECTORY *)(base + head->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT].VirtualAddress);
    auto *names = (DWORD *)(base + list->AddressOfNames), *at = (DWORD *)(base + list->AddressOfFunctions);
    auto *places = (WORD *)(base + list->AddressOfNameOrdinals);
    for (DWORD i = 0; i < list->NumberOfNames; ++i) {
        if (strcmp(base + names[i], name)) continue;
        DWORD *f = at + places[i], before;
        if (!VirtualProtect(f, sizeof *f, PAGE_READWRITE, &before)) return false;
        *f = 0;
        VirtualProtect(f, sizeof *f, before, &before);
        return true;
    }
    return false;
}
