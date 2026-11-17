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

constexpr DWORD kLaserGamepadTraceRva = 0x769280;
typedef int (__thiscall *LaserGamepadTraceFn)(void* thisPtr);
LaserGamepadTraceFn g_origLaserGamepadTrace = nullptr;

int __fastcall LaserTrace_Hook(void* thisPtr, void* dummyEdx)
{
    unsigned char* c = static_cast<unsigned char*>(thisPtr);
    bool overridden = false;
    if (c) {
        float capcomOrig[3] = {};
        float dummyDir[3] = {};

        std::memcpy(capcomOrig, c + 0x2710, sizeof(capcomOrig));
        if (capcomOrig[0] == 0.0f && capcomOrig[1] == 0.0f && capcomOrig[2] == 0.0f)
            std::memcpy(capcomOrig, c + 0x26f0, sizeof(capcomOrig));

        float finalOrig[3], finalDir[3];
        if (ArmIk_TransformLaserRay(thisPtr, capcomOrig, dummyDir, finalOrig, finalDir)) {
            float targ[3] = {
                finalOrig[0] + finalDir[0] * 10000.0f,
                finalOrig[1] + finalDir[1] * 10000.0f,
                finalOrig[2] + finalDir[2] * 10000.0f
            };

            // Raycast origin AND visual laser renderer origin (both mouse and gamepad slots):
            std::memcpy(c + 0x26f0, finalOrig, sizeof(finalOrig));
            std::memcpy(c + 0x2710, finalOrig, sizeof(finalOrig));
            std::memcpy(c + 0x2830, finalOrig, sizeof(finalOrig));

            // Raycast target AND previous/interpolated target coordinates:
            std::memcpy(c + 0x2720, targ, sizeof(targ));
            std::memcpy(c + 0x2730, targ, sizeof(targ));
            std::memcpy(c + 0x2740, targ, sizeof(targ));
            std::memcpy(c + 0x2840, targ, sizeof(targ));
            std::memcpy(c + 0x2850, targ, sizeof(targ));
            std::memcpy(c + 0x2860, targ, sizeof(targ));

            // Normalized direction:
            std::memcpy(c + 0x2750, finalDir, sizeof(finalDir));

            // Clear Capcom's lerp and aim transition flags so the beam stays 100% rigid with the weapon:
            c[0x2764] = 0;
            *reinterpret_cast<float*>(c + 0x276c) = 0.0f;
            overridden = true;
        }
    }
    int res = g_origLaserTrace ? g_origLaserTrace(thisPtr) : 0;
    if (overridden && thisPtr) {
        unsigned char* c = static_cast<unsigned char*>(thisPtr);
        // Ensure visual hit point reflects the collision trace result without lag:
        std::memcpy(c + 0x2740, c + 0x2720, 12);
        std::memcpy(c + 0x2860, c + 0x2720, 12);
    }
    return res;
}

int __fastcall LaserGamepadTrace_Hook(void* thisPtr, void* dummyEdx)
{
    unsigned char* c = static_cast<unsigned char*>(thisPtr);
    bool overridden = false;
    if (c) {
        float capcomOrig[3] = {};
        float dummyDir[3] = {};

        std::memcpy(capcomOrig, c + 0x2830, sizeof(capcomOrig));
        if (capcomOrig[0] == 0.0f && capcomOrig[1] == 0.0f && capcomOrig[2] == 0.0f)
            std::memcpy(capcomOrig, c + 0x26f0, sizeof(capcomOrig));

        float finalOrig[3], finalDir[3];
        if (ArmIk_TransformLaserRay(thisPtr, capcomOrig, dummyDir, finalOrig, finalDir)) {
            float targ[3] = {
                finalOrig[0] + finalDir[0] * 10000.0f,
                finalOrig[1] + finalDir[1] * 10000.0f,
                finalOrig[2] + finalDir[2] * 10000.0f
            };

            // Gamepad mode raycast origin and targets:
            std::memcpy(c + 0x2830, finalOrig, sizeof(finalOrig));
            std::memcpy(c + 0x2840, targ, sizeof(targ));
            std::memcpy(c + 0x2850, targ, sizeof(targ));
            std::memcpy(c + 0x2860, targ, sizeof(targ));

            // Mouse mode slots for crosshair / bullet trace consistency:
            std::memcpy(c + 0x26f0, finalOrig, sizeof(finalOrig));
            std::memcpy(c + 0x2710, finalOrig, sizeof(finalOrig));
            std::memcpy(c + 0x2720, targ, sizeof(targ));
            std::memcpy(c + 0x2730, targ, sizeof(targ));
            std::memcpy(c + 0x2740, targ, sizeof(targ));
            std::memcpy(c + 0x2750, finalDir, sizeof(finalDir));

            c[0x2764] = 0;
            *reinterpret_cast<float*>(c + 0x276c) = 0.0f;
            overridden = true;
        }
    }
    int res = g_origLaserGamepadTrace ? g_origLaserGamepadTrace(thisPtr) : 0;
    if (overridden && thisPtr) {
        unsigned char* c = static_cast<unsigned char*>(thisPtr);
        // Ensure visual hit point reflects the collision trace result without lag:
        std::memcpy(c + 0x2860, c + 0x2840, 12);
        std::memcpy(c + 0x2740, c + 0x2840, 12);
    }
    return res;
}

constexpr DWORD kCreateEffectRva = 0x7570E0;
typedef void (__thiscall *CreateEffectFn)(void* thisPtr, int effectId, void* transform);
CreateEffectFn g_origCreateEffect = nullptr;

void __fastcall CreateEffect_Hook(void* thisPtr, void* dummyEdx, int effectId, void* transform)
{
    float vrMat[16] = {};
    void* actualTransform = transform;
    if (thisPtr && transform && ArmIk_IsActiveWeapon(thisPtr) && ArmIk_IsTargetWeapon(thisPtr)) {
        if (ArmIk_TransformWeaponEffectMatrix(thisPtr, static_cast<const float*>(transform), vrMat)) {
            actualTransform = vrMat;
        }
    }
    if (g_origCreateEffect) {
        g_origCreateEffect(thisPtr, effectId, actualTransform);
    }
}

constexpr DWORD kCreateEffect2Rva = 0x757110;
typedef void (__thiscall *CreateEffect2Fn)(void* thisPtr, int effectId, void* transform, int parent);
CreateEffect2Fn g_origCreateEffect2 = nullptr;

void __fastcall CreateEffect2_Hook(void* thisPtr, void* dummyEdx, int effectId, void* transform, int parent)
{
    float vrMat[16] = {};
    void* actualTransform = transform;
    if (thisPtr && transform && ArmIk_IsActiveWeapon(thisPtr) && ArmIk_IsTargetWeapon(thisPtr)) {
        if (ArmIk_TransformWeaponEffectMatrix(thisPtr, static_cast<const float*>(transform), vrMat)) {
            actualTransform = vrMat;
        }
    }
    if (g_origCreateEffect2) {
        g_origCreateEffect2(thisPtr, effectId, actualTransform, parent);
    }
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

    // Hook mouse laser collision raycast to lock laser to the VR weapon muzzle:
    void* traceTarget = exe + kLaserTraceRva;
    MH_STATUS st = MH_CreateHook(traceTarget, reinterpret_cast<void*>(&LaserTrace_Hook), reinterpret_cast<void**>(&g_origLaserTrace));
    if (st == MH_OK) {
        MH_EnableHook(traceTarget);
        Log_Printf("LaserPatch: hooked mouse laser collision trace at re5dx9.exe+%lX", kLaserTraceRva);
    } else {
        Log_Printf("LaserPatch: failed to hook mouse laser trace (%d)", static_cast<int>(st));
    }

    // Hook gamepad laser collision raycast (0x769280 / RVA 0x769280):
    void* gamepadTraceTarget = exe + kLaserGamepadTraceRva;
    st = MH_CreateHook(gamepadTraceTarget, reinterpret_cast<void*>(&LaserGamepadTrace_Hook), reinterpret_cast<void**>(&g_origLaserGamepadTrace));
    if (st == MH_OK) {
        MH_EnableHook(gamepadTraceTarget);
        Log_Printf("LaserPatch: hooked gamepad laser collision trace at re5dx9.exe+%lX", kLaserGamepadTraceRva);
    } else {
        Log_Printf("LaserPatch: failed to hook gamepad laser trace (%d)", static_cast<int>(st));
    }

    // Weapon muzzle flash / smoke effect hook (0xb570e0 / RVA 0x7570E0):
    void* createEffectTarget = exe + kCreateEffectRva;
    st = MH_CreateHook(createEffectTarget, reinterpret_cast<void*>(&CreateEffect_Hook), reinterpret_cast<void**>(&g_origCreateEffect));
    if (st == MH_OK) {
        MH_EnableHook(createEffectTarget);
        Log_Printf("LaserPatch: hooked cWp::createEffect at re5dx9.exe+%lX", kCreateEffectRva);
    } else {
        Log_Printf("LaserPatch: failed to hook cWp::createEffect (%d)", static_cast<int>(st));
    }

    // Weapon effect 2 hook (0xb57110 / RVA 0x757110):
    void* createEffect2Target = exe + kCreateEffect2Rva;
    st = MH_CreateHook(createEffect2Target, reinterpret_cast<void*>(&CreateEffect2_Hook), reinterpret_cast<void**>(&g_origCreateEffect2));
    if (st == MH_OK) {
        MH_EnableHook(createEffect2Target);
        Log_Printf("LaserPatch: hooked cWp::createEffect2 at re5dx9.exe+%lX", kCreateEffect2Rva);
    } else {
        Log_Printf("LaserPatch: failed to hook cWp::createEffect2 (%d)", static_cast<int>(st));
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
