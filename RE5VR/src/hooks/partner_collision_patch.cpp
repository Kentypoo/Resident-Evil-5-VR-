#include "partner_collision_patch.h"
#include "../util/log.h"

#include <MinHook.h>
#include <windows.h>

#include <atomic>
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

constexpr uintptr_t kOffRegisterContact = 0x00868ac0; // RVA: 0x00c68ac0 - 0x00400000
constexpr uintptr_t kOffPlayerVtable0   = 0x0077fdf0; // RVA: 0x00b7fdf0 - 0x00400000

typedef void(__fastcall* RegisterContact_t)(void* thisNode, void* edxUnused, void* otherNode, void* contactData);
static RegisterContact_t g_origRegisterContact = nullptr;

static std::atomic<bool> g_disablePartnerCollision{true};
static std::atomic<unsigned long long> s_suppressedCount{0};

static void __fastcall hkRegisterContact(void* thisNode, void* edxUnused, void* otherNode, void* contactData)
{
    if (g_disablePartnerCollision.load(std::memory_order_relaxed) && thisNode && otherNode) {
        __try {
            // [node + 0x90] is mpUnit (owning character/unit)
            uintptr_t unitA = *reinterpret_cast<uintptr_t*>(reinterpret_cast<uintptr_t>(thisNode) + 0x90);
            uintptr_t unitB = *reinterpret_cast<uintptr_t*>(reinterpret_cast<uintptr_t>(otherNode) + 0x90);

            if (unitA && unitB && unitA != unitB) {
                uintptr_t vtA = *reinterpret_cast<uintptr_t*>(unitA);
                uintptr_t vtB = *reinterpret_cast<uintptr_t*>(unitB);

                const uintptr_t base = reinterpret_cast<uintptr_t>(GetModuleHandleA(nullptr));
                const uintptr_t kPlayerVtable0 = base + kOffPlayerVtable0;

                if (vtA && vtB) {
                    uintptr_t fnA0 = *reinterpret_cast<uintptr_t*>(vtA);
                    uintptr_t fnB0 = *reinterpret_cast<uintptr_t*>(vtB);

                    if (fnA0 == kPlayerVtable0 && fnB0 == kPlayerVtable0) {
                        // Suppress partner capsule push collision!
                        unsigned long long c = ++s_suppressedCount;
                        if ((c % 300) == 1) {
                            Log_Printf("PartnerCollision: suppressed partner collision contact (#%llu)", c);
                        }
                        return;
                    }
                }
            }
        }
        __except (EXCEPTION_EXECUTE_HANDLER) {
            // Guard against any invalid pointers during object teardown/transition
        }
    }

    g_origRegisterContact(thisNode, edxUnused, otherNode, contactData);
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
        return;
    }

    MH_STATUS st = MH_CreateHook(target, reinterpret_cast<void*>(&hkRegisterContact),
        reinterpret_cast<void**>(&g_origRegisterContact));
    if (st != MH_OK && st != MH_ERROR_ALREADY_CREATED) {
        Log_Printf("PartnerCollisionPatch_Install: MH_CreateHook failed -> %d", static_cast<int>(st));
        return;
    }

    st = MH_EnableHook(target);
    if (st != MH_OK) {
        Log_Printf("PartnerCollisionPatch_Install: MH_EnableHook failed -> %d", static_cast<int>(st));
        return;
    }

    Log_Printf("PartnerCollisionPatch_Install: successfully hooked cObjAdjTree::Node::RegisterContact at %p (disable=%d)",
        target, g_disablePartnerCollision.load() ? 1 : 0);
}
