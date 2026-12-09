#!/bin/bash
set -e
sudo apt-get update
sudo apt-get install -y python3-numpy python3-websockets python3-pip libportaudio2 python3-av python3-aioice python3-cryptography network-manager rfkill
sudo pip3 install --break-system-packages sounddevice aiortc
sudo mkdir -p /opt/karaoke-mic /etc/karaoke-mic
sudo cp mic_sender.py wifi_connect.py /opt/karaoke-mic/
if [ ! -f /etc/karaoke-mic/wifi.conf ]; then sudo cp wifi.conf.example /etc/karaoke-mic/wifi.conf && sudo chmod 600 /etc/karaoke-mic/wifi.conf; fi
sudo cp karaoke-mic.service /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now karaoke-mic.service
sudo systemctl restart karaoke-mic.service