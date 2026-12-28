"""Installs app-v6.apk to app-v11.apk in turn and reads the screen of each."""
import base64, re, subprocess, sys, time
import xml.etree.ElementTree as ET
APP, WORDS, API = "app.helloworld", "Hello World :)", sys.argv[1]
def adb(*w, check=True):
    d = subprocess.run(["adb", *w], capture_output=True, timeout=180)
    if check and d.returncode: raise SystemExit(f"{w}: {(d.stderr or d.stdout).decode()[:600]}")
    return d.stdout
def sh(*w, **k): return adb("shell", *w, **k).decode(errors="replace")
def look():
    sh("am", "force-stop", APP); sh("am", "start", "-W", "-n", f"{APP}/.MainActivity")
    for _ in range(25):
        time.sleep(2); sh("uiautomator", "dump", "/sdcard/s.xml", check=False)
        try: nodes = [n for n in ET.fromstring(adb("exec-out", "cat", "/sdcard/s.xml", check=False)).iter("node") if n.get("package") == APP]
        except ET.ParseError: continue
        if nodes: return nodes
    raise SystemExit("The app never showed")
failed = 0
def test(n, how):
    global failed
    nodes = look(); said = [n_.get("text") or n_.get("content-desc") for n_ in nodes if n_.get("text") or n_.get("content-desc")]
    code = int(re.search(r"versionCode=(\d+)", sh("dumpsys", "package", APP))[1])
    press = [x for x in nodes if x.get("clickable") == "true"]
    tops = [re.findall(r"\d+", x.get("bounds"))[1] for x in nodes if x.get("text")]
    ok = code == n and said == [WORDS] * (n - 5) and not press and len(set(tops)) == n - 5
    failed += not ok
    print(f"RESULT API {API} V{n} {how}: version code {code}, {len(said)} lines, {'passed' if ok else f'FAILED {said} {len(press)}'}", flush=True)
for n in range(6, 12):
    if n == 6: adb("install", "apks/app-v6.apk")
    else: adb("install", "-r", f"apks/app-v{n}.apk")
    test(n, "installed over the one before" if n > 6 else "installed new")
    print(f"FILE pic-{API}-v{n}.png " + base64.b64encode(adb("exec-out", "screencap", "-p")).decode(), flush=True)
for n in range(6, 12):
    adb("uninstall", APP); adb("install", f"apks/app-v{n}.apk"); test(n, "installed alone")
crash = adb("logcat", "-b", "crash", "-d").decode(errors="replace")
print("RESULT no crash" if APP not in crash else crash[-1500:]); sys.exit(bool(failed or APP in crash))
