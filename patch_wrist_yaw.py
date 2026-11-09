import os

arm_path = r'C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\hooks\arm_ik.cpp'
with open(arm_path, 'r', encoding='utf-8') as f:
    c = f.read()

# 1. Update initial g_wristOffset and g_armOffset definitions
old_wrist_def = """float g_wristOffset[kArmSlots][9] = {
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
};"""

new_wrist_def = """float g_wristOffset[kArmSlots][9] = {
    { -0.363909f, -0.126818f, 0.922761f, -0.204026f, 0.977482f, 0.053877f, 0.908814f, 0.168661f, 0.381588f },
    { -0.047120f, 0.020287f, 0.998683f, -0.115079f, 0.993026f, -0.025602f, 0.992238f, 0.116133f, 0.044456f },
    { -0.363909f, -0.126818f, 0.922761f, -0.204026f, 0.977482f, 0.053877f, 0.908814f, 0.168661f, 0.381588f },
    { -0.047120f, 0.020287f, 0.998683f, -0.115079f, 0.993026f, -0.025602f, 0.992238f, 0.116133f, 0.044456f }
};
bool g_haveWristOffset[kArmSlots] = { true, true, true, true };
float g_armOffset[kArmSlots][9] = {
    { -0.363909f, -0.126818f, 0.922761f, -0.204026f, 0.977482f, 0.053877f, 0.908814f, 0.168661f, 0.381588f },
    { -0.047120f, 0.020287f, 0.998683f, -0.115079f, 0.993026f, -0.025602f, 0.992238f, 0.116133f, 0.044456f },
    { -0.363909f, -0.126818f, 0.922761f, -0.204026f, 0.977482f, 0.053877f, 0.908814f, 0.168661f, 0.381588f },
    { -0.047120f, 0.020287f, 0.998683f, -0.115079f, 0.993026f, -0.025602f, 0.992238f, 0.116133f, 0.044456f }
};"""

assert old_wrist_def in c, 'old_wrist_def not found'
c = c.replace(old_wrist_def, new_wrist_def, 1)

# 2. Update defWrist in fallback
old_defwrist = """                const float defWrist[2][9] = {
                    { -0.908814f, -0.168661f, -0.381588f, -0.204026f, 0.977482f, 0.053877f, -0.363909f, -0.126818f, 0.922761f },
                    { -0.992238f, -0.116133f, -0.044456f, -0.115079f, 0.993026f, -0.025602f, -0.047120f, 0.020287f, 0.998683f }
                };"""

new_defwrist = """                const float defWrist[2][9] = {
                    { -0.363909f, -0.126818f, 0.922761f, -0.204026f, 0.977482f, 0.053877f, 0.908814f, 0.168661f, 0.381588f },
                    { -0.047120f, 0.020287f, 0.998683f, -0.115079f, 0.993026f, -0.025602f, 0.992238f, 0.116133f, 0.044456f }
                };"""

assert old_defwrist in c, 'old_defwrist not found'
c = c.replace(old_defwrist, new_defwrist, 1)

with open(arm_path, 'w', encoding='utf-8', newline='\r\n') as f:
    f.write(c)

print('arm_ik.cpp successfully updated!')
