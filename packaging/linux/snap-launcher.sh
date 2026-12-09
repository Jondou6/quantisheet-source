#!/bin/sh
# Starts QuantiSheet inside the snap (tools/build_linux.py).
# A snap sees only its own files and its base, so the system libraries
# the program needs (libGL, libxcb, Wayland...) are in $SNAP/lib.
export LD_LIBRARY_PATH="$SNAP/lib:$SNAP/app/_internal${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
# keyboard layouts and font settings from the snap, where the base has none
[ -d /usr/share/X11/xkb ] || export XKB_CONFIG_ROOT="$SNAP/share/X11/xkb"
[ -d /usr/share/X11/locale ] || export XLOCALEDIR="$SNAP/share/X11/locale"
[ -f /etc/fonts/fonts.conf ] || export FONTCONFIG_PATH="$SNAP/etc/fonts"
# File pickers go through the desktop's own portal, so they open in the
# person's real home folder and not the snap's private one. Where there is
# no portal QuantiSheet uses its own (app/filedialogs.py).
export QT_QPA_PLATFORMTHEME="${QT_QPA_PLATFORMTHEME:-xdgdesktopportal}"
exec "$SNAP/app/QuantiSheet" "$@"
