#!/usr/bin/env bash
# hunt.sh —— 对任意一台云机，一条命令出「判别力报告」
#
#   ./hunt.sh <serial>                 # 首次会安装探针
#   ./hunt.sh <serial> --no-install    # 已装过
#   ./hunt.sh <serial> --granted       # 额外跑授权轮（含相机）
#
# 依赖 baselines/*.json（真机基线）。没有基线时会提示你先采集一台。
set -uo pipefail
cd "$(dirname "$0")"

if [ $# -lt 1 ]; then
  echo "用法: ./hunt.sh <serial> [--no-install] [--granted]"
  echo "  示例: ./hunt.sh 1.2.3.4:5555"
  exit 2
fi

DEV="$1"; shift

if ! ls baselines/*.json >/dev/null 2>&1; then
  echo "⚠  还没有真机基线。先接一台真机跑："
  echo "     ./run.sh --serial <真机序列号> --set-baseline"
  echo "   然后再对云机执行本命令。"
  exit 2
fi

./run.sh --serial "$DEV" "$@"
RC=$?

OUT="$(ls -d out/*/ | tail -1)"
echo
echo "================ 判别力 ================"
if [ -f "$OUT/discriminate.summary" ]; then
  cat "$OUT/discriminate.summary"
  echo
  echo "报告：判别力报告.md"
  echo "逐项：${OUT}discriminate.md"
  echo "原始：${OUT}probe-zero.txt"
else
  echo "未生成对照（可能是基线设备本身，或对照失败）"
fi
exit $RC
