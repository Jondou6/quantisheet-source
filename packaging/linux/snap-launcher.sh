#!/bin/sh
# Starts QuantiSheet inside the snap (tools/build_linux.py).
# File pickers go through the desktop's own portal, so they open in the
# person's real home folder and not the snap's private one.
export QT_QPA_PLATFORMTHEME="${QT_QPA_PLATFORMTHEME:-xdgdesktopportal}"
exec "$SNAP/app/QuantiSheet" "$@"
