import os, shutil, subprocess

for p in ("/boot/firmware/wifi.conf", "/boot/wifi.conf"):
    if os.path.isfile(p):
        shutil.copy2(p, "/etc/karaoke-mic/wifi.conf")
        os.chmod("/etc/karaoke-mic/wifi.conf", 0o600)

conf = "/etc/karaoke-mic/wifi.conf"
if not os.path.isfile(conf):
    raise SystemExit(0)

cfg = {}
for line in open(conf, encoding="utf-8"):
    line = line.strip()
    if "=" in line and not line.startswith("#"):
        k, v = line.split("=", 1)
        cfg[k.strip()] = v.strip().strip('"').strip("'")

ssid = cfg.get("WIFI_SSID", "")
pwd = cfg.get("WIFI_PASS", "")
if not ssid or ssid == "YOUR_WIFI_SSID":
    raise SystemExit(0)

subprocess.run(["rfkill", "unblock", "wifi"], check=False)
subprocess.run(["nmcli", "device", "wifi", "rescan"], check=False)
subprocess.run(["sleep", "2"], check=False)
subprocess.run(["nmcli", "device", "wifi", "connect", ssid, "password", pwd], check=False)