#pragma once

#include <string>

// Asks GitHub Releases for the mod repository's latest release tag, once, on a background
// thread. Uses GitHub's public REST API without an API key, so no credentials ship in the mod
// and nothing about the player is sent.

enum class UpdateState {
    Off,       // the player turned the check off
    Checking,
    UpToDate,
    Available, // GitHub has a newer release
    Failed,    // no answer, or one we couldn't read
};

struct UpdateStatus {
    UpdateState state = UpdateState::Off;
    std::string latest; // GitHub release version string, when we got one
};

// Starts a check unless one is already running. Safe to call from any thread.
void UpdateCheck_Start();
void UpdateCheck_SetOff();
UpdateStatus UpdateCheck_GetStatus();

// The mod's GitHub Releases page, for an "open in browser" button.
const char* UpdateCheck_ReleasesUrl();
void UpdateCheck_OpenReleasesPage();

// Compares version strings like "0.4.1" and "0.4.0a": numbers part by part,
// then any trailing letters. Negative, zero or positive like strcmp.
int UpdateCheck_CompareVersions(const char* a, const char* b);
