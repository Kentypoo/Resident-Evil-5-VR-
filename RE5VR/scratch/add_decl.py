path1 = r"C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\hooks\camera_rig_hook.cpp"
with open(path1, "r", encoding="utf-8") as f:
    c1 = f.read()

c1_norm = c1.replace("\r\n", "\n")

target = "constexpr DWORD kOffControllerCharacter = 0x140;"
replacement = "constexpr DWORD kOffControllerCharacter = 0x140;\nconstexpr DWORD kOffCharacterPos = 0x30;"

# Replace only if not already right below target
if "constexpr DWORD kOffControllerCharacter = 0x140;\nconstexpr DWORD kOffCharacterPos = 0x30;" not in c1_norm:
    c1_norm = c1_norm.replace(target, replacement, 1)
    with open(path1, "w", encoding="utf-8", newline="\r\n") as f:
        f.write(c1_norm)
    print("Added kOffCharacterPos right below kOffControllerCharacter!")
else:
    print("Already there!")
