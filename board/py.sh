#!/bin/sh
# Python with the unpacked packages (site/) of the folder this script is in
D=$(dirname "$(readlink -f "$0")")
PYTHONPATH="$D/site:$D" exec python3 "$@"
