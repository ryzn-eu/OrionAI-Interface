#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
: "${KOTLIN_LIB:?}" "${JSON_JAR:?}" "${LAUNCH4J:?Launch4j 3.50}" "${JRE_WINDOWS:?Java 21 x64 JRE}"
cd build
mkdir -p deb/{DEBIAN,usr/{bin,share/{orion,applications,pixmaps}}} windows
cp desktop.jar assets/labels.json assets/*.txt "$KOTLIN_LIB/kotlin-stdlib-2.0.21.jar" "$JSON_JAR" deb/usr/share/orion/
mkdir -p windows/lib
cp -r deb/usr/share/orion/. windows/lib/
cat >deb/DEBIAN/control <<'DESC'
Package: orion-ai
Version: 0.1.0
Architecture: all
Maintainer: Orion AI
Depends: default-jre | java17-runtime
Description: Orion AI desktop chat preview
 Native Swing client for the five Orion AI text models.
DESC
cat >deb/usr/bin/orion-ai <<'SH'
#!/bin/sh
exec java -cp '/usr/share/orion/*:/usr/share/orion' ai.orion.DesktopKt "$@"
SH
chmod 755 deb/usr/bin/orion-ai
cp ../../orion.png deb/usr/share/pixmaps/orion-ai.png
cat >deb/usr/share/applications/orion-ai.desktop <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=Orion AI
Exec=orion-ai
Icon=orion-ai
Categories=Network;Chat;
Terminal=false
DESKTOP
chmod -R a+rX deb
dpkg-deb --root-owner-group --build deb Orion-Debian.deb
mkdir -p windows/runtime
cp -rf "$JRE_WINDOWS/." windows/runtime/
cp ../desktop/launch.xml windows/
(cd windows;java -cp "$LAUNCH4J/*" net.sf.launch4j.Main launch.xml; zip -qr ../Orion-Windows-x64.zip Orion.exe lib runtime)
