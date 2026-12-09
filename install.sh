[Unit]
Description=Karaoke USB Mic Pitch Sender
After=network-online.target sound.target
Wants=network-online.target

[Service]
Type=simple
Environment="KARAOKE_SERVER_HOST=192.168.0.100"
Environment="KARAOKE_SERVER_PORT=7300"
Environment="KARAOKE_DUET_MODE=true"
Environment="KARAOKE_NOISE_GATE=0.0018"
ExecStart=/usr/bin/python3 /opt/karaoke-mic/mic_sender.py
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target

sudo mkdir -p /etc/karaoke-mic
if [ ! -f /etc/karaoke-mic/wifi.conf ]; then sudo cp wifi.conf.example /etc/karaoke-mic/wifi.conf && sudo chmod 600 /etc/karaoke-mic/wifi.conf; fi
