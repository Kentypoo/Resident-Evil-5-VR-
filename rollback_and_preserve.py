import os

def rollback_and_preserve():
    # 1. Update arm_ik.cpp
    arm_path = r"C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\hooks\arm_ik.cpp"
    with open(arm_path, "r", encoding="utf-8") as f:
        arm_text = f.read()

    # Revert ArmIk_UntwistTorso() to not run during aiming:
    old_untwist = "if (!settings.untwistTorso || !g_haveBody || !g_body.joints || !g_body.character \n        || !g_body.left.valid || !g_body.right.valid)\n        return;"
    old_untwist_crlf = "if (!settings.untwistTorso || !g_haveBody || !g_body.joints || !g_body.character \r\n        || !g_body.left.valid || !g_body.right.valid)\r\n        return;"
    new_untwist = "if (!settings.untwistTorso || !g_haveBody || !g_body.joints || !g_body.character \r\n        || !g_body.left.valid || !g_body.right.valid || g_body.aiming)\r\n        return;"

    if old_untwist_crlf in arm_text:
        arm_text = arm_text.replace(old_untwist_crlf, new_untwist, 1)
        print("Restored g_body.aiming check in ArmIk_UntwistTorso (crlf)")
    elif old_untwist in arm_text:
        arm_text = arm_text.replace(old_untwist, new_untwist, 1)
        print("Restored g_body.aiming check in ArmIk_UntwistTorso (lf)")
    else:
        print("ArmIk_UntwistTorso already has aiming check or pattern not matched")

    # Restore SteadyGunNow scripted guard
    old_steady_guard = "const bool isAiming = g_body.aiming || CameraRigHook_IsVrAimHeld();\n    if ((!settings.armIk && !settings.findGunWriter) || !g_haveBody || !g_body.joints || !g_body.character\n        || !g_body.left.valid || !g_body.right.valid || (scripted && !isAiming))\n        return;"
    old_steady_guard_crlf = "const bool isAiming = g_body.aiming || CameraRigHook_IsVrAimHeld();\r\n    if ((!settings.armIk && !settings.findGunWriter) || !g_haveBody || !g_body.joints || !g_body.character\r\n        || !g_body.left.valid || !g_body.right.valid || (scripted && !isAiming))\r\n        return;"
    new_steady_guard = "if ((!settings.armIk && !settings.findGunWriter) || !g_haveBody || !g_body.joints || !g_body.character\r\n        || !g_body.left.valid || !g_body.right.valid || scripted)\r\n        return;"

    if old_steady_guard_crlf in arm_text:
        arm_text = arm_text.replace(old_steady_guard_crlf, new_steady_guard, 1)
        print("Restored original scripted guard in SteadyGunNow (crlf)")
    elif old_steady_guard in arm_text:
        arm_text = arm_text.replace(old_steady_guard, new_steady_guard, 1)
        print("Restored original scripted guard in SteadyGunNow (lf)")

    # Restore SteadyGunNow thresholds to original values (stops gun flying off or grabbing hip/back object)
    arm_text = arm_text.replace("a.onHand = Length3(d) * 100.0f / upm <= 100.0f;", "a.onHand = Length3(d) * 100.0f / upm <= 25.0f;")
    arm_text = arm_text.replace("if (nearestIdx < 0 || nearest > 100.0f) {", "if (nearestIdx < 0 || nearest > 25.0f) {")
    arm_text = arm_text.replace("if (!handSteady || kicking || nearest > 100.0f) {", "if (!handSteady || kicking || nearest > 12.0f) {")
    arm_text = arm_text.replace("if (anchor < 0 || Length3(sk.holdPos[0]) > 80.0f) {", "if (anchor < 0 || Length3(sk.holdPos[0]) > 15.0f) {")
    arm_text = arm_text.replace("if (offCm > 100.0f && !(g_aimEdgeMs && nowMs - g_aimEdgeMs < 800)) {", "if (offCm > 50.0f && !(g_aimEdgeMs && nowMs - g_aimEdgeMs < 800)) {")

    with open(arm_path, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(arm_text)
    print("arm_ik.cpp updated successfully")

rollback_and_preserve()
