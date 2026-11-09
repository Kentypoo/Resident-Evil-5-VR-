import os

def normalize_crlf(path):
    with open(path, "rb") as f:
        data = f.read()
    # Normalize all line breaks to \n first, then convert to \r\n
    data = data.replace(b"\r\r\n", b"\n").replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    data = data.replace(b"\n", b"\r\n")
    with open(path, "wb") as f:
        f.write(data)

def fix_camera_rig():
    path = r"C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\hooks\camera_rig_hook.cpp"
    normalize_crlf(path)
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()

    # In target1, remove CameraRigHook_GameIsDrivingCamera from the anonymous namespace
    bad_fn = """bool CameraRigHook_GameIsDrivingCamera() {
    return GameIsDrivingTheCamera();
}"""
    if bad_fn in text:
        text = text.replace(bad_fn, "")
        print("Removed bad_fn from anonymous namespace in camera_rig_hook.cpp")

    # Add CameraRigHook_GameIsDrivingCamera right after CameraRigHook_InScriptedCamera
    target_scripted = """bool CameraRigHook_InScriptedCamera()
{
    if (!g_enabled)
        return false;
    const unsigned long long last = g_lastPlayerHeadMs;
    return last != 0 && GetTickCount64() - last >= kScriptedQuietMs;
}"""

    repl_scripted = """bool CameraRigHook_InScriptedCamera()
{
    if (!g_enabled)
        return false;
    const unsigned long long last = g_lastPlayerHeadMs;
    return last != 0 && GetTickCount64() - last >= kScriptedQuietMs;
}

bool CameraRigHook_GameIsDrivingCamera()
{
    return GameIsDrivingTheCamera();
}"""

    text_nl = text.replace("\r\n", "\n")
    target_nl = target_scripted.replace("\r\n", "\n")
    repl_nl = repl_scripted.replace("\r\n", "\n")
    if target_nl in text_nl:
        text_nl = text_nl.replace(target_nl, repl_nl, 1)
        print("Added CameraRigHook_GameIsDrivingCamera with external linkage!")

    final_text = text_nl.replace("\n", "\r\n")
    with open(path, "wb") as f:
        f.write(final_text.encode("utf-8"))

def main():
    normalize_crlf(r"C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\hooks\arm_ik.cpp")
    normalize_crlf(r"C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\render\stereo_test.cpp")
    fix_camera_rig()
    print("Done cleaning and fixing camera_rig_hook.cpp!")

if __name__ == "__main__":
    main()
