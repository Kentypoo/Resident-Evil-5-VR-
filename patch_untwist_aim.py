path = r'C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\hooks\arm_ik.cpp'

with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Allow UntwistTorso in RunSolve when aiming
target1 = '''    if (!body.aiming && !remote) {
        ArmIk_UntwistTorso();
    }'''
rep1 = '''    if (!remote) {
        ArmIk_UntwistTorso();
    }'''
assert target1 in content, "target1 not found"
content = content.replace(target1, rep1, 1)

# 2. Remove g_body.aiming guard in ArmIk_UntwistTorso
target2 = '''void ArmIk_UntwistTorso()
{
    const XrInputSettings settings = XrInput_GetSettings();
    if (!settings.untwistTorso || !g_haveBody || !g_body.joints || !g_body.character 
        || !g_body.left.valid || !g_body.right.valid || g_body.aiming)
        return;'''
rep2 = '''void ArmIk_UntwistTorso()
{
    const XrInputSettings settings = XrInput_GetSettings();
    if (!settings.untwistTorso || !g_haveBody || !g_body.joints || !g_body.character 
        || !g_body.left.valid || !g_body.right.valid)
        return;'''
assert target2 in content, "target2 not found"
content = content.replace(target2, rep2, 1)

# 3. Allow larger twist angles up to -0.95f
target3 = '    if (dot > 0.9999f || dot < -0.5f)\n        return;'
rep3 = '    if (dot > 0.9999f || dot < -0.95f)\n        return;'
assert target3 in content, "target3 not found"
content = content.replace(target3, rep3, 1)

with open(path, 'w', encoding='utf-8') as f:
    f.write(content)

print("UntwistTorso aiming patch applied successfully!")
