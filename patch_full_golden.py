import os
import sys

def patch_camera_rig():
    path = r"C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\hooks\camera_rig_hook.cpp"
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()

    # 1. Add ApplyStandingRigNeckLock and export CameraRigHook_GameIsDrivingCamera & CameraRigHook_IsVrAimHeld
    target1 = "const unsigned char* g_playerController = nullptr;"
    replacement1 = """const unsigned char* g_playerController = nullptr;

// Standing neck pose in rig space (relative to kOffNormalTransform)
// Shared across UpdateHead, ComputeBodyEye, PinCameraToBody, and BuildHeadLockedView
static float g_standingRigNeck[3] = { 0.0f, 160.0f, 0.0f };
static bool g_haveStandingRig = false;
static bool g_wasAimingShared = false;
static unsigned long long g_aimReleaseMsShared = 0;

bool CameraRigHook_IsVrAimHeld() {
    XINPUT_GAMEPAD pad = {};
    return XrInput_GetPad(&pad) && pad.bLeftTrigger > 128;
}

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
}

bool CameraRigHook_GameIsDrivingCamera() {
    return GameIsDrivingTheCamera();
}"""

    content_nl = content.replace("\r\n", "\n")
    target1_nl = target1.replace("\r\n", "\n")
    assert target1_nl in content_nl, "target1 not found"
    content_nl = content_nl.replace(target1_nl, replacement1, 1)

    # 2. UpdateHead: ApplyStandingRigNeckLock + world-space eyeRigAim match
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

    target2_nl = target2.replace("\r\n", "\n")
    assert target2_nl in content_nl, "target2 not found"
    content_nl = content_nl.replace(target2_nl, replacement2, 1)

    # 3. In UpdateBodyFollowsHead: change delta threshold from 1.0f to 0.05f for 120 Hz smooth body rotation
    target_bfh = """        const float target = WrapDeg180(s_heading + s_overlay);
        const float delta = WrapDeg180(target - theta);
        if (std::fabs(delta) > 1.0f)
            TurnBodyBy(character, delta);"""

    repl_bfh = """        const float target = WrapDeg180(s_heading + s_overlay);
        const float delta = WrapDeg180(target - theta);
        if (std::fabs(delta) > 0.05f)
            TurnBodyBy(character, delta);"""

    target_bfh_nl = target_bfh.replace("\r\n", "\n")
    assert target_bfh_nl in content_nl, "target_bfh not found"
    content_nl = content_nl.replace(target_bfh_nl, repl_bfh, 1)

    # 4. In ComputeBodyEye: call ApplyStandingRigNeckLock
    target3 = """    // Lock standing eye/neck height while aiming so camera height does not drop when Chris crouches
    unsigned char aimFlag = 0;
    const bool isAiming = g_playerController && TryRead(&aimFlag, g_playerController + kOffControllerAimFlag, sizeof(aimFlag)) && aimFlag == 1;
    static float s_lastStandingNeckY = 0.0f;
    if (!isAiming && pivot[1] > 50.0f) {
        s_lastStandingNeckY = pivot[1];
    } else if (isAiming && s_lastStandingNeckY > 50.0f) {
        pivot[1] = s_lastStandingNeckY;
    }"""
    repl3 = """    ApplyStandingRigNeckLock(g_playerController, pivot, GetTickCount64());"""
    target3_nl = target3.replace("\r\n", "\n")
    assert target3_nl in content_nl, "target3 not found"
    content_nl = content_nl.replace(target3_nl, repl3, 1)

    # 5. In BuildHeadLockedView: call ApplyStandingRigNeckLock
    target4 = """            for (int k = 0; k < 3; ++k)
                pivot[k] = rootPos[k] + rootRot[k] * s_held[0] + rootRot[3 + k] * s_held[1]
                    + rootRot[6 + k] * s_held[2];
        }
    }"""
    repl4 = """            for (int k = 0; k < 3; ++k)
                pivot[k] = rootPos[k] + rootRot[k] * s_held[0] + rootRot[3 + k] * s_held[1]
                    + rootRot[6 + k] * s_held[2];
        }
    }

    ApplyStandingRigNeckLock(CameraRigHook_GetPlayerController(), pivot, GetTickCount64());"""
    target4_nl = target4.replace("\r\n", "\n")
    assert target4_nl in content_nl, "target4 not found"
    content_nl = content_nl.replace(target4_nl, repl4, 1)

    # 6. In PinCameraToBody: call ApplyStandingRigNeckLock
    target5 = """                if (Length3(gap) < 60.0f) {
                    std::memcpy(head, neck, sizeof(neck));
                    eyeAbove = g_vrEyeAboveNeck.load(std::memory_order_relaxed);
                }
            }
        }
    }
    head[0] += g_leadX.load(std::memory_order_relaxed);"""
    repl5 = """                if (Length3(gap) < 60.0f) {
                    std::memcpy(head, neck, sizeof(neck));
                    eyeAbove = g_vrEyeAboveNeck.load(std::memory_order_relaxed);
                }
            }
        }
    }

    ApplyStandingRigNeckLock(CameraRigHook_GetPlayerController(), head, GetTickCount64());

    head[0] += g_leadX.load(std::memory_order_relaxed);"""
    target5_nl = target5.replace("\r\n", "\n")
    assert target5_nl in content_nl, "target5 not found"
    content_nl = content_nl.replace(target5_nl, repl5, 1)

    final_content = content_nl.replace("\n", "\r\n")
    with open(path, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(final_content)
    print("Successfully patched camera_rig_hook.cpp!")

def patch_arm_ik():
    path = r"C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\hooks\arm_ik.cpp"
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()
    content_nl = content.replace("\r\n", "\n")

    # 1. Scripted camera guard in RunSolve
    target_solve = """    // Not while the game is running its own camera: a cutscene poses the arms
    // deliberately, and a vault or a stomp is an animation nobody wants a
    // controller interrupting.
    if (CameraRigHook_InScriptedCamera()) {
        if (remote)
            g_partnerWhy = "the game has taken the camera";
        return;
    }"""
    repl_solve = """    // Only yield arm IK to the game during genuine cutscenes when arm IK is not active
    if (CameraRigHook_InScriptedCamera() && CameraRigHook_GameIsDrivingCamera() && !settings.armIk) {
        if (remote)
            g_partnerWhy = "the game has taken the camera";
        return;
    }"""
    target_solve_nl = target_solve.replace("\r\n", "\n")
    assert target_solve_nl in content_nl, "target_solve not found in arm_ik.cpp"
    content_nl = content_nl.replace(target_solve_nl, repl_solve, 1)

    # 2. SteadyGunNow scripted guard
    target_steady = """    if ((!settings.armIk && !settings.findGunWriter) || !g_haveBody || !g_body.joints || !g_body.character
        || !g_body.left.valid || !g_body.right.valid || scripted)
        return;"""
    repl_steady = """    if ((!settings.armIk && !settings.findGunWriter) || !g_haveBody || !g_body.joints || !g_body.character
        || !g_body.left.valid || !g_body.right.valid || (scripted && CameraRigHook_GameIsDrivingCamera() && !settings.armIk))
        return;"""
    target_steady_nl = target_steady.replace("\r\n", "\n")
    assert target_steady_nl in content_nl, "target_steady not found in arm_ik.cpp"
    content_nl = content_nl.replace(target_steady_nl, repl_steady, 1)

    # 3. SteadyGunNow proximity checks: expand thresholds and decouple held gun from 25cm gate
    target_onhand = """        const float d[3] = { m[12] - hp[0], m[13] - hp[1], m[14] - hp[2] };
        a.onHand = Length3(d) * 100.0f / upm <= 25.0f;
        if (!a.onHand)
            continue; // not on the gun hand"""
    repl_onhand = """        const float d[3] = { m[12] - hp[0], m[13] - hp[1], m[14] - hp[2] };
        a.onHand = Length3(d) * 100.0f / upm <= 85.0f;
        if (!a.onHand)
            continue; // not on the gun hand"""
    target_onhand_nl = target_onhand.replace("\r\n", "\n")
    assert target_onhand_nl in content_nl, "target_onhand not found in arm_ik.cpp"
    content_nl = content_nl.replace(target_onhand_nl, repl_onhand, 1)

    target_holdgate = """            // Something on your back is not something in your hand. This is
            // what caught "the minigun backpack on my back ... being connected
            // to my hand": the search accepts anything within about a metre.
            if (nearestIdx < 0 || nearest > 25.0f) {
                sk.hold = false;
                continue;
            }"""
    repl_holdgate = """            // Something on your back is not something in your hand. This is
            // what caught "the minigun backpack on my back ... being connected
            // to my hand": the search accepts anything within about a metre.
            // Allow up to 85 cm (arm reach), and if the weapon was already held/learned, keep it held!
            if (nearestIdx < 0 || (!sk.hold && !sk.haveLearned && nearest > 85.0f)) {
                sk.hold = false;
                continue;
            }"""
    target_holdgate_nl = target_holdgate.replace("\r\n", "\n")
    assert target_holdgate_nl in content_nl, "target_holdgate not found in arm_ik.cpp"
    content_nl = content_nl.replace(target_holdgate_nl, repl_holdgate, 1)

    target_learngate = """                if (!handSteady || kicking || nearest > 12.0f) {
                    sk.settleFrames = 0;
                    continue;
                }"""
    repl_learngate = """                if (!handSteady || kicking || (!sk.haveLearned && nearest > 80.0f)) {
                    sk.settleFrames = 0;
                    continue;
                }"""
    target_learngate_nl = target_learngate.replace("\r\n", "\n")
    assert target_learngate_nl in content_nl, "target_learngate not found in arm_ik.cpp"
    content_nl = content_nl.replace(target_learngate_nl, repl_learngate, 1)

    target_posgate = """            if (anchor < 0 || Length3(sk.holdPos[0]) > 15.0f) {
                sk.hold = false;
                continue;
            }"""
    repl_posgate = """            if (anchor < 0 || (!sk.hold && Length3(sk.holdPos[0]) > 80.0f)) {
                sk.hold = false;
                continue;
            }"""
    target_posgate_nl = target_posgate.replace("\r\n", "\n")
    assert target_posgate_nl in content_nl, "target_posgate not found in arm_ik.cpp"
    content_nl = content_nl.replace(target_posgate_nl, repl_posgate, 1)

    # 4. UntwistTorso: turn held weapons with the untwisted upper body
    target_untwist = """    for (int i = 0; i < count; ++i) {
        if (!s_turn[i])
            continue;
        LeanOneJoint(g_body.joints + i * kJointStride, M, pivotPos);
    }

    static unsigned long long s_lastUntwistLog = 0;"""
    repl_untwist = """    for (int i = 0; i < count; ++i) {
        if (!s_turn[i])
            continue;
        LeanOneJoint(g_body.joints + i * kJointStride, M, pivotPos);
    }

    // Turn held weapons with the untwisted upper body so weapons stay in the hand
    for (int s = 0; s < g_gunSkCount; ++s) {
        const GunSkeleton& sk = g_gunSk[s];
        if (!sk.joints || sk.count <= 0)
            continue;
        const int anchor = sk.anchor >= 0 && sk.anchor < sk.count ? sk.anchor : 0;
        float grip[3];
        if (!JointWorldPos(sk.joints, anchor, grip))
            continue;
        for (int i = 0; i < sk.count; ++i) {
            LeanOneJoint(sk.joints + i * kJointStride, M, pivotPos);
        }
    }

    static unsigned long long s_lastUntwistLog = 0;"""
    target_untwist_nl = target_untwist.replace("\r\n", "\n")
    assert target_untwist_nl in content_nl, "target_untwist not found in arm_ik.cpp"
    content_nl = content_nl.replace(target_untwist_nl, repl_untwist, 1)

    final_content = content_nl.replace("\n", "\r\n")
    with open(path, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(final_content)
    print("Successfully patched arm_ik.cpp!")

if __name__ == "__main__":
    patch_camera_rig()
    patch_arm_ik()
