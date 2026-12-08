import base64
import json
import os
import socket
import struct
import threading
import time
import numpy as np
import sounddevice as sd

# 環境変数から設定を読み込み（未設定時はデフォルト値を使用）
SERVER_HOST = os.getenv("KARAOKE_SERVER_HOST", "192.168.0.100")
SERVER_PORT = int(os.getenv("KARAOKE_SERVER_PORT", "3000"))
DUET_MODE = os.getenv("KARAOKE_DUET_MODE", "true").lower() == "true"
NOISE_GATE = float(os.getenv("KARAOKE_NOISE_GATE", "0.0018"))


class MiniWS:
    """外部ライブラリ不要の軽量 WebSocket クライアント"""

    def __init__(self, host, port):
        self.sock = socket.create_connection((host, port), timeout=5)
        self.sock.settimeout(None)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (
            f"GET / HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode())
        resp = b""
        while b"\r\n\r\n" not in resp:
            ch = self.sock.recv(1024)
            if not ch:
                raise RuntimeError("WebSocket handshake failed")
            resp += ch

    def send(self, text):
        data = text.encode("utf-8")
        mask = os.urandom(4)
        ln = len(data)
        if ln < 126:
            hdr = bytes([0x81, 0x80 | ln]) + mask
        elif ln < 65536:
            hdr = bytes([0x81, 0x80 | 126]) + struct.pack("!H", ln) + mask
        else:
            hdr = bytes([0x81, 0x80 | 127]) + struct.pack("!Q", ln) + mask
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        self.sock.sendall(hdr + masked)

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass


ws_conn = None
ws_lock = threading.Lock()


def ws_worker():
    global ws_conn
    while True:
        try:
            ws = MiniWS(SERVER_HOST, SERVER_PORT)
            with ws_lock:
                ws_conn = ws
            print(f"[WS] Connected to {SERVER_HOST}:{SERVER_PORT}")
            while True:
                if not ws.sock.recv(1024):
                    break
        except Exception as e:
            with ws_lock:
                if ws_conn:
                    ws_conn.close()
                ws_conn = None
            print(f"[WS] Reconnecting... ({e})")
            time.sleep(2.0)


def detect_midi(buf, sr):
    """YINアルゴリズムによるリアルタイム音程（MIDIノート番号）検出"""
    x = buf - np.mean(buf)
    rms = float(np.sqrt(np.mean(x * x)))
    if rms < NOISE_GATE:
        return None, rms

    min_lag = int(sr / 1100)
    max_lag = min(len(x) // 2, int(sr / 80))
    if max_lag <= min_lag:
        return None, rms

    w_len = len(x) - max_lag
    x0 = x[:w_len]
    taus = np.arange(min_lag, max_lag)

    diff = np.array([np.sum((x0 - x[t : t + w_len]) ** 2) for t in taus])
    cmnd = diff * taus / (np.cumsum(diff) + 1e-9)

    below = np.where(cmnd < 0.18)[0]
    if len(below) == 0:
        return None, rms

    idx = below[0]
    while idx + 1 < len(cmnd) and cmnd[idx + 1] < cmnd[idx]:
        idx += 1

    best_tau = taus[idx]
    if 0 < idx < len(cmnd) - 1:
        s0, s1, s2 = cmnd[idx - 1], cmnd[idx], cmnd[idx + 1]
        denom = 2 * (2 * s1 - s2 - s0)
        if abs(denom) > 1e-9:
            best_tau += (s2 - s0) / denom

    midi = 69.0 + 12.0 * np.log2((sr / best_tau) / 440.0)
    return float(midi), rms


def send_pitch(player, midi, rms):
    global ws_conn
    with ws_lock:
        ws = ws_conn
    if ws is None:
        return
    try:
        payload = json.dumps(
            {
                "type": "PITCH_UPDATE",
                "player": player,
                "midi": round(midi, 2) if midi is not None else None,
                "rms": round(rms, 4),
            }
        )
        ws.send(payload)
    except Exception:
        with ws_lock:
            if ws_conn:
                ws_conn.close()
            ws_conn = None


def find_usb_mic():
    devs = sd.query_devices()
    keywords = ("ur22", "steinberg", "usb", "audio")
    for i, d in enumerate(devs):
        if d["max_input_channels"] > 0 and any(k in d["name"].lower() for k in keywords):
            return i, int(d["default_samplerate"])
    for i, d in enumerate(devs):
        if d["max_input_channels"] > 0:
            return i, int(d["default_samplerate"])
    return None, 48000


if __name__ == "__main__":
    threading.Thread(target=ws_worker, daemon=True).start()
    while True:
        try:
            dev_idx, sr = find_usb_mic()
            if dev_idx is None:
                time.sleep(2.0)
                continue
            max_ch = sd.query_devices(dev_idx)["max_input_channels"]
            chs = 2 if (DUET_MODE and max_ch >= 2) else 1
            blk = 2048 if sr >= 44100 else 1024

            def cb(indata, frames, ti, st):
                m1, r1 = detect_midi(indata[:, 0], sr)
                send_pitch("MIC1", m1, r1)
                if chs >= 2:
                    m2, r2 = detect_midi(indata[:, 1], sr)
                    send_pitch("MIC2", m2, r2)

            with sd.InputStream(
                device=dev_idx,
                samplerate=sr,
                blocksize=blk,
                channels=chs,
                dtype="float32",
                callback=cb,
            ):
                print(f"[AUDIO] Streaming device={dev_idx}, sr={sr}, channels={chs}")
                while True:
                    time.sleep(1.0)
        except Exception as e:
            print(f"[AUDIO] Retry... ({e})")
            time.sleep(2.0)
