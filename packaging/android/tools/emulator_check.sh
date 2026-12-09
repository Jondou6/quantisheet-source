#!/usr/bin/env bash
# Runs on an Android emulator (android-build.yml): installs the debug build,
# starts it, and checks the Java side that Chromium alone can't:
#   1. the app starts and the bundled web build loads with no INTERNET
#      permission (the bridge logs "QS ready")
#   2. a PDF handed to the app reaches the page ("QS opened")
#   3. Save PDF comes back to the app as a file ("QS export")
#   4. "Open with" from another app, and Save PDF over that original
# Pictures of each step go to $OUT (default emulator-shots/).
set -u
APK="$1"
NAME="${2:-phone}"
OUT="${OUT:-emulator-shots}"
PKG=com.quantisheet.app.debug
ACT=com.quantisheet.app.MainActivity
mkdir -p "$OUT"
fail=0

shot() { adb exec-out screencap -p > "$OUT/$NAME-$1.png" || true; }
wait_log() {   # wait_log "text" seconds
  local i=0
  while [ "$i" -lt "$2" ]; do
    if adb logcat -d -s QuantiSheet:I | grep -q "$1"; then return 0; fi
    sleep 2; i=$((i + 2))
  done
  return 1
}
check() {      # check "what" "text" seconds
  if wait_log "$2" "$3"; then echo "  ok   $1"; else echo "  FAIL $1"; fail=1; fi
}

echo "== $NAME =="
adb shell dumpsys webviewupdate | grep -i "current webview package" || true
adb shell wm size; adb shell wm density
adb install -r "$APK" || exit 1
adb logcat -c
adb shell am start -W -n "$PKG/$ACT" || exit 1
check "the app starts and the bundled web build is ready" "QS ready qsWeb=true hasOpen=true" 180
sleep 4; shot 1-start

adb shell am start -W -n "$PKG/$ACT" --ez qsOpenSample true
check "a PDF handed to the app opens in the page" "QS opened Sample Plan A101.pdf" 120
sleep 5; shot 2-plan

# Save PDF: the debug build presses the page's own button when asked
adb shell am start -W -n "$PKG/$ACT" --ez qsTapSavePdf true
check "Save PDF hands the app a file" "QS export Sample Plan A101.pdf" 120
sleep 4; shot 3-saved

# 4. "Open with" from another app, and Save PDF over the original: a PDF in
# the device's Download folder is handed to the app by its content address
# with read and write access, the way a file manager does it.
adb shell input keyevent 4; sleep 1          # close the "Saved as a copy" box
HERE="$(cd "$(dirname "$0")" && pwd)"
SAMPLE="$HERE/../app/src/debug/assets/Sample Plan A101.pdf"
adb push "$SAMPLE" /sdcard/Download/PlanInPlaceP301.pdf
adb shell content call --uri content://media --method scan_volume --arg external_primary >/dev/null 2>&1 || true
adb shell am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file:///sdcard/Download/PlanInPlaceP301.pdf >/dev/null 2>&1 || true
ID=""
for i in 1 2 3 4 5 6 7 8 9 10; do
  ID=$(adb shell content query --uri content://media/external/file --projection _id \
        --where "_display_name=\'PlanInPlaceP301.pdf\'" | tr -d '\r' | sed -n 's/.*_id=\([0-9]*\).*/\1/p' | head -n 1)
  [ -n "$ID" ] && break
  sleep 2
done
if [ -z "$ID" ]; then
  echo "  FAIL the test PDF did not show up in the device's file index"; fail=1
else
  URI="content://media/external/file/$ID"
  BEFORE=$(adb shell stat -c %Y /sdcard/Download/PlanInPlaceP301.pdf | tr -d '\r')
  sleep 2
  adb logcat -c
  adb shell am start -W -a android.intent.action.VIEW -d "$URI" -t application/pdf \
    --grant-read-uri-permission --grant-write-uri-permission -n "$PKG/$ACT"
  check "Open with: a PDF from another app opens" "QS opened PlanInPlaceP301.pdf" 120
  sleep 4; shot 4-open-with
  adb shell am start -W -n "$PKG/$ACT" --ez qsTapSavePdf true
  check "Save PDF writes over the original file" "QS saveOriginal PlanInPlaceP301.pdf ok" 120
  sleep 3; shot 5-saved-original
  AFTER=$(adb shell stat -c %Y /sdcard/Download/PlanInPlaceP301.pdf | tr -d '\r')
  HEAD=$(adb shell head -c 5 /sdcard/Download/PlanInPlaceP301.pdf | tr -d '\r')
  SIZE=$(adb shell stat -c %s /sdcard/Download/PlanInPlaceP301.pdf | tr -d '\r')
  if [ "$AFTER" -gt "$BEFORE" ] && [ "$HEAD" = "%PDF-" ] && [ "$SIZE" -gt 1000 ]; then
    echo "  ok   the original was rewritten and is still a PDF ($SIZE bytes)"
  else
    echo "  FAIL the original on the device: time $BEFORE -> $AFTER, starts '$HEAD', $SIZE bytes"; fail=1
  fi
  adb shell input keyevent 4; sleep 1
fi

# The pictures, small, in the log too (base64 JPEG between the marks), for
# reading a run where the artifact can't be fetched.
if python3 -c "import PIL" 2>/dev/null || pip install --quiet pillow 2>/dev/null; then
  for f in "$OUT"/"$NAME"-*.png; do
    python3 - "$f" <<'PY' || true
import base64, io, sys
from PIL import Image
im = Image.open(sys.argv[1]).convert("RGB")
im.thumbnail((720, 720))
buf = io.BytesIO()
im.save(buf, "JPEG", quality=55)
print("QSSHOT-BEGIN " + sys.argv[1])
print(base64.b64encode(buf.getvalue()).decode())
print("QSSHOT-END")
PY
  done
fi

echo "---- app log ----"
adb logcat -d -s QuantiSheet:V | tail -n 60
if adb logcat -d | grep -E "FATAL EXCEPTION|AndroidRuntime: Process: $PKG" | head -n 5 | grep -q .; then
  echo "  FAIL the app crashed"; adb logcat -d -s AndroidRuntime:E | tail -n 40; fail=1
fi
exit $fail
