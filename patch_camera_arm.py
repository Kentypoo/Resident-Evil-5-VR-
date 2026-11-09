import os

path = r'C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\hooks\camera_rig_hook.cpp'
with open(path, 'rb') as f:
    content = f.read()

# 1. kSkeletonBackOffset in UpdateRoomscaleCapsule: 15.24f (6 inches = 9 inches - 3 inches)
target1 = b'constexpr float kSkeletonBackOffset = 22.86f; // 9 inches (in cm)'
replacement1 = b'constexpr float kSkeletonBackOffset = 15.24f; // 6 inches (in cm, 3 inches forward from 9 inches)'
assert target1 in content, 'target1 not found'
content = content.replace(target1, replacement1, 1)

# 2. kSkeletonBackOffset in OnRigsReady: 15.24f
target2 = b'constexpr float kSkeletonBackOffset = 22.86f; // 9 inches in cm'
replacement2 = b'constexpr float kSkeletonBackOffset = 15.24f; // 6 inches in cm'
assert target2 in content, 'target2 not found'
content = content.replace(target2, replacement2, 1)

# 3. ComputeBodyEye: anchor camera directly to g_playerWorldX/Z when roomStep is active to eliminate camera arm swing
target3 = b'''    const float flat = std::sqrt(forward[0] * forward[0] + forward[2] * forward[2]);\r\n    static float s_lastAheadX = 0.0f, s_lastAheadZ = 1.0f;\r\n    if (flat > 0.15f) {\r\n        s_lastAheadX = forward[0] / flat;\r\n        s_lastAheadZ = forward[2] / flat;\r\n    }\r\n    const float aheadX = s_lastAheadX;\r\n    const float aheadZ = s_lastAheadZ;\r\n    // The same running lead the rig applies, so the two placements agree.\r\n    const float aheadDist = (g_vrActive.load(std::memory_order_relaxed) && g_vrEyeOnNeck.load(std::memory_order_relaxed)) ? 0.0f : kEyeAheadOfPivot;\r\n    outEye[0] = pivot[0] + aheadX * aheadDist + g_leadX.load(std::memory_order_relaxed);\r\n    outEye[1] = pivot[1] + eyeAbove;\r\n    outEye[2] = pivot[2] + aheadZ * aheadDist + g_leadZ.load(std::memory_order_relaxed);\r\n    return true;'''

replacement3 = b'''    if (g_havePlayerWorld && XrInput_GetSettings().roomStep) {\r\n        outEye[0] = g_playerWorldX;\r\n        outEye[2] = g_playerWorldZ;\r\n    } else {\r\n        const float flat = std::sqrt(forward[0] * forward[0] + forward[2] * forward[2]);\r\n        static float s_lastAheadX = 0.0f, s_lastAheadZ = 1.0f;\r\n        if (flat > 0.15f) {\r\n            s_lastAheadX = forward[0] / flat;\r\n            s_lastAheadZ = forward[2] / flat;\r\n        }\r\n        const float aheadX = s_lastAheadX;\r\n        const float aheadZ = s_lastAheadZ;\r\n        const float aheadDist = (g_vrActive.load(std::memory_order_relaxed) && g_vrEyeOnNeck.load(std::memory_order_relaxed)) ? 0.0f : kEyeAheadOfPivot;\r\n        outEye[0] = pivot[0] + aheadX * aheadDist + g_leadX.load(std::memory_order_relaxed);\r\n        outEye[2] = pivot[2] + aheadZ * aheadDist + g_leadZ.load(std::memory_order_relaxed);\r\n    }\r\n    outEye[1] = pivot[1] + eyeAbove;\r\n    return true;'''

assert target3 in content, 'target3 not found'
content = content.replace(target3, replacement3, 1)

# 4. BuildHeadLockedView: anchor newEye to g_playerWorldX/Z
target4 = b'''    const float aheadDist = (g_vrActive.load(std::memory_order_relaxed) && g_vrEyeOnNeck.load(std::memory_order_relaxed)) ? 0.0f : kEyeAheadOfPivot;\r\n    float newEye[3] = {\r\n        pivot[0] + aheadX * aheadDist,\r\n        pivot[1] + eyeAbove,\r\n        pivot[2] + aheadZ * aheadDist,\r\n    };'''

replacement4 = b'''    const float aheadDist = (g_vrActive.load(std::memory_order_relaxed) && g_vrEyeOnNeck.load(std::memory_order_relaxed)) ? 0.0f : kEyeAheadOfPivot;\r\n    float newEye[3] = {\r\n        (g_havePlayerWorld && XrInput_GetSettings().roomStep) ? g_playerWorldX : (pivot[0] + aheadX * aheadDist),\r\n        pivot[1] + eyeAbove,\r\n        (g_havePlayerWorld && XrInput_GetSettings().roomStep) ? g_playerWorldZ : (pivot[2] + aheadZ * aheadDist),\r\n    };'''

assert target4 in content, 'target4 not found'
content = content.replace(target4, replacement4, 1)

# 5. PinCameraToBody: anchor head to g_playerWorldX/Z
target5 = b'''    head[0] += g_leadX.load(std::memory_order_relaxed);\r\n    head[1] += eyeAbove;\r\n    head[2] += g_leadZ.load(std::memory_order_relaxed);'''

replacement5 = b'''    if (g_havePlayerWorld && XrInput_GetSettings().roomStep) {\r\n        head[0] = g_playerWorldX;\r\n        head[2] = g_playerWorldZ;\r\n    } else {\r\n        head[0] += g_leadX.load(std::memory_order_relaxed);\r\n        head[2] += g_leadZ.load(std::memory_order_relaxed);\r\n    }\r\n    head[1] += eyeAbove;'''

assert target5 in content, 'target5 not found'
content = content.replace(target5, replacement5, 1)

with open(path, 'wb') as f:
    f.write(content)
print('Successfully patched camera arm swing and offset in camera_rig_hook.cpp')
