import os

arm_path = r'C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\hooks\arm_ik.cpp'
with open(arm_path, 'rb') as f:
    arm_content = f.read()

# Replace default g_wristOffset definition at lines 314-328
target_def = b'''// 1:1 Identity ties: wrists and arms follow VR controllers directly without needing calibration.\r\nfloat g_wristOffset[kArmSlots][9] = {\r\n    { 1.0f, 0.0f, 0.0f,  0.0f, 1.0f, 0.0f,  0.0f, 0.0f, 1.0f },\r\n    { 1.0f, 0.0f, 0.0f,  0.0f, 1.0f, 0.0f,  0.0f, 0.0f, 1.0f },\r\n    { 1.0f, 0.0f, 0.0f,  0.0f, 1.0f, 0.0f,  0.0f, 0.0f, 1.0f },\r\n    { 1.0f, 0.0f, 0.0f,  0.0f, 1.0f, 0.0f,  0.0f, 0.0f, 1.0f }\r\n};\r\nbool g_haveWristOffset[kArmSlots] = { true, true, true, true };\r\nfloat g_armOffset[kArmSlots][9] = {\r\n    { 1.0f, 0.0f, 0.0f,  0.0f, 1.0f, 0.0f,  0.0f, 0.0f, 1.0f },\r\n    { 1.0f, 0.0f, 0.0f,  0.0f, 1.0f, 0.0f,  0.0f, 0.0f, 1.0f },\r\n    { 1.0f, 0.0f, 0.0f,  0.0f, 1.0f, 0.0f,  0.0f, 0.0f, 1.0f },\r\n    { 1.0f, 0.0f, 0.0f,  0.0f, 1.0f, 0.0f,  0.0f, 0.0f, 1.0f }\r\n};\r\nbool g_haveArmOffset[kArmSlots] = { true, true, true, true };'''

replacement_def = b'''// Default forward-aligned wrist ties: hands point naturally forward with the controller before calibration,
// eliminating the 90-degree yaw rotation away from the body:
float g_wristOffset[kArmSlots][9] = {
    { -0.908814f, -0.168661f, -0.381588f, -0.204026f, 0.977482f, 0.053877f, -0.363909f, -0.126818f, 0.922761f },
    { -0.992238f, -0.116133f, -0.044456f, -0.115079f, 0.993026f, -0.025602f, -0.047120f, 0.020287f, 0.998683f },
    { -0.908814f, -0.168661f, -0.381588f, -0.204026f, 0.977482f, 0.053877f, -0.363909f, -0.126818f, 0.922761f },
    { -0.992238f, -0.116133f, -0.044456f, -0.115079f, 0.993026f, -0.025602f, -0.047120f, 0.020287f, 0.998683f }
};
bool g_haveWristOffset[kArmSlots] = { true, true, true, true };
float g_armOffset[kArmSlots][9] = {
    { -0.908814f, -0.168661f, -0.381588f, -0.204026f, 0.977482f, 0.053877f, -0.363909f, -0.126818f, 0.922761f },
    { -0.992238f, -0.116133f, -0.044456f, -0.115079f, 0.993026f, -0.025602f, -0.047120f, 0.020287f, 0.998683f },
    { -0.908814f, -0.168661f, -0.381588f, -0.204026f, 0.977482f, 0.053877f, -0.363909f, -0.126818f, 0.922761f },
    { -0.992238f, -0.116133f, -0.044456f, -0.115079f, 0.993026f, -0.025602f, -0.047120f, 0.020287f, 0.998683f }
};
bool g_haveArmOffset[kArmSlots] = { true, true, true, true };
float g_ctrlRef[kArmSlots][9] = {
    { 0.168077f, -0.204026f, -0.964429f, 0.089194f, 0.977482f, -0.191243f, -0.981730f, 0.053877f, -0.182490f },
    { -0.159116f, -0.115079f, -0.980530f, -0.043867f, 0.993026f, -0.109427f, -0.986285f, -0.025602f, 0.163055f },
    { 0.168077f, -0.204026f, -0.964429f, 0.089194f, 0.977482f, -0.191243f, -0.981730f, 0.053877f, -0.182490f },
    { -0.159116f, -0.115079f, -0.980530f, -0.043867f, 0.993026f, -0.109427f, -0.986285f, -0.025602f, 0.163055f }
};
bool g_haveCtrlRef[kArmSlots] = { true, true, true, true };'''.replace(b'\n', b'\r\n')

assert target_def in arm_content, 'target_def not found'
arm_content = arm_content.replace(target_def, replacement_def, 1)

# In fallback when !ArmIk_LoadCalibration(): replace identity with proven default forward values
target_fallback = b'''        if (!ArmIk_LoadCalibration()) {\r\n            for (int h = 0; h < 2; ++h) {\r\n                const int slot = kPlayerSlot + h;\r\n                g_calUnitsPerMetre[slot] = 68.0f;\r\n                g_calHaveHand[slot] = false;\r\n                g_shoulderFromHead[slot][0] = (h == 0 ? -0.19f : 0.19f);\r\n                g_shoulderFromHead[slot][1] = -0.22f;\r\n                g_shoulderFromHead[slot][2] = 0.04f;\r\n                g_haveShoulderFromHead[slot] = true;\r\n                g_tiesCalibrated[slot] = false;\r\n\r\n                for (int r = 0; r < 9; ++r) {\r\n                    g_wristOffset[slot][r] = (r % 4 == 0) ? 1.0f : 0.0f;\r\n                    g_armOffset[slot][r] = (r % 4 == 0) ? 1.0f : 0.0f;\r\n                    g_ctrlRef[slot][r] = (r % 4 == 0) ? 1.0f : 0.0f;\r\n                }\r\n                g_haveWristOffset[slot] = false;\r\n                g_haveArmOffset[slot] = false;\r\n                g_haveCtrlRef[slot] = false;'''

replacement_fallback = b'''        if (!ArmIk_LoadCalibration()) {\r\n            for (int h = 0; h < 2; ++h) {\r\n                const int slot = kPlayerSlot + h;\r\n                g_calUnitsPerMetre[slot] = (h == 0 ? 80.0f : 82.0f);\r\n                g_calHaveHand[slot] = false;\r\n                g_shoulderFromHead[slot][0] = (h == 0 ? -0.2123f : 0.2123f);\r\n                g_shoulderFromHead[slot][1] = -0.2063f;\r\n                g_shoulderFromHead[slot][2] = 0.08f;\r\n                g_haveShoulderFromHead[slot] = true;\r\n                g_tiesCalibrated[slot] = true;\r\n\r\n                const float defWrist[2][9] = {\r\n                    { -0.908814f, -0.168661f, -0.381588f, -0.204026f, 0.977482f, 0.053877f, -0.363909f, -0.126818f, 0.922761f },\r\n                    { -0.992238f, -0.116133f, -0.044456f, -0.115079f, 0.993026f, -0.025602f, -0.047120f, 0.020287f, 0.998683f }\r\n                };\r\n                const float defCtrl[2][9] = {\r\n                    { 0.168077f, -0.204026f, -0.964429f, 0.089194f, 0.977482f, -0.191243f, -0.981730f, 0.053877f, -0.182490f },\r\n                    { -0.159116f, -0.115079f, -0.980530f, -0.043867f, 0.993026f, -0.109427f, -0.986285f, -0.025602f, 0.163055f }\r\n                };\r\n                for (int r = 0; r < 9; ++r) {\r\n                    g_wristOffset[slot][r] = defWrist[h][r];\r\n                    g_armOffset[slot][r] = defWrist[h][r];\r\n                    g_ctrlRef[slot][r] = defCtrl[h][r];\r\n                }\r\n                g_haveWristOffset[slot] = true;\r\n                g_haveArmOffset[slot] = true;\r\n                g_haveCtrlRef[slot] = true;'''

assert target_fallback in arm_content, 'target_fallback not found'
arm_content = arm_content.replace(target_fallback, replacement_fallback, 1)

with open(arm_path, 'wb') as f:
    f.write(arm_content)
print('Successfully patched arm_ik.cpp default calibration')
