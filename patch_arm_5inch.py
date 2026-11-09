import sys

path = r'C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\hooks\arm_ik.cpp'
with open(path, 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Dynamic reach allowance in SolveArm
old_solve = '''    // Dynamic reach allowance: allow smooth stretching up to 25% when extending past arm length
    // so reaching out never abruptly halts the virtual hand in mid-air
    if (wanted > baseSpan) {
        const float stretch = std::fmin(wanted / baseSpan, 1.25f);
        l1 *= stretch;
        l2 *= stretch;
    }'''

new_solve = '''    // Dynamic reach allowance: allow smooth stretching up to 30% (+5-6 inches) when extending past arm length
    // so reaching out for 73-inch wingspan extends all the way to the player's physical hand
    if (wanted > baseSpan) {
        const float stretch = std::fmin(wanted / baseSpan, 1.30f);
        l1 *= stretch;
        l2 *= stretch;
    }'''

# 2. Clavicle protraction
old_clav = '''                        float tt = (frac - kClavicleOnset) / (1.0f - kClavicleOnset);
                        tt = tt < 0.0f ? 0.0f : (tt > 1.35f ? 1.35f : tt);
                        clavShare = (std::min)(1.0f, XrInput_GetSettings().armIkShoulder * tt * 1.3f);'''

new_clav = '''                        float tt = (frac - kClavicleOnset) / (1.0f - kClavicleOnset);
                        tt = tt < 0.0f ? 0.0f : (tt > 1.50f ? 1.50f : tt);
                        clavShare = (std::min)(1.0f, XrInput_GetSettings().armIkShoulder * tt * 1.4f);'''

# 3. Bone scaling in RunSolve
old_scale = '''    // Lengthen arm bones by 5 inches (12.7 cm total, ~20.5% per segment) for 73-inch wingspan:
    static unsigned char* s_stretchedJoints = nullptr;
    if (body.joints && s_stretchedJoints != body.joints) {
        s_stretchedJoints = body.joints;
        const float kArmStretchScale = 1.205f; // +5 inches (12.7 cm) total reach
        for (int h = 0; h < 2; ++h) {
            const ArmIkArm& a = (h == 0) ? body.left : body.right;
            if (!a.valid) continue;
            int j = a.wrist;
            for (int guard = 0; guard < 16 && j >= 0 && j < count && j != a.shoulder; ++guard) {
                float off[4];
                if (TryRead(off, body.joints + j * kJointStride + kOffJointBindOffset, sizeof(off))) {
                    for (int k = 0; k < 4; ++k)
                        off[k] *= kArmStretchScale;
                    TryWrite(body.joints + j * kJointStride + kOffJointBindOffset, off, sizeof(off));
                }
                const int p = parents[j];
                if (p >= count || p == j) break;
                j = p;
            }
        }
        Log_Printf("ArmIk: arm bones lengthened by 5 inches (x%.3f) to match 73-inch wingspan", kArmStretchScale);
    }'''

new_scale = '''    // Lengthen arm bones by 5 inches (12.7 cm total, ~20.5% per segment) for 73-inch wingspan:
    if (body.joints) {
        const float kArmStretchScale = 1.205f; // +5 inches (12.7 cm) total reach
        for (int h = 0; h < 2; ++h) {
            const ArmIkArm& a = (h == 0) ? body.left : body.right;
            if (!a.valid) continue;
            if (a.shoulder >= 0 && a.shoulder < count) {
                float sc[3];
                if (TryRead(sc, body.joints + a.shoulder * kJointStride + kOffJointScale, sizeof(sc))) {
                    if (std::fabs(sc[0] - kArmStretchScale) > 0.005f) {
                        const float wantSc[3] = { kArmStretchScale, kArmStretchScale, kArmStretchScale };
                        TryWrite(body.joints + a.shoulder * kJointStride + kOffJointScale, wantSc, sizeof(wantSc));
                    }
                }
            }
            if (a.wrist >= 0 && a.wrist < count) {
                float sc[3];
                const float kHandScale = 1.0f / kArmStretchScale;
                if (TryRead(sc, body.joints + a.wrist * kJointStride + kOffJointScale, sizeof(sc))) {
                    if (std::fabs(sc[0] - kHandScale) > 0.005f) {
                        const float wantSc[3] = { kHandScale, kHandScale, kHandScale };
                        TryWrite(body.joints + a.wrist * kJointStride + kOffJointScale, wantSc, sizeof(wantSc));
                    }
                }
            }
        }
    }'''

# 4. Reach target scaling in RunSolve
old_target = '''                const float rel[3] = { local[0] - g_shoulderFromHead[slot][0],
                    local[1] - g_shoulderFromHead[slot][1], local[2] - g_shoulderFromHead[slot][2] };
                for (int i = 0; i < 3; ++i) {
                    target[i] = shoulderPos[i]
                        + (right[i] * rel[0] + up[i] * rel[1] + forward[i] * rel[2]) * upm
                        + gripBack[i];
                }'''

new_target = '''                const float reachMultiplier = 1.24f; // +5 inches reach for 73-inch wingspan
                const float rel[3] = { local[0] - g_shoulderFromHead[slot][0],
                    local[1] - g_shoulderFromHead[slot][1], local[2] - g_shoulderFromHead[slot][2] };
                for (int i = 0; i < 3; ++i) {
                    target[i] = shoulderPos[i]
                        + (right[i] * rel[0] + up[i] * rel[1] + forward[i] * rel[2]) * (upm * reachMultiplier)
                        + gripBack[i];
                }'''

old_fallback_target = '''            } else {
                for (int i = 0; i < 3; ++i) {
                    target[i] = eye[i]
                        + (right[i] * local[0] + up[i] * local[1] + forward[i] * local[2]) * upm;
                }
            }'''

new_fallback_target = '''            } else {
                const float reachMultiplier = 1.24f;
                for (int i = 0; i < 3; ++i) {
                    target[i] = eye[i]
                        + (right[i] * local[0] + up[i] * local[1] + forward[i] * local[2]) * (upm * reachMultiplier);
                }
            }'''

assert old_solve in text, 'old_solve not found'
assert old_clav in text, 'old_clav not found'
assert old_scale in text, 'old_scale not found'
assert old_target in text, 'old_target not found'
assert old_fallback_target in text, 'old_fallback_target not found'

text = text.replace(old_solve, new_solve)
text = text.replace(old_clav, new_clav)
text = text.replace(old_scale, new_scale)
text = text.replace(old_target, new_target)
text = text.replace(old_fallback_target, new_fallback_target)

with open(path, 'w', encoding='utf-8') as f:
    f.write(text)
print('arm_ik patched successfully')
