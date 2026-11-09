path1 = r"C:\Users\Administrator\.gemini\antigravity\scratch\ResidentEvil5VR\RE5VR\src\hooks\camera_rig_hook.cpp"
with open(path1, "r", encoding="utf-8") as f:
    c1 = f.read()

c1_norm = c1.replace("\r\n", "\n")

# Find the second occurrence of constexpr DWORD kOffCharacterPos = 0x30;
idx1 = c1_norm.find("constexpr DWORD kOffCharacterPos = 0x30;")
if idx1 != -1:
    idx2 = c1_norm.find("constexpr DWORD kOffCharacterPos = 0x30;", idx1 + 1)
    if idx2 != -1:
        # Remove idx2 line
        c1_norm = c1_norm[:idx2] + c1_norm[idx2 + len("constexpr DWORD kOffCharacterPos = 0x30;\n"):]
        with open(path1, "w", encoding="utf-8", newline="\r\n") as f:
            f.write(c1_norm)
        print("Removed second definition of kOffCharacterPos!")
    else:
        print("Only one occurrence found!")
else:
    print("Not found!")
