#!/usr/bin/env bash
# package.sh —— 检测 → 报告 → 打包交付
#
#   ./package.sh <serial>                 # 完整流程并打包
#   ./package.sh <serial> --no-install    # 设备已装探针
#   ./package.sh <serial> --with-tooling  # 连同探针与脚本一起打包
#
# 产出：deliver-<机型>-<时间>.zip
set -uo pipefail
cd "$(dirname "$0")"

DEV=""
ARGS=()
WITH_TOOLING=0
for a in "$@"; do
  case "$a" in
    --with-tooling) WITH_TOOLING=1 ;;
    *) ARGS+=("$a"); [ -z "$DEV" ] && DEV="$a" ;;
  esac
done
[ -z "$DEV" ] && { echo "用法: ./package.sh <serial> [--no-install] [--with-tooling]"; exit 2; }

echo "==> 执行检测"
RC=0
./hunt.sh "${ARGS[@]}" || RC=$?

OUT="$(ls -d out/*/ | tail -1)"
[ -f "${OUT}report.md" ] || { echo "[FAIL] 未生成报告，中止打包"; exit 2; }

SAFE="$(python3 -c "import json,re,sys;m=json.load(open(sys.argv[1])).get('model','device');print(re.sub(r'[^A-Za-z0-9._-]','_',m).strip('_') or 'device')" "${OUT}score-zero.json")"
STAMP="$(date +%Y%m%d-%H%M%S)"
PKG="deliver-${SAFE}-${STAMP}"

rm -rf "$PKG"
mkdir -p "$PKG/data"

cp "${OUT}report.md"        "$PKG/02-redblue-report.md"
cp 判别力报告.md             "$PKG/01-discrimination.md"
cp "${OUT}probe-zero.txt"   "$PKG/03-raw-data.txt"
cp "${OUT}score-zero.json"  "$PKG/data/score.json"
cp "${OUT}validate.log"     "$PKG/data/validate.log"        2>/dev/null
cp "${OUT}camera.txt"       "$PKG/data/camera.txt"          2>/dev/null
cp "${OUT}discriminate.md"  "$PKG/data/discriminate-full.md" 2>/dev/null

python3 make_readme.py "$PKG" "${OUT}score-zero.json" >/dev/null

if [ "$WITH_TOOLING" -eq 1 ]; then
  mkdir -p "$PKG/tooling"
  cp apk/out/signed.apk "$PKG/tooling/probe.apk" 2>/dev/null
  cp run.sh hunt.sh score.py report_doc.py compare_multi.py validate.py make_readme.py "$PKG/tooling/" 2>/dev/null
  cp -r baselines "$PKG/tooling/" 2>/dev/null
  echo "==> 已附工具（probe.apk + 脚本 + 基线）"
fi

python3 - "$PKG" <<'PY'
import os, sys, zipfile
pkg = sys.argv[1]
with zipfile.ZipFile(pkg + ".zip", "w", zipfile.ZIP_DEFLATED) as z:
    for root, _, files in os.walk(pkg):
        for f in files:
            full = os.path.join(root, f)
            z.write(full, os.path.relpath(full, "."))
print("zipped")
PY
rm -rf "$PKG"

echo
echo "==> 交付包：${PKG}.zip  ($(du -h "${PKG}.zip" | cut -f1))"
exit "$RC"
