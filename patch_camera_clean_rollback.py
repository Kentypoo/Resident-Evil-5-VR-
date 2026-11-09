import os

def patch_camera_rig():
    path = r"C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\hooks\camera_rig_hook.cpp"
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()

    # 1. In UpdateHead: restore s_lastNonAimEyeY and pivotAim
    old_update_head = """    if (vrActive && (!g_playerController || controller == g_playerController)) {
        ApplyStandingRigNeckLock(controller, pivotWorld, now);
    }"""
    repl_update_head = """    // Lock VR eye height while aiming so the view does not drop when Chris crouches into his stance
    unsigned char aimFlag = 0;
    const bool isAiming = TryRead(&aimFlag, controller + kOffControllerAimFlag, sizeof(aimFlag)) && aimFlag == 1;
    static float s_lastNonAimEyeY = 0.0f;
    if (vrActive && (!g_playerController || controller == g_playerController)) {
        if (!isAiming && pivotWorld[1] > 50.0f) {
            s_lastNonAimEyeY = pivotWorld[1];
        } else if (isAiming && s_lastNonAimEyeY > 50.0f) {
            pivotWorld[1] = s_lastNonAimEyeY;
        }
    }"""
    if old_update_head in text:
        text = text.replace(old_update_head, repl_update_head, 1)
        print("Patched UpdateHead neck lock")
    else:
        print("UpdateHead neck lock not found (may already be patched)")

    # Restore pivotAim
    old_pivot_aim = "    // Eye in rig space. VR gets its own forward offset (g_vrEyeAheadScale).\n    float pivotNormal[3];\n    WorldToRig(controller, kOffNormalTransform, pivotWorld, pivotNormal);"
    repl_pivot_aim = "    // Eye in rig space. VR gets its own forward offset (g_vrEyeAheadScale).\n    float pivotNormal[3], pivotAim[3];\n    WorldToRig(controller, kOffNormalTransform, pivotWorld, pivotNormal);\n    WorldToRig(controller, kOffAimTransform, pivotWorld, pivotAim);"
    text = text.replace(old_pivot_aim.replace("\n", "\r\n"), repl_pivot_aim.replace("\n", "\r\n"), 1)

    # 2. Update UpdateRoomscaleCapsule:
    # Use clean pos[0] = s_anchorX + lean[0] and pos[2] = s_anchorZ + lean[2],
    # with aim root motion filtering
    capsule_start = "void UpdateRoomscaleCapsule(unsigned char* character)\n{"
    capsule_start_crlf = "void UpdateRoomscaleCapsule(unsigned char* character)\r\n{"
    capsule_end = "    // Update matrix translation rows (+0x60 and +0xA0) immediately\n    for (int t = 0; t < 2; ++t) {"
    capsule_end_crlf = "    // Update matrix translation rows (+0x60 and +0xA0) immediately\r\n    for (int t = 0; t < 2; ++t) {"

    new_capsule = """void UpdateRoomscaleCapsule(unsigned char* character)
{
    if (!character || !XrInput_GetSettings().roomStep)
        return;

    static float s_anchorX = 0.0f;
    static float s_anchorZ = 0.0f;
    static float s_lastWrittenX = 0.0f;
    static float s_lastWrittenZ = 0.0f;
    static unsigned char* s_lastChar = nullptr;
    static bool s_anchorSet = false;

    static float s_prevLeanX = 0.0f;
    static float s_prevLeanZ = 0.0f;
    static float s_prevRoomDx = 0.0f;
    static float s_prevRoomDz = 0.0f;
    static bool s_prevLeanValid = false;

    float* pos = reinterpret_cast<float*>(character + kOffCharacterPos);

    if (!s_anchorSet || character != s_lastChar) {
        s_anchorX = pos[0];
        s_anchorZ = pos[2];
        s_lastWrittenX = pos[0];
        s_lastWrittenZ = pos[2];
        s_lastChar = character;
        s_anchorSet = true;
        s_prevLeanValid = false;
    }

    float lean[3] = {};
    float roomDx = 0.0f, roomDz = 0.0f;
    float bRight[3] = {}, bFwd[3] = {};
    const bool haveLean = StereoTest_GetLeanData(lean, &roomDx, &roomDz, bRight, bFwd);

    if (g_recenterRoomscale.exchange(false, std::memory_order_acquire)) {
        s_anchorX = pos[0];
        s_anchorZ = pos[2];
        s_lastWrittenX = pos[0];
        s_lastWrittenZ = pos[2];
        if (haveLean) {
            s_prevLeanX = lean[0];
            s_prevLeanZ = lean[2];
            s_prevRoomDx = roomDx;
            s_prevRoomDz = roomDz;
            s_prevLeanValid = true;
        } else {
            s_prevLeanValid = false;
        }
        Log_Printf("CameraRigHook: roomscale recentered at (%.1f, %.1f) - anchor updated", s_anchorX, s_anchorZ);
    }

    // Detect game locomotion (thumbstick walk, running, animations, ladder):
    const float gameMovedX = pos[0] - s_lastWrittenX;
    const float gameMovedZ = pos[2] - s_lastWrittenZ;
    if (std::fabs(gameMovedX) > 1e-4f || std::fabs(gameMovedZ) > 1e-4f) {
        if (gameMovedX * gameMovedX + gameMovedZ * gameMovedZ > 500.0f * 500.0f) {
            // Discontinuity or teleport (> 5m): re-anchor
            s_anchorX = pos[0];
            s_anchorZ = pos[2];
            s_prevLeanValid = false;
        } else {
            // In RE5, Chris is rooted during aiming unless thumbstick locomotion is used.
            // Do NOT let the aim stance animation root motion displace the roomscale anchor!
            unsigned char aimVal = 0;
            const bool isAiming = g_playerController 
                && TryRead(&aimVal, g_playerController + kOffControllerAimFlag, sizeof(aimVal)) 
                && aimVal == 1;
            float stickFwd = 0.0f, stickStrafe = 0.0f;
            const bool stickActive = ReadLeftStick(&stickFwd, &stickStrafe) 
                && (stickFwd * stickFwd + stickStrafe * stickStrafe > 0.05f * 0.05f);
            if (!isAiming || stickActive) {
                s_anchorX += gameMovedX;
                s_anchorZ += gameMovedZ;
            }
        }
    }

    if (!haveLean)
        return;

    if (!s_prevLeanValid) {
        s_prevLeanX = lean[0];
        s_prevLeanZ = lean[2];
        s_prevRoomDx = roomDx;
        s_prevRoomDz = roomDz;
        s_prevLeanValid = true;
    } else {
        // Physical walk delta in room tracking space:
        const float dWalkX = roomDx - s_prevRoomDx;
        const float dWalkZ = roomDz - s_prevRoomDz;
        // Physical walk delta projected into world space using current heading:
        const float walkWorldX = bRight[0] * dWalkX + bFwd[0] * dWalkZ;
        const float walkWorldZ = bRight[2] * dWalkX + bFwd[2] * dWalkZ;

        // Total change in leanWorld:
        const float totalLeanChangeX = lean[0] - s_prevLeanX;
        const float totalLeanChangeZ = lean[2] - s_prevLeanZ;

        // The portion of lean change caused purely by rotation of playspace heading:
        const float rotLeanChangeX = totalLeanChangeX - walkWorldX;
        const float rotLeanChangeZ = totalLeanChangeZ - walkWorldZ;

        // Rotational swing anchor shift removed to prevent wobble/jitter during room turns

        s_prevLeanX = lean[0];
        s_prevLeanZ = lean[2];
        s_prevRoomDx = roomDx;
        s_prevRoomDz = roomDz;
    }

    // Chris's capsule stays exactly at the player's physical feet in roomscale:
    pos[0] = s_anchorX + lean[0];
    pos[2] = s_anchorZ + lean[2];

    s_lastWrittenX = pos[0];
    s_lastWrittenZ = pos[2];

    // Update matrix translation rows (+0x60 and +0xA0) immediately
    for (int t = 0; t < 2; ++t) {"""

    # Replace UpdateRoomscaleCapsule body
    import re
    pat_capsule = re.compile(r"void UpdateRoomscaleCapsule\(unsigned char\* character\)\s*\{.*?// Update matrix translation rows \(\+0x60 and \+0xA0\) immediately\s*for \(int t = 0; t < 2; \+\+t\) \{", re.DOTALL)
    m = pat_capsule.search(text)
    if m:
        text = text[:m.start()] + new_capsule.replace("\n", "\r\n") + text[m.end():]
        print("Replaced UpdateRoomscaleCapsule with clean version")
    else:
        print("FAILED to find UpdateRoomscaleCapsule block")

    # 3. Restore ComputeBodyEye
    pat_cbe = re.compile(r"ApplyStandingRigNeckLock\(CameraRigHook_GetPlayerController\(\), pivot, GetTickCount64\(\)\);\s*if \(g_havePlayerWorld\) \{.*?outEye\[1\] = pivot\[1\] \+ eyeAbove;\s*return true;", re.DOTALL)
    repl_cbe = """    // Lock standing eye/neck height while aiming so camera height does not drop when Chris crouches
    unsigned char aimFlag = 0;
    const bool isAiming = g_playerController && TryRead(&aimFlag, g_playerController + kOffControllerAimFlag, sizeof(aimFlag)) && aimFlag == 1;
    static float s_lastStandingNeckY = 0.0f;
    if (!isAiming && pivot[1] > 50.0f) {
        s_lastStandingNeckY = pivot[1];
    } else if (isAiming && s_lastStandingNeckY > 50.0f) {
        pivot[1] = s_lastStandingNeckY;
    }

    const float flat = std::sqrt(forward[0] * forward[0] + forward[2] * forward[2]);
    static float s_lastAheadX = 0.0f, s_lastAheadZ = 1.0f;
    if (flat > 0.15f) {
        s_lastAheadX = forward[0] / flat;
        s_lastAheadZ = forward[2] / flat;
    }
    const float aheadX = s_lastAheadX;
    const float aheadZ = s_lastAheadZ;
    // The same running lead the rig applies, so the two placements agree.
    outEye[0] = pivot[0] + aheadX * kEyeAheadOfPivot + g_leadX.load(std::memory_order_relaxed);
    outEye[1] = pivot[1] + eyeAbove;
    outEye[2] = pivot[2] + aheadZ * kEyeAheadOfPivot + g_leadZ.load(std::memory_order_relaxed);
    return true;"""
    m2 = pat_cbe.search(text)
    if m2:
        text = text[:m2.start()] + repl_cbe.replace("\n", "\r\n") + text[m2.end():]
        print("Restored ComputeBodyEye")
    else:
        print("ComputeBodyEye pattern not found")

    # 4. In BuildHeadLockedView: remove ApplyStandingRigNeckLock and restore newEye
    old_bhlv_lock = "    ApplyStandingRigNeckLock(CameraRigHook_GetPlayerController(), pivot, GetTickCount64());\r\n\r\n"
    if old_bhlv_lock in text:
        text = text.replace(old_bhlv_lock, "", 1)
        print("Removed ApplyStandingRigNeckLock from BuildHeadLockedView")

    pat_bhlv_eye = re.compile(r"float newEye\[3\] = \{\s*g_havePlayerWorld \? g_playerWorldX : pivot\[0\],\s*pivot\[1\] \+ eyeAbove,\s*g_havePlayerWorld \? g_playerWorldZ : pivot\[2\],\s*\};", re.DOTALL)
    repl_bhlv_eye = """    const float flat = std::sqrt(dir[0] * dir[0] + dir[2] * dir[2]);
    const float aheadX = flat > 1e-4f ? dir[0] / flat : 0.0f;
    const float aheadZ = flat > 1e-4f ? dir[2] / flat : 1.0f;
    float newEye[3] = {
        pivot[0] + aheadX * kEyeAheadOfPivot,
        pivot[1] + eyeAbove,
        pivot[2] + aheadZ * kEyeAheadOfPivot,
    };"""
    m3 = pat_bhlv_eye.search(text)
    if m3:
        text = text[:m3.start()] + repl_bhlv_eye.replace("\n", "\r\n") + text[m3.end():]
        print("Restored newEye in BuildHeadLockedView")
    else:
        print("BuildHeadLockedView eye pattern not found")

    # 5. In PinCameraToBody: restore head[0], head[1], head[2]
    pat_pin = re.compile(r"ApplyStandingRigNeckLock\(CameraRigHook_GetPlayerController\(\), head, GetTickCount64\(\)\);\s*if \(g_havePlayerWorld\) \{.*?head\[1\] \+= eyeAbove;", re.DOTALL)
    repl_pin = """    head[0] += g_leadX.load(std::memory_order_relaxed);
    head[1] += eyeAbove;
    head[2] += g_leadZ.load(std::memory_order_relaxed);"""
    m4 = pat_pin.search(text)
    if m4:
        text = text[:m4.start()] + repl_pin.replace("\n", "\r\n") + text[m4.end():]
        print("Restored PinCameraToBody head position")
    else:
        print("PinCameraToBody pattern not found")

    # 6. Looking down logic:
    # Smooth horizontal tracking, no flip on nadir, freeze body yaw on down-look (> 30 deg):
    pat_yaw = re.compile(r"if \(pitchDownDeg <= 30\.0f && pitchDownDeg >= -45\.0f && flatF >= 0\.35f\) \{.*?\} else \{.*?\}", re.DOTALL)
    repl_yaw = """// When looking down (at chest, belt, or floor), forward vector tilts vertical
        // and fz flips sign, which would cause atan2(fx, fz) to jump 180 degrees.
        // Also, looking down at one's own body should never turn or twist Chris's torso.
        // Freeze body yaw at the last stable heading when looking down (> 30 deg):
        if (pitchDownDeg <= 30.0f && pitchDownDeg >= -45.0f && flatF >= 0.40f) {
            headRightDeg = std::atan2(fx, fz) * 180.0f / kPi;
            s_lastStableHeadDeg = headRightDeg;
            s_haveStableHeadDeg = true;
        } else if (s_haveStableHeadDeg) {
            headRightDeg = s_lastStableHeadDeg;
        } else {
            const float flatR = std::sqrt(rx * rx + rz * rz);
            if (flatR > 0.1f) {
                headRightDeg = std::atan2(-rz, rx) * 180.0f / kPi;
            } else {
                headRightDeg = std::atan2(fx, fz) * 180.0f / kPi;
            }
        }"""
    m5 = pat_yaw.search(text)
    if m5:
        text = text[:m5.start()] + repl_yaw.replace("\n", "\r\n") + text[m5.end():]
        print("Patched looking down logic in UpdateBodyFollowsHead")
    else:
        print("Looking down pattern not found")

    with open(path, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(text)
    print("camera_rig_hook.cpp updated successfully")

patch_camera_rig()
