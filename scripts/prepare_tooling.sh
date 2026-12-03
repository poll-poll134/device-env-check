#!/usr/bin/env bash
# prepare_tooling.sh —— 准备自包含的工具包目录（供 package.sh --with-tooling 与测试复用）
#
#   ./scripts/prepare_tooling.sh <目标目录> [探针 APK]
#
# 保证解包后直接可用：
#   - 复制全部根目录脚本（score.py 依赖 mask.py、report_doc 依赖 redblue_doc.py）
#   - 复制 scripts/ 与 baselines/
#   - 若给了 APK，放到 run.sh 默认查找位（apk/out/app-release.apk）
set -euo pipefail
cd "$(dirname "$0")/.."

TARGET="${1:-}"
APK="${2:-}"
[ -n "$TARGET" ] || { echo "用法: ./scripts/prepare_tooling.sh <目标目录> [探针 APK]"; exit 2; }

mkdir -p "$TARGET"
cp ./*.py run.sh hunt.sh "$TARGET/"
mkdir -p "$TARGET/scripts"
# 只带**面向使用者的分析脚本**；开发/审计脚本需要 git 仓库或 docs/evidence，不随包
for f in score_model_preview.py signal_durability.py stability.py; do
  cp "scripts/$f" "$TARGET/scripts/"
done
cp -r baselines "$TARGET/"
# score.py 的证据覆盖度依赖 docs/collect-key-map.json（#44）；预览依赖 rule-families.json
mkdir -p "$TARGET/docs"
cp docs/collect-key-map.json "$TARGET/docs/"
cp docs/rule-families.json "$TARGET/docs/"
if [ -n "$APK" ] && [ -f "$APK" ]; then
  mkdir -p "$TARGET/apk/out"
  cp "$APK" "$TARGET/apk/out/app-release.apk"
fi
echo "工具包已准备：$TARGET"
