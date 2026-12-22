#!/usr/bin/env bash
# packaging/install-window.sh ROOT: Nina's window (nina-ui: her panel in a web view, the tray, the kiosk) installed under
# ROOT as a package lays it out: /usr/bin/nina-ui, its desktop entry and autostart, its icons, its licence. One source
# for every package that carries the window: nina-live's nina-ui package (her core and this window, since nina-split
# step 7, 2026-12-22) and this repository's test package (build-deb.sh).
# The window's dependencies, for a package's Depends: install-window.sh --depends
set -euo pipefail
if [ "${1:-}" = --depends ]; then
  echo "python3, python3-gi, gir1.2-gtk-3.0, gir1.2-webkit2-4.1, gir1.2-ayatanaappindicator3-0.1"; exit 0
fi
R=${1:?ROOT}
A=$(cd "$(dirname "$0")/.." && pwd)
install -D -m 755 "$A/gnome/nina-ui" "$R/usr/bin/nina-ui"
install -D -m 644 "$A/data/live.nina.ui.desktop" "$R/usr/share/applications/live.nina.ui.desktop"
install -D -m 644 "$A/data/live.nina.ui-autostart.desktop" "$R/etc/xdg/autostart/live.nina.ui.desktop"
(cd "$A/data/icons" && find hicolor -name '*.png' -exec install -D -m 644 {} "$R/usr/share/icons/{}" \;)
install -D -m 644 "$A/LICENSE" "$R/usr/share/doc/nina-ui/window.LICENSE"
