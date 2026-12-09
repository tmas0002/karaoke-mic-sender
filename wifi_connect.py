import os, shutil, subprocess

for p in ("/boot/firmware/wifi.conf", "/boot/wifi.conf"):
    if os.path.isfile(p):
        shutil.copy2(p, "/etc/karaoke-mic/wifi.conf")
        os.chmod("/etc/karaoke-mic/wifi.conf", 0o600)

conf = "/etc/karaoke-mic/wifi.conf"
cfg = {}
if os.path.isfile(conf):
    for line in open(conf, encoding="utf-8"):
        line = line.strip()
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            cfg[k.strip()] = v.strip().strip('"').strip("'")

ssid = cfg.get("WIFI_SSID", "")
pwd = cfg.get("WIFI_PASS", "")
if not ssid or ssid == "YOUR_WIFI_SSID":
    res = subprocess.run(["nmcli", "-t", "-f", "UUID,TYPE", "connection", "show"], capture_output=True, text=True, check=False)
    for row in res.stdout.splitlines():
        if ":802-11-wireless" in row:
            uuid = row.split(":", 1)[0]
            subprocess.run(["nmcli", "connection", "delete", uuid], check=False)
    raise SystemExit(0)

subprocess.run(["rfkill", "unblock", "wifi"], check=False)
subprocess.run(["nmcli", "device", "wifi", "rescan"], check=False)
subprocess.run(["sleep", "2"], check=False)
subprocess.run(["nmcli", "device", "wifi", "connect", ssid, "password", pwd], check=False)