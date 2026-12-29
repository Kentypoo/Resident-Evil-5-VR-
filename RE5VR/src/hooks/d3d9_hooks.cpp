#include "d3d9_hooks.h"
#include "constant_probe.h"
#include "pixel_constant_probe.h"
#include "head_hide_probe.h"
#include "camera_rig_hook.h"
#include "aim_finder.h"
#include "ammo.h"
#include "pose_guard.h"
#include "frame_times.h"
#include "boom_finder.h"
#include "fade_probe.h"
#include "fade_patch.h"
#include "culling_patch.h"
#include "partner_collision_patch.h"
#include "query_probe.h"
#include "skeleton_probe.h"
#include "state_probe.h"
#include "laser_patch.h"
#include "tremor_patch.h"
#include "filter_patch.h"
#include "hud_probe.h"
#include "../render/stereo_test.h"
#include "../render/bone_palette.h"
#include "../render/hud_shaders.h"
#include "../render/render_size.h"
#include "../vr/openxr_bridge.h"
#include "../vr/d3d12_addon_bridge.h"
#include "../ui/input_block.h"
#include "../ui/menu.h"
#include "../util/log.h"

#include <MinHook.h>
#include <windows.h>

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>

// Developer diagnostics: the probes and captures used to find things in the
// game, plus the Phase 0 blinking quad. Off in released builds - players hit
// F-keys by accident, and some of these visibly break the camera or write
// large files into the game folder. Now shared, so the experiment hotkeys in
// the VR bridge and stereo path are gated by the same switch.
#include "../util/build_config.h"

namespace {

// Stable, widely-documented Direct3D9 COM vtable slot indices (unchanged
// since Windows XP/Vista; 0 = QueryInterface). Verified against the
// IDirect3D9 / IDirect3DDevice9 declaration order in d3d9.h.
constexpr size_t kIDirect3D9_CreateDevice = 16;
constexpr size_t kIDirect3DDevice9_CreateTexture = 23;
constexpr size_t kIDirect3DDevice9_EndScene = 42;
constexpr size_t kIDirect3DTexture9_LockRect = 19;
constexpr size_t kIDirect3DTexture9_UnlockRect = 20;

void* VTableEntry(void* pInterface, size_t index)
{
    void** vtable = *reinterpret_cast<void***>(pInterface);
    return vtable[index];
}

bool g_minHookInitialized = false;
bool g_deviceHooksInstalled = false;

void EnsureMinHookInitialized()
{
    if (g_minHookInitialized)
        return;
    MH_STATUS st = MH_Initialize();
    g_minHookInitialized = (st == MH_OK || st == MH_ERROR_ALREADY_INITIALIZED);
    Log_Printf("MH_Initialize -> %d", static_cast<int>(st));
}


// ---- Resolution ------------------------------------------------------------
// Each VR eye used to be half the backbuffer. Forcing a bigger backbuffer here
// (re5vr_res.txt, 2026-09-12 to 2026-09-14) turned out to be the wrong lever:
// RE5 sizes its scene targets from its own render size, not the backbuffer,
// and just copied the old-size image into the corner of the bigger frame. Full
// resolution per eye now asks RE5 itself for the size - render/render_size.cpp.

// Logs what the backbuffer ACTUALLY ended up as, which is the only proof that
// an override stuck: D3D9 is free to hand back something else, and dgVoodoo
// sits in the middle with opinions of its own.
void LogActualBackbuffer(IDirect3DDevice9* pDevice, const char* when)
{
    IDirect3DSurface9* bb = nullptr;
    if (FAILED(pDevice->GetBackBuffer(0, 0, D3DBACKBUFFER_TYPE_MONO, &bb)) || !bb) {
        Log_Printf("LogActualBackbuffer(%s): GetBackBuffer failed", when);
        return;
    }
    D3DSURFACE_DESC d = {};
    const HRESULT hr = bb->GetDesc(&d);
    bb->Release();
    if (FAILED(hr)) {
        Log_Printf("LogActualBackbuffer(%s): GetDesc failed (0x%08lX)", when, hr);
        return;
    }
    Log_Printf("LogActualBackbuffer(%s): backbuffer is %ux%u (format %d, multisample %d) - each VR eye gets %ux%u",
        when, d.Width, d.Height, static_cast<int>(d.Format), static_cast<int>(d.MultiSampleType),
        d.Width / 2, d.Height);
}

// ---- IDirect3D9::CreateDevice -------------------------------------------
//
// Phase 0 only needs to prove this proxy's hooks run inside the game's real
// D3D9 pipeline (log + on-screen debug quad) - it doesn't need an Ex
// device. Upgrading the game's own device to Ex (via CreateDeviceEx, for
// Phase 2's shared-surface textures) turned out to be fragile on this
// driver's windowed<->exclusive-fullscreen transition even after fixing
// every documented Ex restriction (SwapEffect, desktop BackBufferFormat,
// D3DCREATE_PUREDEVICE, pFullscreenDisplayMode) - PresentEx/ResetEx kept
// returning D3DERR_INVALIDCALL. Rather than keep fighting that, Phase 0
// leaves the game's device completely untouched (plain CreateDevice) and
// only hooks EndScene. Shared-surface textures for the VR bridge will come
// from a separate, dedicated hidden Ex device created later (Phase 2),
// decoupled from the game's own device/window lifecycle entirely.

typedef HRESULT(WINAPI* CreateDevice_t)(
    IDirect3D9* This,
    UINT Adapter,
    D3DDEVTYPE DeviceType,
    HWND hFocusWindow,
    DWORD BehaviorFlags,
    D3DPRESENT_PARAMETERS* pPresentationParameters,
    IDirect3DDevice9** ppReturnedDeviceInterface);

CreateDevice_t oCreateDevice = nullptr;

HWND g_lastFocusWindow = nullptr;

void ConvertExclusiveFullscreenToBorderless(HWND hwnd, D3DPRESENT_PARAMETERS* pp)
{
    if (!pp || pp->Windowed)
        return;

    const UINT w = pp->BackBufferWidth;
    const UINT h = pp->BackBufferHeight;
    pp->Windowed = TRUE;
    pp->FullScreen_RefreshRateInHz = 0;

    HWND target = pp->hDeviceWindow ? pp->hDeviceWindow : hwnd;
    if (target && IsWindow(target)) {
        MONITORINFO mi = {};
        mi.cbSize = sizeof(mi);
        HMONITOR mon = MonitorFromWindow(target, MONITOR_DEFAULTTONEAREST);
        if (mon && GetMonitorInfoA(mon, &mi)) {
            LONG style = GetWindowLongA(target, GWL_STYLE);
            const LONG newStyle = (style & ~(WS_CAPTION | WS_THICKFRAME | WS_MINIMIZEBOX | WS_MAXIMIZEBOX | WS_SYSMENU))
                | WS_POPUP | WS_VISIBLE;
            if (newStyle != style)
                SetWindowLongA(target, GWL_STYLE, newStyle);
            const RECT& rc = mi.rcMonitor;
            SetWindowPos(target, HWND_TOP, rc.left, rc.top, rc.right - rc.left, rc.bottom - rc.top,
                SWP_FRAMECHANGED | SWP_NOOWNERZORDER | SWP_SHOWWINDOW);
        }
    }

    static bool s_logged = false;
    if (!s_logged) {
        s_logged = true;
        Log_Printf("Fullscreen: converted exclusive fullscreen to borderless windowed (%ux%u) so VR SBS resolutions never crash Reset", w, h);
    }
}

HRESULT WINAPI hkCreateDevice(
    IDirect3D9* This,
    UINT Adapter,
    D3DDEVTYPE DeviceType,
    HWND hFocusWindow,
    DWORD BehaviorFlags,
    D3DPRESENT_PARAMETERS* pPresentationParameters,
    IDirect3DDevice9** ppReturnedDeviceInterface)
{
    Log_Printf("hkCreateDevice: Adapter=%u DeviceType=%d BehaviorFlags=0x%08lX Windowed=%d %ux%u",
        Adapter, DeviceType, BehaviorFlags,
        pPresentationParameters ? pPresentationParameters->Windowed : -1,
        pPresentationParameters ? pPresentationParameters->BackBufferWidth : 0,
        pPresentationParameters ? pPresentationParameters->BackBufferHeight : 0);

    if (hFocusWindow)
        g_lastFocusWindow = hFocusWindow;
    ConvertExclusiveFullscreenToBorderless(hFocusWindow, pPresentationParameters);

    HRESULT hr = oCreateDevice(This, Adapter, DeviceType, hFocusWindow, BehaviorFlags,
        pPresentationParameters, ppReturnedDeviceInterface);

    if (SUCCEEDED(hr) && ppReturnedDeviceInterface && *ppReturnedDeviceInterface) {
        Log_Printf("hkCreateDevice: real CreateDevice succeeded");
        LogActualBackbuffer(*ppReturnedDeviceInterface, "after CreateDevice");
        Hooks_OnDeviceCreated(*ppReturnedDeviceInterface);
    } else {
        Log_Printf("hkCreateDevice: real CreateDevice failed (hr=0x%08lX)", hr);
    }

    return hr;
}

// ---- IDirect3DDevice9::EndScene: frame counter + Phase 0 debug quad ----

typedef HRESULT(WINAPI* EndScene_t)(IDirect3DDevice9* This);

EndScene_t oEndScene = nullptr;
UINT64 g_frameCounter = 0;

// ---- Inventory button prompt patch (LT -> RG in mes_tex) ----------------
typedef HRESULT(WINAPI* CreateTexture_t)(IDirect3DDevice9* This, UINT Width, UINT Height, UINT Levels,
    DWORD Usage, D3DFORMAT Format, D3DPOOL Pool, IDirect3DTexture9** ppTexture, HANDLE* pSharedHandle);
typedef HRESULT(WINAPI* TexLockRect_t)(IDirect3DTexture9* This, UINT Level, D3DLOCKED_RECT* pLockedRect,
    const RECT* pRect, DWORD Flags);
typedef HRESULT(WINAPI* TexUnlockRect_t)(IDirect3DTexture9* This, UINT Level);

CreateTexture_t oCreateTexture = nullptr;
TexLockRect_t oTexLockRect = nullptr;
TexUnlockRect_t oTexUnlockRect = nullptr;
bool g_texVtableHooked = false;
std::atomic<bool> g_texVtableHookAttempted{ false };
std::atomic<bool> g_mesTexPatched{ false };
SRWLOCK g_mesTexLock = SRWLOCK_INIT;
struct TrackedMesTex {
    IDirect3DTexture9* tex = nullptr;
    void* pBits = nullptr;
    int pitch = 0;
    bool patched = false;
};
TrackedMesTex g_trackedMesTex[8] = {};

TrackedMesTex* FindTrackedMesTex(IDirect3DTexture9* tex)
{
    for (TrackedMesTex& e : g_trackedMesTex) {
        if (e.tex == tex)
            return &e;
    }
    return nullptr;
}

bool PatchMesTexPixelsSafe(void* pBits, int pitch)
{
    __try {
        BYTE* base = static_cast<BYTE*>(pBits);
        // Verify unique mes_tex signature pixels inside the "LT" glyph (1024x256 A8R8G8B8).
        const DWORD p0 = *reinterpret_cast<const DWORD*>(base + 136 * pitch + 17 * 4);
        const DWORD p1 = *reinterpret_cast<const DWORD*>(base + 148 * pitch + 17 * 4);
        const DWORD p2 = *reinterpret_cast<const DWORD*>(base + 135 * pitch + 27 * 4);
        const DWORD p3 = *reinterpret_cast<const DWORD*>(base + 144 * pitch + 27 * 4);
        if (p0 != 0xFF313131u || p1 != 0xFF383838u || p2 != 0xFF2D2D2Du || p3 != 0xFFB2B2B2u)
            return false;

        // Erase original "LT" glyphs inside x=15..29, y=134..148 using column x=13's metallic gradient.
        for (int y = 134; y <= 148; ++y) {
            DWORD* row = reinterpret_cast<DWORD*>(base + y * pitch);
            const DWORD bg = row[13];
            for (int x = 15; x <= 29; ++x)
                row[x] = bg;
        }

        // Draw crisp 7x14 "R" (x=15..21) and "G" (x=23..29) matching Capcom's button font weight.
        static const char* const kGlyphR[14] = {
            "######.",
            "#######",
            "##...##",
            "##...##",
            "##...##",
            "##..###",
            "######.",
            "#####..",
            "##..##.",
            "##...##",
            "##...##",
            "##...##",
            "##...##",
            "##...##"
        };
        static const char* const kGlyphG[14] = {
            ".#####.",
            "#######",
            "##...##",
            "##.....",
            "##.....",
            "##.....",
            "##..###",
            "##..###",
            "##...##",
            "##...##",
            "##...##",
            "##...##",
            "#######",
            ".#####."
        };

        constexpr DWORD kInk = 0xFF2E2E2Eu;
        for (int r = 0; r < 14; ++r) {
            DWORD* row = reinterpret_cast<DWORD*>(base + (135 + r) * pitch);
            for (int c = 0; c < 7; ++c) {
                if (kGlyphR[r][c] == '#')
                    row[15 + c] = kInk;
                if (kGlyphG[r][c] == '#')
                    row[23 + c] = kInk;
            }
        }
        return true;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

void TryPatchMesTexLtToRg(TrackedMesTex& entry)
{
    if (entry.patched || !entry.tex || !entry.pBits || entry.pitch < 1024 * 4)
        return;
    D3DSURFACE_DESC desc = {};
    if (FAILED(entry.tex->GetLevelDesc(0, &desc))
        || desc.Width != 1024 || desc.Height != 256 || desc.Format != D3DFMT_A8R8G8B8) {
        entry.tex = nullptr;
        entry.pBits = nullptr;
        entry.pitch = 0;
        return;
    }
    if (!PatchMesTexPixelsSafe(entry.pBits, entry.pitch))
        return;
    entry.patched = true;
    g_mesTexPatched.store(true, std::memory_order_release);
    Log_Printf("HUD: patched CoreResource mes_tex inventory icon LT -> RG");
}

HRESULT WINAPI hkTexLockRect(IDirect3DTexture9* This, UINT Level, D3DLOCKED_RECT* pLockedRect,
    const RECT* pRect, DWORD Flags)
{
    if (g_mesTexPatched.load(std::memory_order_acquire))
        return oTexLockRect(This, Level, pLockedRect, pRect, Flags);
    const HRESULT hr = oTexLockRect(This, Level, pLockedRect, pRect, Flags);
    if (SUCCEEDED(hr) && Level == 0 && pLockedRect && pLockedRect->pBits && !pRect) {
        AcquireSRWLockExclusive(&g_mesTexLock);
        if (TrackedMesTex* e = FindTrackedMesTex(This)) {
            e->pBits = pLockedRect->pBits;
            e->pitch = pLockedRect->Pitch;
        }
        ReleaseSRWLockExclusive(&g_mesTexLock);
    }
    return hr;
}

HRESULT WINAPI hkTexUnlockRect(IDirect3DTexture9* This, UINT Level)
{
    if (g_mesTexPatched.load(std::memory_order_acquire))
        return oTexUnlockRect(This, Level);
    if (Level == 0) {
        AcquireSRWLockExclusive(&g_mesTexLock);
        if (TrackedMesTex* e = FindTrackedMesTex(This)) {
            if (e->pBits)
                TryPatchMesTexLtToRg(*e);
            e->pBits = nullptr;
            e->pitch = 0;
        }
        ReleaseSRWLockExclusive(&g_mesTexLock);
    }
    return oTexUnlockRect(This, Level);
}

HRESULT WINAPI hkCreateTexture(IDirect3DDevice9* This, UINT Width, UINT Height, UINT Levels,
    DWORD Usage, D3DFORMAT Format, D3DPOOL Pool, IDirect3DTexture9** ppTexture, HANDLE* pSharedHandle)
{
    const HRESULT hr = oCreateTexture(This, Width, Height, Levels, Usage, Format, Pool, ppTexture, pSharedHandle);
    if (g_mesTexPatched.load(std::memory_order_acquire))
        return hr;
    if (SUCCEEDED(hr) && Width == 1024 && Height == 256 && Format == D3DFMT_A8R8G8B8 && ppTexture && *ppTexture) {
        if (!g_texVtableHookAttempted.exchange(true, std::memory_order_acq_rel)) {
            void* pLock = VTableEntry(*ppTexture, kIDirect3DTexture9_LockRect);
            void* pUnlock = VTableEntry(*ppTexture, kIDirect3DTexture9_UnlockRect);
            if (MH_CreateHook(pLock, reinterpret_cast<void*>(&hkTexLockRect), reinterpret_cast<void**>(&oTexLockRect)) == MH_OK
                && MH_CreateHook(pUnlock, reinterpret_cast<void*>(&hkTexUnlockRect), reinterpret_cast<void**>(&oTexUnlockRect)) == MH_OK) {
                MH_EnableHook(pLock);
                MH_EnableHook(pUnlock);
                g_texVtableHooked = true;
            }
        }
        AcquireSRWLockExclusive(&g_mesTexLock);
        TrackedMesTex* slot = FindTrackedMesTex(*ppTexture);
        if (!slot) {
            for (TrackedMesTex& e : g_trackedMesTex) {
                if (!e.tex) {
                    slot = &e;
                    break;
                }
            }
            if (!slot)
                slot = &g_trackedMesTex[0];
        }
        slot->tex = *ppTexture;
        slot->pBits = nullptr;
        slot->pitch = 0;
        slot->patched = false;
        ReleaseSRWLockExclusive(&g_mesTexLock);
    }
    return hr;
}

#if RE5VR_DIAGNOSTICS
struct DebugVertex {
    float x, y, z, rhw;
    DWORD color;
};

void DrawDebugQuad(IDirect3DDevice9* pDevice)
{
    const DWORD color = ((g_frameCounter / 30) % 2) ? 0xFFFF0000 : 0xFF00FF00;
    const float left = 10.0f, top = 10.0f, size = 40.0f;

    DebugVertex verts[4] = {
        { left,        top,        0.0f, 1.0f, color },
        { left + size, top,        0.0f, 1.0f, color },
        { left,        top + size, 0.0f, 1.0f, color },
        { left + size, top + size, 0.0f, 1.0f, color },
    };

    pDevice->SetTexture(0, nullptr);
    pDevice->SetTextureStageState(0, D3DTSS_COLOROP, D3DTOP_SELECTARG1);
    pDevice->SetTextureStageState(0, D3DTSS_COLORARG1, D3DTA_DIFFUSE);
    pDevice->SetTextureStageState(0, D3DTSS_ALPHAOP, D3DTOP_DISABLE);
    pDevice->SetRenderState(D3DRS_ZENABLE, FALSE);
    pDevice->SetRenderState(D3DRS_ALPHABLENDENABLE, FALSE);
    pDevice->SetRenderState(D3DRS_LIGHTING, FALSE);
    pDevice->SetFVF(D3DFVF_XYZRHW | D3DFVF_DIFFUSE);

    // Never let this get caught up in stereo_test's draw duplication/
    // render-target redirection - it must always land on the real,
    // currently-visible backbuffer.
    StereoTest_SetSuppressed(true);
    pDevice->DrawPrimitiveUP(D3DPT_TRIANGLESTRIP, 2, verts, sizeof(DebugVertex));
    StereoTest_SetSuppressed(false);
}
#endif


// ---- IDirect3DDevice9::Reset --------------------------------------------
// The game resets the device whenever display settings change, on some
// alt-tab paths, and when full resolution per eye switches its render size.
constexpr size_t kIDirect3DDevice9_Reset = 16;

typedef HRESULT(WINAPI* Reset_t)(IDirect3DDevice9* This, D3DPRESENT_PARAMETERS* pPresentationParameters);
Reset_t oReset = nullptr;

HRESULT WINAPI hkReset(IDirect3DDevice9* This, D3DPRESENT_PARAMETERS* pPresentationParameters)
{
    Log_Printf("hkReset: game asked for %ux%u (windowed=%d)",
        pPresentationParameters ? pPresentationParameters->BackBufferWidth : 0,
        pPresentationParameters ? pPresentationParameters->BackBufferHeight : 0,
        pPresentationParameters ? pPresentationParameters->Windowed : -1);
    ConvertExclusiveFullscreenToBorderless(g_lastFocusWindow, pPresentationParameters);
    RenderSize_OnBeforeReset(pPresentationParameters);
    Menu_OnBeforeReset(); // the menu's D3DPOOL_DEFAULT textures and buffers must go first
    StereoTest_OnBeforeDeviceReset(); // and so must the theatre's copy of the frame
    D3D12AddonBridge_NotifyReset(true);
    const HRESULT hr = oReset(This, pPresentationParameters);
    D3D12AddonBridge_NotifyReset(false);
    Menu_OnAfterReset();
    if (SUCCEEDED(hr)) {
        LogActualBackbuffer(This, "after Reset");
        StereoTest_OnDeviceReset();
    } else {
        Log_Printf("hkReset: Reset failed (hr=0x%08lX)", hr);
    }
    RenderSize_OnReset(hr);
    return hr;
}

constexpr size_t kIDirect3DDevice9_SetGammaRamp = 21;
constexpr DWORD kRvaSRenderPtr = 0xE345D4;
constexpr DWORD kOffSRenderGamma = 0x6C;

typedef void(WINAPI* SetGammaRamp_t)(IDirect3DDevice9* This, UINT iSwapChain, DWORD Flags, const D3DGAMMARAMP* pRamp);
SetGammaRamp_t oSetGammaRamp = nullptr;
D3DGAMMARAMP g_savedGameRamp = {};
bool g_haveSavedRamp = false;

void MakeIdentityGammaRamp(D3DGAMMARAMP& out)
{
    for (int i = 0; i < 256; ++i) {
        const WORD v = static_cast<WORD>(i * 257);
        out.red[i] = v;
        out.green[i] = v;
        out.blue[i] = v;
    }
}

void WINAPI hkSetGammaRamp(IDirect3DDevice9* This, UINT iSwapChain, DWORD Flags, const D3DGAMMARAMP* pRamp)
{
    if (pRamp) {
        g_savedGameRamp = *pRamp;
        g_haveSavedRamp = true;
        const double y = static_cast<double>(pRamp->red[128]) / 65535.0;
        constexpr double x = 128.0 / 255.0;
        if (y > 0.005 && y < 0.995) {
            float invGamma = static_cast<float>(std::log(y) / std::log(x));
            invGamma = (std::clamp)(invGamma, 0.25f, 4.0f);
            static float s_lastRampInvGamma = -1.0f;
            if (std::fabs(invGamma - s_lastRampInvGamma) > 0.01f) {
                s_lastRampInvGamma = invGamma;
                Log_Printf("hkSetGammaRamp: invGamma=%.3f (mid=%u)", invGamma,
                    static_cast<unsigned>(pRamp->red[128]));
            }
            D3D12AddonBridge_SetGammaExponent(invGamma);
        }
    }
    if (CameraRigHook_IsVrActive()) {
        D3DGAMMARAMP ident = {};
        MakeIdentityGammaRamp(ident);
        oSetGammaRamp(This, iSwapChain, Flags, &ident);
        return;
    }
    oSetGammaRamp(This, iSwapChain, Flags, pRamp);
}

bool ReadBytesSafe(const void* addr, void* out, size_t len)
{
    __try {
        std::memcpy(out, addr, len);
        return true;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}

void SyncVrBrightnessFromSRender(IDirect3DDevice9* pDevice)
{
    static float s_lastInvGamma = -1.0f;
    static int s_lastVrActive = -1;

    const uintptr_t base = reinterpret_cast<uintptr_t>(GetModuleHandleA(nullptr));
    unsigned char* sRender = nullptr;
    float mGamma = 0.0f;
    if (base && ReadBytesSafe(reinterpret_cast<const void*>(base + kRvaSRenderPtr), &sRender, sizeof(sRender))
        && reinterpret_cast<uintptr_t>(sRender) >= 0x10000
        && ReadBytesSafe(sRender + kOffSRenderGamma, &mGamma, sizeof(mGamma))
        && std::isfinite(mGamma) && mGamma >= 0.35f && mGamma <= 3.0f) {
        const float invGamma = (std::clamp)(1.0f / mGamma, 0.25f, 4.0f);
        D3D12AddonBridge_SetGammaExponent(invGamma);
        if (std::fabs(invGamma - s_lastInvGamma) > 0.01f) {
            s_lastInvGamma = invGamma;
            Log_Printf("Brightness: sRender->mGamma=%.3f -> VR invGamma=%.3f", mGamma, invGamma);
        }
    }

    const int vrActive = CameraRigHook_IsVrActive() ? 1 : 0;
    if (vrActive != s_lastVrActive) {
        s_lastVrActive = vrActive;
        if (oSetGammaRamp && pDevice) {
            if (vrActive) {
                D3DGAMMARAMP ident = {};
                MakeIdentityGammaRamp(ident);
                oSetGammaRamp(pDevice, 0, 0, &ident);
                Log_Printf("Brightness: cleared windowed D3D9 gamma ramp for VR (single-pass VR blit)");
            } else if (g_haveSavedRamp) {
                oSetGammaRamp(pDevice, 0, 0, &g_savedGameRamp);
                Log_Printf("Brightness: restored native D3D9 gamma ramp for Flat Vanilla");
            }
        }
    }
}
// ---- IDirect3DDevice9::Present: the one true frame boundary ------------
// EndScene fires several times per rendered frame here (once per pass), so
// it can't mark "a new frame starts now". Present can: stereo_test latches
// the head pose there so every pass of the next frame uses the same one.
constexpr size_t kIDirect3DDevice9_Present = 17;

typedef HRESULT(WINAPI* Present_t)(IDirect3DDevice9* This, const RECT* pSourceRect, const RECT* pDestRect,
    HWND hDestWindowOverride, const RGNDATA* pDirtyRegion);
Present_t oPresent = nullptr;

// ---- Dynamic headset refresh-rate pacing & RE5 sMain delta-time lock ----
typedef void(__fastcall* SMainUpdateTimer_t)(void* sMain, void* edx);
SMainUpdateTimer_t oSMainUpdateTimer = nullptr;
bool g_smainTimerHooked = false;
int g_smainTimerAttempts = 0;

void __fastcall hkSMainUpdateTimer(void* sMain, void* edx)
{
    static bool s_savedOrig = false;
    static float s_origMaxFps = 120.0f;
    static uint8_t s_origFixedTime = 0;
    static float s_loggedPeriodMs = 0.0f;

    unsigned char* base = static_cast<unsigned char*>(sMain);
    const bool vrActive = VRBridge_IsSessionRunning();
    const float periodMs = vrActive ? VRBridge_GetNominalDisplayPeriodMs() : 0.0f;
    const bool lockActive = vrActive && base && periodMs >= 5.0f && periodMs <= 25.0f;

    if (lockActive) {
        if (!s_savedOrig) {
            s_origMaxFps = *reinterpret_cast<const float*>(base + 0x3C);
            s_origFixedTime = *reinterpret_cast<const uint8_t*>(base + 0x40);
            s_savedOrig = true;
        }
        // Cap RE5 slightly above the headset refresh rate so RE5's sleep loop never
        // fights OpenXR xrWaitFrame while preventing 240fps GPU flooding if pacing pauses.
        const float nominalHz = 1000.0f / periodMs;
        const float safeCapHz = (std::min)(144.0f, (std::max)(60.0f, nominalHz * 1.08f));
        *reinterpret_cast<float*>(base + 0x3C) = safeCapHz;
        *reinterpret_cast<uint8_t*>(base + 0x40) = 0;
    } else if (base && s_savedOrig) {
        *reinterpret_cast<float*>(base + 0x3C) = s_origMaxFps;
        *reinterpret_cast<uint8_t*>(base + 0x40) = s_origFixedTime;
        s_savedOrig = false;
    }

    oSMainUpdateTimer(sMain, edx);

    if (lockActive) {
        const float nomFps = *reinterpret_cast<const float*>(base + 0x38);
        const float timeScale = *reinterpret_cast<const float*>(base + 0x74);
        float* pDt = reinterpret_cast<float*>(base + 0x68);
        const float rawDt = *pDt;
        const float idealDt = (nomFps > 1.0f ? nomFps : 60.0f) * (periodMs / 1000.0f) * timeScale;

        if (timeScale > 0.01f && rawDt > 0.0f && idealDt > 0.0f) {
            float snappedDt = rawDt;
            bool snapped = false;
            if (rawDt >= idealDt * 0.80f && rawDt <= idealDt * 1.25f) {
                snappedDt = idealDt;
                snapped = true;
            } else if (rawDt >= idealDt * 1.80f && rawDt <= idealDt * 2.25f) {
                snappedDt = idealDt * 2.0f;
                snapped = true;
            }
            if (snapped) {
                *pDt = snappedDt;
                // Keep sMain's QPC accumulator phase-aligned so sub-ms scheduling
                // jitter does not accumulate into periodic double/half steps.
                *reinterpret_cast<int64_t*>(base + 0x50) = *reinterpret_cast<const int64_t*>(base + 0x48);
            }
        }
        if (std::fabs(periodMs - s_loggedPeriodMs) > 0.25f) {
            s_loggedPeriodMs = periodMs;
            Log_Printf("FramePacer: synced to %.1f Hz (period %.2f ms, base step %.4f)",
                1000.0f / periodMs, periodMs, (nomFps > 1.0f ? nomFps : 60.0f) * (periodMs / 1000.0f));
        }
    }
}

void EnsureTimingHookInstalled()
{
    if (g_smainTimerHooked || g_smainTimerAttempts >= 60)
        return;
    static ULONGLONG s_lastTryMs = 0;
    const ULONGLONG now = GetTickCount64();
    if (s_lastTryMs && now - s_lastTryMs < 500)
        return;
    s_lastTryMs = now;
    ++g_smainTimerAttempts;

    const uintptr_t exeBase = reinterpret_cast<uintptr_t>(GetModuleHandleA(nullptr));
    if (!exeBase)
        return;
    void* target = reinterpret_cast<void*>(exeBase + 0x26E60);
    static const unsigned char kExpected[10] = { 0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF8, 0x83, 0xEC, 0x30, 0x53 };
    unsigned char seen[sizeof(kExpected)] = {};
    if (!ReadBytesSafe(target, seen, sizeof(seen)))
        return;
    if (std::memcmp(seen, kExpected, sizeof(kExpected)) != 0) {
        if (g_smainTimerAttempts == 1 || g_smainTimerAttempts == 60) {
            Log_Printf("FramePacer: exe+26E60 bytes %02X %02X %02X %02X - waiting for unpacker (attempt %d)",
                seen[0], seen[1], seen[2], seen[3], g_smainTimerAttempts);
        }
        return;
    }

    MH_STATUS st = MH_CreateHook(target, reinterpret_cast<void*>(&hkSMainUpdateTimer),
        reinterpret_cast<void**>(&oSMainUpdateTimer));
    if (st == MH_OK || st == MH_ERROR_ALREADY_CREATED)
        st = Hooks_IsBatchHookInstall() ? MH_QueueEnableHook(target) : MH_EnableHook(target);
    if (st == MH_OK) {
        g_smainTimerHooked = true;
        Log_Printf("FramePacer: sMain::updateTimer hook at exe+26E60 enabled (attempt %d)", g_smainTimerAttempts);
    }
}

// ---- sRender::execute (re5dx9.exe+55DC0): mono scissored PiP sniper scope pass ----
typedef void(__stdcall* SRenderExecute_t)(void* sRender);
SRenderExecute_t oSRenderExecute = nullptr;
bool g_srenderExecHooked = false;
int g_srenderExecAttempts = 0;

void __stdcall hkSRenderExecute(void* sRender)
{
    IDirect3DDevice9* pDev = nullptr;
    if (sRender && ReadBytesSafe(static_cast<unsigned char*>(sRender) + 0x34, &pDev, sizeof(pDev))
        && reinterpret_cast<uintptr_t>(pDev) >= 0x10000) {
        if (StereoTest_BeginPipScopePass(pDev)) {
            oSRenderExecute(sRender);
            StereoTest_EndPipScopePass(pDev);
        }
    }
    oSRenderExecute(sRender);
}

void EnsureSRenderExecuteHookInstalled()
{
    if (g_srenderExecHooked || g_srenderExecAttempts >= 60)
        return;
    static ULONGLONG s_lastTryMs = 0;
    const ULONGLONG now = GetTickCount64();
    if (s_lastTryMs && now - s_lastTryMs < 500)
        return;
    s_lastTryMs = now;
    ++g_srenderExecAttempts;

    const uintptr_t exeBase = reinterpret_cast<uintptr_t>(GetModuleHandleA(nullptr));
    if (!exeBase)
        return;
    void* target = reinterpret_cast<void*>(exeBase + 0x55DC0);
    static const unsigned char kExpected[12] = {
        0x55, 0x8B, 0xEC, 0x83, 0xE4, 0xF0, 0xB8, 0x74, 0x11, 0x00, 0x00, 0xE8
    };
    unsigned char seen[sizeof(kExpected)] = {};
    if (!ReadBytesSafe(target, seen, sizeof(seen)))
        return;
    if (std::memcmp(seen, kExpected, sizeof(kExpected)) != 0) {
        if (g_srenderExecAttempts == 1 || g_srenderExecAttempts == 60) {
            Log_Printf("PipScope: exe+55DC0 bytes %02X %02X %02X %02X - waiting for unpacker (attempt %d)",
                seen[0], seen[1], seen[2], seen[3], g_srenderExecAttempts);
        }
        return;
    }

    MH_STATUS st = MH_CreateHook(target, reinterpret_cast<void*>(&hkSRenderExecute),
        reinterpret_cast<void**>(&oSRenderExecute));
    if (st == MH_OK || st == MH_ERROR_ALREADY_CREATED)
        st = Hooks_IsBatchHookInstall() ? MH_QueueEnableHook(target) : MH_EnableHook(target);
    if (st == MH_OK) {
        g_srenderExecHooked = true;
        Log_Printf("PipScope: sRender::execute hook at exe+55DC0 enabled (attempt %d)", g_srenderExecAttempts);
    }
}

// ---- uToneMapFilter callbacks (exe+72600/72650/72660): skip HDR auto-exposure updates during PiP scope pass ----
typedef void(__fastcall* ToneMapCb_t)(void* self, void* edxUnused, void* arg);
ToneMapCb_t oToneMapCb0 = nullptr;
ToneMapCb_t oToneMapCb1 = nullptr;
ToneMapCb_t oToneMapCb2 = nullptr;
bool g_toneMapHooked[3] = { false, false, false };
int g_toneMapAttempts = 0;

void __fastcall hkToneMapCb0(void* self, void* edxUnused, void* arg)
{
    if (StereoTest_IsPipScopePass())
        return;
    if (oToneMapCb0)
        oToneMapCb0(self, edxUnused, arg);
}

void __fastcall hkToneMapCb1(void* self, void* edxUnused, void* arg)
{
    if (StereoTest_IsPipScopePass())
        return;
    if (oToneMapCb1)
        oToneMapCb1(self, edxUnused, arg);
}

void __fastcall hkToneMapCb2(void* self, void* edxUnused, void* arg)
{
    if (StereoTest_IsPipScopePass())
        return;
    if (oToneMapCb2)
        oToneMapCb2(self, edxUnused, arg);
}

void EnsureToneMapPipGuardInstalled()
{
    if ((g_toneMapHooked[0] && g_toneMapHooked[1] && g_toneMapHooked[2]) || g_toneMapAttempts >= 60)
        return;
    static ULONGLONG s_lastTryMs = 0;
    const ULONGLONG now = GetTickCount64();
    if (s_lastTryMs && now - s_lastTryMs < 500)
        return;
    s_lastTryMs = now;
    ++g_toneMapAttempts;

    const uintptr_t exeBase = reinterpret_cast<uintptr_t>(GetModuleHandleA(nullptr));
    if (!exeBase)
        return;

    struct ToneHook {
        uintptr_t rva;
        const unsigned char* expected;
        size_t len;
        void* detour;
        void** orig;
        const char* label;
    };
    static const unsigned char kExp0[12] = { 0xA1, 0xD4, 0x45, 0x23, 0x01, 0x80, 0xB8, 0x78, 0x75, 0x01, 0x00, 0x00 };
    static const unsigned char kExp1[13] = { 0xC7, 0x81, 0xB0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0xC2, 0x04, 0x00 };
    static const unsigned char kExp2[10] = { 0x83, 0xB1, 0xA8, 0x00, 0x00, 0x00, 0x01, 0xC2, 0x04, 0x00 };
    const ToneHook kHooks[3] = {
        { 0x72600u, kExp0, sizeof(kExp0), reinterpret_cast<void*>(&hkToneMapCb0), reinterpret_cast<void**>(&oToneMapCb0), "exe+72600" },
        { 0x72650u, kExp1, sizeof(kExp1), reinterpret_cast<void*>(&hkToneMapCb1), reinterpret_cast<void**>(&oToneMapCb1), "exe+72650" },
        { 0x72660u, kExp2, sizeof(kExp2), reinterpret_cast<void*>(&hkToneMapCb2), reinterpret_cast<void**>(&oToneMapCb2), "exe+72660" }
    };

    for (int i = 0; i < 3; ++i) {
        if (g_toneMapHooked[i])
            continue;
        void* target = reinterpret_cast<void*>(exeBase + kHooks[i].rva);
        unsigned char seen[16] = {};
        if (!ReadBytesSafe(target, seen, kHooks[i].len))
            continue;
        if (std::memcmp(seen, kHooks[i].expected, kHooks[i].len) != 0)
            continue;
        MH_STATUS st = MH_CreateHook(target, kHooks[i].detour, kHooks[i].orig);
        if (st == MH_OK || st == MH_ERROR_ALREADY_CREATED)
            st = Hooks_IsBatchHookInstall() ? MH_QueueEnableHook(target) : MH_EnableHook(target);
        if (st == MH_OK) {
            g_toneMapHooked[i] = true;
            Log_Printf("PipScope: uToneMapFilter guard %s enabled (attempt %d)", kHooks[i].label, g_toneMapAttempts);
        }
    }
}

HRESULT WINAPI hkPresent(IDirect3DDevice9* This, const RECT* pSourceRect, const RECT* pDestRect,
    HWND hDestWindowOverride, const RGNDATA* pDirtyRegion)
{
    EnsureTimingHookInstalled();
    EnsureSRenderExecuteHookInstalled();
    EnsureToneMapPipGuardInstalled();
    SyncVrBrightnessFromSRender(This);

    // How many frames a second this machine is actually drawing (2026-09-24,
    // user: "I bet my game is getting 62fps vs his 120"). Worth settling with a
    // number rather than an inference: two machines sharing arms run the same
    // solve at whatever rate each of them draws, and every per-frame constant
    // in it means something different at 40 than at 120. Present is one real
    // frame, which EndScene is not - the game calls that dozens of times a
    // frame - so this is the only honest count, and it costs one integer.
    {
        static unsigned s_frames = 0;
        static unsigned long long s_sinceMs = 0;
        const unsigned long long nowFps = GetTickCount64();
        ++s_frames;
        if (!s_sinceMs)
            s_sinceMs = nowFps;
        else if (nowFps - s_sinceMs >= 5000) {
            Log_Printf("Frames: %.1f a second over the last %.1f s", s_frames * 1000.0 / (nowFps - s_sinceMs),
                (nowFps - s_sinceMs) / 1000.0);
            s_frames = 0;
            s_sinceMs = nowFps;
        }
    }

    // Render VR-only 3D overlays (e.g. held shotgun shell) before flatscreen theatre capture.
    StereoTest_DrawOverlays(This);

    // The theatre first, then the menu on top of it. A menu or a cutscene has
    // been drawn flat across the whole back buffer; this copies it onto a
    // screen in each eye. The mod's own menu is drawn afterwards so that it
    // stays where it always is rather than being pasted onto the film.
    StereoTest_ComposeTheatre(This);

    // Before the real Present, so the menu is in the frame that reaches the
    // monitor and the headset.
    LARGE_INTEGER pStart;
    QueryPerformanceCounter(&pStart);
    Menu_OnPresent(This);
    {
        LARGE_INTEGER now;
        QueryPerformanceCounter(&now);
        FrameTimes_Note(kPhaseMenu, now.QuadPart - pStart.QuadPart);
    }
    StereoTest_PrePresent();
    const HRESULT hr = oPresent(This, pSourceRect, pDestRect, hDestWindowOverride, pDirtyRegion);
    StereoTest_NotePresented();
    VRBridge_WaitForNextFrameTick();
    LARGE_INTEGER afterPresent;
    QueryPerformanceCounter(&afterPresent);
    StereoTest_OnPresent();
    CameraRigHook_OnPresent();
    RenderSize_OnPresent(This);
    {
        LARGE_INTEGER now;
        QueryPerformanceCounter(&now);
        FrameTimes_Note(kPhasePresent, now.QuadPart - afterPresent.QuadPart);
    }
    FrameTimes_NotePresent();
#if RE5VR_DIAGNOSTICS
    HudProbe_OnPresent(); // K: record the HUD's draw calls
#endif
    return hr;
}

HRESULT WINAPI hkEndScene(IDirect3DDevice9* This)
{
    // The menu's / overlay's / PiP scope's own scene: none of the per-frame work below belongs to it.
    if (Menu_IsDrawing() || StereoTest_IsOverlayDrawing() || StereoTest_IsPipScopePass())
        return oEndScene(This);
    ++g_frameCounter;

    // Where the time goes (2026-09-18). Three likely causes were picked off
    // the source and removed, and none of them was the tester's rhythmic drop
    // from 120 to 96. Running dgVoodoo without this DLL is rock solid, so the
    // cost is here somewhere; this measures each phase instead of guessing at
    // it again. Two QPC reads per phase, no allocation, no I/O, and the numbers
    // are read out in the menu's Status tab.
    LARGE_INTEGER phaseStart;
    QueryPerformanceCounter(&phaseStart);
    const LARGE_INTEGER frameStart = phaseStart;
    const auto phase = [&phaseStart](int which) {
        LARGE_INTEGER now;
        QueryPerformanceCounter(&now);
        FrameTimes_Note(which, now.QuadPart - phaseStart.QuadPart);
        phaseStart = now;
    };

    // Poll the F8 stereo-test toggle first.
    StereoTest_OnEndScene(This);
    phase(kPhaseStereo);
    CameraRigHook_OnEndScene();
    phase(kPhaseCamera);
    AimFinder_OnEndScene(); // reports if a watch window has finished
    Ammo_OnEndScene();      // reads back what the magazine hook has found
    BonePalette_OnEndScene(); // ties the shader's bone table to the skeleton
    PoseGuard_Tick();       // re-arms the arm-pose watch on any new threads
    phase(kPhaseGuard);
#if RE5VR_DIAGNOSTICS
    BoomFinder_OnEndScene();   // F5: hardware-watchpoint finder
    StateProbe_OnEndScene();   // "=": game-state capture
    SkeletonProbe_OnEndScene();
#endif
#if RE5VR_DIAGNOSTICS
    // All three only REPORT - they do no work the game depends on - and each
    // ends in a rate-limited Log_Printf, which is a mutex and an fflush on the
    // render thread. At three, five and ten seconds their cadences overlap into
    // something close to once a second, and the frame timer caught them: every
    // other phase stayed under 0.3 ms while this one reached 2 ms, which is
    // precisely the 120 to 96 a tester measured (2026-09-18). Found by measuring
    // after three wrong guesses at it.
    FadePatch_OnEndScene();
    CullingPatch_OnEndScene();
    QueryProbe_OnEndScene();
#endif
    phase(kPhasePatches);

    // At this point the game's own rendering for this frame is completely
    // finished (backbuffer holds the final, fully composited/tonemapped
    // image - side-by-side if stereo_test is on) - the right moment to
    // grab it and submit to the headset, before anything else (like the
    // debug quad below) draws on top of it.
    VRBridge_OnEndScene(This);
    phase(kPhaseSubmit);

#if RE5VR_DIAGNOSTICS
    DrawDebugQuad(This);
    ConstantProbe_OnEndScene();      // F6/F9/F10 (F10 visibly shears the camera)
    PixelConstantProbe_OnEndScene(); // Page Up/Down, Delete
    HeadHideProbe_OnEndScene();      // F1-F3, F11, F12 (F12 is Steam's screenshot key)
#endif

#if RE5VR_DIAGNOSTICS
    // Also a disk write on a render thread, for the same reason as the pacing
    // line above: a heartbeat is worth having while debugging and worth nothing
    // to a player.
    if (g_frameCounter % 300 == 0)
        Log_Printf("hkEndScene: frame %llu", g_frameCounter);
#endif

    FrameTimes_EndFrame(frameStart.QuadPart);
    return oEndScene(This);
}

} // namespace

static bool g_batchHookInstall = false;

bool Hooks_IsBatchHookInstall()
{
    return g_batchHookInstall;
}

void Hooks_OnD3D9ExCreated(IDirect3D9Ex* pD3D9Ex)
{
    EnsureMinHookInitialized();
    if (!g_minHookInitialized)
        return;

    void* pTarget = VTableEntry(pD3D9Ex, kIDirect3D9_CreateDevice);

    MH_STATUS st = MH_CreateHook(pTarget, reinterpret_cast<void*>(&hkCreateDevice),
        reinterpret_cast<void**>(&oCreateDevice));
    if (st != MH_OK && st != MH_ERROR_ALREADY_CREATED) {
        Log_Printf("Hooks_OnD3D9ExCreated: MH_CreateHook(CreateDevice) failed -> %d", static_cast<int>(st));
        return;
    }

    st = MH_EnableHook(pTarget);
    Log_Printf("Hooks_OnD3D9ExCreated: CreateDevice hook enabled -> %d", static_cast<int>(st));
}

void Hooks_OnDeviceCreated(IDirect3DDevice9* pDevice)
{
    if (g_deviceHooksInstalled)
        return;
    g_deviceHooksInstalled = true;

    EnsureMinHookInitialized();
    if (!g_minHookInitialized)
        return;

    const unsigned long long t0 = GetTickCount64();
    g_batchHookInstall = true;

    void* pTarget = VTableEntry(pDevice, kIDirect3DDevice9_EndScene);
    MH_STATUS st = MH_CreateHook(pTarget, reinterpret_cast<void*>(&hkEndScene),
        reinterpret_cast<void**>(&oEndScene));
    if (st != MH_OK && st != MH_ERROR_ALREADY_CREATED) {
        g_batchHookInstall = false;
        Log_Printf("Hooks_OnDeviceCreated: MH_CreateHook(EndScene) failed -> %d", static_cast<int>(st));
        return;
    }

    st = MH_QueueEnableHook(pTarget);
    Log_Printf("Hooks_OnDeviceCreated: EndScene hook queued -> %d", static_cast<int>(st));

    void* pPresent = VTableEntry(pDevice, kIDirect3DDevice9_Present);
    st = MH_CreateHook(pPresent, reinterpret_cast<void*>(&hkPresent), reinterpret_cast<void**>(&oPresent));
    if (st == MH_OK || st == MH_ERROR_ALREADY_CREATED)
        st = MH_QueueEnableHook(pPresent);
    Log_Printf("Hooks_OnDeviceCreated: Present hook queued -> %d", static_cast<int>(st));

    // Reset: the menu has to release its D3DPOOL_DEFAULT resources around it.
    void* pReset = VTableEntry(pDevice, kIDirect3DDevice9_Reset);
    st = MH_CreateHook(pReset, reinterpret_cast<void*>(&hkReset), reinterpret_cast<void**>(&oReset));
    if (st == MH_OK || st == MH_ERROR_ALREADY_CREATED)
        st = MH_QueueEnableHook(pReset);
    Log_Printf("Hooks_OnDeviceCreated: Reset hook queued -> %d", static_cast<int>(st));

    void* pSetGammaRamp = VTableEntry(pDevice, kIDirect3DDevice9_SetGammaRamp);
    st = MH_CreateHook(pSetGammaRamp, reinterpret_cast<void*>(&hkSetGammaRamp), reinterpret_cast<void**>(&oSetGammaRamp));
    if (st == MH_OK || st == MH_ERROR_ALREADY_CREATED)
        st = MH_QueueEnableHook(pSetGammaRamp);
    Log_Printf("Hooks_OnDeviceCreated: SetGammaRamp hook queued -> %d", static_cast<int>(st));

    void* pCreateTexture = VTableEntry(pDevice, kIDirect3DDevice9_CreateTexture);
    st = MH_CreateHook(pCreateTexture, reinterpret_cast<void*>(&hkCreateTexture), reinterpret_cast<void**>(&oCreateTexture));
    if (st == MH_OK || st == MH_ERROR_ALREADY_CREATED)
        st = MH_QueueEnableHook(pCreateTexture);
    Log_Printf("Hooks_OnDeviceCreated: CreateTexture hook queued -> %d", static_cast<int>(st));

    ConstantProbe_Install(pDevice);
#if RE5VR_DIAGNOSTICS
    PixelConstantProbe_Install(pDevice);
#endif
    QueryProbe_Install(pDevice);
    // Before the game loads its shaders, so every one of them is hashed at creation.
    HudShaders_Install(pDevice);
    StereoTest_Install(pDevice);
    RenderSize_Install();
    VRBridge_Install();
    CameraRigHook_Install();
    EnsureTimingHookInstalled();
    EnsureSRenderExecuteHookInstalled();
    FadePatch_Install();
    CullingPatch_Install();
    PartnerCollisionPatch_Install();
    LaserPatch_Install();
    TremorPatch_Install();
    Ammo_Install();
    FilterPatch_Install();
#if RE5VR_DIAGNOSTICS
    HudProbe_Install();
#endif
    // Last: loading re5vr.ini applies settings through everything above.
    InputBlock_Install();

    g_batchHookInstall = false;
    const MH_STATUS applySt = MH_ApplyQueued();
    Log_Printf("Hooks_OnDeviceCreated: MH_ApplyQueued -> %d in %llu ms",
        static_cast<int>(applySt), GetTickCount64() - t0);

    Menu_Install(pDevice);
}
