#!/bin/sh
# Name: Dashboard starten
# Author: kindle-dashboard
#
# Starts the dashboard loop detached from the library UI.
# To stop it: hold the power button ~40 s to reboot.

DIR=/mnt/us/dashboard
if [ ! -f "$DIR/dash.sh" ]; then
  eips 1 1 "dashboard/dash.sh fehlt"; exit 1
fi
cd "$DIR" || exit 1
if command -v setsid >/dev/null 2>&1; then
  setsid sh ./dash.sh >> ./log.txt 2>&1 < /dev/null &
else
  nohup sh ./dash.sh >> ./log.txt 2>&1 < /dev/null &
fi
