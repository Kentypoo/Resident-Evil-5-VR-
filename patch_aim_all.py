import re

path = r"C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\hooks\camera_rig_hook.cpp"
with open(path, "rb") as f:
    content = f.read().decode("utf-8")

# 1. Add ApplyStandingRigNeckLock after g_playerController = nullptr;
target1 = "const unsigned char* g_playerController = nullptr;"
replacement1 = """const unsigned char* g_playerController = nullptr;

// Standing neck pose in rig space (relative to kOffNormalTransform)
// Shared across UpdateHead, ComputeBodyEye, PinCameraToBody, and BuildHeadLockedView
static float g_standingRigNeck[3] = { 0.0f, 160.0f, 0.0f };
static bool g_haveStandingRig = false;
static bool g_wasAimingShared = false;
static unsigned long long g_aimReleaseMsShared = 0;

inline bool CameraRigHook_IsVrAimHeld() {
    XINPUT_GAMEPAD pad = {};
    return XrInput_GetPad(&pad) && pad.bLeftTrigger > 128;
}

inline bool CameraRigHook_IsPlayerAiming(const unsigned char* controller) {
    if (!controller) controller = g_playerController;
    if (!controller) return CameraRigHook_IsVrAimHeld();
    unsigned char aimFlag = 0;
    const bool inEngineAim = TryRead(&aimFlag, controller + kOffControllerAimFlag, sizeof(aimFlag)) && aimFlag == 1;
    return inEngineAim || CameraRigHook_IsVrAimHeld();
}

inline void ApplyStandingRigNeckLock(const unsigned char* controller, float pivotWorld[3], unsigned long long now) {
    if (!controller) controller = g_playerController;
    if (!controller) return;

    const bool isAiming = CameraRigHook_IsPlayerAiming(controller);
    if (g_wasAimingShared && !isAiming) {
        g_aimReleaseMsShared = now;
    }
    g_wasAimingShared = isAiming;

    float rigNow[3] = {};
    WorldToRig(controller, kOffNormalTransform, pivotWorld, rigNow);
    const bool inRecovery = !isAiming && (now - g_aimReleaseMsShared < 350);
    const bool holdStanding = g_haveStandingRig && (isAiming || (inRecovery && rigNow[1] < g_standingRigNeck[1] - 1.0f));

    if (!holdStanding) {
        if (rigNow[1] >= 80.0f && rigNow[1] <= 250.0f) {
            std::memcpy(g_standingRigNeck, rigNow, sizeof(g_standingRigNeck));
            g_haveStandingRig = true;
        }
    } else {
        RigToWorld(controller, kOffNormalTransform, g_standingRigNeck, pivotWorld);
    }
}"""

if target1 not in content:
    print("Error: target1 not found")
    exit(1)
content = content.replace(target1, replacement1, 1)

# 2. UpdateHead patch
target2 = """    // Lock VR eye pose in rig space while aiming and during stand-up recovery so the view does not drop, shift right, or bounce
    unsigned char aimFlag = 0;
    const bool isAiming = TryRead(&aimFlag, controller + kOffControllerAimFlag, sizeof(aimFlag)) && aimFlag == 1;
    static bool s_wasAiming = false;
    static unsigned long long s_aimReleaseMs = 0;
    if (s_wasAiming && !isAiming) {
        s_aimReleaseMs = now;
    }
    s_wasAiming = isAiming;

    static float s_standingRigNeck[3] = {};
    static bool s_haveStandingRig = false;
    if (vrActive && (!g_playerController || controller == g_playerController)) {
        float rigNow[3] = {};
        WorldToRig(controller, kOffNormalTransform, pivotWorld, rigNow);
        const bool inRecovery = !isAiming && (now - s_aimReleaseMs < 350);
        const bool holdStanding = s_haveStandingRig && (isAiming || (inRecovery && rigNow[1] < s_standingRigNeck[1] - 1.0f));
        if (!holdStanding) {
            if (rigNow[1] >= 80.0f && rigNow[1] <= 250.0f) {
                std::memcpy(s_standingRigNeck, rigNow, sizeof(s_standingRigNeck));
                s_haveStandingRig = true;
            }
        } else {
            RigToWorld(controller, kOffNormalTransform, s_standingRigNeck, pivotWorld);
        }
    }

    // Eye in rig space. VR gets its own forward offset (g_vrEyeAheadScale).
    float pivotNormal[3], pivotAim[3];
    WorldToRig(controller, kOffNormalTransform, pivotWorld, pivotNormal);
    WorldToRig(controller, kOffAimTransform, pivotWorld, pivotAim);
    // Plausibility: a head pivot is roughly above the root, at head height.
    const bool plausible = pivotNormal[1] >= 80.0f && pivotNormal[1] <= 250.0f &&
        std::fabs(pivotNormal[0]) <= 100.0f && std::fabs(pivotNormal[2]) <= 100.0f;
    const EyeOffsetScale& eyeScale = vrActive ? g_vrEye : g_flatEye;
    const float ahead = track->eyeAhead * eyeScale.ahead;
    const float up = eyeUpUnits >= 0.0f ? eyeUpUnits : track->eyeUp * eyeScale.up;
    const float eyeRigNormal[3] = { pivotNormal[0], pivotNormal[1] + up, pivotNormal[2] + ahead };
#if RE5VR_DIAGNOSTICS
    if (vrActive && track->isPlayer) {
        static unsigned long long s_toldMs = 0;
        if (now - s_toldMs >= 3000) {
            s_toldMs = now;
            Log_Printf("VrEye: on the %s, %.1f units up and %.1f ahead; the running lead moved it up to %.1f units",
                eyeUpUnits >= 0.0f ? "neck" : "head", up, ahead, track->lastLead);
            track->lastLead = 0.0f;
        }
    }
#endif
    const float eyeRigAim[3] = { pivotAim[0], pivotAim[1] + up, pivotAim[2] + ahead };"""

replacement2 = """    if (vrActive && (!g_playerController || controller == g_playerController)) {
        ApplyStandingRigNeckLock(controller, pivotWorld, now);
    }

    // Eye in rig space. VR gets its own forward offset (g_vrEyeAheadScale).
    float pivotNormal[3];
    WorldToRig(controller, kOffNormalTransform, pivotWorld, pivotNormal);
    // Plausibility: a head pivot is roughly above the root, at head height.
    const bool plausible = pivotNormal[1] >= 80.0f && pivotNormal[1] <= 250.0f &&
        std::fabs(pivotNormal[0]) <= 100.0f && std::fabs(pivotNormal[2]) <= 100.0f;
    const EyeOffsetScale& eyeScale = vrActive ? g_vrEye : g_flatEye;
    const float ahead = track->eyeAhead * eyeScale.ahead;
    const float up = eyeUpUnits >= 0.0f ? eyeUpUnits : track->eyeUp * eyeScale.up;
    const float eyeRigNormal[3] = { pivotNormal[0], pivotNormal[1] + up, pivotNormal[2] + ahead };

    // Match eyeRigAim to eyeRigNormal in world space so normal rigs and aim rigs agree 100% across all weapons
    float eyeWorldMatch[3];
    RigToWorld(controller, kOffNormalTransform, eyeRigNormal, eyeWorldMatch);
    float eyeRigAim[3];
    WorldToRig(controller, kOffAimTransform, eyeWorldMatch, eyeRigAim);

#if RE5VR_DIAGNOSTICS
    if (vrActive && track->isPlayer) {
        static unsigned long long s_toldMs = 0;
        if (now - s_toldMs >= 3000) {
            s_toldMs = now;
            Log_Printf("VrEye: on the %s, %.1f units up and %.1f ahead; the running lead moved it up to %.1f units",
                eyeUpUnits >= 0.0f ? "neck" : "head", up, ahead, track->lastLead);
            track->lastLead = 0.0f;
        }
    }
#endif"""

# Normalize CRLF for matching
content_nl = content.replace("\r\n", "\n")
target2_nl = target2.replace("\r\n", "\n")
replacement2_nl = replacement2.replace("\r\n", "\n")

if target2_nl not in content_nl:
    print("Error: target2 not found")
    exit(1)
content_nl = content_nl.replace(target2_nl, replacement2_nl, 1)

# 3. ComputeBodyEye patch
target3_nl = """    // Lock standing eye/neck pose in rig space while aiming and during stand-up recovery so the view does not drop, shift right, or bounce
    unsigned char aimFlag = 0;
    const bool isAiming = g_playerController && TryRead(&aimFlag, g_playerController + kOffControllerAimFlag, sizeof(aimFlag)) && aimFlag == 1;
    static bool s_wasAiming = false;
    static unsigned long long s_aimReleaseMs = 0;
    const unsigned long long now = GetTickCount64();
    if (s_wasAiming && !isAiming) {
        s_aimReleaseMs = now;
    }
    s_wasAiming = isAiming;

    static float s_standingRigNeck[3] = {};
    static bool s_haveStandingRig = false;
    if (g_playerController) {
        float rigNow[3] = {};
        WorldToRig(g_playerController, kOffNormalTransform, pivot, rigNow);
        const bool inRecovery = !isAiming && (now - s_aimReleaseMs < 350);
        const bool holdStanding = s_haveStandingRig && (isAiming || (inRecovery && rigNow[1] < s_standingRigNeck[1] - 1.0f));
        if (!holdStanding) {
            if (rigNow[1] >= 80.0f && rigNow[1] <= 250.0f) {
                std::memcpy(s_standingRigNeck, rigNow, sizeof(s_standingRigNeck));
                s_haveStandingRig = true;
            }
        } else {
            RigToWorld(g_playerController, kOffNormalTransform, s_standingRigNeck, pivot);
        }
    }"""

replacement3_nl = """    ApplyStandingRigNeckLock(g_playerController, pivot, GetTickCount64());"""

if target3_nl not in content_nl:
    print("Error: target3 not found")
    exit(1)
content_nl = content_nl.replace(target3_nl, replacement3_nl, 1)

# 4. BuildHeadLockedView patch
target4_nl = """            for (int k = 0; k < 3; ++k)
                pivot[k] = rootPos[k] + rootRot[k] * s_held[0] + rootRot[3 + k] * s_held[1]
                    + rootRot[6 + k] * s_held[2];
        }
    }"""

replacement4_nl = """            for (int k = 0; k < 3; ++k)
                pivot[k] = rootPos[k] + rootRot[k] * s_held[0] + rootRot[3 + k] * s_held[1]
                    + rootRot[6 + k] * s_held[2];
        }
    }

    ApplyStandingRigNeckLock(CameraRigHook_GetPlayerController(), pivot, GetTickCount64());"""

if target4_nl not in content_nl:
    print("Error: target4 not found")
    exit(1)
content_nl = content_nl.replace(target4_nl, replacement4_nl, 1)

# 5. PinCameraToBody patch
target5_nl = """                if (Length3(gap) < 60.0f) {
                    std::memcpy(head, neck, sizeof(neck));
                    eyeAbove = g_vrEyeAboveNeck.load(std::memory_order_relaxed);
                }
            }
        }
    }
    head[0] += g_leadX.load(std::memory_order_relaxed);"""

replacement5_nl = """                if (Length3(gap) < 60.0f) {
                    std::memcpy(head, neck, sizeof(neck));
                    eyeAbove = g_vrEyeAboveNeck.load(std::memory_order_relaxed);
                }
            }
        }
    }

    ApplyStandingRigNeckLock(CameraRigHook_GetPlayerController(), head, GetTickCount64());

    head[0] += g_leadX.load(std::memory_order_relaxed);"""

if target5_nl not in content_nl:
    print("Error: target5 not found")
    exit(1)
content_nl = content_nl.replace(target5_nl, replacement5_nl, 1)

# Convert back to CRLF
final_content = content_nl.replace("\n", "\r\n")
with open(path, "wb") as f:
    f.write(final_content.encode("utf-8"))

print("Successfully patched all 4 camera sites + shared aim lock state!")
