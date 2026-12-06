#include "filter_patch.h"
#include "d3d9_hooks.h"
#include "camera_rig_hook.h"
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
constexpr DWORD kRvaVolumeNoiseDraw = 0x06B230;               // uVolumeNoiseFilter::draw (ret 4)
constexpr BYTE kVolumeNoisePrologue[14] = { 0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF0, 0x83, 0xEC, 0x64, 0x53, 0x56, 0x8B, 0x75, 0x08 };
constexpr DWORD kRvaNoiseFogDraw = 0x06C180;                  // uNoiseFogFilter::draw (ret 4)
constexpr BYTE kNoiseFogPrologue[14] = { 0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF0, 0x83, 0xEC, 0x64, 0x53, 0x56, 0x8B, 0x75, 0x08 };
constexpr DWORD kRvaDofDraw = 0x063DC0;                       // uDOFFilter::draw
constexpr BYTE kDofPrologue[11] = { 0xA1, 0x2C, 0x45, 0x23, 0x01, 0x83, 0xB8, 0xD4, 0x68, 0x00, 0x00 };
constexpr DWORD kRvaMotionBlurDraw = 0x070990;                // uMotionBlurFilter::draw
constexpr BYTE kMotionBlurPrologue[11] = { 0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF0, 0x8B, 0x15, 0x2C, 0x45, 0x23 };
constexpr DWORD kRvaDirectionalGlowDraw = 0x078FE0;           // uDirectionalGlowFilter::draw
constexpr BYTE kDirectionalGlowPrologue[11] = { 0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF0, 0x83, 0xEC, 0x34, 0x53, 0x56 };
constexpr DWORD kRvaFishEyeDraw = 0x0799B0;                   // uFishEyeFilter::draw
constexpr BYTE kFishEyePrologue[11] = { 0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF8, 0x83, 0xEC, 0x0C, 0x53, 0x56 };
constexpr DWORD kRvaLightScatteringDraw = 0x0840B0;           // uLightScatteringFilter::draw
constexpr BYTE kLightScatteringPrologue[11] = { 0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF0, 0x83, 0xEC, 0x54, 0x53, 0x56 };
constexpr DWORD kRvaMovieDraw = 0x23F4D0;                     // uMovie::draw (ret 4)
constexpr BYTE kMoviePrologue[12] = { 0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF8, 0x83, 0xEC, 0x74, 0x53, 0x56, 0x57 };
constexpr DWORD kRvaCinemaScopeDraw = 0x44F9F0;               // uCinemaScope::draw (ret 4)
constexpr BYTE kCinemaScopePrologue[16] = { 0x83, 0xEC, 0x18, 0x53, 0x55, 0x8B, 0x6C, 0x24, 0x24, 0x8B, 0x45, 0x08, 0x56, 0x57, 0x8B, 0xF9 };

using HazeDrawFn = void(__fastcall*)(void* self, void* edxUnused, void* arg);
HazeDrawFn g_origBioHazeDraw = nullptr;
HazeDrawFn g_origHazeDraw = nullptr;
HazeDrawFn g_origVolumeNoiseDraw = nullptr;
HazeDrawFn g_origNoiseFogDraw = nullptr;
HazeDrawFn g_origDofDraw = nullptr;
HazeDrawFn g_origMotionBlurDraw = nullptr;
HazeDrawFn g_origDirectionalGlowDraw = nullptr;
HazeDrawFn g_origFishEyeDraw = nullptr;
HazeDrawFn g_origLightScatteringDraw = nullptr;
HazeDrawFn g_origMovieDraw = nullptr;
HazeDrawFn g_origCinemaScopeDraw = nullptr;
bool g_hazeAvailable = false;
std::atomic<bool> g_hazeOff{ true };
std::atomic<unsigned long long> g_lastMovieDrawMs{ 0 };
std::atomic<unsigned long long> g_lastCinemaScopeMs{ 0 };

void __fastcall hkBioHazeDraw(void* self, void* edxUnused, void* arg)
{
    if (g_hazeOff.load(std::memory_order_relaxed)) {
        static bool s_logged = false;
        if (!s_logged) {
            s_logged = true;
            Log_Printf("FilterPatch: suppressed uBioHazeFilter::draw");
        }
        return;
    }
    if (g_origBioHazeDraw)
        g_origBioHazeDraw(self, edxUnused, arg);
}

void __fastcall hkHazeDraw(void* self, void* edxUnused, void* arg)
{
    if (g_hazeOff.load(std::memory_order_relaxed)) {
        static bool s_logged = false;
        if (!s_logged) {
            s_logged = true;
            Log_Printf("FilterPatch: suppressed uHazeFilter::draw");
        }
        return;
    }
    if (g_origHazeDraw)
        g_origHazeDraw(self, edxUnused, arg);
}

void __fastcall hkVolumeNoiseDraw(void* self, void* edxUnused, void* arg)
{
    if (g_hazeOff.load(std::memory_order_relaxed)) {
        static bool s_logged = false;
        if (!s_logged) {
            s_logged = true;
            Log_Printf("FilterPatch: suppressed uVolumeNoiseFilter::draw (heat wave / desert mirage)");
        }
        return;
    }
    if (g_origVolumeNoiseDraw)
        g_origVolumeNoiseDraw(self, edxUnused, arg);
}

void __fastcall hkNoiseFogDraw(void* self, void* edxUnused, void* arg)
{
    if (g_hazeOff.load(std::memory_order_relaxed)) {
        static bool s_logged = false;
        if (!s_logged) {
            s_logged = true;
            Log_Printf("FilterPatch: suppressed uNoiseFogFilter::draw");
        }
        return;
    }
    if (g_origNoiseFogDraw)
        g_origNoiseFogDraw(self, edxUnused, arg);
}

void __fastcall hkDofDraw(void* self, void* edxUnused, void* arg)
{
    if (g_hazeOff.load(std::memory_order_relaxed) && CameraRigHook_IsVrActive()) {
        static bool s_logged = false;
        if (!s_logged) {
            s_logged = true;
            Log_Printf("FilterPatch: suppressed uDOFFilter::draw (VR)");
        }
        return;
    }
    if (g_origDofDraw)
        g_origDofDraw(self, edxUnused, arg);
}

void __fastcall hkMotionBlurDraw(void* self, void* edxUnused, void* arg)
{
    if (g_hazeOff.load(std::memory_order_relaxed) && CameraRigHook_IsVrActive()) {
        static bool s_logged = false;
        if (!s_logged) {
            s_logged = true;
            Log_Printf("FilterPatch: suppressed uMotionBlurFilter::draw (VR)");
        }
        return;
    }
    if (g_origMotionBlurDraw)
        g_origMotionBlurDraw(self, edxUnused, arg);
}

void __fastcall hkDirectionalGlowDraw(void* self, void* edxUnused, void* arg)
{
    if (g_hazeOff.load(std::memory_order_relaxed) && CameraRigHook_IsVrActive()) {
        static bool s_logged = false;
        if (!s_logged) {
            s_logged = true;
            Log_Printf("FilterPatch: suppressed uDirectionalGlowFilter::draw (VR)");
        }
        return;
    }
    if (g_origDirectionalGlowDraw)
        g_origDirectionalGlowDraw(self, edxUnused, arg);
}

void __fastcall hkFishEyeDraw(void* self, void* edxUnused, void* arg)
{
    if (g_hazeOff.load(std::memory_order_relaxed) && CameraRigHook_IsVrActive()) {
        static bool s_logged = false;
        if (!s_logged) {
            s_logged = true;
            Log_Printf("FilterPatch: suppressed uFishEyeFilter::draw (VR)");
        }
        return;
    }
    if (g_origFishEyeDraw)
        g_origFishEyeDraw(self, edxUnused, arg);
}

void __fastcall hkLightScatteringDraw(void* self, void* edxUnused, void* arg)
{
    if (g_hazeOff.load(std::memory_order_relaxed) && CameraRigHook_IsVrActive()) {
        static bool s_logged = false;
        if (!s_logged) {
            s_logged = true;
            Log_Printf("FilterPatch: suppressed uLightScatteringFilter::draw (VR)");
        }
        return;
    }
    if (g_origLightScatteringDraw)
        g_origLightScatteringDraw(self, edxUnused, arg);
}

void __fastcall hkMovieDraw(void* self, void* edxUnused, void* arg)
{
    g_lastMovieDrawMs.store(GetTickCount64(), std::memory_order_relaxed);
    if (g_origMovieDraw)
        g_origMovieDraw(self, edxUnused, arg);
}

void __fastcall hkCinemaScopeDraw(void* self, void* edxUnused, void* arg)
{
    g_lastCinemaScopeMs.store(GetTickCount64(), std::memory_order_relaxed);
    // In VR, suppress RE5's black letterbox bars across top and bottom of cutscenes.
    if (CameraRigHook_IsVrActive())
        return;
    if (g_origCinemaScopeDraw)
        g_origCinemaScopeDraw(self, edxUnused, arg);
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
    const MH_STATUS stEnable = Hooks_IsBatchHookInstall() ? MH_QueueEnableHook(target) : MH_EnableHook(target);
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
    const bool okVol = TryHookHazeFn(base, kRvaVolumeNoiseDraw, kVolumeNoisePrologue, sizeof(kVolumeNoisePrologue),
        reinterpret_cast<void*>(&hkVolumeNoiseDraw), &g_origVolumeNoiseDraw, "uVolumeNoiseFilter::draw");
    const bool okFog = TryHookHazeFn(base, kRvaNoiseFogDraw, kNoiseFogPrologue, sizeof(kNoiseFogPrologue),
        reinterpret_cast<void*>(&hkNoiseFogDraw), &g_origNoiseFogDraw, "uNoiseFogFilter::draw");
    const bool okDof = TryHookHazeFn(base, kRvaDofDraw, kDofPrologue, sizeof(kDofPrologue),
        reinterpret_cast<void*>(&hkDofDraw), &g_origDofDraw, "uDOFFilter::draw");
    const bool okMotion = TryHookHazeFn(base, kRvaMotionBlurDraw, kMotionBlurPrologue, sizeof(kMotionBlurPrologue),
        reinterpret_cast<void*>(&hkMotionBlurDraw), &g_origMotionBlurDraw, "uMotionBlurFilter::draw");
    const bool okGlow = TryHookHazeFn(base, kRvaDirectionalGlowDraw, kDirectionalGlowPrologue,
        sizeof(kDirectionalGlowPrologue), reinterpret_cast<void*>(&hkDirectionalGlowDraw), &g_origDirectionalGlowDraw,
        "uDirectionalGlowFilter::draw");
    const bool okFish = TryHookHazeFn(base, kRvaFishEyeDraw, kFishEyePrologue, sizeof(kFishEyePrologue),
        reinterpret_cast<void*>(&hkFishEyeDraw), &g_origFishEyeDraw, "uFishEyeFilter::draw");
    const bool okScatter = TryHookHazeFn(base, kRvaLightScatteringDraw, kLightScatteringPrologue,
        sizeof(kLightScatteringPrologue), reinterpret_cast<void*>(&hkLightScatteringDraw), &g_origLightScatteringDraw,
        "uLightScatteringFilter::draw");
    TryHookHazeFn(base, kRvaMovieDraw, kMoviePrologue, sizeof(kMoviePrologue),
        reinterpret_cast<void*>(&hkMovieDraw), &g_origMovieDraw, "uMovie::draw");
    TryHookHazeFn(base, kRvaCinemaScopeDraw, kCinemaScopePrologue, sizeof(kCinemaScopePrologue),
        reinterpret_cast<void*>(&hkCinemaScopeDraw), &g_origCinemaScopeDraw, "uCinemaScope::draw");
    g_hazeAvailable = okBio || okHaze || okVol || okFog || okDof || okMotion || okGlow || okFish || okScatter;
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

bool FilterPatch_IsMoviePlaying()
{
    const unsigned long long ms = g_lastMovieDrawMs.load(std::memory_order_relaxed);
    return ms != 0 && (GetTickCount64() - ms) < 80ull;
}

bool FilterPatch_IsCinemaScopeActive()
{
    const unsigned long long ms = g_lastCinemaScopeMs.load(std::memory_order_relaxed);
    return ms != 0 && (GetTickCount64() - ms) < 80ull;
}
