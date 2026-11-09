import re

path = r"C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\hooks\camera_rig_hook.cpp"
with open(path, "rb") as f:
    content = f.read().decode("utf-8")

content = content.replace(
    "inline bool CameraRigHook_IsPlayerAiming(const unsigned char* controller) {",
    "inline bool CameraRigHook_IsPlayerAiming(const void* controller_in) {\n    const unsigned char* controller = static_cast<const unsigned char*>(controller_in);"
)

content = content.replace(
    "inline void ApplyStandingRigNeckLock(const unsigned char* controller, float pivotWorld[3], unsigned long long now) {",
    "inline void ApplyStandingRigNeckLock(const void* controller_in, float pivotWorld[3], unsigned long long now) {\n    const unsigned char* controller = static_cast<const unsigned char*>(controller_in);"
)

with open(path, "wb") as f:
    f.write(content.encode("utf-8"))

print("Updated parameter types to const void*")
