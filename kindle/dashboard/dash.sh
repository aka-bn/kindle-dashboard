#!/bin/sh
# Kindle Paperwhite 4 dashboard loop (needs a jailbroken Kindle).
# Fetches a prepared PNG, shows it full-screen and suspends to save battery.
# To get back to the normal Kindle UI: hold the power button ~40 s to reboot.

DIR=/mnt/us/dashboard
URL="$(head -n 1 "$DIR/url.txt" | tr -d '\r\n ')"
IMG=/tmp/dashboard.png
LOG="$DIR/log.txt"
INTERVAL=1800          # seconds between refreshes during the day
NIGHT_START=23         # no refreshes between NIGHT_START and NIGHT_END (local Kindle time)
NIGHT_END=6
LOW_BATTERY=15         # percent

log() { echo "$(date '+%F %T') $*" >> "$LOG"; }

# keep the log small
[ -f "$LOG" ] && [ "$(wc -c < "$LOG")" -gt 200000 ] && tail -n 200 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"

case "$URL" in
  https://*.png) ;;
  *) eips -c; eips 2 10 "dashboard/url.txt: Bild-URL fehlt"; exit 1 ;;
esac
case "$URL" in
  *DEIN-*) eips -c; eips 2 10 "dashboard/url.txt: Platzhalter ersetzen"; exit 1 ;;
esac

# stop the stock UI and keep the screensaver away
stop lab126_gui 2>/dev/null || /etc/init.d/framework stop 2>/dev/null
sleep 2
lipc-set-prop com.lab126.powerd preventScreenSaver 1 2>/dev/null

wait_for_wifi() {
  lipc-set-prop com.lab126.cmd wirelessEnable 1 2>/dev/null
  i=0
  while [ $i -lt 60 ]; do
    lipc-get-prop com.lab126.wifid cmState 2>/dev/null | grep -q CONNECTED && return 0
    sleep 1; i=$((i + 1))
  done
  return 1
}

seconds_until_next() {
  h=$(date +%H | sed 's/^0//'); m=$(date +%M | sed 's/^0//')
  if [ "${h:-0}" -ge $NIGHT_START ] || [ "${h:-0}" -lt $NIGHT_END ]; then
    # sleep until NIGHT_END:00
    now=$(( ${h:-0} * 3600 + ${m:-0} * 60 ))
    target=$(( NIGHT_END * 3600 ))
    [ $now -ge $target ] && target=$(( target + 86400 ))
    echo $(( target - now ))
  else
    echo $INTERVAL
  fi
}

suspend_for() {
  secs=$1
  if command -v rtcwake >/dev/null 2>&1; then
    rtcwake -d /dev/rtc1 -m mem -s "$secs" >/dev/null 2>&1 && return
  fi
  echo 0 > /sys/class/rtc/rtc1/wakealarm 2>/dev/null
  echo "+$secs" > /sys/class/rtc/rtc1/wakealarm 2>/dev/null
  echo mem > /sys/power/state 2>/dev/null || sleep "$secs"
}

while true; do
  if wait_for_wifi && curl -fsS -m 60 -o "$IMG.new" "$URL"; then
    mv "$IMG.new" "$IMG"
    eips -f -g "$IMG"
    log "refreshed"
  else
    log "fetch failed"
    [ -f "$IMG" ] && eips -f -g "$IMG"
    eips 1 1 "Kein Update - WLAN?"
  fi

  bat=$(gasgauge-info -s 2>/dev/null | tr -dc '0-9')
  if [ -n "$bat" ] && [ "$bat" -le $LOW_BATTERY ]; then
    eips 1 2 "Akku ${bat}% - bitte laden"
  fi

  lipc-set-prop com.lab126.cmd wirelessEnable 0 2>/dev/null
  suspend_for "$(seconds_until_next)"
  sleep 5   # give drivers a moment after resume
done
