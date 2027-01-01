#!/bin/sh
# Copyright (C) 2026 Enrico Miot (EndrX)
# Licensed under GNU GPL v3 or later — see the LICENSE file or <https://www.gnu.org/licenses/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Build dist/skorpion-launcher_<version>_all.deb (Skorpion OS / Debian 13).
set -eu
umask 022
cd "$(dirname "$0")/.."
PKG=skorpion-launcher
VERSION=$(cat VERSION)
STAGE="$PWD/build/deb/${PKG}_${VERSION}_all"
rm -rf "$STAGE"
APP="$STAGE/usr/share/skorpion/launcher"
mkdir -p "$APP/guide" "$STAGE/usr/bin" "$STAGE/usr/share/applications"
install -m 644 ./*.py "$APP/"
install -m 644 guide/visualizer.py guide/*.html "$APP/guide/"
install -m 644 packaging/*.desktop "$STAGE/usr/share/applications/"
cat > "$STAGE/usr/bin/skorpion-launcher" <<'SH'
#!/bin/sh
exec /usr/bin/python3 /usr/share/skorpion/launcher/launcher.py "$@"
SH
cat > "$STAGE/usr/bin/skorpion-guide" <<'SH'
#!/bin/sh
exec /usr/bin/python3 /usr/share/skorpion/launcher/guide/visualizer.py "$@"
SH
chmod 755 "$STAGE"/usr/bin/*

install -D -m 644 README.md "$STAGE/usr/share/doc/$PKG/README.md"
cat > "$STAGE/usr/share/doc/$PKG/copyright" <<TXT
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: launcher
Upstream-Contact: Enrico Miot (EndrX)

Files: *
Copyright: 2026 Enrico Miot
License: GPL-3.0-or-later
 On Debian systems the full text is in /usr/share/common-licenses/GPL-3.
TXT
mkdir -p "$STAGE/DEBIAN"
cat > "$STAGE/DEBIAN/control" <<CTL
Package: $PKG
Version: $VERSION
Section: utils
Priority: optional
Architecture: all
Installed-Size: $(du -sk "$STAGE/usr" | cut -f1)
Depends: python3, python3-pyside6.qtcore, python3-pyside6.qtgui, python3-pyside6.qtnetwork, python3-pyside6.qtwidgets, python3-pyside6.qtwebenginecore, python3-pyside6.qtwebenginewidgets, python3-requests
Recommends: skai-manager
Suggests: sk-notes
Maintainer: Enrico Miot (EndrX) <maintainer@localhost>
Homepage: https://github.com/Endrx2008/launcher
Description: app launcher of Skorpion OS with a SKAI chat
 Launcher for the i3 and Hyprland editions of Skorpion OS, with a chat with
 the local AI, the multicalculator and the guide of the system.
CTL
# byte-compile at install time (faster start), clean up before the files go
cat > "$STAGE/DEBIAN/postinst" <<'SH'
#!/bin/sh
set -e
if [ "$1" = configure ]; then
    python3 -m compileall -q /usr/share/skorpion/launcher >/dev/null 2>&1 || true
fi
SH
cat > "$STAGE/DEBIAN/prerm" <<'SH'
#!/bin/sh
set -e
find /usr/share/skorpion/launcher -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null || true
SH
chmod 755 "$STAGE/DEBIAN/postinst" "$STAGE/DEBIAN/prerm"
find "$STAGE" -type d -exec chmod 755 {} +
mkdir -p dist
fakeroot dpkg-deb --build -Zxz "$STAGE" "dist/${PKG}_${VERSION}_all.deb" >/dev/null
echo "built dist/${PKG}_${VERSION}_all.deb"
