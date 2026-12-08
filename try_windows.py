import window_control as wc

windows = wc._list_windows()
print(len(windows), "open windows:")
for w in windows:
    print(f"  {w['exe'][:22]:22} {w['title'][:60]}")

protected = wc._protected_pids()
print()
while True:
    query = input("app to test (empty to stop): ").strip()
    if not query:
        break
    targets = wc.pick(query, windows, wc._api().GetForegroundWindow(), protected)
    if not targets:
        print("  nothing would be closed (not found, or protected)")
        continue
    for w in targets:
        print("  would close:", w["exe"], "-", w["title"][:60])
    if input("  really close them? (y/n): ").strip().lower() == "y":
        for w in targets:
            wc._api().PostMessageW(w["hwnd"], wc.WM_CLOSE, 0, 0)