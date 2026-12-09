#!/bin/bash
set -e
sudo apt-get update
sudo apt-get install -y python3-numpy python3-websockets python3-pip libportaudio2 python3-av python3-aioice python3-cryptography network-manager rfkill
sudo pip3 install --break-system-packages sounddevice aiortc
sudo mkdir -p /opt/karaoke-mic /etc/karaoke-mic
sudo cp mic_sender.py /opt/karaoke-mic/mic_sender.py
if [ ! -f /etc/karaoke-mic/wifi.conf ]; then sudo cp wifi.conf.example /etc/karaoke-mic/wifi.conf && sudo chmod 600 /etc/karaoke-mic/wifi.conf; fi

cat << 'EOF' | sudo tee /opt/karaoke-mic/wifi_connect.sh > /dev/null
#!/bin/bash
for BOOT_CONF in /boot/firmware/wifi.conf /boot/wifi.conf; do
    if [ -f "$BOOT_CONF" ]; then
        cp "$BOOT_CONF" /etc/karaoke-mic/wifi.conf
        chmod 600 /etc/karaoke-mic/wifi.conf
    fi
done
[ -f /etc/karaoke-mic/wifi.conf ] || exit 0
source /etc/karaoke-mic/wifi.conf
if [ -z "$WIFI_SSID" ] || [ "$WIFI_SSID" = "YOUR_WIFI_SSID" ]; then
    exit 0
fi
rfkill unblock wifi || true
nmcli device wifi rescan || true
sleep 2
nmcli device wifi connect "$WIFI_SSID" password "$WIFI_PASS" || true
EOF
sudo chmod +x /opt/karaoke-mic/wifi_connect.sh

sudo cp karaoke-mic.service /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now karaoke-mic.service
sudo systemctl restart karaoke-mic.service