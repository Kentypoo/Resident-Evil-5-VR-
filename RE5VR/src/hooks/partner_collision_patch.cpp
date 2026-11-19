#include "partner_collision_patch.h"
#include "arm_ik.h"
#include "camera_rig_hook.h"
#include "../util/log.h"

#include <MinHook.h>
#include <windows.h>

#include <atomic>
#include <cstdint>
#include <cstring>

// ---- Why ------------------------------------------------------------------
// In Resident Evil 5 VR, Sheva (the AI or co-op partner) constantly collides
// with, pushes, and blocks the player in doorways, tight hallways, and during combat.
//
// MT Framework collision architecture:
// - cScrAdj (+0x1110 on character): Screen/Script adjust (terrain, floors, walls, scenery).
// - cObjAdj (+0x11e0 on character): Object push/bump adjust against other characters.
// - cObjAdjTree::Node (+0x8c array on cObjAdj): Primitive capsule nodes.
// - 0x00c68ac0 (exe+0x868ac0): cObjAdjTree::Node::RegisterContact
//     __thiscall on Node A (ecx), Node B at [ebp+8], contactData at [ebp+0xC].
//     Calls Node::AddContact (0x00c67ea0) at 0x00c68ad8.
//     Every playable character (Chris, Sheva, Jill, Wesker, etc.) inherits from uPlayer,
//     and their vtables all have vtable[0] == (base + 0x0077fdf0).
//     Enemies (Majini, Lickers, Reapers, bosses) do NOT have vtable[0] == (base + 0x0077fdf0).
//
// By hooking 0x00c68ac0, when both Node A and Node B belong to playable characters
// (unitA != unitB && unitA_vtable[0] == playerVtable0 && unitB_vtable[0] == playerVtable0),
// we immediately return without registering the contact.
//
// Result:
// - Chris walks smoothly through Sheva with zero bumping, pushing, or blocking.
// - Sheva walks smoothly through Chris without pushing him off aim or out of doorways.
// - Enemy physical pushing, grabbing, and collision remain 100% functional.
// - Environment, wall, floor, door, and scenery collision remain 100% functional.

namespace {

constexpr uintptr_t kOffRegisterContact        = 0x00868ac0; // RVA: 0x00c68ac0 - 0x00400000
constexpr uintptr_t kOffObjAdjApply            = 0x00867640; // RVA: 0x00c67640 - 0x00400000
constexpr uintptr_t kOffPlayerVtable0          = 0x0077fdf0; // RVA: 0x00b7fdf0 - 0x00400000
constexpr uintptr_t kOffHavokUpdate            = 0x00908060; // sHavok::update (ret 0)
constexpr uintptr_t kOffBioHavokAddPushSphere  = 0x00377ac0; // sBioHavok::AddPushSphere (ret 12)
constexpr uintptr_t kOffHavokTlsSlot           = 0x00e0c7c4; // Havok TLS index slot

typedef void(__fastcall* RegisterContact_t)(void* thisNode, void* edxUnused, void* otherNode, void* contactData);
typedef unsigned char(__fastcall* ObjAdjApply_t)(void* thisObjAdj, void* edxUnused, float* pos,
    const float* prevPos, unsigned char useDelta, unsigned char allowY);
typedef void(__fastcall* HavokUpdate_t)(void* sHavok, void* edxUnused);
typedef void(__fastcall* BioHavokAddPushSphere_t)(void* sHavok, void* edxUnused,
    const float pos[3], float radius, void* owner);

static RegisterContact_t g_origRegisterContact = nullptr;
static ObjAdjApply_t g_origObjAdjApply = nullptr;
static HavokUpdate_t g_origHavokUpdate = nullptr;
static BioHavokAddPushSphere_t g_addPushSphere = nullptr;
static const DWORD* g_pHavokTlsIndex = nullptr;

bool ReadHavokWorldAndTls(void* sHavok, void** outWorld, DWORD* outTlsIdx)
{
    __try {
        *outWorld = *reinterpret_cast<void* const*>(static_cast<const unsigned char*>(sHavok) + 0x24);
        *outTlsIdx = g_pHavokTlsIndex ? *g_pHavokTlsIndex : TLS_OUT_OF_INDEXES;
        return (*outWorld != nullptr) && (*outTlsIdx != TLS_OUT_OF_INDEXES);
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

void __fastcall hkHavokUpdate(void* sHavok, void* edxUnused)
{
    static ULONGLONG s_lastPushMs = 0;
    if (sHavok && g_addPushSphere && CameraRigHook_IsVrActive()
        && !CameraRigHook_IsCurrentPlayerInThirdPersonAction()) {
        const ULONGLONG now = GetTickCount64();
        if (now - s_lastPushMs >= 33ull) {
            void* hkpWorld = nullptr;
            DWORD tlsIdx = TLS_OUT_OF_INDEXES;
            if (ReadHavokWorldAndTls(sHavok, &hkpWorld, &tlsIdx) && TlsGetValue(tlsIdx) != nullptr) {
                float handPos[2][3] = {};
                float handSpeed[2] = {};
                bool handValid[2] = {};
                if (ArmIk_GetHandWorldPositions(handPos, handSpeed, handValid)) {
                    for (int i = 0; i < 2; ++i) {
                        if (handValid[i] && handSpeed[i] > 8.0f) {
                            g_addPushSphere(sHavok, nullptr, handPos[i], 15.0f, nullptr);
                        }
                    }
                    s_lastPushMs = now;
                }
            }
        }
    }
    g_origHavokUpdate(sHavok, edxUnused);
}

static std::atomic<bool> g_disablePartnerCollision{true};
static std::atomic<unsigned long long> s_suppressedCount{0};

static bool IsPlayerUnit(uintptr_t unit, uintptr_t playerVtable0)
{
    if (!unit)
        return false;
    uintptr_t vt = *reinterpret_cast<uintptr_t*>(unit);
    if (!vt)
        return false;
    uintptr_t fn0 = *reinterpret_cast<uintptr_t*>(vt);
    return fn0 == playerVtable0;
}

static uintptr_t ReadNodeUnit(void* node)
{
    if (!node)
        return 0;
    uintptr_t baseAddr = reinterpret_cast<uintptr_t>(node);
    uintptr_t unit = *reinterpret_cast<uintptr_t*>(baseAddr + 0x90);
    if (!unit)
        unit = *reinterpret_cast<uintptr_t*>(baseAddr + 0x30);
    return unit;
}

static bool ArePartnerUnits(uintptr_t unitA, uintptr_t unitB, uintptr_t playerVtable0)
{
    if (!unitA || !unitB || unitA == unitB)
        return false;
    const bool aPlayer = IsPlayerUnit(unitA, playerVtable0);
    const bool bPlayer = IsPlayerUnit(unitB, playerVtable0);
    if (aPlayer && bPlayer)
        return true;
    if (aPlayer) {
        uintptr_t p0 = *reinterpret_cast<uintptr_t*>(unitA + 0x2a74);
        uintptr_t p1 = *reinterpret_cast<uintptr_t*>(unitA + 0x2a7c);
        if (p0 == unitB || p1 == unitB)
            return true;
    }
    if (bPlayer) {
        uintptr_t p0 = *reinterpret_cast<uintptr_t*>(unitB + 0x2a74);
        uintptr_t p1 = *reinterpret_cast<uintptr_t*>(unitB + 0x2a7c);
        if (p0 == unitA || p1 == unitA)
            return true;
    }
    return false;
}

static void __fastcall hkRegisterContact(void* thisNode, void* edxUnused, void* otherNode, void* contactData)
{
    if (g_disablePartnerCollision.load(std::memory_order_relaxed) && thisNode && otherNode) {
        __try {
            uintptr_t unitA = ReadNodeUnit(thisNode);
            uintptr_t unitB = ReadNodeUnit(otherNode);
            const uintptr_t base = reinterpret_cast<uintptr_t>(GetModuleHandleA(nullptr));
            const uintptr_t kPlayerVtable0 = base + kOffPlayerVtable0;

            if (ArePartnerUnits(unitA, unitB, kPlayerVtable0)) {
                unsigned long long c = ++s_suppressedCount;
                if ((c % 300) == 1) {
                    Log_Printf("PartnerCollision: suppressed partner collision contact (#%llu)", c);
                }
                return;
            }
        }
        __except (EXCEPTION_EXECUTE_HANDLER) {
            // Guard against any invalid pointers during object teardown/transition
        }
    }

    g_origRegisterContact(thisNode, edxUnused, otherNode, contactData);
}

static unsigned char __fastcall hkObjAdjApply(void* thisObjAdj, void* edxUnused, float* pos,
    const float* prevPos, unsigned char useDelta, unsigned char allowY)
{
    if (g_disablePartnerCollision.load(std::memory_order_relaxed) && thisObjAdj) {
        bool isPlayer = false;
        __try {
            const uintptr_t base = reinterpret_cast<uintptr_t>(GetModuleHandleA(nullptr));
            const uintptr_t kPlayerVtable0 = base + kOffPlayerVtable0;
            uintptr_t objAddr = reinterpret_cast<uintptr_t>(thisObjAdj);
            uintptr_t ownerUnit = *reinterpret_cast<uintptr_t*>(objAddr + 0x90);

            if (IsPlayerUnit(ownerUnit, kPlayerVtable0)) {
                isPlayer = true;
                uintptr_t* nodes = *reinterpret_cast<uintptr_t**>(objAddr + 0x8c);
                uint32_t nodeCount = *reinterpret_cast<uint32_t*>(objAddr + 0x98);
                if (nodes && nodeCount > 0) {
                    if (nodeCount > 16)
                        nodeCount = 16;
                    for (uint32_t n = 0; n < nodeCount; ++n) {
                        uintptr_t node = nodes[n];
                        if (!node)
                            continue;
                        uint32_t cCount = *reinterpret_cast<uint32_t*>(node + 0x2c0);
                        if (cCount == 0)
                            continue;
                        if (cCount > 8)
                            cCount = 8;
                        uint32_t writeIdx = 0;
                        for (uint32_t i = 0; i < cCount; ++i) {
                            uintptr_t entry = node + ((i + 3) << 6);
                            uintptr_t otherUnit = *reinterpret_cast<uintptr_t*>(entry + 0x30);
                            if (ArePartnerUnits(ownerUnit, otherUnit, kPlayerVtable0)) {
                                unsigned long long c = ++s_suppressedCount;
                                if ((c % 300) == 1) {
                                    Log_Printf("PartnerCollision: scrubbed residual partner contact (#%llu)", c);
                                }
                                continue;
                            }
                            if (writeIdx != i) {
                                uintptr_t dstEntry = node + ((writeIdx + 3) << 6);
                                std::memcpy(reinterpret_cast<void*>(dstEntry),
                                    reinterpret_cast<const void*>(entry), 0x40);
                            }
                            ++writeIdx;
                        }
                        if (writeIdx != cCount)
                            *reinterpret_cast<uint32_t*>(node + 0x2c0) = writeIdx;
                    }
                }
            }
        }
        __except (EXCEPTION_EXECUTE_HANDLER) {
            // Guard against teardown/invalid pointers
        }

        if (isPlayer) {
            // Disallow vertical pushout in cObjAdj::Apply for player capsules;
            // all floor/stair/ladder Y positioning comes from cScrAdj::AdjustPos.
            allowY = 0;
        }
    }

    return g_origObjAdjApply(thisObjAdj, edxUnused, pos, prevPos, useDelta, allowY);
}

} // namespace

bool PartnerCollision_GetDisabled()
{
    return g_disablePartnerCollision.load(std::memory_order_relaxed);
}

void PartnerCollision_SetDisabled(bool disabled)
{
    g_disablePartnerCollision.store(disabled, std::memory_order_relaxed);
    Log_Printf("PartnerCollision: partner collision disable set to %d", disabled ? 1 : 0);
}

void PartnerCollisionPatch_Install()
{
    const uintptr_t base = reinterpret_cast<uintptr_t>(GetModuleHandleA(nullptr));
    void* target = reinterpret_cast<void*>(base + kOffRegisterContact);

    // Read initial config from re5vr.ini
    char iniPath[MAX_PATH] = "";
    if (GetModuleFileNameA(nullptr, iniPath, MAX_PATH)) {
        char* slash = strrchr(iniPath, '\\');
        if (slash) {
            strcpy_s(slash + 1, MAX_PATH - (slash + 1 - iniPath), "re5vr.ini");
            int val = GetPrivateProfileIntA("VR", "DisablePartnerCollision", 1, iniPath);
            g_disablePartnerCollision.store(val != 0, std::memory_order_relaxed);
        }
    }

    // Prologue check: push ebp / mov ebp,esp / and esp,-16 / sub esp,8
    static const unsigned char kPrologue[] = { 0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF0, 0x83, 0xEC, 0x08 };
    if (std::memcmp(target, kPrologue, sizeof(kPrologue)) != 0) {
        Log_Printf("PartnerCollisionPatch_Install: prologue mismatch at %p - not hooking", target);
    } else {
        MH_STATUS st = MH_CreateHook(target, reinterpret_cast<void*>(&hkRegisterContact),
            reinterpret_cast<void**>(&g_origRegisterContact));
        if (st != MH_OK && st != MH_ERROR_ALREADY_CREATED) {
            Log_Printf("PartnerCollisionPatch_Install: MH_CreateHook(RegisterContact) failed -> %d",
                static_cast<int>(st));
        } else {
            st = MH_EnableHook(target);
            if (st != MH_OK) {
                Log_Printf("PartnerCollisionPatch_Install: MH_EnableHook(RegisterContact) failed -> %d",
                    static_cast<int>(st));
            } else {
                Log_Printf("PartnerCollisionPatch_Install: hooked cObjAdjTree::Node::RegisterContact at %p (disable=%d)",
                    target, g_disablePartnerCollision.load() ? 1 : 0);
            }
        }
    }

    void* applyTarget = reinterpret_cast<void*>(base + kOffObjAdjApply);
    // Prologue check: push ebp / mov ebp,esp / and esp,-16 / sub esp,0x18
    static const unsigned char kApplyPrologue[] = { 0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF0, 0x83, 0xEC, 0x18 };
    if (std::memcmp(applyTarget, kApplyPrologue, sizeof(kApplyPrologue)) != 0) {
        Log_Printf("PartnerCollisionPatch_Install: ObjAdj_Apply prologue mismatch at %p - not hooking", applyTarget);
    } else {
        MH_STATUS st = MH_CreateHook(applyTarget, reinterpret_cast<void*>(&hkObjAdjApply),
            reinterpret_cast<void**>(&g_origObjAdjApply));
        if (st != MH_OK && st != MH_ERROR_ALREADY_CREATED) {
            Log_Printf("PartnerCollisionPatch_Install: MH_CreateHook(ObjAdj_Apply) failed -> %d",
                static_cast<int>(st));
        } else {
            st = MH_EnableHook(applyTarget);
            if (st != MH_OK) {
                Log_Printf("PartnerCollisionPatch_Install: MH_EnableHook(ObjAdj_Apply) failed -> %d",
                    static_cast<int>(st));
            } else {
                Log_Printf("PartnerCollisionPatch_Install: hooked cObjAdj::Apply at %p (allowY=0 for uPlayer)",
                    applyTarget);
            }
        }
    }

    // sBioHavok hand push spheres for dynamic rigid bodies (loose crates/boxes) in VR
    void* havokUpdateTarget = reinterpret_cast<void*>(base + kOffHavokUpdate);
    void* addPushTarget = reinterpret_cast<void*>(base + kOffBioHavokAddPushSphere);
    static const unsigned char kHavokUpdatePrologue[] = {
        0x56, 0x8B, 0xF1, 0x83, 0x7E, 0x24, 0x00, 0x74, 0x53
    };
    static const unsigned char kAddPushPrologue[] = {
        0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF0, 0x83, 0xEC, 0x28, 0x8B, 0x45, 0x08
    };
    if (std::memcmp(havokUpdateTarget, kHavokUpdatePrologue, sizeof(kHavokUpdatePrologue)) != 0
        || std::memcmp(addPushTarget, kAddPushPrologue, sizeof(kAddPushPrologue)) != 0) {
        Log_Printf("PartnerCollisionPatch_Install: sHavok::update or sBioHavok::AddPushSphere prologue mismatch");
    } else {
        g_pHavokTlsIndex = reinterpret_cast<const DWORD*>(base + kOffHavokTlsSlot);
        g_addPushSphere = reinterpret_cast<BioHavokAddPushSphere_t>(addPushTarget);
        MH_STATUS st = MH_CreateHook(havokUpdateTarget, reinterpret_cast<void*>(&hkHavokUpdate),
            reinterpret_cast<void**>(&g_origHavokUpdate));
        if (st == MH_OK || st == MH_ERROR_ALREADY_CREATED)
            st = MH_EnableHook(havokUpdateTarget);
        Log_Printf("PartnerCollisionPatch_Install: hooked sHavok::update for VR hand box collision -> %d",
            static_cast<int>(st));
    }
}
