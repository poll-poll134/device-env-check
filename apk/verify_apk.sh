#!/usr/bin/env bash
# 校验 APK 安全属性：debuggable、包名、SDK、ABI、签名来源
set -uo pipefail
cd "$(dirname "$0")/.."

APK="${1:?用法: ./apk/verify_apk.sh <apk> [dev|release]}"
VARIANT="${2:-dev}"
SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:-$HOME/Library/Android/sdk}}"
# 与 build_apk.sh 用同一套探测逻辑，避免版本错配
BT="${BUILD_TOOLS:-$(ls -d "$SDK"/build-tools/* 2>/dev/null | sort -V | tail -1)}"
[ -n "$BT" ] && [ -x "$BT/aapt2" ] || { echo "[FAIL] 找不到 build-tools（SDK=${SDK}）"; exit 2; }
BAD="$("$BT/aapt2" dump badging "$APK" 2>/dev/null)"
FAIL=0
chk() { if [ "$1" = "1" ]; then echo "  PASS  $2"; else echo "  FAIL  $2"; FAIL=$((FAIL+1)); fi; }

echo "==> APK 安全属性（${VARIANT}）"
if [ "$VARIANT" = "release" ]; then
  chk "$(echo "$BAD" | grep -q "application-debuggable" && echo 0 || echo 1)" "非 debuggable"
else
  # dev 变体允许 debuggable（用于「调试构建反例」，#162）；正式包必须拒绝
  echo "  INFO  开发构建允许 debuggable（不得作为正式交付）"
fi
chk "$(echo "$BAD" | grep -q "package: name='com.dsh.probe'" && echo 1 || echo 0)" "包名 com.dsh.probe"
chk "$(echo "$BAD" | grep -q "minSdkVersion:'29'" && echo 1 || echo 0)" "minSdk 29"
chk "$(echo "$BAD" | grep -q "native-code:.*arm64-v8a" && echo 1 || echo 0)" "包含 arm64-v8a"

SIGN="$("$BT/apksigner" verify --print-certs "$APK" 2>&1)"
chk "$(echo "$SIGN" | grep -q "certificate SHA-256" && echo 1 || echo 0)" "已签名"
if [ "$VARIANT" = "release" ]; then
  chk "$(echo "$SIGN" | grep -qi "android debug" && echo 0 || echo 1)" "未使用 debug 证书"
else
  echo "  INFO  开发构建，使用本机 debug 证书，不得作为正式交付"
fi

echo
[ "$FAIL" -eq 0 ] && { echo "[PASS] APK 校验通过"; exit 0; }
echo "[FAIL] $FAIL 项未通过"; exit 1
