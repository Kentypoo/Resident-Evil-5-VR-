import os

def patch_files():
    # 1. Patch camera_rig_hook.cpp
    cam_path = r'C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\hooks\camera_rig_hook.cpp'
    with open(cam_path, 'r', encoding='utf-8') as f:
        cam_text = f.read()

    # Smooth head yaw extraction (no 25-degree gate)
    old_yaw_gate = '''        if (pitchDownDeg > 50.0f || fz < 0.10f || flatF < 0.45f) {
            // In steep down-look, Right vector gives true horizontal yaw without 180 flip
            float downYawDeg = s_lastStableHeadDeg;
            const float flatR = std::sqrt(rx * rx + rz * rz);
            if (flatR > 0.1f) {
                downYawDeg = std::atan2(-rz, rx) * 180.0f / kPi;
            }
            // Freeze body yaw during neck down-look unless user turns body in room (> 25 deg):
            if (s_haveStableHeadDeg && std::fabs(WrapDeg180(downYawDeg - s_lastStableHeadDeg)) < 25.0f) {
                headRightDeg = s_lastStableHeadDeg;
            } else {
                headRightDeg = downYawDeg;
                s_lastStableHeadDeg = headRightDeg;
                s_haveStableHeadDeg = true;
            }
        } else {
            // Normal horizontal head look:
            headRightDeg = std::atan2(fx, fz) * 180.0f / kPi;
            s_lastStableHeadDeg = headRightDeg;
            s_haveStableHeadDeg = true;
        }'''

    new_yaw_gate = '''        // Continuous smooth head yaw extraction without artificial deadbands or flips:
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
        s_haveStableHeadDeg = true;'''

    if old_yaw_gate in cam_text:
        cam_text = cam_text.replace(old_yaw_gate, new_yaw_gate)
        print('Replaced old_yaw_gate in camera_rig_hook.cpp')

    old_turn = '''        const float target = WrapDeg180(s_heading + s_overlay);
        const float delta = WrapDeg180(target - theta);
        if (std::fabs(delta) > 1.0f)
            TurnBodyBy(character, delta);'''

    new_turn = '''        const float target = WrapDeg180(s_heading + s_overlay);
        const float delta = WrapDeg180(target - theta);
        if (std::fabs(delta) > 0.05f)
            TurnBodyBy(character, delta);'''

    if old_turn in cam_text:
        cam_text = cam_text.replace(old_turn, new_turn)
        print('Lowered turn deadband in camera_rig_hook.cpp')

    old_offset = 'constexpr float kSkeletonBackOffset = 0.0f; // Body positioned naturally under player neck'
    new_offset = 'constexpr float kSkeletonBackOffset = 5.08f; // 2 inches (5.08 cm) backward shift for natural chest position under chin'
    if old_offset in cam_text:
        cam_text = cam_text.replace(old_offset, new_offset)
        print('Updated kSkeletonBackOffset in camera_rig_hook.cpp')

    old_rot_swing = '''        // Shift anchor to cancel rotational swing, keeping the player's physical neck as rotation pivot:
        s_anchorX -= rotLeanChangeX;
        s_anchorZ -= rotLeanChangeZ;'''

    new_rot_swing = '''        // Rotational swing anchor shift removed to prevent wobble/jitter during room turns'''
    if old_rot_swing in cam_text:
        cam_text = cam_text.replace(old_rot_swing, new_rot_swing)
        print('Removed rotLeanChange jitter in camera_rig_hook.cpp')

    with open(cam_path, 'w', encoding='utf-8', newline='\r\n') as f:
        f.write(cam_text)
    print('camera_rig_hook.cpp written successfully')

    # 2. Patch arm_ik.cpp
    arm_path = r'C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\hooks\arm_ik.cpp'
    with open(arm_path, 'r', encoding='utf-8') as f:
        arm_text = f.read()

    old_solve_head = '''    if (!remote) {
        ArmIk_UntwistTorso();
    }

    // The character's own axes. Row 0 of the transform at +0x60 is across the
    // body, not along it - the correction the head lock already needed - and it
    // points LEFT, not right (2026-09-17). Nothing before this had a reason to
    // care which way across: the head lock only ever uses the forward axis
    // derived from it, which comes out the same either way. Hands care. Taken
    // as right, the arm search called the left hand the right one and then sent
    // the right controller's target to the character's left, which is one sign
    // showing up as two complaints: the wrong hand moves, and it moves the
    // wrong way.
    float row0[4] = {};
    if (!TryRead(row0, body.character + kOffBodyTransform, sizeof(row0))) {
        if (remote)
            g_partnerWhy = "their body transform could not be read";
        return;
    }'''

    new_solve_head = '''    // Lock bone movement when aiming:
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
    }'''

    assert old_solve_head in arm_text, 'old_solve_head not found'
    arm_text = arm_text.replace(old_solve_head, new_solve_head)
    print('Patched RunSolve head bone lock in arm_ik.cpp')

    old_shoulder_override = '''                // Lock shoulder anchor pose across aim transitions so Chris's crouching aim animation
                // cannot drop the shoulders or shift them horizontally when entering/exiting aim mode:
                static float s_standingShoulderRel[kArmSlots][3] = {};
                static bool s_haveStandingShoulderRel[kArmSlots] = {};

                float charPos[3] = {};
                const bool haveCharPos = body.character && TryRead(charPos, body.character + kOffBodyTransform + 0x30, sizeof(charPos));

                if (!s_haveStandingShoulderRel[slot]) {
                    s_standingShoulderRel[slot][0] = (hand == 1 ? 1.0f : -1.0f) * 20.0f;
                    s_standingShoulderRel[slot][1] = 142.0f;
                    s_standingShoulderRel[slot][2] = 0.0f;
                    s_haveStandingShoulderRel[slot] = true;
                }

                if (!body.aiming && haveCharPos) {
                    const float actualHeight = shoulderPos[1] - charPos[1];
                    if (actualHeight >= 120.0f && actualHeight <= 170.0f) {
                        const float dx = shoulderPos[0] - charPos[0];
                        const float dz = shoulderPos[2] - charPos[2];
                        s_standingShoulderRel[slot][0] = dx * right[0] + dz * right[2];
                        s_standingShoulderRel[slot][1] = actualHeight;
                        s_standingShoulderRel[slot][2] = dx * forward[0] + dz * forward[2];
                    }
                } else if (body.aiming && haveCharPos) {
                    shoulderPos[0] = charPos[0] + right[0] * s_standingShoulderRel[slot][0] + forward[0] * s_standingShoulderRel[slot][2];
                    shoulderPos[1] = charPos[1] + s_standingShoulderRel[slot][1];
                    shoulderPos[2] = charPos[2] + right[2] * s_standingShoulderRel[slot][0] + forward[2] * s_standingShoulderRel[slot][2];
                }'''

    new_shoulder_override = '''                // With skeleton bone movement stopped during aim, shoulderPos is naturally exact'''

    assert old_shoulder_override in arm_text, 'old_shoulder_override not found'
    arm_text = arm_text.replace(old_shoulder_override, new_shoulder_override)
    print('Removed old shoulder override in arm_ik.cpp')

    old_untwist_check = 'if (!settings.untwistTorso || !g_haveBody || !g_body.joints || !g_body.character \r\n        || !g_body.left.valid || !g_body.right.valid)'
    if old_untwist_check not in arm_text:
        old_untwist_check = 'if (!settings.untwistTorso || !g_haveBody || !g_body.joints || !g_body.character \n        || !g_body.left.valid || !g_body.right.valid)'

    new_untwist_check = 'if (!settings.untwistTorso || !g_haveBody || !g_body.joints || !g_body.character \r\n        || !g_body.left.valid || !g_body.right.valid || g_body.aiming)'
    assert old_untwist_check in arm_text, 'old_untwist_check not found'
    arm_text = arm_text.replace(old_untwist_check, new_untwist_check)
    print('Restored g_body.aiming check in UntwistTorso')

    old_on_hand = 'a.onHand = Length3(d) * 100.0f / upm <= 50.0f;'
    new_on_hand = 'a.onHand = Length3(d) * 100.0f / upm <= 100.0f;'
    assert old_on_hand in arm_text, 'old_on_hand not found'
    arm_text = arm_text.replace(old_on_hand, new_on_hand)

    old_near_25 = 'if (nearestIdx < 0 || nearest > 25.0f) {'
    new_near_25 = 'if (nearestIdx < 0 || nearest > 100.0f) {'
    assert old_near_25 in arm_text, 'old_near_25 not found'
    arm_text = arm_text.replace(old_near_25, new_near_25)

    old_near_50 = 'if (!handSteady || kicking || nearest > 50.0f) {'
    new_near_50 = 'if (!handSteady || kicking || nearest > 100.0f) {'
    assert old_near_50 in arm_text, 'old_near_50 not found'
    arm_text = arm_text.replace(old_near_50, new_near_50)

    old_off_50 = 'if (offCm > 50.0f && !(g_aimEdgeMs && nowMs - g_aimEdgeMs < 800)) {'
    new_off_50 = 'if (offCm > 100.0f && !(g_aimEdgeMs && nowMs - g_aimEdgeMs < 800)) {'
    assert old_off_50 in arm_text, 'old_off_50 not found'
    arm_text = arm_text.replace(old_off_50, new_off_50)

    with open(arm_path, 'w', encoding='utf-8', newline='\r\n') as f:
        f.write(arm_text)
    print('arm_ik.cpp patched successfully')

patch_files()
