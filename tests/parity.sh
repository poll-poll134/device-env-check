#!/usr/bin/env bash
# 双实现一致性校验：同一份采集数据，Kotlin（App）与 Python（CLI）的判定必须逐项相同。
# 用法: ./tests/parity.sh            # 用 PATH 里的 kotlinc
#       KOTLINC=/path/to/kotlinc ./tests/parity.sh
set -uo pipefail
cd "$(dirname "$0")/.."

KOTLINC="${KOTLINC:-kotlinc}"
FIX="tests/fixtures/probe-cloud-a53.txt"
[ -f "$FIX" ] || { echo "[FAIL] 缺少样本 $FIX"; exit 2; }
command -v "$KOTLINC" >/dev/null 2>&1 || { echo "[SKIP] 未找到 kotlinc，跳过 Kotlin 侧校验"; exit 0; }

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

echo "==> 编译 Kotlin 侧"
"$KOTLINC" -include-runtime -d "$TMP/parity.jar" \
    apk/src/com/dsh/probe/Scorer.kt tests/parity/ScorerMain.kt >"$TMP/kotlinc.log" 2>&1 || {
    echo "[FAIL] Kotlin 编译失败"; tail -5 "$TMP/kotlinc.log"; exit 2; }

java -jar "$TMP/parity.jar" "$FIX" > "$TMP/kotlin.json" 2>"$TMP/java.err" || {
    echo "[FAIL] Kotlin 运行失败"; tail -5 "$TMP/java.err"; exit 2; }

python3 - "$FIX" "$TMP/kotlin.json" <<'PY'
import json, sys
sys.path.insert(0, ".")
from score import evaluate, parse

kv = parse(sys.argv[1])
py = {cid: v for cid, _c, _n, v, _d in evaluate(kv)}
kt = json.load(open(sys.argv[2], encoding="utf-8"))

only_py = sorted(set(py) - set(kt))
only_kt = sorted(set(kt) - set(py))
diff = sorted(k for k in set(py) & set(kt) if py[k] != kt[k])

if only_py:
    print("[FAIL] 仅 Python 有:", only_py)
if only_kt:
    print("[FAIL] 仅 Kotlin 有:", only_kt)
if diff:
    print("[FAIL] 判定不一致:")
    for k in diff:
        print(f"    {k}: python={py[k]} kotlin={kt[k]}")
if only_py or only_kt or diff:
    sys.exit(1)
print(f"[PASS] 两套实现逐项一致（{len(py)} 项）")
PY
