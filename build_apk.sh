#!/usr/bin/env bash
# build_apk.sh —— 编译探针 APK
set -euo pipefail

cd "$(dirname "$0")"

ANDROID_HOME="${ANDROID_HOME:-$HOME/Library/Android/sdk}"
BT="$(ls -d "$ANDROID_HOME"/build-tools/* 2>/dev/null | sort -V | tail -1)"
JAR="$ANDROID_HOME/platforms/android-34/android.jar"
KS="${KS:-$HOME/.android/debug.keystore}"

[ -x "$BT/aapt2" ] || { echo "找不到 aapt2（ANDROID_HOME=$ANDROID_HOME）"; exit 1; }
[ -f "$JAR" ]      || { echo "找不到 android.jar: $JAR"; exit 1; }
[ -f "$KS" ]       || { echo "找不到 debug keystore: $KS"; exit 1; }

cd apk
rm -rf out && mkdir -p out/classes out/dex

NDK="$(ls -d "$ANDROID_HOME"/ndk/* 2>/dev/null | sort -V | tail -1)"
CC="$NDK/toolchains/llvm/prebuilt/darwin-x86_64/bin/aarch64-linux-android29-clang"

echo "[0/6] 原生库"
[ -x "$CC" ] || { echo "找不到 NDK clang: $CC"; exit 1; }
mkdir -p out/lib/arm64-v8a
"$CC" -shared -fPIC -O2 -o out/lib/arm64-v8a/librawprobe.so jni/rawprobe.c

KOTLINC="/Applications/Android Studio.app/Contents/plugins/Kotlin/kotlinc/bin/kotlinc"
KSTD="/Applications/Android Studio.app/Contents/plugins/Kotlin/kotlinc/lib/kotlin-stdlib.jar"

echo "[1/6] javac"
rm -rf out/classes out/kotlin
java_ok=0
javac --release 11 -classpath "$JAR" -d out/classes src/com/dsh/probe/*.java 2>/tmp/javac1.log && java_ok=1

echo "[2/6] kotlinc"
[ -x "$KOTLINC" ] || { echo "找不到 kotlinc"; exit 1; }
"$KOTLINC" -classpath "$JAR:out/classes" -jvm-target 11 -d out/kotlin src/com/dsh/probe/*.kt 2>&1 | grep -v "^warning:" | head -20 || true

# Java 依赖 Kotlin 时，第一遍会失败；Kotlin 编完再编一次 Java
if [ "$java_ok" -ne 1 ]; then
  javac --release 11 -classpath "$JAR:out/kotlin" -d out/classes src/com/dsh/probe/*.java
fi

echo "[3/6] d8"
"$BT/d8" --release --min-api 29 --lib "$JAR" --output out/dex \
  $(find out/classes out/kotlin -name '*.class') "$KSTD"

echo "[4/6] aapt2 link"
"$BT/aapt2" link -o out/base.apk -I "$JAR" --manifest AndroidManifest.xml \
    --min-sdk-version 29 --target-sdk-version 34

echo "[5/6] package"
cd out
cp base.apk unsigned.apk
zip -q -j unsigned.apk dex/classes.dex
zip -q -r unsigned.apk lib
"$BT/zipalign" -f -p 4 unsigned.apk aligned.apk

echo "[6/6] sign"
"$BT/apksigner" sign --ks "$KS" --ks-pass pass:android --key-pass pass:android \
    --ks-key-alias androiddebugkey --out signed.apk aligned.apk

echo "OK -> apk/out/signed.apk ($(du -h signed.apk | cut -f1))"
