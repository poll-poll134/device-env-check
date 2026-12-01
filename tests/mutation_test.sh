#!/usr/bin/env bash
# 变异测试：故意改坏 Python 侧一条判据，parity 必须失败。
# 用于证明 parity 不是“永远通过”的空门禁。
set -uo pipefail
cd "$(dirname "$0")/.."

KOTLINC="${KOTLINC:-kotlinc}"
command -v "$KOTLINC" >/dev/null 2>&1 || { echo "[SKIP] 未找到 kotlinc"; exit 0; }

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/repo"
for f in score.py mask.py deliver.py report_doc.py; do cp "$f" "$TMP/repo/"; done
cp -R apk tests "$TMP/repo/"
# parity.sh 依赖 scripts/kotlin_sources.py 提供编译源集合（单一事实来源）
cp -R scripts "$TMP/repo/"

# 变异：把 I05 的阈值从 >0 改成 >9999，A53 样本应因此从 HIT 变 MISS
python3 - "$TMP/repo/score.py" <<'PY'
import sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
old = 'lambda kv: num(kv.get("G_VSIM_PROP_COUNT")) > 0'
new = 'lambda kv: num(kv.get("G_VSIM_PROP_COUNT")) > 9999'
if old not in s:
    print("变异锚点未找到，测试无效"); sys.exit(3)
open(p, "w", encoding="utf-8").write(s.replace(old, new))
PY
[ $? -ne 0 ] && { echo "[FAIL] 无法注入变异"; exit 1; }

cd "$TMP/repo"
if KOTLINC="$KOTLINC" ./tests/parity.sh >"$TMP/out.log" 2>&1; then
  echo "[FAIL] 改坏了一条判据，parity 仍然通过 —— 门禁无效"
  tail -5 "$TMP/out.log"
  exit 1
fi
echo "[PASS] 变异被 parity 捕获"
grep -E "判定不一致|FAIL" "$TMP/out.log" | head -3
