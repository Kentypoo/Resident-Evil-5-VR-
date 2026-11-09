import sys

path = r'C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\hooks\arm_ik.cpp'

with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Fix a.onHand check at line 8925
target1 = '        a.onHand = Length3(d) * 100.0f / upm <= 85.0f;'
rep1 = '        a.onHand = Length3(d) * 100.0f / upm <= 25.0f;'
assert target1 in content, "target1 not found"
content = content.replace(target1, rep1, 1)

# 2. Fix UntwistTorso weapon loop
target2 = '''    // Turn held weapons with the untwisted upper body so weapons stay in the hand
    for (int s = 0; s < g_gunSkCount; ++s) {
        const GunSkeleton& sk = g_gunSk[s];
        if (!sk.joints || sk.count <= 0)
            continue;
        const int anchor = sk.anchor >= 0 && sk.anchor < sk.count ? sk.anchor : 0;
        float grip[3];
        if (!JointWorldPos(sk.joints, anchor, grip))
            continue;
        for (int i = 0; i < sk.count; ++i) {
            LeanOneJoint(sk.joints + i * kJointStride, M, pivotPos);
        }
    }'''
assert target2 in content, "target2 not found"
content = content.replace(target2, '', 1)

# 3. Fix gunLock loop in SteadyGunNow
target3 = '''    if (settings.gunLock) {
        DiscoverGunSkeletons(g_body, settings, hp, hr, upm);
        static float s_rel[kMaxGunJoints][9], s_relPos[kMaxGunJoints][3], s_rowLen[kMaxGunJoints][3];
        static float s_mat[kMaxGunJoints][16];
        static bool s_good[kMaxGunJoints];
        const bool twoHandNow = XrInput_GetTwoHand(nullptr);
        for (int s = 0; s < g_gunSkCount; ++s) {
            GunSkeleton& sk = g_gunSk[s];
            const int n = sk.count < kMaxGunJoints ? sk.count : kMaxGunJoints;
            if (n < 2)
                continue;

            // One read of the whole weapon, and how near your hand it is.
            float nearest = 1e9f;
            int nearestIdx = -1;
            for (int i = 0; i < n; ++i) {
                s_good[i] = false;
                float w[16];
                if (!TryRead(w, sk.joints + i * kJointStride + kOffJointWorldMatrix, sizeof(w))
                    || std::fabs(w[15] - 1.0f) > 1e-3f)
                    continue;
                float jrows[9];
                bool jok = true;
                for (int r = 0; r < 3 && jok; ++r) {
                    float v[3] = { w[r * 4], w[r * 4 + 1], w[r * 4 + 2] };
                    s_rowLen[i][r] = Length3(v);
                    jok = s_rowLen[i][r] > 0.01f && Normalise3(v);
                    std::memcpy(jrows + r * 3, v, sizeof(v));
                }
                if (!jok)
                    continue;
                Mul3(jrows, hrT, s_rel[i]);
                const float jd[3] = { w[12] - hp[0], w[13] - hp[1], w[14] - hp[2] };
                for (int r = 0; r < 3; ++r)
                    s_relPos[i][r] = Dot3(hr + r * 3, jd);
                const float away = Length3(jd);
                if (away < nearest) {
                    nearest = away;
                    nearestIdx = i;
                }
                std::memcpy(s_mat[i], w, sizeof(w));
                s_good[i] = true;
            }
            // Something on your back is not something in your hand. This is
            // what caught "the minigun backpack on my back ... being connected
            // to my hand": the search accepts anything within about a metre.
            // Allow up to 85 cm (arm reach), and if the weapon was already held/learned, keep it held!
            if (nearestIdx < 0 || (!sk.hold && !sk.haveLearned && nearest > 85.0f)) {
                sk.hold = false;
                continue;
            }

            if (!sk.hold && sk.haveLearned && !kicking && sk.learnedAnchor >= 0 && sk.learnedAnchor < n) {
                // STRAIGHT INTO THE HAND (2026-09-25, user: "the gun doesn't
                // arrive into the hand fast enough. The drift shouldn't happen at
                // all. When I press aim, the gun should already be in the hand.
                // This is similar to the hopping bug").
                //
                // Same root as the hopping, yes. Every time the gun comes up the
                // grip is worked out again from scratch, which means waiting for
                // the game's draw animation to finish putting it somewhere worth
                // measuring - and that wait IS the drift. Tightening the test for
                // when it has arrived, which is what the last build did, makes
                // the wait more correct and no shorter.
                //
                // But how a weapon sits in a hand is a property of the weapon.
                // It was true the last time it was raised and it is true now.
                // Once it has been learned there is nothing to wait for: put the
                // gun where it belongs on the first frame it is near the hand and
                // let the draw animation play out underneath, held.
                //
                // Measuring still happens, once, the first time each weapon is
                // raised - and that one time still waits for the grip to stop
                // moving, because a number learned wrongly would now be reapplied
                // instantly for ever after.
                sk.anchor = sk.learnedAnchor;
                std::memcpy(sk.holdRot[0], sk.learnedRot, sizeof(sk.learnedRot));
                std::memcpy(sk.holdPos[0], sk.learnedPos, sizeof(sk.learnedPos));
                sk.offSinceAll = 0;
                sk.settleFrames = 0;
                sk.hold = true;
                continue;
            }
            if (!sk.hold) {
                // Never read mid-swing: the game draws the gun from where your
                // hand was, so a reading taken then is the lag, not the grip.
                // And never read a gun that is not in your hand yet
                // (2026-09-23, user: "occasionally while aiming, the gun
                // didn't grab the right hand position, so I was left with a
                // floating gun that trailed me"). Caught halfway out of a
                // holster, the nearest bone can be a hand's breadth away, and
                // holding it there is exactly a gun that floats and follows.
                // A grip is AT the hand: twelve units, about an inch and a
                // half, or it waits.
                if (!handSteady || kicking || (!sk.haveLearned && nearest > 80.0f)) {
                    sk.settleFrames = 0;
                    continue;
                }
                // AND IT HAS TO HAVE STOPPED MOVING (2026-09-25, user: "when I
                // hit the aim button, the gun takes a little bit to drift into
                // my hand - if you catch it mid drift with your support hand,
                // the gun actually stops in place and won't continue to your
                // hand until you let go").
                //
                // That second sentence is the bug, and it is a lovely piece of
                // reporting. The drift is the game drawing the weapon, which is
                // its own animation and none of our business. Bringing the
                // support hand up steadies the gun hand, which satisfies
                // handSteady, and the nearest bone is already inside twelve
                // units even though the gun is still travelling - so the hold
                // engages mid-draw and pins the grip at whatever wrong offset it
                // had at that instant. It then sits there, exactly as told,
                // until letting go drops the hold and the draw finishes.
                //
                // Being near the hand is not the same as being in it. A grip
                // that has arrived stops moving relative to the hand; one still
                // being drawn does not. Six frames within one unit is about
                // sixty milliseconds and it cannot be satisfied by a gun in
                // flight, whatever the other hand is doing.
                {
                    float moved = 0.0f;
                    if (sk.settleFrames > 0) {
                        const float d3[3] = { s_relPos[nearestIdx][0] - sk.settleRel[0],
                            s_relPos[nearestIdx][1] - sk.settleRel[1],
                            s_relPos[nearestIdx][2] - sk.settleRel[2] };
                        moved = Length3(d3);
                    }
                    std::memcpy(sk.settleRel, s_relPos[nearestIdx], sizeof(sk.settleRel));
                    if (sk.settleFrames > 0 && moved < 1.0f)
                        ++sk.settleFrames;
                    else
                        sk.settleFrames = 1;
                    if (sk.settleFrames < 6)
                        continue;
                    sk.settleFrames = 0;
                }
                sk.anchor = nearestIdx;
                std::memcpy(sk.holdRot[0], s_rel[sk.anchor], sizeof(s_rel[0]));
                std::memcpy(sk.holdPos[0], s_relPos[sk.anchor], sizeof(s_relPos[0]));
                // Learned, so the next time this weapon comes up it goes
                // straight there.
                std::memcpy(sk.learnedRot, sk.holdRot[0], sizeof(sk.learnedRot));
                std::memcpy(sk.learnedPos, sk.holdPos[0], sizeof(sk.learnedPos));
                sk.learnedAnchor = sk.anchor;
                sk.haveLearned = true;
                sk.offSinceAll = 0;
                sk.hold = true;
                continue;
            }
            const int anchor = sk.anchor >= 0 && sk.anchor < n && s_good[sk.anchor] ? sk.anchor : -1;
            // A held place that is not in the hand is a floating gun, whatever
            // it was when it was read. Once it is held the gun sits exactly
            // where it is put, so nothing else would ever notice.
            if (anchor < 0 || (!sk.hold && Length3(sk.holdPos[0]) > 80.0f)) {
                sk.hold = false;
                continue;
            }

            // How far the grip is from where it is held.
            float tr = 0.0f;
            for (int r = 0; r < 3; ++r)
                tr += Dot3(sk.holdRot[0] + r * 3, s_rel[anchor] + r * 3);
            float cs = (tr - 1.0f) * 0.5f;
            cs = cs > 1.0f ? 1.0f : (cs < -1.0f ? -1.0f : cs);
            const float offDeg = std::acos(cs) * 57.2957795f;
            float dv[3];
            Sub3(sk.holdPos[0], s_relPos[anchor], dv);
            const float offCm = Length3(dv) * 100.0f / upm;

            // The held place is LEARNED, not snapshotted (2026-09-23, user:
            // "the gun just didn't quite align with my hand so my laser was in
            // the right spot, gun was offset so using the sights of the gun
            // wasn't landing"). One frame's reading is not the grip: the game
            // draws the gun from where your hand was, so any single reading
            // carries whatever lag was in that moment, and holding it forever
            // holds the lag forever. The laser proves the point - it comes
            // from the game's own placement, so it lands where the gun should
            // be and the model does not.
            //
            // So it is averaged, slowly, and only over frames worth learning
            // from: hand still, not firing, not steering with two hands. On
            // those frames there is no lag to learn, so the average walks onto
            // the true grip and stays there, and a reading taken at a bad
            // moment is corrected within a second or so rather than kept.
            // Half a metre from the hand means the game has genuinely taken the
            // gun somewhere else - a holster, a swap - and there is no sense
            // holding a place it no longer has. But not while it is being
            // readied, for the same reason as below: that is a move we know
            // about and do not want to adopt.
            if (offCm > 50.0f && !(g_aimEdgeMs && nowMs - g_aimEdgeMs < 800)) {
                std::memcpy(sk.holdRot[0], s_rel[anchor], sizeof(s_rel[0]));
                std::memcpy(sk.holdPos[0], s_relPos[anchor], sizeof(s_relPos[0]));
                continue; // a draw or a holster: it IS where it is held
            }'''

rep3 = '''    if (settings.gunLock) {
        DiscoverGunSkeletons(g_body, settings, hp, hr, upm);
        static float s_rel[kMaxGunJoints][9], s_relPos[kMaxGunJoints][3], s_rowLen[kMaxGunJoints][3];
        static float s_mat[kMaxGunJoints][16];
        static bool s_good[kMaxGunJoints];
        const bool twoHandNow = XrInput_GetTwoHand(nullptr);

        // Find which weapon skeleton is genuinely closest to the hand (the active weapon).
        // Only ONE weapon can be in the player's hand at a time.
        // Holstered weapons (shoulder holster, hip, back) are far away and MUST NOT be held.
        int bestS = -1;
        float bestDist = 1e9f;
        for (int s = 0; s < g_gunSkCount; ++s) {
            GunSkeleton& sk = g_gunSk[s];
            const int n = sk.count < kMaxGunJoints ? sk.count : kMaxGunJoints;
            if (n < 2)
                continue;
            float skNearest = 1e9f;
            for (int i = 0; i < n; ++i) {
                float w[16];
                if (!TryRead(w, sk.joints + i * kJointStride + kOffJointWorldMatrix, sizeof(w))
                    || std::fabs(w[15] - 1.0f) > 1e-3f)
                    continue;
                const float jd[3] = { w[12] - hp[0], w[13] - hp[1], w[14] - hp[2] };
                const float away = Length3(jd);
                if (away < skNearest)
                    skNearest = away;
            }
            if (skNearest < bestDist) {
                bestDist = skNearest;
                bestS = s;
            }
        }
        // Only weapons within 25 units (cm) can be considered in the hand.
        if (bestDist > 25.0f) {
            bestS = -1;
        }

        for (int s = 0; s < g_gunSkCount; ++s) {
            GunSkeleton& sk = g_gunSk[s];
            const int n = sk.count < kMaxGunJoints ? sk.count : kMaxGunJoints;
            if (n < 2)
                continue;

            // If this is not the single active weapon in the hand, drop the hold immediately
            // so holstered weapons stay resting in their holsters on the body!
            if (s != bestS) {
                sk.hold = false;
                sk.settleFrames = 0;
                continue;
            }

            // One read of the whole weapon, and how near your hand it is.
            float nearest = 1e9f;
            int nearestIdx = -1;
            for (int i = 0; i < n; ++i) {
                s_good[i] = false;
                float w[16];
                if (!TryRead(w, sk.joints + i * kJointStride + kOffJointWorldMatrix, sizeof(w))
                    || std::fabs(w[15] - 1.0f) > 1e-3f)
                    continue;
                float jrows[9];
                bool jok = true;
                for (int r = 0; r < 3 && jok; ++r) {
                    float v[3] = { w[r * 4], w[r * 4 + 1], w[r * 4 + 2] };
                    s_rowLen[i][r] = Length3(v);
                    jok = s_rowLen[i][r] > 0.01f && Normalise3(v);
                    std::memcpy(jrows + r * 3, v, sizeof(v));
                }
                if (!jok)
                    continue;
                Mul3(jrows, hrT, s_rel[i]);
                const float jd[3] = { w[12] - hp[0], w[13] - hp[1], w[14] - hp[2] };
                for (int r = 0; r < 3; ++r)
                    s_relPos[i][r] = Dot3(hr + r * 3, jd);
                const float away = Length3(jd);
                if (away < nearest) {
                    nearest = away;
                    nearestIdx = i;
                }
                std::memcpy(s_mat[i], w, sizeof(w));
                s_good[i] = true;
            }
            if (nearestIdx < 0 || nearest > 25.0f) {
                sk.hold = false;
                continue;
            }

            if (!sk.hold && sk.haveLearned && !kicking && sk.learnedAnchor >= 0 && sk.learnedAnchor < n) {
                sk.anchor = sk.learnedAnchor;
                std::memcpy(sk.holdRot[0], sk.learnedRot, sizeof(sk.learnedRot));
                std::memcpy(sk.holdPos[0], sk.learnedPos, sizeof(sk.learnedPos));
                sk.offSinceAll = 0;
                sk.settleFrames = 0;
                sk.hold = true;
                continue;
            }
            if (!sk.hold) {
                if (!handSteady || kicking || nearest > 15.0f) {
                    sk.settleFrames = 0;
                    continue;
                }
                {
                    float moved = 0.0f;
                    if (sk.settleFrames > 0) {
                        const float d3[3] = { s_relPos[nearestIdx][0] - sk.settleRel[0],
                            s_relPos[nearestIdx][1] - sk.settleRel[1],
                            s_relPos[nearestIdx][2] - sk.settleRel[2] };
                        moved = Length3(d3);
                    }
                    std::memcpy(sk.settleRel, s_relPos[nearestIdx], sizeof(sk.settleRel));
                    if (sk.settleFrames > 0 && moved < 1.0f)
                        ++sk.settleFrames;
                    else
                        sk.settleFrames = 1;
                    if (sk.settleFrames < 6)
                        continue;
                    sk.settleFrames = 0;
                }
                sk.anchor = nearestIdx;
                std::memcpy(sk.holdRot[0], s_rel[sk.anchor], sizeof(s_rel[0]));
                std::memcpy(sk.holdPos[0], s_relPos[sk.anchor], sizeof(s_relPos[0]));
                std::memcpy(sk.learnedRot, sk.holdRot[0], sizeof(sk.learnedRot));
                std::memcpy(sk.learnedPos, sk.holdPos[0], sizeof(sk.learnedPos));
                sk.learnedAnchor = sk.anchor;
                sk.haveLearned = true;
                sk.offSinceAll = 0;
                sk.hold = true;
                continue;
            }
            const int anchor = sk.anchor >= 0 && sk.anchor < n && s_good[sk.anchor] ? sk.anchor : -1;
            if (anchor < 0 || Length3(sk.holdPos[0]) > 25.0f) {
                sk.hold = false;
                continue;
            }

            // How far the grip is from where it is held.
            float tr = 0.0f;
            for (int r = 0; r < 3; ++r)
                tr += Dot3(sk.holdRot[0] + r * 3, s_rel[anchor] + r * 3);
            float cs = (tr - 1.0f) * 0.5f;
            cs = cs > 1.0f ? 1.0f : (cs < -1.0f ? -1.0f : cs);
            const float offDeg = std::acos(cs) * 57.2957795f;
            float dv[3];
            Sub3(sk.holdPos[0], s_relPos[anchor], dv);
            const float offCm = Length3(dv) * 100.0f / upm;

            // Half a metre (or 25 cm) from the hand means the game has genuinely taken the
            // gun somewhere else - a holster, a swap - and there is no sense
            // holding a place it no longer has. Drop the hold so it stays in its holster!
            if (offCm > 25.0f && !(g_aimEdgeMs && nowMs - g_aimEdgeMs < 800)) {
                sk.hold = false;
                continue; // a draw or a holster: it IS where it is held
            }'''

assert target3 in content, "target3 not found"
content = content.replace(target3, rep3, 1)

with open(path, 'w', encoding='utf-8') as f:
    f.write(content)

print("Patch applied successfully!")
