#!/bin/bash
# One-shot setup on a fresh Raspberry Pi OS (Bookworm) install.
# Run from the software/ directory:   bash install.sh
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
USER_NAME="${SUDO_USER:-$USER}"

echo "== magstation install =="
echo "directory: $HERE"
echo "user:      $USER_NAME"

echo
echo "-- system clock in UTC"
sudo timedatectl set-timezone UTC

echo
echo "-- packages"
sudo apt-get update
sudo apt-get install -y python3-venv python3-pip i2c-tools gpsd gpsd-clients \
                        chrony pps-tools unclutter curl

echo
echo "-- enabling I2C"
sudo raspi-config nonint do_i2c 0 || true
if ! grep -q "^dtparam=i2c_arm_baudrate" /boot/firmware/config.txt 2>/dev/null; then
    echo "   note: long Cat6 runs are happier at a slower bus clock."
    echo "   Add this to /boot/firmware/config.txt if reads are flaky:"
    echo "       dtparam=i2c_arm_baudrate=50000"
fi
sudo adduser "$USER_NAME" i2c || true

echo
echo "-- python environment"
python3 -m venv "$HERE/venv"
"$HERE/venv/bin/pip" install --upgrade pip
"$HERE/venv/bin/pip" install -r "$HERE/requirements.txt"

echo
echo "-- config"
if [ ! -f "$HERE/config.toml" ]; then
    cp "$HERE/config.example.toml" "$HERE/config.toml"
    echo "   created config.toml - edit it before running for real"
else
    echo "   config.toml already exists, left alone"
fi

echo
echo "-- leaflet (for the dashboard map)"
"$HERE/venv/bin/python" "$HERE/tools/fetch_vendor.py" || true

echo
echo "== done =="
cat <<'NEXT'

Next:
  1. edit config.toml  (site id, GPS source, your coordinates)
  2. bench check:      venv/bin/python tools/selftest.py
  3. try it dry:       venv/bin/python -m magstation.logger --simulate -v
  4. dashboard:        venv/bin/python web/app.py     then open :8080
  5. offline map:      venv/bin/python tools/fetch_tiles.py --lat .. --lon .. --radius-km 3
  6. run at boot:      sudo cp systemd/magstation-*.service /etc/systemd/system/
                       sudo systemctl daemon-reload
                       sudo systemctl enable --now magstation-logger magstation-web

NEXT
