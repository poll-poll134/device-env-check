#!/usr/bin/env bash
# multiround.sh —— 同一设备连续多轮测量（#45 稳定性）
#
# 用途：在同一规则版本下重复采集，交给 scripts/stability.py 逐判据比较抖动。
# 只做零权限基线轮（不改变设备授权状态），每轮输出到独立目录。
#
# 用法：
#   ./scripts/multiround.sh <serial> [轮数] [输出根目录]
#   例：./scripts/multiround.sh 183.62.127.90:3878 3 /tmp/stability
set -euo pipefail
cd "$(dirname "$0")/.."

SERIAL="${1:?用法: ./scripts/multiround.sh <serial> [轮数] [输出根目录]}"
ROUNDS="${2:-3}"
ROOT="${3:-/tmp/stability-$(date +%Y%m%d-%H%M%S)}"
PKG=com.dsh.probe
ACT=$PKG/.MainActivity
PROBE_DEV="/sdcard/Android/data/$PKG/files/probe.txt"
ADB="${ADB:-adb}"

mkdir -p "$ROOT"
echo "==> 设备 ${SERIAL}，${ROUNDS} 轮，输出 ${ROOT}"

APK=""
for cand in apk/out/app-release.apk apk/out/app-dev.apk; do
  [ -f "$cand" ] && { APK="$cand"; break; }
done
if [ -n "$APK" ]; then
  echo "==> 安装 ${APK}"
  "$ADB" -s "${SERIAL}" install -r "${APK}" >/dev/null 2>&1 || {
    echo "[FAIL] 安装失败（可能需要先卸载）"; exit 2; }
fi

for i in $(seq 1 "$ROUNDS"); do
  OUT="$ROOT/round-$i"
  mkdir -p "$OUT"
  for p in READ_PHONE_STATE READ_PHONE_NUMBERS ACCESS_FINE_LOCATION \
           ACCESS_COARSE_LOCATION BLUETOOTH_CONNECT CAMERA; do
    "$ADB" -s "${SERIAL}" shell pm revoke "$PKG" "android.permission.$p" >/dev/null 2>&1 || true
  done
  "$ADB" -s "${SERIAL}" shell am force-stop "$PKG" >/dev/null 2>&1 || true
  "$ADB" -s "${SERIAL}" shell rm -f "$PROBE_DEV" >/dev/null 2>&1 || true
  "$ADB" -s "${SERIAL}" shell am start -W -n "$ACT" --ez auto true >/dev/null 2>&1
  ok=0
  for t in $(seq 1 45); do
    if "$ADB" -s "${SERIAL}" shell test -s "$PROBE_DEV" 2>/dev/null; then ok=1; break; fi
    sleep 1
  done
  [ "$ok" = "1" ] || { echo "[FAIL] 第 $i 轮没有产出探针文件"; exit 3; }
  "$ADB" -s "${SERIAL}" shell cat "$PROBE_DEV" > "$OUT/probe-zero.txt" 2>/dev/null
  # score.py 在有命中时返回 1（对 CI 是信号）；多轮采集不应因此中断
  python3 score.py "$OUT/probe-zero.txt" --json "$OUT/score-zero.json" >/dev/null 2>&1 || true
  python3 - "$OUT" <<'PY'
import json, sys, os
d = json.load(open(os.path.join(sys.argv[1], "score-zero.json")))
print(f"    第 {os.path.basename(sys.argv[1])}: 分数 {d['score']} 命中 {d['hit']}/{d['total']} "
      f"指纹 {d['ruleset']['fingerprint']}")
PY
done

echo "==> 稳定性分析"
python3 scripts/stability.py "$ROOT"/round-*/score-zero.json
echo "==> 结果目录：${ROOT}"
