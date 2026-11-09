import os

def patch_camera_rig():
    path = r"C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\hooks\camera_rig_hook.cpp"
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()

    # 1. Add ApplyStandingRigNeckLock definition
    target1 = "const unsigned char* g_playerController = nullptr;"
    replacement1 = """const unsigned char* g_playerController = nullptr;

// Standing neck pose in rig space (relative to kOffNormalTransform)
// Shared across UpdateHead, ComputeBodyEye, PinCameraToBody, and BuildHeadLockedView
static float g_standingRigNeck[3] = { 0.0f, 160.0f, 0.0f };
static bool g_haveStandingRig = false;
static bool g_wasAimingShared = false;
static unsigned long long g_aimReleaseMsShared = 0;

inline bool CameraRigHook_IsPlayerAiming(const void* controller_in) {
    const unsigned char* controller = static_cast<const unsigned char*>(controller_in);
    if (!controller) controller = g_playerController;
    if (!controller) return CameraRigHook_IsVrAimHeld();
    unsigned char aimFlag = 0;
    const bool inEngineAim = TryRead(&aimFlag, controller + kOffControllerAimFlag, sizeof(aimFlag)) && aimFlag == 1;
    return inEngineAim || CameraRigHook_IsVrAimHeld();
}

inline void ApplyStandingRigNeckLock(const void* controller_in, float pivotWorld[3], unsigned long long now) {
    const unsigned char* controller = static_cast<const unsigned char*>(controller_in);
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

    assert target1 in content, "target1 not found"
    content = content.replace(target1, replacement1, 1)

    # 2. UpdateHead patch: ApplyStandingRigNeckLock + match eyeRigAim to eyeRigNormal
    target2 = """    // Lock VR eye height while aiming so the view does not drop when Chris crouches into his stance
    unsigned char aimFlag = 0;
    const bool isAiming = TryRead(&aimFlag, controller + kOffControllerAimFlag, sizeof(aimFlag)) && aimFlag == 1;
    static float s_lastNonAimEyeY = 0.0f;
    if (vrActive && (!g_playerController || controller == g_playerController)) {
        if (!isAiming && pivotWorld[1] > 50.0f) {
            s_lastNonAimEyeY = pivotWorld[1];
        } else if (isAiming && s_lastNonAimEyeY > 50.0f) {
            pivotWorld[1] = s_lastNonAimEyeY;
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

    content_nl = content.replace("\r\n", "\n")
    target2_nl = target2.replace("\r\n", "\n")
    replacement2_nl = replacement2.replace("\r\n", "\n")
    assert target2_nl in content_nl, "target2 not found"
    content_nl = content_nl.replace(target2_nl, replacement2_nl, 1)

    # 3. ComputeBodyEye patch
    target3 = """    // Lock standing eye/neck height while aiming so camera height does not drop when Chris crouches
    unsigned char aimFlag = 0;
    const bool isAiming = g_playerController && TryRead(&aimFlag, g_playerController + kOffControllerAimFlag, sizeof(aimFlag)) && aimFlag == 1;
    static float s_lastStandingNeckY = 0.0f;
    if (!isAiming && pivot[1] > 50.0f) {
        s_lastStandingNeckY = pivot[1];
    } else if (isAiming && s_lastStandingNeckY > 50.0f) {
        pivot[1] = s_lastStandingNeckY;
    }"""
    replacement3 = """    ApplyStandingRigNeckLock(g_playerController, pivot, GetTickCount64());"""
    target3_nl = target3.replace("\r\n", "\n")
    replacement3_nl = replacement3.replace("\r\n", "\n")
    assert target3_nl in content_nl, "target3 not found"
    content_nl = content_nl.replace(target3_nl, replacement3_nl, 1)

    # 4. BuildHeadLockedView patch
    target4 = """            for (int k = 0; k < 3; ++k)
                pivot[k] = rootPos[k] + rootRot[k] * s_held[0] + rootRot[3 + k] * s_held[1]
                    + rootRot[6 + k] * s_held[2];
        }
    }"""
    replacement4 = """            for (int k = 0; k < 3; ++k)
                pivot[k] = rootPos[k] + rootRot[k] * s_held[0] + rootRot[3 + k] * s_held[1]
                    + rootRot[6 + k] * s_held[2];
        }
    }

    ApplyStandingRigNeckLock(CameraRigHook_GetPlayerController(), pivot, GetTickCount64());"""
    target4_nl = target4.replace("\r\n", "\n")
    replacement4_nl = replacement4.replace("\r\n", "\n")
    assert target4_nl in content_nl, "target4 not found"
    content_nl = content_nl.replace(target4_nl, replacement4_nl, 1)

    # 5. PinCameraToBody patch
    target5 = """                if (Length3(gap) < 60.0f) {
                    std::memcpy(head, neck, sizeof(neck));
                    eyeAbove = g_vrEyeAboveNeck.load(std::memory_order_relaxed);
                }
            }
        }
    }
    head[0] += g_leadX.load(std::memory_order_relaxed);"""
    replacement5 = """                if (Length3(gap) < 60.0f) {
                    std::memcpy(head, neck, sizeof(neck));
                    eyeAbove = g_vrEyeAboveNeck.load(std::memory_order_relaxed);
                }
            }
        }
    }

    ApplyStandingRigNeckLock(CameraRigHook_GetPlayerController(), head, GetTickCount64());

    head[0] += g_leadX.load(std::memory_order_relaxed);"""
    target5_nl = target5.replace("\r\n", "\n")
    replacement5_nl = replacement5.replace("\r\n", "\n")
    assert target5_nl in content_nl, "target5 not found"
    content_nl = content_nl.replace(target5_nl, replacement5_nl, 1)

    final_content = content_nl.replace("\n", "\r\n")
    with open(path, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(final_content)
    print("Successfully patched camera_rig_hook.cpp with weapon camera lock!")

def patch_arm_ik():
    path = r"C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\hooks\arm_ik.cpp"
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()

    # 1. Scripted camera guard in RunSolve
    target_solve = """    // Not while the game is running its own camera: a cutscene poses the arms
    // deliberately, and a vault or a stomp is an animation nobody wants a
    // controller interrupting.
    if (CameraRigHook_InScriptedCamera()) {
        if (remote)
            g_partnerWhy = "the game has taken the camera";
        return;
    }"""

    replacement_solve = """    // Only yield arm IK to the game during genuine cutscenes when arm IK is not active
    if (CameraRigHook_InScriptedCamera() && GameIsDrivingTheCamera() && !settings.armIk) {
        if (remote)
            g_partnerWhy = "the game has taken the camera";
        return;
    }"""

    content_nl = content.replace("\r\n", "\n")
    target_solve_nl = target_solve.replace("\r\n", "\n")
    replacement_solve_nl = replacement_solve.replace("\r\n", "\n")
    assert target_solve_nl in content_nl, "target_solve not found in arm_ik.cpp"
    content_nl = content_nl.replace(target_solve_nl, replacement_solve_nl, 1)

    # 2. SteadyGunNow scripted guard
    target_steady = """    if ((!settings.armIk && !settings.findGunWriter) || !g_haveBody || !g_body.joints || !g_body.character
        || !g_body.left.valid || !g_body.right.valid || scripted)
        return;"""

    replacement_steady = """    if ((!settings.armIk && !settings.findGunWriter) || !g_haveBody || !g_body.joints || !g_body.character
        || !g_body.left.valid || !g_body.right.valid || (scripted && GameIsDrivingTheCamera() && !settings.armIk))
        return;"""

    target_steady_nl = target_steady.replace("\r\n", "\n")
    replacement_steady_nl = replacement_steady.replace("\r\n", "\n")
    assert target_steady_nl in content_nl, "target_steady not found in arm_ik.cpp"
    content_nl = content_nl.replace(target_steady_nl, replacement_steady_nl, 1)

    final_content = content_nl.replace("\n", "\r\n")
    with open(path, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(final_content)
    print("Successfully patched arm_ik.cpp to keep guns and 6DOF arms active in idle and aim!")

if __name__ == "__main__":
    patch_camera_rig()
    patch_arm_ik()
