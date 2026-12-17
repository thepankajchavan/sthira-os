#!/bin/sh
# Sthira OS live compatibility test. Run from the live session:
#   sh /run/media/$USER/Ventoy/SthiraCheck/live/sthira-check.sh
# Add -i to also test the speakers.
exec python3 "$(dirname "$0")/sthira-check.py" "$@"
