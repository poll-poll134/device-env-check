#!/usr/bin/env bash
# 交付物敏感值扫描：任意交付路径都不得残留明文设备标识
set -uo pipefail
cd "$(dirname "$0")/.."

FIX="tests/canary/probe-canary.txt"
CANARIES="***REMOVED*** 310150123456789 89860012345678901234 13800001111 canary0123456789 CANARYSN0001 11:22:33:44:55:66 aa:bb:cc:dd:ee:ff CANARYOAID0123456789 CanaryPhoneXYZ CANARYSERIAL42"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
fails=0

scan() {
  local label="$1" file="$2"
  for c in $CANARIES; do
    if grep -qF "$c" "$file" 2>/dev/null; then
      echo "  [FAIL] $label 含明文: $c"
      fails=$((fails+1))
    fi
  done
}

echo "==> Python 交付路径"
python3 score.py "$FIX" --json "$TMP/score.json" --md "$TMP/score.md" >/dev/null 2>&1 || true
python3 report_doc.py "$FIX" "$TMP/score.json" "$TMP/report.md" >/dev/null 2>&1
python3 deliver.py "$FIX" "$TMP/raw.txt" >/dev/null 2>&1
scan "score.json" "$TMP/score.json"
scan "report.md"  "$TMP/report.md"
scan "raw.txt"    "$TMP/raw.txt"

echo "==> Kotlin 交付路径"
KOTLINC="${KOTLINC:-kotlinc}"
if command -v "$KOTLINC" >/dev/null 2>&1; then
  if "$KOTLINC" -include-runtime -d "$TMP/canary.jar" \
       apk/src/com/dsh/probe/JudgeKeys.kt apk/src/com/dsh/probe/Sensitive.kt apk/src/com/dsh/probe/Scorer.kt \
       apk/src/com/dsh/probe/BuildInfo.kt apk/src/com/dsh/probe/Scorer.kt \
       apk/src/com/dsh/probe/Consistency.kt apk/src/com/dsh/probe/Suggestions.kt apk/src/com/dsh/probe/CapabilityResult.kt apk/src/com/dsh/probe/SensorCapability.kt apk/src/com/dsh/probe/CameraCapability.kt apk/src/com/dsh/probe/CodecAudioCapability.kt \
       apk/src/com/dsh/probe/ReportContent.kt tests/canary/CanaryMain.kt >"$TMP/kt.log" 2>&1; then
    # 1) 生产交付包内容（ReportContent.buildFiles）不得含明文
    java -jar "$TMP/canary.jar" "$FIX" files > "$TMP/kotlin-files.txt" 2>>"$TMP/kt.log"
    scan "kotlin-deliver" "$TMP/kotlin-files.txt"
    # 2) 评分明细不得含明文
    java -jar "$TMP/canary.jar" "$FIX" detail > "$TMP/kotlin-detail.txt" 2>>"$TMP/kt.log"
    scan "kotlin-detail" "$TMP/kotlin-detail.txt"
    # 3) 与 Python 脱敏逐行一致（#20）
    java -jar "$TMP/canary.jar" "$FIX" mask > "$TMP/kotlin-mask.txt" 2>>"$TMP/kt.log"
    python3 tests/canary_cmp.py "$FIX" "$TMP/kotlin-mask.txt" || fails=$((fails+1))
  else
    echo "  [FAIL] Kotlin 编译失败"; tail -3 "$TMP/kt.log"; fails=$((fails+1))
  fi
else
  echo "  [SKIP] 未找到 kotlinc"
  [ -n "${CI:-}" ] && { echo "  [FAIL] CI 必须有 kotlinc"; fails=$((fails+1)); }
fi

echo
if [ "$fails" -eq 0 ]; then echo "[PASS] 所有交付物均无明文敏感值"; exit 0; fi
echo "[FAIL] $fails 处泄露"; exit 1
