#!/bin/sh

exec uwsm start -N 'Niri (UWSM)' -D niri -e -- niri-session
