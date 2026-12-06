#!/bin/sh
# Name: Dashboard Test
# Author: kindle-dashboard
#
# Shows the bundled test image for 20 s and writes system info for setup checks.

DIR=/mnt/us/dashboard
INFO="$DIR/test-info.txt"

{
  echo "== date";      date
  echo "== id";        id
  echo "== uname";     uname -a
  echo "== version";   cat /etc/prettyversion.txt 2>/dev/null
  echo "== tools"
  for t in curl wget eips lipc-set-prop lipc-get-prop gasgauge-info rtcwake setsid nohup; do
    printf '%s: ' "$t"; command -v "$t" || echo "missing"
  done
  echo "== rtc";       ls -l /dev/rtc* /sys/class/rtc/ 2>&1
  echo "== battery";   gasgauge-info -s 2>&1
  echo "== wifi";      lipc-get-prop com.lab126.wifid cmState 2>&1
  echo "== gui jobs";  initctl list 2>/dev/null | grep -E 'lab126_gui|framework'
  echo "== screen";    eips -i 2>&1 | head -n 20
  echo "== https test"
  curl -fsS -m 20 -o /dev/null -w '%{http_code}\n' https://api.open-meteo.com/v1/forecast?latitude=50.7\&longitude=7.0\&current=temperature_2m 2>&1
} > "$INFO" 2>&1

if eips -f -g "$DIR/test.png"; then
  echo "== eips: ok" >> "$INFO"
else
  echo "== eips: FAILED" >> "$INFO"
  eips 1 1 "Dashboard-Test: Bildanzeige fehlgeschlagen"
fi

sleep 20
eips -c
lipc-set-prop com.lab126.appmgrd start app://com.lab126.booklet.home 2>/dev/null
