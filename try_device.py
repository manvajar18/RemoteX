import device_index as dev

print("Scanning apps (a few seconds the first time)...")
apps = dev.apps()
print(len(apps), "apps found. First 40:")
print(", ".join(sorted(a["name"] for a in apps)[:40]))

print()
for spoken in ["chrome", "file manager", "notepad", "calculator", "vs code", "powershell"]:
    item = dev.find_app(spoken)
    print(f"  {spoken!r:16} -> {item['name'] if item else 'NOT FOUND'}")

print()
cache = dev.refresh(apps_too=False)
print(cache["files"], "files and", cache["folders"], "folders indexed in", [str(r) for r in dev.FILE_ROOTS])
print("Type a file or folder name to test matching (empty line to stop).")
while True:
    query = input("name: ").strip()
    if not query:
        break
    print("  file  ->", dev.find_path(query, want_dir=False))
    print("  folder->", dev.find_path(query, want_dir=True))