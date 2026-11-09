import sys

path = r'C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\hooks\camera_rig_hook.cpp'
with open(path, 'r', encoding='utf-8') as f:
    text = f.read()

target = """    float* pos = reinterpret_cast<float*>(character + kOffCharacterPos);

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
            // Discontinuity or teleport (> 5m): re-anchor directly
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

        // Shift anchor to cancel rotational swing, keeping the player's physical head/feet as rotation pivot:
        s_anchorX -= rotLeanChangeX;
        s_anchorZ -= rotLeanChangeZ;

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
    for (int t = 0; t < 2; ++t) {
        float* row3 = reinterpret_cast<float*>(character + kOffBodyTransform[t] + 0x30);
        row3[0] = pos[0];
        row3[2] = pos[2];
    }"""

repl = """    float* pos = reinterpret_cast<float*>(character + kOffCharacterPos);

    float fwdX = 0.0f, fwdZ = 1.0f;
    GetCharacterForward(character, &fwdX, &fwdZ);
    constexpr float kSkeletonBackOffset = 11.43f; // 4.5 inches (in cm)

    if (!s_anchorSet || character != s_lastChar) {
        s_anchorX = pos[0] + fwdX * kSkeletonBackOffset;
        s_anchorZ = pos[2] + fwdZ * kSkeletonBackOffset;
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

    // Chris's whole skeleton is shifted backward along his facing direction by 4.5 inches (~11.43 cm),
    // placing his neck joint directly beneath the VR camera:
    pos[0] = playerX - fwdX * kSkeletonBackOffset;
    pos[2] = playerZ - fwdZ * kSkeletonBackOffset;

    s_lastWrittenX = pos[0];
    s_lastWrittenZ = pos[2];

    // Update matrix translation rows (+0x60 and +0xA0) immediately
    for (int t = 0; t < 2; ++t) {
        float* row3 = reinterpret_cast<float*>(character + kOffBodyTransform[t] + 0x30);
        row3[0] = pos[0];
        row3[2] = pos[2];
    }"""

assert target in text, 'target not found'
text = text.replace(target, repl, 1)

target_rigs = """        if (TryRead(&character, controller + kOffControllerCharacter, sizeof(character)) && character) {
            UpdateRoomscaleCapsule(character);
        }"""

repl_rigs = """        if (TryRead(&character, controller + kOffControllerCharacter, sizeof(character)) && character) {
            UpdateRoomscaleCapsule(character);
            if (!XrInput_GetSettings().roomStep) {
                float fwdX = 0.0f, fwdZ = 1.0f;
                GetCharacterForward(character, &fwdX, &fwdZ);
                constexpr float kSkeletonBackOffset = 11.43f;
                float* pos = reinterpret_cast<float*>(character + kOffCharacterPos);
                for (int t = 0; t < 2; ++t) {
                    float* row3 = reinterpret_cast<float*>(character + kOffBodyTransform[t] + 0x30);
                    row3[0] = pos[0] - fwdX * kSkeletonBackOffset;
                    row3[2] = pos[2] - fwdZ * kSkeletonBackOffset;
                }
            }
        }"""

assert target_rigs in text, 'target_rigs not found'
text = text.replace(target_rigs, repl_rigs, 1)

with open(path, 'w', encoding='utf-8', newline='\r\n') as f:
    f.write(text)

print('UpdateRoomscaleCapsule updated successfully')
