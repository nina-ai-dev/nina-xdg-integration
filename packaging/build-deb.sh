#!/usr/bin/env bash
# packaging/build-deb.sh VERSION OUT: nina-ui_VERSION_all.deb, Nina's window on a GNOME desktop. dpkg-deb only.
set -euo pipefail
VERSION=${1:?VERSION}; OUT=${2:?OUT}
A=$(cd "$(dirname "$0")/.." && pwd)
R=$(mktemp -d); trap 'rm -rf "$R"' EXIT
install -D -m 755 "$A/gnome/nina-ui" "$R/usr/bin/nina-ui"
install -D -m 644 "$A/data/live.nina.ui.desktop" "$R/usr/share/applications/live.nina.ui.desktop"
install -D -m 644 "$A/data/live.nina.ui-autostart.desktop" "$R/etc/xdg/autostart/live.nina.ui.desktop"
(cd "$A/data/icons" && find hicolor -name '*.png' -exec install -D -m 644 {} "$R/usr/share/icons/{}" \;)
install -D -m 644 "$A/LICENSE" "$R/usr/share/doc/nina-ui/copyright"
mkdir -p "$R/DEBIAN"
cat > "$R/DEBIAN/control" <<C
Package: nina-ui
Version: $VERSION
Architecture: all
Maintainer: nina-ai-dev <https://github.com/nina-ai-dev>
Section: misc
Priority: optional
Installed-Size: $(du -sk "$R" | cut -f1)
Depends: python3, python3-gi, gir1.2-gtk-3.0, gir1.2-webkit2-4.1, gir1.2-ayatanaappindicator3-0.1
Recommends: nina-core, gnome-shell-extension-appindicator
Homepage: https://github.com/nina-ai-dev/nina-xdg-integration
Description: Nina's window on a GNOME desktop
 Her panel in a window of its own, from the app grid; closing it keeps her
 in the top bar's tray, where she opens again. It opens the panel of the
 account's own Nina (nina-core), with the account's token.
C
cat > "$R/DEBIAN/postinst" <<'P'
#!/bin/sh
set -e
if [ "$1" = configure ]; then
	command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q -f /usr/share/icons/hicolor || true
	command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
fi
exit 0
P
chmod 755 "$R/DEBIAN/postinst"
chmod -R u+rwX,go+rX,go-w "$R"
mkdir -p "$OUT"
dpkg-deb --root-owner-group -Zxz --build "$R" "$OUT/nina-ui_${VERSION}_all.deb" >/dev/null
echo "$OUT/nina-ui_${VERSION}_all.deb"
