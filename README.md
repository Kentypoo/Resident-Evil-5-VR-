# Resident Evil 5 VR (Kentypoo Fork — WIP)

**Work in Progress (WIP)** fork of [**SpreadTheBirb/ResidentEvil5VR**](https://github.com/SpreadTheBirb/ResidentEvil5VR) (`v0.5.0a`) for Resident Evil 5 (`re5dx9.exe`, 32-bit DX9).

[![Support on Ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/kentyo)
*Want to help cover the AI/dev bill? Toss a tip on [Ko-fi](https://ko-fi.com/kentyo)!*

## Install
1. Download **`RE5VR-Kentypoo-Full-VR.zip`** from **[Releases](../../releases)** and extract all 6 files into `...\Steam\steamapps\common\Resident Evil 5\` next to `re5dx9.exe`.
2. Recommended: apply the [4GB Patch](https://ntcore.com/4gb-patch/) to `re5dx9.exe` to prevent 32-bit memory stutters.
3. Launch via Steam using SteamVR or Virtual Desktop (VDXR) in **windowed or fullscreen mode** (fullscreen is automatically converted to borderless windowed for VR resolution compatibility).
4. **VR Menu:** **Insert**, **Ctrl+M**, or **click both sticks (`L3 + R3`)**. *(Uninstall: delete the 6 extracted files.)*

> **Antivirus note:** `d3d9_dgvoodoo.dll` (dgVoodoo2) can trigger false positives in some AV scanners.

## What's Changed (WIP)
- **Weapons & Manual Reloading:** 1:1 weapon grip, bore-aligned lasers, gunstock-tweaked two-hand grips, hip-pouch reloads, pistol slide-lock/release, MP5 charging handle, shell-by-shell shotgun loading + pump, and head-aimed sniper scoping. *(Tuned on M92F, SIG P226, MP5, VZ61, shotguns, and sniper; other guns may still need tweaks.)*
- **Melee & Physics:** Freeform VR knife swings, 1st-person gun melee, pushing Havok props & smashing breakables, off-hand prop grabbing/throwing, and disabled Sheva/player prop bumping.
- **IK, Play Modes & Controls:** 1:1 arm reach & squat knee IK, `STAGE` roomscale & OVRAS Space Turn support, Quest & Steam Frame controller layouts, world-locked VR menu with ray pointer, plus **VR 1P / Alpha VR 3P / Flat 2D Theatre** modes.
- **Visual & Crash Fixes:** Flicker & shadow culling fixes, heat haze removal, GPU occlusion lighting + exposure/contrast sliders, refresh-rate table repair, and reload crash fixes.

## Known Limitations (WIP)
- Tested primarily on **Chris (single-player)** — Sheva (left-handed) and online co-op are untested.
- **VR Third-Person** is early alpha; untested weapons and recent tweaks may have rough edges.

## Build & Credits
Build `RE5VR/RE5VR.sln` and `RE5VR/addon/RE5VR_DgVoodooAddon.vcxproj` in Visual Studio as **Release | Win32** (`RE5VR_DIAGNOSTICS 0`).
Credits: [**SpreadTheBirb/ResidentEvil5VR**](https://github.com/SpreadTheBirb/ResidentEvil5VR), [**RE5Fix**](https://github.com/Lyall/RE5Fix), MinHook, Dear ImGui, OpenXR SDK, dgVoodoo2.
