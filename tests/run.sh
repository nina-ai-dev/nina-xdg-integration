#!/usr/bin/env bash
# tests/run.sh IMAGE DEB: the window's tests (tests/test_ui.py, test_kiosk.py) in a clean container of IMAGE (ubuntu:22.04,
# ubuntu:24.04, ubuntu:26.04…) with the package installed, under Xvfb and a D-Bus session of its own.
set -euo pipefail
IMAGE=${1:?IMAGE}; DEB=$(realpath "${2:?DEB}"); T=$(cd "$(dirname "$0")" && pwd)
docker run --rm -i -v "$DEB:/tmp/ui.deb:ro" -v "$T:/tests:ro" "$IMAGE" bash -s <<'IN'
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
for try in 1 2 3; do  # a mirror in the middle of its sync answers 404 for a while
  apt-get update -qq >/dev/null
  apt-get install -y -qq --no-install-recommends /tmp/ui.deb xvfb xauth dbus dbus-x11 xdotool procps libglib2.0-bin \
    >/dev/null 2>&1 && break
  [ $try = 3 ] && { apt-get install -y --no-install-recommends /tmp/ui.deb | tail -5; echo "FAIL: install"; exit 1; }
  sleep 20
done
. /etc/os-release; echo "== $PRETTY_NAME: nina-ui $(dpkg-query -W -f '${Version}' nina-ui)"
for f in /usr/bin/nina-ui /usr/share/applications/live.nina.ui.desktop /etc/xdg/autostart/live.nina.ui.desktop \
         /usr/share/icons/hicolor/48x48/apps/live.nina.ui.png; do [ -e "$f" ] || { echo "FAIL: no $f"; exit 1; }; done
desktop-file-validate /usr/share/applications/live.nina.ui.desktop 2>/dev/null || true
useradd -m ada
for t in test_ui test_kiosk; do
  echo "-- $t"
  su ada -c "cd /tmp && HOME=/home/ada xvfb-run -a -s '-screen 0 1024x600x24' dbus-run-session -- python3 /tests/$t.py" 2>&1 \
    | grep -vE "libEGL|MESA|dri|Gtk-WARNING.*theme|AT-SPI|atspi|^$"
done
IN
