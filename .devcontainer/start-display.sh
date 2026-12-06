#!/usr/bin/env bash
set -euo pipefail

export DISPLAY=:1

nohup Xvfb "$DISPLAY" -screen 0 1024x768x24 -ac -nolisten tcp \
    >/tmp/dungeon-escape-xvfb.log 2>&1 </dev/null &

display_ready=0
for attempt in {1..40}; do
    if xdpyinfo -display "$DISPLAY" >/dev/null 2>&1; then
        display_ready=1
        break
    fi
    sleep 0.25
done

if [[ "$display_ready" != 1 ]]; then
    cat /tmp/dungeon-escape-xvfb.log
    echo "Xvfb did not start on display $DISPLAY." >&2
    exit 1
fi

nohup x11vnc -display "$DISPLAY" -localhost -forever -shared -nopw -rfbport 5900 \
    >/tmp/dungeon-escape-x11vnc.log 2>&1 </dev/null &

vnc_ready=0
for attempt in {1..40}; do
    if python -c 'import socket; socket.create_connection(("127.0.0.1", 5900), timeout=1).close()' \
        >/dev/null 2>&1; then
        vnc_ready=1
        break
    fi
    sleep 0.25
done

if [[ "$vnc_ready" != 1 ]]; then
    cat /tmp/dungeon-escape-x11vnc.log
    echo "The VNC server did not start on port 5900." >&2
    exit 1
fi

nohup websockify --web=/usr/share/novnc 6080 127.0.0.1:5900 \
    >/tmp/dungeon-escape-websockify.log 2>&1 </dev/null &

service_ready=0
for attempt in {1..40}; do
    if curl --silent --fail http://127.0.0.1:6080/vnc.html >/dev/null; then
        service_ready=1
        break
    fi
    sleep 0.25
done

if [[ "$service_ready" != 1 ]]; then
    cat /tmp/dungeon-escape-x11vnc.log /tmp/dungeon-escape-websockify.log
    echo "noVNC did not start on port 6080." >&2
    exit 1
fi
