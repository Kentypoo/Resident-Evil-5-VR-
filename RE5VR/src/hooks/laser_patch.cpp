#include "laser_patch.h"
#include "arm_ik.h"
#include "../util/log.h"

#include <windows.h>
#include <cstring>
#include <MinHook.h>

// ---- Why (2026-09-11) --------------------------------------------------
// RE5 draws a laser sight when you aim with a gamepad and a crosshair when you
// aim with the mouse. In VR there is no HUD, so the laser is the only aiming
// aid - and the user wants it with the mouse on a monitor too.
//
// Found by diffing the game's code with the community trainer's laser-sight
// toggle off and on (state_probe.cpp captures): it changes exactly three
// conditional jumps (je, 74) into unconditional ones (jmp, EB). Two of them
// follow a call to re5dx9.exe+75C4F0, which the laser code asks before
// drawing and which answers "yes" in mouse mode; the third skips a call that
// sets [obj+0x2918] - by the look of it, the crosshair. This applies the same
// three bytes, after checking the original instructions are all there.
//
// (The first attempt looked for a data flag instead, and forcing candidate
// bytes from an outside process blue-screened the PC - see project memory.)

namespace {

constexpr DWORD kLaserTraceRva = 0x768E10;
typedef int (__thiscall *LaserTraceFn)(void* thisPtr);
LaserTraceFn g_origLaserTrace = nullptr;

int __fastcall LaserTrace_Hook(void* thisPtr, void* dummyEdx)
{
    float orig[3], dir[3];
    bool overridden = false;
    if (ArmIk_GetGunLaserRay(thisPtr, orig, dir)) {
        float targ[3] = {
            orig[0] + dir[0] * 10000.0f,
            orig[1] + dir[1] * 10000.0f,
            orig[2] + dir[2] * 10000.0f
        };
        unsigned char* c = static_cast<unsigned char*>(thisPtr);

        // Raycast origin AND visual laser renderer origin:
        std::memcpy(c + 0x26f0, orig, sizeof(orig));
        std::memcpy(c + 0x2710, orig, sizeof(orig));

        // Raycast target AND previous/interpolated target coordinates:
        std::memcpy(c + 0x2720, targ, sizeof(targ));
        std::memcpy(c + 0x2730, targ, sizeof(targ));
        std::memcpy(c + 0x2740, targ, sizeof(targ));

        // Clear Capcom's lerp and aim transition flags so the beam stays 100% rigid with the weapon:
        c[0x2764] = 0;
        *reinterpret_cast<float*>(c + 0x276c) = 0.0f;
        overridden = true;
    }
    int res = g_origLaserTrace ? g_origLaserTrace(thisPtr) : 0;
    if (overridden && thisPtr) {
        unsigned char* c = static_cast<unsigned char*>(thisPtr);
        // Ensure visual hit point reflects the collision trace result without lag:
        std::memcpy(c + 0x2740, c + 0x2720, 12);
    }
    return res;
}

struct Patch {
    DWORD rva;          // "test r8,r8 / je rel8"; the je opcode is at +2
    BYTE original[4];
};

constexpr Patch kPatches[] = {
    { 0x769A8F, { 0x84, 0xDB, 0x74, 0x17 } },
    { 0x776DBF, { 0x84, 0xC0, 0x74, 0x23 } },
    { 0x77714F, { 0x84, 0xC0, 0x74, 0x0B } },
};
constexpr int kJumpOpcode = 2;
constexpr BYTE kJmpShort = 0xEB;

bool g_applied = false;  // the three jumps are currently ours
bool g_available = false; // and the site matched, so they can be
bool g_wanted = true;

// Writes the jump opcode, or puts the original one back. One byte each, three
// places, and the bytes were checked before any of this ran.
void SetJumps(bool on)
{
    BYTE* exe = reinterpret_cast<BYTE*>(GetModuleHandleA(nullptr));
    for (const Patch& p : kPatches) {
        BYTE* jump = exe + p.rva + kJumpOpcode;
        const BYTE want = on ? kJmpShort : p.original[kJumpOpcode];
        if (*jump == want)
            continue;
        DWORD oldProtect = 0;
        VirtualProtect(jump, 1, PAGE_EXECUTE_READWRITE, &oldProtect);
        *jump = want;
        VirtualProtect(jump, 1, oldProtect, &oldProtect);
        FlushInstructionCache(GetCurrentProcess(), jump, 1);
    }
    g_applied = on;
}

// Original bytes, or already patched (the trainer's toggle is on).
bool LooksRight(const BYTE* at, const Patch& p)
{
    if (std::memcmp(at, p.original, sizeof(p.original)) == 0)
        return true;
    BYTE patched[4];
    std::memcpy(patched, p.original, sizeof(patched));
    patched[kJumpOpcode] = kJmpShort;
    return std::memcmp(at, patched, sizeof(patched)) == 0;
}

} // namespace

void LaserPatch_Install()
{
    if (g_available)
        return;
    BYTE* exe = reinterpret_cast<BYTE*>(GetModuleHandleA(nullptr));

    // All or nothing: one unexpected site means a different game build.
    for (const Patch& p : kPatches) {
        const BYTE* at = exe + p.rva;
        if (!LooksRight(at, p)) {
            Log_Printf("LaserPatch: exe+%lX holds %02X %02X %02X %02X, not the expected instructions - laser left as the game has it",
                p.rva, at[0], at[1], at[2], at[3]);
            return;
        }
    }
    g_available = true;
    SetJumps(g_wanted);
    Log_Printf("LaserPatch: laser sight %s (exe+769A91, +776DC1, +777151: je -> jmp, same as the trainer's toggle)",
        g_wanted ? "forced on" : "left to the game and to any other mod");

    // Hook laser collision raycast to lock laser to the VR weapon muzzle:
    void* traceTarget = exe + kLaserTraceRva;
    MH_STATUS st = MH_CreateHook(traceTarget, reinterpret_cast<void*>(&LaserTrace_Hook), reinterpret_cast<void**>(&g_origLaserTrace));
    if (st == MH_OK) {
        MH_EnableHook(traceTarget);
        Log_Printf("LaserPatch: hooked laser collision trace at re5dx9.exe+%lX", kLaserTraceRva);
    } else {
        Log_Printf("LaserPatch: failed to hook laser trace (%d)", static_cast<int>(st));
    }
}

bool LaserPatch_IsAvailable()
{
    return g_available;
}

bool LaserPatch_IsForcedOn()
{
    return g_wanted;
}

void LaserPatch_SetForcedOn(bool on)
{
    if (g_wanted == on && g_applied == (on && g_available))
        return;
    g_wanted = on;
    if (!g_available)
        return;
    SetJumps(on);
    Log_Printf("LaserPatch: laser sight %s", on ? "forced on" : "left to the game and to any other mod");
}
