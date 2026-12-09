import asyncio, base64, fractions, json, os, queue, socket, struct, threading, time
import numpy as np, sounddevice as sd
from av import AudioFrame
from aiortc import RTCPeerConnection, RTCSessionDescription, MediaStreamTrack

def find_server(port=7300):
    import concurrent.futures
    ip = socket.gethostbyname(socket.gethostname())
    pfx = '.'.join(ip.split('.')[:3]) + '.'
    def chk(i):
        h = pfx + str(i)
        try:
            with socket.create_connection((h, port), timeout=0.25): return h
        except: return None
    with concurrent.futures.ThreadPoolExecutor(max_workers=64) as ex:
        for r in ex.map(chk, range(1, 255)):
            if r: return r
    return '127.0.0.1'
def find_server(port=7300):
    import concurrent.futures
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
    except Exception:
        ip = "192.168.1.1"
    finally:
        s.close()
    pfx = ".".join(ip.split(".")[:3]) + "."
    def chk(i):
        h = pfx + str(i)
        try:
            with socket.create_connection((h, port), timeout=0.25):
                return h
        except Exception:
            return None
    with concurrent.futures.ThreadPoolExecutor(max_workers=64) as ex:
        for r in ex.map(chk, range(1, 255)):
            if r:
                return r
    return "127.0.0.1"
def find_server(port=7300):
    import concurrent.futures, subprocess
    out = subprocess.check_output(['hostname', '-I'], text=True).split()
    ip = next((x for x in out if '.' in x and not x.startswith('127.')), '192.168.1.1')
    pfx = '.'.join(ip.split('.')[:3]) + '.'
    def chk(i):
        h = pfx + str(i)
        try:
            with socket.create_connection((h, port), timeout=0.25): return h
        except: return None
    with concurrent.futures.ThreadPoolExecutor(max_workers=64) as ex:
        for r in ex.map(chk, range(1, 255)):
            if r: return r
    return '127.0.0.1'

SERVER_HOST = os.getenv("KARAOKE_SERVER_HOST", "")
SERVER_PORT = int(os.getenv("KARAOKE_SERVER_PORT", "7300"))
DUET_MODE = os.getenv("KARAOKE_DUET_MODE", "true").lower() == "true"
NOISE_GATE = float(os.getenv("KARAOKE_NOISE_GATE", "0.0018"))

class MiniWS:
    def __init__(self, host, port):
        self.sock = socket.create_connection((host, port), timeout=5)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.sock.settimeout(None)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall(f"GET / HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
        resp = b""
        while b"\r\n\r\n" not in resp:
            ch = self.sock.recv(1024)
            if not ch: raise RuntimeError("WS handshake failed")
            resp += ch
        self._rx_buf = b""
        self._tx_lock = threading.Lock()

    def send(self, text):
        data = text.encode("utf-8")
        mask = os.urandom(4)
        ln = len(data)
        hdr = (bytes([0x81, 0x80 | ln]) if ln < 126 else (bytes([0x81, 0x80 | 126]) + struct.pack("!H", ln) if ln < 65536 else bytes([0x81, 0x80 | 127]) + struct.pack("!Q", ln))) + mask
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        with self._tx_lock: self.sock.sendall(hdr + masked)

    def recv_text(self):
        while True:
            while len(self._rx_buf) < 2:
                ch = self.sock.recv(4096)
                if not ch: return None
                self._rx_buf += ch
            op, masked, ln, idx = self._rx_buf[0] & 0x0F, (self._rx_buf[1] & 0x80) != 0, self._rx_buf[1] & 0x7F, 2
            if ln == 126:
                if len(self._rx_buf) < 4:
                    ch = self.sock.recv(4096)
                    if not ch: return None
                    self._rx_buf += ch; continue
                ln, idx = struct.unpack("!H", self._rx_buf[2:4])[0], 4
            elif ln == 127:
                if len(self._rx_buf) < 10:
                    ch = self.sock.recv(4096)
                    if not ch: return None
                    self._rx_buf += ch; continue
                ln, idx = struct.unpack("!Q", self._rx_buf[2:10])[0], 10
            total = idx + (4 if masked else 0) + ln
            while len(self._rx_buf) < total:
                ch = self.sock.recv(4096)
                if not ch: return None
                self._rx_buf += ch
            payload = self._rx_buf[idx + (4 if masked else 0) : total]
            self._rx_buf = self._rx_buf[total:]
            if op == 8: return None
            if op == 9:
                with self._tx_lock: self.sock.sendall(bytes([0x8A, 0x80]) + os.urandom(4))
                continue
            if op == 1: return payload.decode("utf-8", errors="ignore")

    def close(self):
        try: self.sock.close()
        except Exception: pass
ws_conn, ws_lock = None, threading.Lock()
audio_q = queue.Queue(maxsize=64)
rtc_queues = {"MIC1": queue.Queue(maxsize=40), "MIC2": queue.Queue(maxsize=40)}
rtc_active, rtc_loop, pcs = False, None, {}

class WiredMicTrack(MediaStreamTrack):
    kind = "audio"
    def __init__(self, player):
        super().__init__()
        self.player, self.pts, self.sr = player, 0, 48000
    async def recv(self):
        q = rtc_queues[self.player]
        try: pcm = await asyncio.get_event_loop().run_in_executor(None, lambda: q.get(timeout=0.05))
        except Exception: pcm = np.zeros(960, dtype=np.int16)
        frame = AudioFrame.from_ndarray(pcm.reshape(1, -1), format="s16", layout="mono")
        frame.sample_rate, frame.pts, frame.time_base = self.sr, self.pts, fractions.Fraction(1, self.sr)
        self.pts += len(pcm)
        return frame

def send_json(obj):
    global ws_conn
    with ws_lock: ws = ws_conn
    if not ws: return
    try: ws.send(json.dumps(obj, separators=(",", ":")))
    except Exception:
        with ws_lock:
            if ws_conn: ws_conn.close()
            ws_conn = None

async def start_webrtc(mode="ADM"):
    global rtc_active
    rtc_active = True
    for p in ("MIC1", "MIC2"):
        key = f"{mode}_{p}"
        if key in pcs:
            try: await pcs[key].close()
            except Exception: pass
        pc = RTCPeerConnection()
        pcs[key] = pc
        pc.addTrack(WiredMicTrack(p))
        await pc.setLocalDescription(await pc.createOffer())
        for _ in range(20):
            if pc.iceGatheringState == "complete": break
            await asyncio.sleep(0.05)
        send_json({"type": f"{mode}_OFFER", "player": p, "offer": {"type": pc.localDescription.type, "sdp": pc.localDescription.sdp}})

async def stop_webrtc():
    global rtc_active
    rtc_active = False
    for pc in list(pcs.values()):
        try: await pc.close()
        except Exception: pass
    pcs.clear()

def rtc_thread():
    global rtc_loop
    rtc_loop = asyncio.new_event_loop()
    asyncio.set_event_loop(rtc_loop)
    rtc_loop.run_forever()

def ensure_wifi():
    import subprocess
    conf_paths = ["/etc/karaoke-mic/wifi.conf", os.path.join(os.path.dirname(__file__), "wifi.conf")]
    cfg = {}
    for p in conf_paths:
        if os.path.exists(p):
            with open(p, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, v = line.split("=", 1)
                        cfg[k.strip()] = v.strip().strip('"').strip("'")
            break
    ssid = cfg.get("WIFI_SSID", "")
    pw = cfg.get("WIFI_PASSWORD", "")
    country = cfg.get("WIFI_COUNTRY", "JP")
    if not ssid or ssid == "Your_WiFi_SSID":
        return
    try:
        subprocess.run(["sudo", "rfkill", "unblock", "wifi"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        res = subprocess.run(["nmcli", "-t", "-f", "ACTIVE,SSID", "dev", "wifi"], capture_output=True, text=True)
        if res.returncode == 0:
            if f"yes:{ssid}" in res.stdout.splitlines():
                return
            print(f"[WIFI] Connecting to {ssid} via nmcli...")
            subprocess.run(["sudo", "nmcli", "dev", "wifi", "connect", ssid, "password", pw], check=False)
            return
    except FileNotFoundError:
        pass
    try:
        wpa_conf = f'ctrl_interface=DIR=/var/run/wpa_supplicant GROUP=netdev\nupdate_config=1\ncountry={country}\nnetwork={{\n    ssid="{ssid}"\n    psk="{pw}"\n}}\n'
        with open("/tmp/karaoke_wpa.conf", "w", encoding="utf-8") as wf:
            wf.write(wpa_conf)
        subprocess.run(["sudo", "mv", "/tmp/karaoke_wpa.conf", "/etc/wpa_supplicant/wpa_supplicant.conf"], check=False)
        subprocess.run(["sudo", "wpa_cli", "-i", "wlan0", "reconfigure"], check=False)
        print(f"[WIFI] Configured wpa_supplicant for {ssid}")
    except Exception as e:
        print(f"[WIFI] Setup warning: {e}")

def discover_server(default_host, port):
    from concurrent.futures import ThreadPoolExecutor
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        my_ip = s.getsockname()[0]
        s.close()
        prefix = ".".join(my_ip.split(".")[:3]) + "."
        found = []
        def chk(ip):
            if found: return
            try:
                c = socket.create_connection((ip, port), timeout=0.25)
                c.sendall(f"GET /api/info HTTP/1.0\r\nHost: {ip}\r\n\r\n".encode())
                res = c.recv(256)
                c.close()
                if b"expiresInSec" in res or b"activeJoinPin" in res:
                    found.append(ip)
            except Exception:
                pass
        with ThreadPoolExecutor(max_workers=40) as ex:
            ex.map(chk, [prefix + str(i) for i in range(1, 255)])
        if found:
            return found[0]
    except Exception:
        pass
    return default_host

def ensure_wifi():
    cands = [os.getenv("KARAOKE_WIFI_CONF", ""), "/boot/firmware/wifi.conf", "/boot/wifi.conf", "/etc/karaoke-mic/wifi.conf"]
    conf_path = next((p for p in cands if p and os.path.exists(p)), "")
    if not os.path.exists(conf_path):
        print("[NET] Wired LAN mode (no wifi.conf)")
        return
    ssid, pw = "", ""
    try:
        with open(conf_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k, v = k.strip(), v.strip().strip('"').strip("'")
                if k == "WIFI_SSID":
                    ssid = v
                elif k == "WIFI_PASS":
                    pw = v
    except Exception as e:
        print(f"[NET] wifi.conf read error: {e}")
        return
    if not ssid or ssid in ("YOUR_WIFI_SSID", "DEFAULT", "NONE"):
        print("[NET] Wired LAN mode (default/empty WIFI_SSID)")
        return
    print(f"[NET] Connecting to Wi-Fi SSID: {ssid} ...")
    try:
        import subprocess
        subprocess.run(["nmcli", "radio", "wifi", "on"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        res = subprocess.run(["nmcli", "dev", "wifi", "connect", ssid, "password", pw], capture_output=True, text=True, timeout=20)
        if res.returncode == 0:
            print(f"[NET] Wi-Fi connected: {ssid}")
        else:
            print(f"[NET] Wi-Fi connect warning: {res.stderr.strip()}")
    except Exception as e:
        print(f"[NET] Wi-Fi connect error: {e}")

def ws_worker():
    global ws_conn
    while True:
        try:
            host = discover_server(SERVER_HOST, SERVER_PORT); ws = MiniWS(host, SERVER_PORT)
            with ws_lock: ws_conn = ws
            print(f"[WS] Connected to {host}:{SERVER_PORT}")
            while True:
                msg = ws.recv_text()
                if msg is None: break
                d = json.loads(msg)
                t = d.get("type")
                if t in ("ADM_REQ", "RTC_REQ") and rtc_loop:
                    asyncio.run_coroutine_threadsafe(start_webrtc(t[:3]), rtc_loop)
                elif t == "MIC_TEST_MONITOR" and rtc_loop:
                    asyncio.run_coroutine_threadsafe(start_webrtc("ADM") if d.get("enabled") else stop_webrtc(), rtc_loop)
                elif t in ("ADM_ANSWER", "RTC_ANSWER") and rtc_loop:
                    pc = pcs.get(f"{t[:3]}_{d.get('player')}")
                    ans = d.get("answer")
                    if pc and ans:
                        asyncio.run_coroutine_threadsafe(pc.setRemoteDescription(RTCSessionDescription(sdp=ans["sdp"], type=ans["type"])), rtc_loop)
        except Exception as e:
            with ws_lock:
                if ws_conn: ws_conn.close()
                ws_conn = None
            print(f"[WS] Reconnecting... ({e})")
            time.sleep(2.0)

def detect_midi(buf, sr):
    x = buf - np.mean(buf)
    rms = float(np.sqrt(np.mean(x * x)))
    if rms < NOISE_GATE: return None, rms
    min_lag, max_lag = int(sr / 1100), min(len(x) // 2, int(sr / 80))
    if max_lag <= min_lag: return None, rms
    w_len = len(x) - max_lag
    x0, taus = x[:w_len], np.arange(min_lag, max_lag)
    diff = np.array([np.sum((x0 - x[t : t + w_len]) ** 2) for t in taus])
    cmnd = diff * taus / (np.cumsum(diff) + 1e-9)
    below = np.where(cmnd < 0.18)[0]
    if len(below) == 0: return None, rms
    idx = below[0]
    while idx + 1 < len(cmnd) and cmnd[idx + 1] < cmnd[idx]: idx += 1
    best_tau = taus[idx]
    if 0 < idx < len(cmnd) - 1:
        s0, s1, s2 = cmnd[idx - 1], cmnd[idx], cmnd[idx + 1]
        denom = 2 * (2 * s1 - s2 - s0)
        if abs(denom) > 1e-9: best_tau += (s2 - s0) / denom
    return float(69.0 + 12.0 * np.log2((sr / best_tau) / 440.0)), rms

def push_rtc(player, mono_buf, sr):
    if not rtc_active: return
    if sr != 48000 and len(mono_buf) > 1:
        new_len = max(1, int(round(len(mono_buf) * 48000 / sr)))
        buf48 = np.interp(np.linspace(0.0, 1.0, new_len, endpoint=False), np.linspace(0.0, 1.0, len(mono_buf), endpoint=False), mono_buf)
    else: buf48 = mono_buf
    pcm = np.clip(buf48 * 32767.0, -32768, 32767).astype(np.int16)
    q = rtc_queues[player]
    for i in range(0, len(pcm), 960):
        chunk = pcm[i : i + 960]
        if len(chunk) == 960:
            try: q.put_nowait(chunk)
            except queue.Full:
                try: q.get_nowait(); q.put_nowait(chunk)
                except Exception: pass

def process_worker():
    while True:
        sr, chs, data = audio_q.get()
        ch1 = data[:, 0]
        m1, r1 = detect_midi(ch1, sr)
        send_json({"type": "PITCH_UPDATE", "player": "MIC1", "midi": round(m1, 2) if m1 is not None else None, "rms": round(r1, 4)})
        push_rtc("MIC1", ch1, sr)
        if chs >= 2:
            ch2 = data[:, 1]
            m2, r2 = detect_midi(ch2, sr)
            send_json({"type": "PITCH_UPDATE", "player": "MIC2", "midi": round(m2, 2) if m2 is not None else None, "rms": round(r2, 4)})
            push_rtc("MIC2", ch2, sr)

def find_usb_mic():
    devs = sd.query_devices()
    keywords = ("ur22", "steinberg", "duo", "m-audio", "usb", "audio")
    for i, d in enumerate(devs):
        if d["max_input_channels"] > 0 and any(k in d["name"].lower() for k in keywords): return i, int(d["default_samplerate"])
    for i, d in enumerate(devs):
        if d["max_input_channels"] > 0: return i, int(d["default_samplerate"])
    return None, 48000

if __name__ == "__main__":
    ensure_wifi()
    ensure_wifi()
    threading.Thread(target=rtc_thread, daemon=True).start()
    threading.Thread(target=ws_worker, daemon=True).start()
    threading.Thread(target=process_worker, daemon=True).start()
    while True:
        try:
            dev_idx, sr = find_usb_mic()
            if dev_idx is None: time.sleep(2.0); continue
            chs = 2 if (DUET_MODE and sd.query_devices(dev_idx)["max_input_channels"] >= 2) else 1
            blk = 2048 if sr >= 44100 else 1024
            def cb(indata, frames, ti, st):
                try: audio_q.put_nowait((sr, chs, indata.copy()))
                except queue.Full: pass
            with sd.InputStream(device=dev_idx, samplerate=sr, blocksize=blk, channels=chs, dtype="float32", latency="high", callback=cb):
                print(f"[AUDIO] Streaming device={dev_idx}, sr={sr}, channels={chs}")
                while True: time.sleep(1.0)
        except Exception as e:
            print(f"[AUDIO] Retry... ({e})")
            time.sleep(2.0)
