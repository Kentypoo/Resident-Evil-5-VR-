import sys

# Patch camera_rig_hook.cpp
path1 = r"C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\hooks\camera_rig_hook.cpp"
with open(path1, "r", encoding="utf-8") as f:
    c1 = f.read()

target1 = """inline void ApplyStandingRigNeckLock(const void* controller_in, float pivotWorld[3], unsigned long long now) {
    const unsigned char* controller = static_cast<const unsigned char*>(controller_in);
    if (!controller) controller = g_playerController;
    if (!controller) return;

    if (controller != s_lastLockController) {
        s_lastLockController = controller;
        g_haveStandingRig = false;
    }

    float rigNow[3] = {};
    WorldToRig(controller, kOffNormalTransform, pivotWorld, rigNow);

    // Initial calibration of standing height from the upright skeleton
    if (!g_haveStandingRig) {
        if (rigNow[1] >= 135.0f && rigNow[1] <= 180.0f) {
            g_standingRigHeight = rigNow[1];
            g_haveStandingRig = true;
        }
    } else if (rigNow[1] > g_standingRigHeight && rigNow[1] <= 170.0f) {
        // If the player stands up straighter, adapt upward to full standing height
        g_standingRigHeight = rigNow[1];
    }

    float lockedRig[3] = { 0.0f, g_standingRigHeight, 0.0f };

    // When genuinely knocked down, falling, or crawling on the floor, follow the vertical drop:
    if (rigNow[1] < 115.0f) {
        lockedRig[1] = rigNow[1];
    }

    RigToWorld(controller, kOffNormalTransform, lockedRig, pivotWorld);
}"""

replacement1 = """inline void ApplyStandingRigNeckLock(const void* controller_in, float pivotWorld[3], unsigned long long now) {
    const unsigned char* controller = static_cast<const unsigned char*>(controller_in);
    if (!controller) controller = static_cast<const unsigned char*>(CameraRigHook_GetPlayerController());
    if (!controller) controller = g_playerController;
    if (!controller) return;

    unsigned char* character = nullptr;
    if (!TryRead(&character, controller + kOffControllerCharacter, sizeof(character)) || !character) {
        return;
    }

    float charPos[3] = {};
    if (!TryRead(charPos, character + kOffCharacterPos, sizeof(charPos))) {
        return;
    }

    if (controller != s_lastLockController) {
        s_lastLockController = controller;
        g_haveStandingRig = false;
    }

    const float actualHeight = pivotWorld[1] - charPos[1];

    // Initial calibration of standing height from the upright skeleton
    if (!g_haveStandingRig) {
        if (actualHeight >= 135.0f && actualHeight <= 180.0f) {
            g_standingRigHeight = actualHeight;
            g_haveStandingRig = true;
        }
    } else if (actualHeight > g_standingRigHeight && actualHeight <= 170.0f) {
        // If the player stands up straighter, adapt upward to full standing height
        g_standingRigHeight = actualHeight;
    }

    // When genuinely knocked down, falling, or crawling on the floor, follow the vertical drop:
    const bool isKnockedDown = actualHeight < 115.0f;
    const float height = isKnockedDown ? actualHeight : g_standingRigHeight;

    if (isKnockedDown) {
        pivotWorld[1] = charPos[1] + height;
    } else {
        // Horizontally anchored directly over the player collision cylinder:
        // Completely eliminates lateral camera jumps on aim release and holster/unholster movements.
        pivotWorld[0] = charPos[0];
        pivotWorld[1] = charPos[1] + height;
        pivotWorld[2] = charPos[2];
    }
}"""

target_call = """ApplyStandingRigNeckLock(g_playerController, pivot, GetTickCount64());"""
replacement_call = """ApplyStandingRigNeckLock(CameraRigHook_GetPlayerController(), pivot, GetTickCount64());"""

# Normalize line endings to test
c1_norm = c1.replace("\r\n", "\n")
target1_norm = target1.replace("\r\n", "\n")
target_call_norm = target_call.replace("\r\n", "\n")

if target1_norm not in c1_norm:
    print("ERROR: target1 not found in camera_rig_hook.cpp")
    sys.exit(1)

c1_norm = c1_norm.replace(target1_norm, replacement1.replace("\r\n", "\n"))
c1_norm = c1_norm.replace(target_call_norm, replacement_call.replace("\r\n", "\n"))

with open(path1, "w", encoding="utf-8", newline="\r\n") as f:
    f.write(c1_norm)
print("camera_rig_hook.cpp patched successfully!")

# Patch stereo_test.cpp
path2 = r"C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\render\stereo_test.cpp"
with open(path2, "r", encoding="utf-8") as f:
    c2 = f.read()

target2 = """            const bool roomscaleCapsuleActive = haveBodyEye && !departed && XrInput_GetSettings().roomStep;
            if (roomscaleCapsuleActive) {
                // Capsule position incorporates the neck roomscale offset (neckDx, neckDz).
                // Add the eye-to-neck delta (dx - neckDx, dz - neckDz) directly to basis.camPos
                // so the headset visual camera and pivot point remain 100% rock-solid with zero world sliding.
                const float eyeDiffX = dx - neckDx;
                const float eyeDiffZ = dz - neckDz;
                for (int i = 0; i < 3; ++i)
                    basis.camPos[i] += baseBasis.right[i] * eyeDiffX + baseBasis.forward[i] * eyeDiffZ;
                basis.camPos[1] += dy;
            } else {
                for (int i = 0; i < 3; ++i)
                    basis.camPos[i] += baseBasis.right[i] * dx + baseBasis.up[i] * dy + baseBasis.forward[i] * dz;
            }"""

replacement2 = """            const bool roomscaleCapsuleActive = haveBodyEye && !departed && XrInput_GetSettings().roomStep;
            if (roomscaleCapsuleActive) {
                // Capsule position incorporates the neck roomscale offset (neckDx, neckDz).
                // The visual camera stays anchored directly on Chris's neck pivot (bodyEye),
                // so head rotations (including 180 and 360 deg turns) never displace the camera
                // behind Chris's neck mesh.
                basis.camPos[1] += dy;
            } else {
                // In non-roomscale mode, apply the neck translation delta so turning your head
                // produces 0 artificial translation and leaning out still works:
                for (int i = 0; i < 3; ++i)
                    basis.camPos[i] += baseBasis.right[i] * neckDx + baseBasis.up[i] * dy + baseBasis.forward[i] * neckDz;
            }"""

c2_norm = c2.replace("\r\n", "\n")
target2_norm = target2.replace("\r\n", "\n")

if target2_norm not in c2_norm:
    print("ERROR: target2 not found in stereo_test.cpp")
    sys.exit(1)

c2_norm = c2_norm.replace(target2_norm, replacement2.replace("\r\n", "\n"))

with open(path2, "w", encoding="utf-8", newline="\r\n") as f:
    f.write(c2_norm)
print("stereo_test.cpp patched successfully!")
