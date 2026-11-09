import os

def patch_camera_rig():
    path = r"C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\hooks\camera_rig_hook.cpp"
    with open(path, "rb") as f:
        content = f.read().decode("utf-8")

    # 1. Yaw extraction - prevent flipping when looking down
    target_yaw = """        const float flatF = std::sqrt(fx * fx + fz * fz);
        // Pitch in degrees: positive is looking down, negative is looking up (fy is negative when looking down)
        const float pitchDownDeg = std::atan2(-fy, flatF) * 180.0f / kPi;

        // When looking steeply down (at chest, belt, or floor), forward vector crosses vertical
        // and fz flips sign, causing atan2(fx, fz) to jump 180 degrees.
        // Also, looking down at one's body should not twist Chris's torso.
        // Continuous smooth head yaw extraction without artificial deadbands or flips:
        if (flatF >= 0.15f) {
            headRightDeg = std::atan2(fx, fz) * 180.0f / kPi;
        } else {
            const float flatR = std::sqrt(rx * rx + rz * rz);
            if (flatR > 0.1f) {
                headRightDeg = std::atan2(-rz, rx) * 180.0f / kPi;
            } else {
                headRightDeg = s_lastStableHeadDeg;
            }
        }
        s_lastStableHeadDeg = headRightDeg;
        s_haveStableHeadDeg = true;"""

    repl_yaw = """        const float flatF = std::sqrt(fx * fx + fz * fz);
        // Pitch in degrees: positive is looking down, negative is looking up (fy is negative when looking down)
        const float pitchDownDeg = std::atan2(-fy, flatF) * 180.0f / kPi;

        // When looking down (at chest, belt, or floor), forward vector tilts vertical
        // and fz flips sign, which would cause atan2(fx, fz) to jump 180 degrees.
        // Also, looking down at one's own body should never turn or twist Chris's torso.
        // Only update body yaw when head is looking reasonably horizontal.
        // When pitch is down (> 30 deg), freeze body yaw at the last stable heading:
        if (pitchDownDeg <= 30.0f && pitchDownDeg >= -45.0f && flatF >= 0.35f) {
            headRightDeg = std::atan2(fx, fz) * 180.0f / kPi;
            s_lastStableHeadDeg = headRightDeg;
            s_haveStableHeadDeg = true;
        } else if (s_haveStableHeadDeg) {
            headRightDeg = s_lastStableHeadDeg;
        } else {
            headRightDeg = std::atan2(fx, fz) * 180.0f / kPi;
        }"""

    target_yaw_crlf = target_yaw.replace("\r\n", "\n").replace("\n", "\r\n")
    repl_yaw_crlf = repl_yaw.replace("\r\n", "\n").replace("\n", "\r\n")
    if target_yaw_crlf in content:
        content = content.replace(target_yaw_crlf, repl_yaw_crlf, 1)
        print("Patched yaw extraction in camera_rig_hook.cpp")
    else:
        print("FAILED to find target_yaw in camera_rig_hook.cpp")

    # 2. kSkeletonBackOffset 5.08f -> 7.62f (3 inches)
    target_offset = "constexpr float kSkeletonBackOffset = 5.08f; // 2 inches (5.08 cm) backward shift for natural chest position under chin"
    repl_offset = "constexpr float kSkeletonBackOffset = 7.62f; // 3 inches (7.62 cm) backward shift for natural chest position under chin"
    if target_offset in content:
        content = content.replace(target_offset, repl_offset, 1)
        print("Patched kSkeletonBackOffset in camera_rig_hook.cpp")
    else:
        print("FAILED to find target_offset in camera_rig_hook.cpp")

    # 3. Fix world shift on letting off aim
    target_aim = """            // In RE5, Chris is rooted during aiming unless thumbstick locomotion is used.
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
            }"""
    repl_aim = """            s_anchorX += gameMovedX;
            s_anchorZ += gameMovedZ;"""

    target_aim_crlf = target_aim.replace("\r\n", "\n").replace("\n", "\r\n")
    repl_aim_crlf = repl_aim.replace("\r\n", "\n").replace("\n", "\r\n")
    if target_aim_crlf in content:
        content = content.replace(target_aim_crlf, repl_aim_crlf, 1)
        print("Patched aim roomscale anchor in camera_rig_hook.cpp")
    else:
        print("FAILED to find target_aim in camera_rig_hook.cpp")

    with open(path, "wb") as f:
        f.write(content.encode("utf-8"))

def patch_arm_ik():
    path = r"C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\hooks\arm_ik.cpp"
    with open(path, "rb") as f:
        content = f.read().decode("utf-8")

    # 1. Scripted camera guard in RunSolve
    target_solve_scripted = """    if (CameraRigHook_InScriptedCamera()) {
        if (remote)
            g_partnerWhy = "the game has taken the camera";
        return;
    }"""
    repl_solve_scripted = """    if (CameraRigHook_InScriptedCamera() && !body.aiming && !CameraRigHook_IsVrAimHeld()) {
        if (remote)
            g_partnerWhy = "the game has taken the camera";
        return;
    }"""
    target_solve_scripted_crlf = target_solve_scripted.replace("\r\n", "\n").replace("\n", "\r\n")
    repl_solve_scripted_crlf = repl_solve_scripted.replace("\r\n", "\n").replace("\n", "\r\n")
    if target_solve_scripted_crlf in content:
        content = content.replace(target_solve_scripted_crlf, repl_solve_scripted_crlf, 1)
        print("Patched scripted camera guard in RunSolve")
    else:
        print("FAILED to find target_solve_scripted in arm_ik.cpp")

    # 2. Remove s_standingJoints and s_standingRow0 in RunSolve
    target_standing_joints = """    // Lock bone movement when aiming:
    // Caches the entire skeleton joint hierarchy while standing, and restores/freezes
    // all joints when aiming so Capcom's aim animation cannot move, twist, or crouch the bones.
    static unsigned char s_standingJoints[kMaxJoints * kJointStride] = {};
    static int s_standingJointCount = 0;
    static bool s_haveStandingJoints = false;
    static float s_standingRow0[4] = {};
    static bool s_haveStandingRow0 = false;

    float row0[4] = {};
    if (!TryRead(row0, body.character + kOffBodyTransform, sizeof(row0))) {
        if (remote)
            g_partnerWhy = "their body transform could not be read";
        return;
    }

    if (!remote) {
        if (!body.aiming) {
            if (count > 0) {
                const int nCopy = count < kMaxJoints ? count : kMaxJoints;
                std::memcpy(s_standingJoints, body.joints, nCopy * kJointStride);
                s_standingJointCount = nCopy;
                s_haveStandingJoints = true;
                std::memcpy(s_standingRow0, row0, sizeof(row0));
                s_haveStandingRow0 = true;
            }
            ArmIk_UntwistTorso();
        } else if (s_haveStandingJoints) {
            // STOP ALL BONE MOVEMENT WHEN AIMING:
            // Restore standing skeleton pose completely so the body and shoulders never animate or nudge:
            std::memcpy(body.joints, s_standingJoints, s_standingJointCount * kJointStride);
            std::memcpy(row0, s_standingRow0, sizeof(row0));
        }
    }"""

    repl_standing_joints = """    float row0[4] = {};
    if (!TryRead(row0, body.character + kOffBodyTransform, sizeof(row0))) {
        if (remote)
            g_partnerWhy = "their body transform could not be read";
        return;
    }

    if (!remote) {
        ArmIk_UntwistTorso();
    }"""

    target_standing_joints_crlf = target_standing_joints.replace("\r\n", "\n").replace("\n", "\r\n")
    repl_standing_joints_crlf = repl_standing_joints.replace("\r\n", "\n").replace("\n", "\r\n")
    if target_standing_joints_crlf in content:
        content = content.replace(target_standing_joints_crlf, repl_standing_joints_crlf, 1)
        print("Removed s_standingJoints body freezing in arm_ik.cpp")
    else:
        print("FAILED to find target_standing_joints in arm_ik.cpp")

    # 3. Untwist torso during aim
    target_untwist = """void ArmIk_UntwistTorso()
{
    const XrInputSettings settings = XrInput_GetSettings();
    if (!settings.untwistTorso || !g_haveBody || !g_body.joints || !g_body.character 
        || !g_body.left.valid || !g_body.right.valid || g_body.aiming)
        return;"""

    repl_untwist = """void ArmIk_UntwistTorso()
{
    const XrInputSettings settings = XrInput_GetSettings();
    if (!settings.untwistTorso || !g_haveBody || !g_body.joints || !g_body.character 
        || !g_body.left.valid || !g_body.right.valid)
        return;"""

    target_untwist_crlf = target_untwist.replace("\r\n", "\n").replace("\n", "\r\n")
    repl_untwist_crlf = repl_untwist.replace("\r\n", "\n").replace("\n", "\r\n")
    if target_untwist_crlf in content:
        content = content.replace(target_untwist_crlf, repl_untwist_crlf, 1)
        print("Patched ArmIk_UntwistTorso to run during aim")
    else:
        print("FAILED to find target_untwist in arm_ik.cpp")

    # 4. Remove s_standingUntwistRad freeze in ArmIk_UntwistTorso
    target_untwist_rad = """    // Lock untwist angle to standing pose during aiming so upper torso/shoulders never jump or nudge on aim:
    static float s_standingUntwistRad = 0.0f;
    static bool s_haveStandingUntwist = false;
    if (!g_body.aiming) {
        s_standingUntwistRad = angleRad;
        s_haveStandingUntwist = true;
    } else if (s_haveStandingUntwist) {
        angleRad = s_standingUntwistRad;
    }"""
    target_untwist_rad_crlf = target_untwist_rad.replace("\r\n", "\n").replace("\n", "\r\n")
    if target_untwist_rad_crlf in content:
        content = content.replace(target_untwist_rad_crlf, "", 1)
        print("Removed s_standingUntwistRad freeze in arm_ik.cpp")
    else:
        print("FAILED to find target_untwist_rad in arm_ik.cpp")

    # 5. SteadyGunNow scripted guard
    target_steady_guard = """    if ((!settings.armIk && !settings.findGunWriter) || !g_haveBody || !g_body.joints || !g_body.character
        || !g_body.left.valid || !g_body.right.valid || scripted)
        return;"""
    repl_steady_guard = """    const bool isAiming = g_body.aiming || CameraRigHook_IsVrAimHeld();
    if ((!settings.armIk && !settings.findGunWriter) || !g_haveBody || !g_body.joints || !g_body.character
        || !g_body.left.valid || !g_body.right.valid || (scripted && !isAiming))
        return;"""
    target_steady_guard_crlf = target_steady_guard.replace("\r\n", "\n").replace("\n", "\r\n")
    repl_steady_guard_crlf = repl_steady_guard.replace("\r\n", "\n").replace("\n", "\r\n")
    if target_steady_guard_crlf in content:
        content = content.replace(target_steady_guard_crlf, repl_steady_guard_crlf, 1)
        print("Patched scripted camera guard in SteadyGunNow")
    else:
        print("FAILED to find target_steady_guard in arm_ik.cpp")

    # 6. Widen gun hold distance threshold in SteadyGunNow
    target_gun_dist = "if (anchor < 0 || Length3(sk.holdPos[0]) > 15.0f) {"
    repl_gun_dist = "if (anchor < 0 || Length3(sk.holdPos[0]) > 80.0f) {"
    if target_gun_dist in content:
        content = content.replace(target_gun_dist, repl_gun_dist, 1)
        print("Widen gun hold distance threshold in SteadyGunNow")
    else:
        print("FAILED to find target_gun_dist in arm_ik.cpp")

    with open(path, "wb") as f:
        f.write(content.encode("utf-8"))

patch_camera_rig()
patch_arm_ik()
