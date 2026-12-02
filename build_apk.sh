#!/usr/bin/env bash
# build_apk.sh —— 编译探针 APK
set -euo pipefail
VARIANT="dev"
for a in "$@"; do
  case "$a" in
    --variant) shift; VARIANT="$1" ;;
    --variant=*) VARIANT="${a#*=}" ;;
  esac
done
case "$VARIANT" in
  dev|release) ;;
  *) echo "用法: ./build_apk.sh [--variant dev|release]"; exit 2 ;;
esac

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

ANDROID_HOME="${ANDROID_HOME:-$HOME/Library/Android/sdk}"
BT="$(ls -d "$ANDROID_HOME"/build-tools/* 2>/dev/null | sort -V | tail -1)"
JAR="$ANDROID_HOME/platforms/android-34/android.jar"
KS="${KS:-$HOME/.android/debug.keystore}"   # 仅 dev 构建使用

[ -x "$BT/aapt2" ] || { echo "找不到 aapt2（ANDROID_HOME=${ANDROID_HOME}）"; exit 1; }
[ -f "$JAR" ]      || { echo "找不到 android.jar: ${JAR}"; exit 1; }

cd apk
# 只清理中间产物，保留已构建的 app-*.apk：切换 --variant 不应删掉另一个变体的产物
rm -rf out/classes out/kotlin out/base.apk out/unsigned.apk out/signed.apk out/aligned.apk
mkdir -p out/classes out/dex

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
# dev 变体额外编译 Gate 采集/判定代码，用于在设备上验证 SDK 的真实采集路径；
# release 变体不包含，保持交付 APK 与证据口径不变
GATE_SRC=""
if [ "$VARIANT" = "dev" ]; then
  GATE_SRC="$(ls ../gate/src/com/yourco/gate/*.kt 2>/dev/null | tr '\n' ' ')"
  [ -n "$GATE_SRC" ] || { echo "[FAIL] dev 变体需要 gate 源码：../gate/src/com/yourco/gate/*.kt"; exit 2; }
fi
"$KOTLINC" -classpath "$JAR:out/classes" -jvm-target 11 -d out/kotlin src/com/dsh/probe/*.kt $GATE_SRC 2>&1 | grep -v "^warning:" | head -20 || true

# Java 依赖 Kotlin 时，第一遍会失败；Kotlin 编完再编一次 Java
if [ "$java_ok" -ne 1 ]; then
  javac --release 11 -classpath "$JAR:out/kotlin" -d out/classes src/com/dsh/probe/*.java
fi

echo "[3/6] d8"
"$BT/d8" --release --min-api 29 --lib "$JAR" --output out/dex \
  $(find out/classes out/kotlin -name '*.class') "$KSTD"

echo "[4/6] aapt2 link"
# dev 变体额外标记 debuggable，用于「调试构建反例」（#162 C）：正式包绝不带该标记
AAPT_DEBUG=""
[ "$VARIANT" = "dev" ] && AAPT_DEBUG="--debug-mode"
"$BT/aapt2" link -o out/base.apk -I "$JAR" --manifest AndroidManifest.xml \
    --min-sdk-version 29 --target-sdk-version 34 $AAPT_DEBUG

echo "[5/6] package"
cd out
cp base.apk unsigned.apk
zip -q -j unsigned.apk dex/classes.dex
zip -q -r unsigned.apk lib
"$BT/zipalign" -f -p 4 unsigned.apk aligned.apk

echo "[6/6] sign ($VARIANT)"
if [ "$VARIANT" = "release" ]; then
  : "${RELEASE_KEYSTORE:?正式构建需要 RELEASE_KEYSTORE（受控密钥库路径）}"
  : "${RELEASE_KEY_ALIAS:?正式构建需要 RELEASE_KEY_ALIAS}"
  : "${RELEASE_STORE_PASS:?正式构建需要 RELEASE_STORE_PASS}"
  : "${RELEASE_KEY_PASS:?正式构建需要 RELEASE_KEY_PASS}"
  "$BT/apksigner" sign --ks "$RELEASE_KEYSTORE" --ks-pass "pass:$RELEASE_STORE_PASS" \
      --key-pass "pass:$RELEASE_KEY_PASS" --ks-key-alias "$RELEASE_KEY_ALIAS" \
      --out signed.apk aligned.apk
  OUT_NAME="app-release.apk"
else
  # 开发构建：使用本机 debug keystore，产物明确标注为 dev，不作为正式交付
  [ -f "$KS" ] || { echo "[FAIL] 开发构建需要 debug keystore：$KS"; exit 2; }
  "$BT/apksigner" sign --ks "$KS" --ks-pass pass:android --key-pass pass:android \
      --ks-key-alias androiddebugkey --out signed.apk aligned.apk
  OUT_NAME="app-dev.apk"
fi

cp -f signed.apk "$OUT_NAME"
bash "$ROOT/apk/verify_apk.sh" "$ROOT/apk/out/$OUT_NAME" "$VARIANT" || { echo "[FAIL] APK 安全属性校验未通过"; exit 2; }

# 构建记录：把「哪个 commit 构建了哪个 APK」固定下来，供证据链路校验
COMMIT="$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo unknown)"
SHA="$(shasum -a 256 "$OUT_NAME" | cut -d' ' -f1)"
cat > "${OUT_NAME}.buildinfo" <<EOF
{"commit": "${COMMIT}", "variant": "${VARIANT}", "apk": "${OUT_NAME}", "apk_sha256": "${SHA}", "built_at": "$(date -u +%Y-%m-%dT%H:%M:%SZ)"}
EOF

echo "OK -> apk/out/${OUT_NAME} ($(du -h "$OUT_NAME" | cut -f1)，${VARIANT})"
echo "     buildinfo: apk/out/${OUT_NAME}.buildinfo (commit ${COMMIT:0:7})"
