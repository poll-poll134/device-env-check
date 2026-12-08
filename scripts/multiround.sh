#!/usr/bin/env bash
# multiround.sh —— 同一设备连续多轮测量（#45 稳定性）
#
# 用途：在同一规则版本下重复采集，交给 scripts/stability.py 逐判据比较抖动。
# 只做零权限基线轮（不改变设备授权状态），每轮输出到独立目录。
#
# 用法：
#   ./scripts/multiround.sh <serial> [轮数] [输出根目录] [--capabilities] [--runtime-integrity] [--continuity] [--artifact-identity]
#   例：./scripts/multiround.sh 192.0.2.10:3878 3 /tmp/stability
#       ./scripts/multiround.sh 192.0.2.10:3878 3 /tmp/ri --runtime-integrity
set -euo pipefail
cd "$(dirname "$0")/.."

POS=()
CAPABILITIES=""
RUNTIME_INTEGRITY=""
for arg in "$@"; do
  case "$arg" in
    --capabilities) CAPABILITIES=1 ;;
    --runtime-integrity) RUNTIME_INTEGRITY=1 ;;
    --continuity) CONTINUITY=1 ;;
    --artifact-identity) ARTIFACT_IDENTITY=1 ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    *) POS+=("$arg") ;;
  esac
done
SERIAL="${POS[0]:?用法: ./scripts/multiround.sh <serial> [轮数] [输出根目录] [--capabilities] [--runtime-integrity] [--continuity] [--artifact-identity]}"
ROUNDS="${POS[1]:-3}"
ROOT="${POS[2]:-/tmp/stability-$(date +%Y%m%d-%H%M%S)}"
CONTINUITY="${CONTINUITY:-}"
ARTIFACT_IDENTITY="${ARTIFACT_IDENTITY:-}"
AUTO="--ez auto true"
[ -n "$CAPABILITIES" ] && AUTO="$AUTO --ez capabilities true"
[ -n "$RUNTIME_INTEGRITY" ] && AUTO="$AUTO --ez runtime_integrity true"
[ -n "$CONTINUITY" ] && AUTO="$AUTO --ez environment_continuity true"
[ -n "$ARTIFACT_IDENTITY" ] && AUTO="$AUTO --ez artifact_identity true"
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
  # 复用输出目录时必须清理旧结果，否则历史轮次会混入稳定性分析（Codex P2）
  rm -rf "$OUT"
  mkdir -p "$OUT"
  for p in READ_PHONE_STATE READ_PHONE_NUMBERS ACCESS_FINE_LOCATION \
           ACCESS_COARSE_LOCATION BLUETOOTH_CONNECT CAMERA; do
    "$ADB" -s "${SERIAL}" shell pm revoke "$PKG" "android.permission.$p" >/dev/null 2>&1 || true
  done
  "$ADB" -s "${SERIAL}" shell am force-stop "$PKG" >/dev/null 2>&1 || true
  "$ADB" -s "${SERIAL}" shell rm -f "$PROBE_DEV" >/dev/null 2>&1 || true
  "$ADB" -s "${SERIAL}" shell am start -W -n "$ACT" $AUTO >/dev/null 2>&1
  ok=0
  for t in $(seq 1 45); do
    if "$ADB" -s "${SERIAL}" shell test -s "$PROBE_DEV" 2>/dev/null; then ok=1; break; fi
    sleep 1
  done
  [ "$ok" = "1" ] || { echo "[FAIL] 第 $i 轮没有产出探针文件"; exit 3; }
  "$ADB" -s "${SERIAL}" shell cat "$PROBE_DEV" > "$OUT/probe-zero.txt" 2>/dev/null
  if [ -n "$CONTINUITY" ] && ! grep -q '^EC_' "$OUT/probe-zero.txt"; then
    echo "    [WARN] 第 $i 轮未输出 EC_*：APK 可能不支持 --continuity（需 ≥ 1.23.0）"
  fi
  if [ -n "$RUNTIME_INTEGRITY" ] && ! grep -q '^RI_' "$OUT/probe-zero.txt"; then
    echo "    [WARN] 第 $i 轮未输出 RI_*：APK 可能不支持 --runtime-integrity（需 ≥ 1.20.0）"
  fi
  if [ -n "$CAPABILITIES" ] && ! grep -q '^PROBE_OPT_IN=1' "$OUT/probe-zero.txt"; then
    echo "    [WARN] 第 $i 轮未标记 PROBE_OPT_IN：APK 可能不支持 --capabilities"
  fi
  # score.py 在有命中时返回 1（对 CI 是信号），仅放行 1；其它错误必须中断（Codex P2）
  set +e
  python3 score.py "$OUT/probe-zero.txt" --json "$OUT/score-zero.json" >/dev/null 2>&1
  rc=$?
  set -e
  if [ "$rc" -ne 0 ] && [ "$rc" -ne 1 ]; then
    echo "[FAIL] 第 $i 轮评分失败（exit=${rc}），不读取任何旧结果"
    exit 4
  fi
  [ -s "$OUT/score-zero.json" ] || { echo "[FAIL] 第 $i 轮没有生成 score JSON"; exit 4; }
  python3 - "$OUT" <<'PY'
import json, sys, os
d = json.load(open(os.path.join(sys.argv[1], "score-zero.json")))
print(f"    第 {os.path.basename(sys.argv[1])}: 分数 {d['score']} 命中 {d['hit']}/{d['total']} "
      f"指纹 {d['ruleset']['fingerprint']}")
PY
done

echo "==> 稳定性分析"
# 只分析本次运行的轮次，避免 ROOT 复用时混入历史（Codex P2）
ROUND_FILES=()
for i in $(seq 1 "$ROUNDS"); do ROUND_FILES+=("$ROOT/round-$i/score-zero.json"); done
python3 scripts/stability.py "${ROUND_FILES[@]}"
echo "==> 结果目录：${ROOT}"
