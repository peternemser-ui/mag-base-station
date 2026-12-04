#!/bin/bash
# Launch the dashboard full-screen on the touchscreen, after the web service
# is actually answering.  Drop this in autostart (see magstation-kiosk.desktop).

URL="http://127.0.0.1:8080/"

# blank-screen prevention; harmless if the tools are missing
xset s off     2>/dev/null
xset -dpms     2>/dev/null
xset s noblank 2>/dev/null
unclutter -idle 0.5 -root >/dev/null 2>&1 &

for _ in $(seq 1 60); do
    if curl -sf -o /dev/null "$URL"; then break; fi
    sleep 1
done

exec chromium-browser \
    --kiosk \
    --app="$URL" \
    --window-size=800,480 \
    --window-position=0,0 \
    --start-fullscreen \
    --noerrdialogs \
    --disable-infobars \
    --disable-session-crashed-bubble \
    --disable-pinch \
    --overscroll-history-navigation=0 \
    --check-for-update-interval=31536000
