import sys

path = r'C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\hooks\camera_rig_hook.cpp'
with open(path, 'r', encoding='utf-8') as f:
    text = f.read()

# Update GetCharacterForward and ApplyStandingRigNeckLock
old_helper = """inline void GetCharacterForward(const unsigned char* character, float* outFwdX, float* outFwdZ) {
    float row0[4] = {};
    if (character && TryRead(row0, character + kOffBodyTransform[0], sizeof(row0))) {
        const float flat = std::sqrt(row0[0] * row0[0] + row0[2] * row0[2]);
        if (flat > 1e-3f) {
            *outFwdX = row0[0] / flat;
            *outFwdZ = row0[2] / flat;
            return;
        }
    }
    *outFwdX = 0.0f;
    *outFwdZ = 1.0f;
}"""

new_helper = """static float g_playerWorldX = 0.0f;
static float g_playerWorldZ = 0.0f;
static bool g_havePlayerWorld = false;

inline void GetCharacterForward(const unsigned char* character, float* outFwdX, float* outFwdZ) {
    float row0[4] = {};
    if (character && TryRead(row0, character + kOffBodyTransform[0], sizeof(row0))) {
        const float flat = std::sqrt(row0[0] * row0[0] + row0[2] * row0[2]);
        if (flat > 1e-3f) {
            // row0 (+0x60) lies across the body pointing LEFT.
            // Rotating 90 degrees clockwise gives the true forward vector:
            // fwdX = row0[2] / flat, fwdZ = -row0[0] / flat.
            *outFwdX = row0[2] / flat;
            *outFwdZ = -row0[0] / flat;
            return;
        }
    }
    *outFwdX = 0.0f;
    *outFwdZ = 1.0f;
}"""

assert old_helper in text, 'old_helper not found'
text = text.replace(old_helper, new_helper, 1)

old_lock = """    if (isKnockedDown) {
        pivotWorld[1] = charPos[1] + height;
    } else {
        // Horizontally anchored over Chris's neck position (player position):
        // Because Chris's skeleton is shifted backward by 4.5 inches along his facing,
        // placing the VR camera at charPos + fwd * 4.5 inches keeps the camera exactly at the neck/head.
        float fwdX = 0.0f, fwdZ = 1.0f;
        GetCharacterForward(character, &fwdX, &fwdZ);
        constexpr float kSkeletonBackOffset = 11.43f; // 4.5 inches (in cm)

        pivotWorld[0] = charPos[0] + fwdX * kSkeletonBackOffset;
        pivotWorld[1] = charPos[1] + height;
        pivotWorld[2] = charPos[2] + fwdZ * kSkeletonBackOffset;
    }"""

new_lock = """    if (isKnockedDown) {
        pivotWorld[1] = charPos[1] + height;
    } else {
        if (g_havePlayerWorld) {
            // Anchored directly to the player's true physical position in roomspace:
            // 100% rock-solid, zero drift, zero rotation arc, zero lateral jump on aim release/holster.
            pivotWorld[0] = g_playerWorldX;
            pivotWorld[1] = charPos[1] + height;
            pivotWorld[2] = g_playerWorldZ;
        } else {
            float fwdX = 0.0f, fwdZ = 1.0f;
            GetCharacterForward(character, &fwdX, &fwdZ);
            constexpr float kSkeletonBackOffset = 11.43f; // 4.5 inches (in cm)

            pivotWorld[0] = charPos[0] + fwdX * kSkeletonBackOffset;
            pivotWorld[1] = charPos[1] + height;
            pivotWorld[2] = charPos[2] + fwdZ * kSkeletonBackOffset;
        }
    }"""

assert old_lock in text, 'old_lock not found'
text = text.replace(old_lock, new_lock, 1)

# In UpdateRoomscaleCapsule:
old_roomscale_assign = """    // Player's physical feet in room tracking space:
    const float playerX = s_anchorX + lean[0];
    const float playerZ = s_anchorZ + lean[2];

    // Chris's whole skeleton is shifted backward along his facing direction by 4.5 inches (~11.43 cm),
    // placing his neck joint directly beneath the VR camera:
    pos[0] = playerX - fwdX * kSkeletonBackOffset;
    pos[2] = playerZ - fwdZ * kSkeletonBackOffset;"""

new_roomscale_assign = """    // Player's physical feet in room tracking space:
    const float playerX = s_anchorX + lean[0];
    const float playerZ = s_anchorZ + lean[2];

    g_playerWorldX = playerX;
    g_playerWorldZ = playerZ;
    g_havePlayerWorld = true;

    // Chris's whole skeleton is shifted backward along his facing direction by 4.5 inches (~11.43 cm),
    // placing his neck joint directly beneath the VR camera:
    pos[0] = playerX - fwdX * kSkeletonBackOffset;
    pos[2] = playerZ - fwdZ * kSkeletonBackOffset;"""

assert old_roomscale_assign in text, 'old_roomscale_assign not found'
text = text.replace(old_roomscale_assign, new_roomscale_assign, 1)

# Reset on un-anchor
old_unanchor = """    if (!s_anchorSet || character != s_lastChar) {
        s_anchorX = pos[0] + fwdX * kSkeletonBackOffset;
        s_anchorZ = pos[2] + fwdZ * kSkeletonBackOffset;
        s_lastWrittenX = pos[0];
        s_lastWrittenZ = pos[2];
        s_lastChar = character;
        s_anchorSet = true;
        s_prevLeanValid = false;
    }"""

new_unanchor = """    if (!s_anchorSet || character != s_lastChar) {
        s_anchorX = pos[0] + fwdX * kSkeletonBackOffset;
        s_anchorZ = pos[2] + fwdZ * kSkeletonBackOffset;
        s_lastWrittenX = pos[0];
        s_lastWrittenZ = pos[2];
        s_lastChar = character;
        s_anchorSet = true;
        s_prevLeanValid = false;
        g_playerWorldX = s_anchorX;
        g_playerWorldZ = s_anchorZ;
        g_havePlayerWorld = true;
    }"""

assert old_unanchor in text, 'old_unanchor not found'
text = text.replace(old_unanchor, new_unanchor, 1)

with open(path, 'w', encoding='utf-8', newline='\r\n') as f:
    f.write(text)

print('camera_rig_hook.cpp forward correction applied successfully')
