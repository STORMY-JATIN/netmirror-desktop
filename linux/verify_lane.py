import ast, os, sys
sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
LANE = os.path.join(HERE, "app")

for fn in ("nmweb.py", "streamrelay.py", "nmplayer.py",
           "netmirror_api.py", "nmui.py", "ubo_hosts_data.py"):
    ast.parse(open(os.path.join(LANE, fn), encoding="utf-8").read())
print("linux lane: all six parse OK")

src_nmweb = open(os.path.join(LANE, "nmweb.py"), encoding="utf-8").read()
src_relay = open(os.path.join(LANE, "streamrelay.py"), encoding="utf-8").read()
src_player = open(os.path.join(LANE, "nmplayer.py"), encoding="utf-8").read()

checks = {
    "platform guard (WebView2 mount gated)": 'sys.platform != "win32"' in src_nmweb,
    "relay portable mpv": "shutil.which" in src_relay,
    "player linux mpv fallback": "/usr/bin/mpv" in src_player,
    "boot log neutral": "netmirror.log" in src_nmweb,
    "embedded hosts module present": "ubo_hosts_data" in src_nmweb,
}
for k, v in checks.items():
    print(("PASS " if v else "FAIL ") + k)
assert all(checks.values())
print("linux lane: ready")