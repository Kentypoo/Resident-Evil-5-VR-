#include "filter_patch.h"
#include "../util/log.h"

#include <MinHook.h>
#include <windows.h>

#include <atomic>
#include <cstring>

// ---- Why (2026-09-12) --------------------------------------------------
// A tester asked for RE5's colour filter - the heavy yellow grade - to be
// removable. The community trainer has that option, so the same trick as the
// laser sight found it: capture the game's code with the option off and on
// (state_probe.cpp) and diff. It changes exactly one byte.
//
// The site copies a block of effect settings and decides the effect's own
// "enabled" flag:
//     cmp  byte ptr [edx+44h], 0
//     je   skip                     <- exe+3C2FF7, this jump
//     cmp  dword ptr [edx+48h], 0
//     je   skip
//     mov  ecx, 1
//     jmp  store
//   skip:
//     xor  ecx, ecx
//   store:
//     mov  byte ptr [eax+64h], cl
// Forcing the jump makes that flag always 0, so the filter never turns on.
// Unlike the laser patch this one is reversible at runtime: the game re-runs
// this copy as settings change, so the picture follows the toggle. Applied at
// startup - the tester who asked for it wanted the grade gone - and the menu
// puts the original look back for anyone who prefers it.

namespace {

constexpr DWORD kRva = 0x3C2FF3;                              // "cmp byte ptr [edx+44h],0 / je"
constexpr BYTE kOriginal[6] = { 0x80, 0x7A, 0x44, 0x00, 0x74, 0x0D };

constexpr DWORD kRvaBioHazeDraw = 0x42C4C0;                   // uBioHazeFilter::draw (ret 4)
constexpr BYTE kBioHazePrologue[11] = { 0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF0, 0x83, 0xEC, 0x54, 0x53, 0x56 };
constexpr DWORD kRvaHazeDraw = 0x078010;                      // uHazeFilter::draw (ret 4)
constexpr BYTE kHazePrologue[11] = { 0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF0, 0x83, 0xEC, 0x64, 0x53, 0x56 };

using HazeDrawFn = void(__fastcall*)(void* self, void* edxUnused, void* arg);
HazeDrawFn g_origBioHazeDraw = nullptr;
HazeDrawFn g_origHazeDraw = nullptr;
bool g_hazeAvailable = false;
std::atomic<bool> g_hazeOff{ true };

void __fastcall hkBioHazeDraw(void* self, void* edxUnused, void* arg)
{
    if (g_hazeOff.load(std::memory_order_relaxed))
        return;
    if (g_origBioHazeDraw)
        g_origBioHazeDraw(self, edxUnused, arg);
}

void __fastcall hkHazeDraw(void* self, void* edxUnused, void* arg)
{
    if (g_hazeOff.load(std::memory_order_relaxed))
        return;
    if (g_origHazeDraw)
        g_origHazeDraw(self, edxUnused, arg);
}

bool TryHookHazeFn(uintptr_t base, DWORD rva, const BYTE* expected, size_t expectedLen,
    void* detour, HazeDrawFn* outOrig, const char* name)
{
    void* target = reinterpret_cast<void*>(base + rva);
    if (std::memcmp(target, expected, expectedLen) != 0) {
        Log_Printf("FilterPatch: %s prologue mismatch at exe+%lX", name, rva);
        return false;
    }
    const MH_STATUS stCreate = MH_CreateHook(target, detour, reinterpret_cast<void**>(outOrig));
    if (stCreate != MH_OK && stCreate != MH_ERROR_ALREADY_CREATED) {
        Log_Printf("FilterPatch: MH_CreateHook(%s) failed -> %d", name, static_cast<int>(stCreate));
        return false;
    }
    const MH_STATUS stEnable = MH_EnableHook(target);
    if (stEnable != MH_OK && stEnable != MH_ERROR_ENABLED) {
        Log_Printf("FilterPatch: MH_EnableHook(%s) failed -> %d", name, static_cast<int>(stEnable));
        return false;
    }
    Log_Printf("FilterPatch: %s hooked at exe+%lX", name, rva);
    return true;
}

void InstallHazeHooks()
{
    if (g_hazeAvailable)
        return;
    const MH_STATUS stInit = MH_Initialize();
    if (stInit != MH_OK && stInit != MH_ERROR_ALREADY_INITIALIZED) {
        Log_Printf("FilterPatch: MH_Initialize failed for haze hooks -> %d", static_cast<int>(stInit));
        return;
    }
    const uintptr_t base = reinterpret_cast<uintptr_t>(GetModuleHandleA(nullptr));
    if (!base)
        return;
    const bool okBio = TryHookHazeFn(base, kRvaBioHazeDraw, kBioHazePrologue, sizeof(kBioHazePrologue),
        reinterpret_cast<void*>(&hkBioHazeDraw), &g_origBioHazeDraw, "uBioHazeFilter::draw");
    const bool okHaze = TryHookHazeFn(base, kRvaHazeDraw, kHazePrologue, sizeof(kHazePrologue),
        reinterpret_cast<void*>(&hkHazeDraw), &g_origHazeDraw, "uHazeFilter::draw");
    g_hazeAvailable = okBio || okHaze;
}
constexpr int kJumpOffset = 4;                                // the je opcode within kOriginal
constexpr BYTE kJmpShort = 0xEB;

bool g_verified = false;
bool g_filterOff = true; // default: filter removed (user, 2026-09-12); the menu puts the original look back

BYTE* Site()
{
    return reinterpret_cast<BYTE*>(GetModuleHandleA(nullptr)) + kRva;
}

void WriteJumpOpcode(BYTE value)
{
    BYTE* at = Site() + kJumpOffset;
    DWORD oldProtect = 0;
    VirtualProtect(at, 1, PAGE_EXECUTE_READWRITE, &oldProtect);
    *at = value;
    VirtualProtect(at, 1, oldProtect, &oldProtect);
    FlushInstructionCache(GetCurrentProcess(), at, 1);
}

} // namespace

void FilterPatch_Install()
{
    InstallHazeHooks();

    const BYTE* at = Site();
    BYTE patched[sizeof(kOriginal)];
    std::memcpy(patched, kOriginal, sizeof(patched));
    patched[kJumpOffset] = kJmpShort;
    g_verified = std::memcmp(at, kOriginal, sizeof(kOriginal)) == 0 ||
        std::memcmp(at, patched, sizeof(patched)) == 0;
    if (!g_verified) {
        Log_Printf("FilterPatch: exe+%lX holds %02X %02X %02X %02X %02X %02X, not the expected instructions - "
                   "the menu option will do nothing",
            kRva, at[0], at[1], at[2], at[3], at[4], at[5]);
        return;
    }
    WriteJumpOpcode(kJmpShort);
    Log_Printf("FilterPatch: RE5's colour filter removed (exe+%lX) - the menu can put the original look back", kRva + kJumpOffset);
}

// The menu replaced F10 (2026-09-13).
void FilterPatch_OnEndScene()
{
}

bool FilterPatch_IsAvailable()
{
    return g_verified;
}

bool FilterPatch_IsFilterRemoved()
{
    return g_verified && g_filterOff;
}

void FilterPatch_SetFilterRemoved(bool removed)
{
    if (!g_verified || removed == g_filterOff)
        return;
    g_filterOff = removed;
    WriteJumpOpcode(g_filterOff ? kJmpShort : kOriginal[kJumpOffset]);
    Log_Printf("FilterPatch: RE5's colour filter now %s", g_filterOff ? "OFF" : "ON");
}

bool FilterPatch_IsHazeAvailable()
{
    return g_hazeAvailable;
}

bool FilterPatch_IsHazeRemoved()
{
    return g_hazeAvailable && g_hazeOff.load(std::memory_order_relaxed);
}

void FilterPatch_SetHazeRemoved(bool removed)
{
    if (!g_hazeAvailable)
        return;
    const bool prev = g_hazeOff.exchange(removed, std::memory_order_relaxed);
    if (prev != removed)
        Log_Printf("FilterPatch: heat haze now %s", removed ? "OFF" : "ON");
}
