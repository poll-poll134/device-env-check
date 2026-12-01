#!/usr/bin/env bash
# 双实现一致性：遍历全部样本，比对 ID 集合、判定、计分分母、命中数与指数。
set -uo pipefail
cd "$(dirname "$0")/.."

KOTLINC="${KOTLINC:-kotlinc}"
if ! command -v "$KOTLINC" >/dev/null 2>&1; then
  if [ -n "${CI:-}" ]; then echo "[FAIL] CI 环境必须有 kotlinc"; exit 1; fi
  echo "[SKIP] 未找到 kotlinc（本地可用 KOTLINC=... 指定）"; exit 0
fi

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT

echo "==> 编译 Kotlin 侧"
"$KOTLINC" -include-runtime -d "$TMP/parity.jar" \
    apk/src/com/dsh/probe/BuildInfo.kt apk/src/com/dsh/probe/JudgeKeys.kt apk/src/com/dsh/probe/Sensitive.kt \
    apk/src/com/dsh/probe/Scorer.kt apk/src/com/dsh/probe/Consistency.kt \
    apk/src/com/dsh/probe/Suggestions.kt apk/src/com/dsh/probe/CapabilityResult.kt \
    apk/src/com/dsh/probe/SensorCapability.kt apk/src/com/dsh/probe/CameraCapability.kt \
    apk/src/com/dsh/probe/CodecAudioCapability.kt \
    tests/parity/ScorerMain.kt >"$TMP/kotlinc.log" 2>&1 || {
    echo "[FAIL] Kotlin 编译失败"; tail -8 "$TMP/kotlinc.log"; exit 2; }

FAILS=0
for FIX in tests/fixtures/probe-*.txt; do
  [ -f "$FIX" ] || continue
  NAME="$(basename "$FIX")"
  java -jar "$TMP/parity.jar" "$FIX" > "$TMP/kt.json" 2>"$TMP/java.err" || {
    echo "  [FAIL] $NAME Kotlin 运行失败"; tail -3 "$TMP/java.err"; FAILS=$((FAILS+1)); continue; }
  if python3 tests/parity_cmp.py "$FIX" "$TMP/kt.json"; then
    echo "  [PASS] $NAME"
  else
    echo "  [FAIL] $NAME"; FAILS=$((FAILS+1))
  fi
done

echo
[ "$FAILS" -eq 0 ] && { echo "[PASS] 全部样本双实现一致"; exit 0; }
echo "[FAIL] $FAILS 个样本不一致"; exit 1
