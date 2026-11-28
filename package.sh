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
SENTINEL="$(mktemp -t pkgstamp)"
RC=0
./hunt.sh "${ARGS[@]}" || RC=$?
# 退出码：0 健康 / 1 设备有问题（正常结果）/ 2 环境或设备不可用 / 3 报告一致性失败
if [ "$RC" -ge 2 ]; then
  echo "[FAIL] 检测流程失败（exit=${RC}），不打包"
  rm -f "$SENTINEL"
  exit "$RC"
fi

# 只认本次运行新建的目录，避免把上次的旧报告当成本次产出
OUT="$(find out -maxdepth 1 -mindepth 1 -type d -newer "$SENTINEL" 2>/dev/null | sort | tail -1)"
[ -n "$OUT" ] && [ -d "$OUT" ] || { echo "[FAIL] 未找到本次运行目录，不打包"; rm -f "$SENTINEL"; exit 2; }
OUT="$OUT/"

need="report.md score-zero.json probe-zero.txt discriminate.md validate.log"
for f in $need; do
  [ -f "$OUT$f" ] || { echo "[FAIL] 缺少 ${f}，不打包"; rm -f "$SENTINEL"; exit 2; }
  [ "$OUT$f" -nt "$SENTINEL" ] || { echo "[FAIL] $f 不是本次生成，不打包"; rm -f "$SENTINEL"; exit 2; }
done
rm -f "$SENTINEL"

SAFE="$(python3 -c "import json,re,sys;m=json.load(open(sys.argv[1])).get('model','device');print(re.sub(r'[^A-Za-z0-9._-]','_',m).strip('_') or 'device')" "${OUT}score-zero.json")"
STAMP="$(date +%Y%m%d-%H%M%S)"
PKG="deliver-${SAFE}-${STAMP}"

rm -rf "$PKG"
mkdir -p "$PKG/data"

cp "${OUT}report.md"        "$PKG/02-redblue-report.md"
cp "${OUT}discriminate.md"  "$PKG/01-discrimination.md"
# 交付包里的原始数据一律脱敏；完整原始数据只留在 out/ 本地
python3 deliver.py "${OUT}probe-zero.txt" "$PKG/03-raw-data.txt" >/dev/null
# 整个交付包目录一起校验（含 data/ 下的 score.json 等），避免漏扫
python3 deliver.py --check "$PKG" >/dev/null || {
  echo "[FAIL] 交付包含明文敏感值，拒绝打包"; rm -rf "$PKG"; exit 2; }
cp "${OUT}score-zero.json"  "$PKG/data/score.json"
cp "${OUT}validate.log"     "$PKG/data/validate.log"
cp "${OUT}camera.txt"       "$PKG/data/camera.txt"          2>/dev/null
cp "${OUT}discriminate.md"  "$PKG/data/discriminate-full.md"

python3 make_readme.py "$PKG" "${OUT}score-zero.json" >/dev/null

if [ "$WITH_TOOLING" -eq 1 ]; then
  mkdir -p "$PKG/tooling"
  for cand in apk/out/app-release.apk apk/out/app-dev.apk; do
    [ -f "$cand" ] && { cp "$cand" "$PKG/tooling/probe.apk"; break; }
  done
  # 工具包必须自包含：score.py 依赖 mask.py，report_doc 依赖 redblue_doc.py，
  # 分析工具矩阵/趋势/稳定性也要能直接用，因此复制全部根目录脚本 + scripts/ + baselines
  cp ./*.py run.sh hunt.sh "$PKG/tooling/"
  mkdir -p "$PKG/tooling/scripts"
  cp scripts/*.py scripts/*.sh "$PKG/tooling/scripts/"
  cp -r baselines "$PKG/tooling/"
  # 让解包后的 run.sh 开箱可用：探针放到它默认查找的位置
  mkdir -p "$PKG/tooling/apk/out"
  cp "$PKG/tooling/probe.apk" "$PKG/tooling/apk/out/app-release.apk"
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
