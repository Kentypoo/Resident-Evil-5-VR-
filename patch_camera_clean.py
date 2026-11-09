import os

camera_path = r'C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\hooks\camera_rig_hook.cpp'
with open(camera_path, 'r', encoding='utf-8') as f:
    c = f.read()

# 1. Fix GetCharacterForward
target_fwd = """            *outFwdX = row0[2] / flat;
            *outFwdZ = -row0[0] / flat;"""
replacement_fwd = """            *outFwdX = -row0[2] / flat;
            *outFwdZ = row0[0] / flat;"""
if target_fwd in c:
    c = c.replace(target_fwd, replacement_fwd, 1)

# 2. Update UpdateRoomscaleCapsule with dynamic neck offset
old_capsule = """    float* pos = reinterpret_cast<float*>(character + kOffCharacterPos);

    float fwdX = 0.0f, fwdZ = 1.0f;
    GetCharacterForward(character, &fwdX, &fwdZ);
    constexpr float kSkeletonBackOffset = 30.48f; // 12 inches (in cm, 9 + 3 = 12 inches)

    if (!s_anchorSet || character != s_lastChar) {
        s_anchorX = pos[0];
        s_anchorZ = pos[2];
        s_lastWrittenX = pos[0];
        s_lastWrittenZ = pos[2];
        s_lastChar = character;
        s_anchorSet = true;
        s_prevLeanValid = false;
        g_playerWorldX = s_anchorX;
        g_playerWorldZ = s_anchorZ;
        g_havePlayerWorld = true;
    }

    float lean[3] = {};
    float roomDx = 0.0f, roomDz = 0.0f;
    float bRight[3] = {}, bFwd[3] = {};
    const bool haveLean = StereoTest_GetLeanData(lean, &roomDx, &roomDz, bRight, bFwd);

    if (g_recenterRoomscale.exchange(false, std::memory_order_acquire)) {
        s_anchorX = pos[0] + fwdX * kSkeletonBackOffset;
        s_anchorZ = pos[2] + fwdZ * kSkeletonBackOffset;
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
            // Discontinuity or teleport (> 5m): re-anchor directly
            s_anchorX = pos[0] + fwdX * kSkeletonBackOffset;
            s_anchorZ = pos[2] + fwdZ * kSkeletonBackOffset;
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

        // Shift anchor to cancel rotational swing, keeping the player's physical head/feet as rotation pivot:
        s_anchorX -= rotLeanChangeX;
        s_anchorZ -= rotLeanChangeZ;

        s_prevLeanX = lean[0];
        s_prevLeanZ = lean[2];
        s_prevRoomDx = roomDx;
        s_prevRoomDz = roomDz;
    }

    // Player's physical feet in room tracking space:
    const float playerX = s_anchorX + lean[0];
    const float playerZ = s_anchorZ + lean[2];

    g_playerWorldX = playerX;
    g_playerWorldZ = playerZ;
    g_havePlayerWorld = true;

    // Chris's whole skeleton is shifted backward along his facing direction by 4.5 inches (~11.43 cm),
    // placing his neck joint directly beneath the VR camera:
    pos[0] = playerX - fwdX * kSkeletonBackOffset;
    pos[2] = playerZ - fwdZ * kSkeletonBackOffset;"""

new_capsule = """    float* pos = reinterpret_cast<float*>(character + kOffCharacterPos);

    // Measure dynamic horizontal offset from character root to neck joint
    float neckOffsetX = 0.0f;
    float neckOffsetZ = 0.0f;
    bool haveNeckOffset = false;
    if (g_lastPlayerJoints && g_lastPlayerHead) {
        unsigned char links[4] = {};
        if (TryRead(links, g_lastPlayerHead + kOffJointLinks, sizeof(links))) {
            const int neckIndex = links[1];
            float neckWorld[3];
            if (neckIndex < 200 && TryRead(neckWorld, g_lastPlayerJoints + neckIndex * kJointStride + kOffJointWorldPos, sizeof(neckWorld))) {
                neckOffsetX = neckWorld[0] - pos[0];
                neckOffsetZ = neckWorld[2] - pos[2];
                haveNeckOffset = true;
            }
        }
    }
    if (!haveNeckOffset) {
        float fwdX = 0.0f, fwdZ = 1.0f;
        GetCharacterForward(character, &fwdX, &fwdZ);
        constexpr float kFallbackNeckOffset = 18.0f; // in cm (~7 inches)
        neckOffsetX = fwdX * kFallbackNeckOffset;
        neckOffsetZ = fwdZ * kFallbackNeckOffset;
    }

    if (!s_anchorSet || character != s_lastChar) {
        // Anchor tracking origin directly at Chris's neck
        s_anchorX = pos[0] + neckOffsetX;
        s_anchorZ = pos[2] + neckOffsetZ;
        s_lastWrittenX = pos[0];
        s_lastWrittenZ = pos[2];
        s_lastChar = character;
        s_anchorSet = true;
        s_prevLeanValid = false;
        g_playerWorldX = s_anchorX;
        g_playerWorldZ = s_anchorZ;
        g_havePlayerWorld = true;
    }

    float lean[3] = {};
    float roomDx = 0.0f, roomDz = 0.0f;
    float bRight[3] = {}, bFwd[3] = {};
    const bool haveLean = StereoTest_GetLeanData(lean, &roomDx, &roomDz, bRight, bFwd);

    if (g_recenterRoomscale.exchange(false, std::memory_order_acquire)) {
        s_anchorX = pos[0] + neckOffsetX;
        s_anchorZ = pos[2] + neckOffsetZ;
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
        Log_Printf("CameraRigHook: roomscale recentered at neck (%.1f, %.1f) - anchor updated", s_anchorX, s_anchorZ);
    }

    // Detect game locomotion (thumbstick walk, running, animations, ladder):
    const float gameMovedX = pos[0] - s_lastWrittenX;
    const float gameMovedZ = pos[2] - s_lastWrittenZ;
    if (std::fabs(gameMovedX) > 1e-4f || std::fabs(gameMovedZ) > 1e-4f) {
        if (gameMovedX * gameMovedX + gameMovedZ * gameMovedZ > 500.0f * 500.0f) {
            // Discontinuity or teleport (> 5m): re-anchor directly at neck
            s_anchorX = pos[0] + neckOffsetX;
            s_anchorZ = pos[2] + neckOffsetZ;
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

        // Shift anchor to cancel rotational swing, keeping the player's physical neck as rotation pivot:
        s_anchorX -= rotLeanChangeX;
        s_anchorZ -= rotLeanChangeZ;

        s_prevLeanX = lean[0];
        s_prevLeanZ = lean[2];
        s_prevRoomDx = roomDx;
        s_prevRoomDz = roomDz;
    }

    // Player's physical neck in room tracking space:
    const float playerX = s_anchorX + lean[0];
    const float playerZ = s_anchorZ + lean[2];

    g_playerWorldX = playerX;
    g_playerWorldZ = playerZ;
    g_havePlayerWorld = true;

    // Position Chris's root so his neck joint stays exactly at playerX, playerZ:
    pos[0] = playerX - neckOffsetX;
    pos[2] = playerZ - neckOffsetZ;"""

if old_capsule in c:
    c = c.replace(old_capsule, new_capsule, 1)

# 3. Remove duplicate skeleton offset block in CameraRigHook_OnRigsReady
old_onrigs = """            UpdateRoomscaleCapsule(character);
            if (!XrInput_GetSettings().roomStep) {
                float fwdX = 0.0f, fwdZ = 1.0f;
                GetCharacterForward(character, &fwdX, &fwdZ);
                constexpr float kSkeletonBackOffset = 30.48f; // 12 inches in cm
                float* pos = reinterpret_cast<float*>(character + kOffCharacterPos);
                pos[0] -= fwdX * kSkeletonBackOffset;
                pos[2] -= fwdZ * kSkeletonBackOffset;
                for (int t = 0; t < 2; ++t) {
                    float* row3 = reinterpret_cast<float*>(character + kOffBodyTransform[t] + 0x30);
                    row3[0] = pos[0];
                    row3[2] = pos[2];
                }
            }"""
new_onrigs = """            UpdateRoomscaleCapsule(character);"""
if old_onrigs in c:
    c = c.replace(old_onrigs, new_onrigs, 1)

# 4. In ComputeBodyEye: unconditional neck lock
old_computebody = """    ApplyStandingRigNeckLock(CameraRigHook_GetPlayerController(), pivot, GetTickCount64());

    if (g_havePlayerWorld && XrInput_GetSettings().roomStep) {
        outEye[0] = g_playerWorldX;
        outEye[2] = g_playerWorldZ;
    } else {
        const float flat = std::sqrt(forward[0] * forward[0] + forward[2] * forward[2]);
        static float s_lastAheadX = 0.0f, s_lastAheadZ = 1.0f;
        if (flat > 0.15f) {
            s_lastAheadX = forward[0] / flat;
            s_lastAheadZ = forward[2] / flat;
        }
        const float aheadX = s_lastAheadX;
        const float aheadZ = s_lastAheadZ;
        const float aheadDist = (g_vrActive.load(std::memory_order_relaxed) && g_vrEyeOnNeck.load(std::memory_order_relaxed)) ? 0.0f : kEyeAheadOfPivot;
        outEye[0] = pivot[0] + aheadX * aheadDist + g_leadX.load(std::memory_order_relaxed);
        outEye[2] = pivot[2] + aheadZ * aheadDist + g_leadZ.load(std::memory_order_relaxed);
    }
    outEye[1] = pivot[1] + eyeAbove;"""

new_computebody = """    ApplyStandingRigNeckLock(CameraRigHook_GetPlayerController(), pivot, GetTickCount64());

    if (g_havePlayerWorld) {
        outEye[0] = g_playerWorldX;
        outEye[2] = g_playerWorldZ;
    } else {
        outEye[0] = pivot[0];
        outEye[2] = pivot[2];
    }
    outEye[1] = pivot[1] + eyeAbove;"""
if old_computebody in c:
    c = c.replace(old_computebody, new_computebody, 1)

# 5. In BuildHeadLockedView
old_headlocked = """    const float flat = std::sqrt(dir[0] * dir[0] + dir[2] * dir[2]);
    const float aheadX = flat > 1e-4f ? dir[0] / flat : 0.0f;
    const float aheadZ = flat > 1e-4f ? dir[2] / flat : 1.0f;
    const float aheadDist = (g_vrActive.load(std::memory_order_relaxed) && g_vrEyeOnNeck.load(std::memory_order_relaxed)) ? 0.0f : kEyeAheadOfPivot;
    float newEye[3] = {
        (g_havePlayerWorld && XrInput_GetSettings().roomStep) ? g_playerWorldX : (pivot[0] + aheadX * aheadDist),
        pivot[1] + eyeAbove,
        (g_havePlayerWorld && XrInput_GetSettings().roomStep) ? g_playerWorldZ : (pivot[2] + aheadZ * aheadDist),
    };"""

new_headlocked = """    float newEye[3] = {
        g_havePlayerWorld ? g_playerWorldX : pivot[0],
        pivot[1] + eyeAbove,
        g_havePlayerWorld ? g_playerWorldZ : pivot[2],
    };"""
assert old_headlocked in c, 'old_headlocked not found'
c = c.replace(old_headlocked, new_headlocked, 1)

# 6. In PinCameraToBody
old_pin = """    ApplyStandingRigNeckLock(CameraRigHook_GetPlayerController(), head, GetTickCount64());

    if (g_havePlayerWorld && XrInput_GetSettings().roomStep) {
        head[0] = g_playerWorldX;
        head[2] = g_playerWorldZ;
    } else {
        head[0] += g_leadX.load(std::memory_order_relaxed);
        head[2] += g_leadZ.load(std::memory_order_relaxed);
    }
    head[1] += eyeAbove;"""

new_pin = """    ApplyStandingRigNeckLock(CameraRigHook_GetPlayerController(), head, GetTickCount64());

    if (g_havePlayerWorld) {
        head[0] = g_playerWorldX;
        head[2] = g_playerWorldZ;
    } else {
        head[0] += g_leadX.load(std::memory_order_relaxed);
        head[2] += g_leadZ.load(std::memory_order_relaxed);
    }
    head[1] += eyeAbove;"""
if old_pin in c:
    c = c.replace(old_pin, new_pin, 1)

with open(camera_path, 'w', encoding='utf-8', newline='\r\n') as f:
    f.write(c)

print('camera_rig_hook.cpp successfully updated!')
