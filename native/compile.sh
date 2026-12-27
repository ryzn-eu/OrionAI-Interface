#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
: "${KOTLIN_LIB:?Gradle 8.12.1 lib directory}" "${JSON_JAR:?org.json 20250517 jar}" "${SDK:?Android SDK platform 35 directory}" "${BUILD_TOOLS:?Android SDK build tools 35 directory}"
mkdir -p build/assets build/dex
cp resources/*.txt build/assets/
node --input-type=module -e 'import {core} from "../i18n/core.js";console.log(JSON.stringify(core))' >build/assets/labels.json
stdlib=$KOTLIN_LIB/kotlin-stdlib-2.0.21.jar
compile(){ java -cp "$KOTLIN_LIB/*" org.jetbrains.kotlin.cli.jvm.K2JVMCompiler -no-stdlib -no-reflect -jvm-target 1.8 -cp "$stdlib:$1" shared/Orion.kt "$2" -d "$3"; }
compile "$JSON_JAR" desktop/src/main/kotlin/Desktop.kt build/desktop.jar
compile "$SDK/android.jar" android/src/main/kotlin/MainActivity.kt build/android.jar
"$BUILD_TOOLS/d8" --min-api 26 --lib "$SDK/android.jar" --output build/dex build/android.jar "$stdlib"
"$BUILD_TOOLS/aapt2" link -I "$SDK/android.jar" --manifest android/src/main/AndroidManifest.xml -A build/assets -o build/unsigned.apk
(cd build/dex; zip -q -j ../unsigned.apk classes*.dex)
"$BUILD_TOOLS/zipalign" -f -p 4 build/unsigned.apk build/aligned.apk
if [[ ! -e build/debug.jks ]];then
 keytool -genkeypair -keystore build/debug.jks -storepass android -keypass android -alias androiddebugkey -dname 'CN=Orion Debug' -keyalg RSA -keysize 2048 -validity 3650
fi
"$BUILD_TOOLS/apksigner" sign --ks build/debug.jks --ks-pass pass:android --out build/Orion-test.apk build/aligned.apk
"$BUILD_TOOLS/apksigner" verify --verbose build/Orion-test.apk
