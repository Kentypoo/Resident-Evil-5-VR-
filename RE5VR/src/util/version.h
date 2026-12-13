#pragma once

// The mod's version, as shown in the menu and compared against the GitHub Releases page.
// Bump this with every release, to match the GitHub release tag (e.g. "0.5.0a-kentypoo", "0.5.1").
#define RE5VR_VERSION "0.5.0a-kentypoo"

#define RE5VR_WIDEN_(s) L##s
#define RE5VR_WIDEN(s) RE5VR_WIDEN_(s)
#define RE5VR_VERSION_W RE5VR_WIDEN(RE5VR_VERSION)
