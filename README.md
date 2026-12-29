# Resident Evil 5 VR (Kentypoo Fork — WIP)

**Work in Progress (WIP)** fork of [**SpreadTheBirb/ResidentEvil5VR**](https://github.com/SpreadTheBirb/ResidentEvil5VR) (`v0.5.0a`) for Resident Evil 5 (`re5dx9.exe`, 32-bit DX9).

[![Support on Ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/kentyo)
*Want to help cover the AI/dev bill? Toss a tip on [Ko-fi](https://ko-fi.com/kentyo)!*

## Install
1. Download **`RE5VR-Mod.zip`** from **[Releases](../../releases)** and extract all 7 files into `...\Steam\steamapps\common\Resident Evil 5\` next to `re5dx9.exe`.
2. Recommended: apply the [4GB Patch](https://ntcore.com/4gb-patch/) to `re5dx9.exe` to prevent 32-bit memory stutters.
3. Launch via Steam using SteamVR or Virtual Desktop (VDXR) in **windowed or fullscreen mode** (fullscreen is automatically converted to borderless windowed for VR resolution compatibility).
4. **VR Menu:** **Insert**, **Ctrl+M**, or **click both sticks (`L3 + R3`)**. *(Uninstall: delete the 7 extracted files.)*

> **Antivirus note:** `d3d9_dgvoodoo.dll` (dgVoodoo2) can trigger false positives in some AV scanners.

## What's Changed (WIP)
- **Weapons & Manual Reloading:** 1:1 weapon grip, bore-aligned lasers, gunstock-tweaked two-hand grips with smooth snap tween & wider pistol grab zone, hip-pouch reloads, pistol slide-lock/release, MP5 charging handle, shell-by-shell shotgun loading + pump, and Picture-in-Picture (PiP) physical sniper scopes with S75 single-round top-loading & bolt action. *(Tuned on M92F, SIG P226, MP5, VZ61, shotguns, S75, Dragunov SVD, and PSG-1; other guns may still need tweaks.)*
- **Melee & Physics:** Freeform VR knife swings, 1st-person gun melee & empty-hand punching, FBT ankle/boot kicks, pushing Havok props & smashing breakables, skull/gem physics fix, grip-after-touch object grabbing/throwing, and disabled Sheva/player prop bumping.
- **Full-Body & Half-Body IK:** Floor-anchored FBT overhaul with One-Euro tracker smoothing & symmetric ankles, natural 6DOF arm/shoulder/elbow/wrist IK (clean 1-DOF elbow hinge, palm-driven chicken-wing lift, zero twist overhead or in front), live 5-finger controller/hand poses (with Steam Frame ProTube cups boost toggle), half-body Capcom walk with locked waist-up & quintic start/stop tweens, 3D stereo IK mirror, and squat/tiptoe leg IK.
- **Play Modes, Controls & Fixes:** `STAGE` roomscale & OVRAS Space Turn support, Quest & Steam Frame controller layouts, world-locked VR menu with ray pointer, **VR 1P / Alpha VR 3P / Flat 2D Theatre** modes, flicker & shadow culling fixes, heat haze removal, GPU occlusion lighting + exposure/contrast sliders, refresh-rate table repair, and reload crash fixes.

## Known Limitations (WIP)
- Chapter 2-3 first-person jeep turret mode is still work-in-progress.
- Tested primarily on **Chris (single-player)** — Sheva (left-handed) and online co-op are untested.
- **VR Third-Person** is early alpha; untested weapons and recent tweaks may still have rough edges.

## Build & Credits
Build `RE5VR/RE5VR.sln` and `RE5VR/addon/RE5VR_DgVoodooAddon.vcxproj` in Visual Studio as **Release | Win32** (`RE5VR_DIAGNOSTICS 0`).
Credits: [**SpreadTheBirb/ResidentEvil5VR**](https://github.com/SpreadTheBirb/ResidentEvil5VR), [**RE5Fix**](https://github.com/Lyall/RE5Fix), MinHook, Dear ImGui, OpenXR SDK, dgVoodoo2.
