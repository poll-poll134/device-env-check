#!/usr/bin/env bash
# run.sh —— 一条命令：安装探针 -> 运行 -> 采集 -> 评分 -> 归档
#
#   ./run.sh                       # 零权限基线（默认）
#   ./run.sh --granted             # 另跑一遍"授予定位/电话权限"的对照
#   ./run.sh --serial 1.2.3.4:5555
#   ./run.sh --build               # 强制重新编译 APK
#   ./run.sh --capabilities        # 附加：可选专项诊断（Camera/Audio/Codec/GPU，默认关闭）
#   ./run.sh --runtime-integrity   # 附加：运行时完整性诊断 RI_*（默认关闭，不计分）
#   ./run.sh --apk <path>          # 指定 APK（默认按修改时间选 apk/out 下最新构建）
#   ./run.sh --continuity          # 附加：环境连续性诊断 EC_*（默认关闭，不计分）
#   ./run.sh --artifact-identity   # 附加：探针自身制品身份 AI_*（默认关闭，不计分）
#
# 退出码: 0 = 健壮度 >= 85；1 = 有失守项；2 = 环境/设备问题
set -uo pipefail
CALLER_PWD="$PWD"
cd "$(dirname "$0")"

SERIAL="${ADB_SERIAL:-}"
GRANTED=0
FORCE_BUILD=0
NO_INSTALL=0
SET_BASELINE=0
while [ $# -gt 0 ]; do
  case "$1" in
    --serial)  SERIAL="$2"; shift 2 ;;
    --granted) GRANTED=1; shift ;;
    --build)   FORCE_BUILD=1; shift ;;
    --no-install) NO_INSTALL=1; shift ;;
    --set-baseline) SET_BASELINE=1; shift ;;
    --capabilities) CAPABILITIES=1; shift ;;
    --runtime-integrity) RUNTIME_INTEGRITY=1; shift ;;
    --apk) APK_ARG="$2"; shift 2 ;;
    --continuity) CONTINUITY=1; shift ;;
    --artifact-identity) ARTIFACT_IDENTITY=1; shift ;;
    -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
    *) echo "未知参数: $1"; exit 2 ;;
  esac
done

[ -z "$SERIAL" ] && { echo "缺少设备：用 --serial <ip:port|序列号> 或设置 ADB_SERIAL"; sed -n '2,10p' "$0"; exit 2; }

ADB="${ADB:-adb}"
# 选择最新构建的 APK；release 优先同时间？不：以修改时间为准，避免"构建了 dev 却跑旧 release"
APK=""
for cand in apk/out/app-release.apk apk/out/app-dev.apk; do
  [ -f "$cand" ] || continue
  if [ -z "$APK" ] || [ "$cand" -nt "$APK" ]; then APK="$cand"; fi
done
APK_ARG="${APK_ARG:-}"
if [ -n "$APK_ARG" ]; then
  # 相对路径按**调用者目录**解析（脚本已 cd 到仓库根，不能直接按 cwd 解释）
  case "$APK_ARG" in
    /*) : ;;
    *) APK_ARG="$CALLER_PWD/$APK_ARG" ;;
  esac
  [ -f "$APK_ARG" ] || { echo "[FAIL] 指定的 APK 不存在：$APK_ARG" >&2; exit 2; }
  APK="$APK_ARG"
  echo "[INFO] 使用指定 APK：$APK"
fi
case "$APK" in
  *app-dev.apk)
    echo "[WARN] 使用 dev 构建（debuggable 签名）；正式验证/证据请先构建 release" >&2 ;;
esac
PKG="com.dsh.probe"
ACT="$PKG/.MainActivity"
CAPABILITIES="${CAPABILITIES:-}"
RUNTIME_INTEGRITY="${RUNTIME_INTEGRITY:-}"
CONTINUITY="${CONTINUITY:-}"
ARTIFACT_IDENTITY="${ARTIFACT_IDENTITY:-}"
AUTO="--ez auto true"
[ -n "$CAPABILITIES" ] && AUTO="$AUTO --ez capabilities true"
[ -n "$RUNTIME_INTEGRITY" ] && AUTO="$AUTO --ez runtime_integrity true"
[ -n "$CONTINUITY" ] && AUTO="$AUTO --ez environment_continuity true"
[ -n "$ARTIFACT_IDENTITY" ] && AUTO="$AUTO --ez artifact_identity true"
PROBE_DEV="/sdcard/Android/data/$PKG/files/probe.txt"
STAMP="$(date +%Y%m%d-%H%M%S)"
OUT="out/$STAMP"
PERMS=(android.permission.READ_PHONE_STATE android.permission.READ_PHONE_NUMBERS
       android.permission.ACCESS_FINE_LOCATION android.permission.ACCESS_COARSE_LOCATION
       android.permission.BLUETOOTH_CONNECT android.permission.CAMERA)

say() { printf '\033[36m==> %s\033[0m\n' "$*"; }
die() { printf '\033[31m[FAIL] %s\033[0m\n' "$*"; exit 2; }

# ---------- 0. 环境 ----------
command -v "$ADB" >/dev/null || die "找不到 adb"
command -v python3 >/dev/null || die "找不到 python3"
[ -f "$APK" ] || FORCE_BUILD=1

# ---------- 1. 设备 ----------
say "连接 $SERIAL"
# 只有网络设备才 connect；USB 序列号会被补上 :5555 反而制造重复条目
case "$SERIAL" in
  *:*) "$ADB" connect "$SERIAL" >/dev/null 2>&1
       if ! "$ADB" -s "$SERIAL" get-state >/dev/null 2>&1; then sleep 3; "$ADB" connect "$SERIAL" >/dev/null 2>&1; fi ;;
  *)   : ;;
esac
STATE="$("$ADB" -s "$SERIAL" get-state 2>/dev/null | tr -d '\r')"
[ "$STATE" = "device" ] || die "设备不可用（state=${STATE}）。先确认设备在线：${ADB} connect ${SERIAL}"

mkdir -p "$OUT"

# ---------- 2. 编译 ----------
if [ "$FORCE_BUILD" -eq 1 ]; then
  say "编译探针 APK"
  ./build_apk.sh || die "APK 编译失败"
fi

# ---------- 3. 安装 ----------
if [ "$NO_INSTALL" -eq 1 ]; then
  say "跳过安装（--no-install）"
  "$ADB" -s "$SERIAL" shell pm list packages 2>/dev/null | grep -q com.dsh.probe || die "设备上没装探针"
else
  say "安装探针（不加 -g，保证零权限基线）"
  INSTALL_LOG="$("$ADB" -s "$SERIAL" install -r "$APK" 2>&1)"
  printf '%s\n' "$INSTALL_LOG" | grep -E "Success|Failure|error" || true
  case "$INSTALL_LOG" in
    *INSTALL_FAILED_UPDATE_INCOMPATIBLE*)
      echo "[FAIL] 设备上已有不同签名的同包名应用，无法覆盖安装" >&2
      echo "       先卸载再重试：$ADB -s $SERIAL uninstall com.dsh.probe" >&2
      exit 2 ;;
    *INSTALL_FAILED_VERSION_DOWNGRADE*)
      echo "[FAIL] 设备上的版本更高，无法降级安装" >&2
      echo "       先卸载再重试：$ADB -s $SERIAL uninstall com.dsh.probe" >&2
      exit 2 ;;
    *Success*) ;;
    *) die "安装失败" ;;
  esac
fi

# ---------- 4. 跑一轮 ----------
run_once() {           # $1 = 输出前缀（zero / granted）
  local tag="$1"
  "$ADB" -s "$SERIAL" shell pm revoke "$PKG" android.permission.READ_PHONE_STATE >/dev/null 2>&1
  "$ADB" -s "$SERIAL" shell pm revoke "$PKG" android.permission.READ_PHONE_NUMBERS >/dev/null 2>&1
  "$ADB" -s "$SERIAL" shell pm revoke "$PKG" android.permission.ACCESS_FINE_LOCATION >/dev/null 2>&1
  "$ADB" -s "$SERIAL" shell pm revoke "$PKG" android.permission.ACCESS_COARSE_LOCATION >/dev/null 2>&1
  "$ADB" -s "$SERIAL" shell pm revoke "$PKG" android.permission.BLUETOOTH_CONNECT >/dev/null 2>&1
  "$ADB" -s "$SERIAL" shell pm revoke "$PKG" android.permission.CAMERA >/dev/null 2>&1

  if [ "$tag" = "granted" ]; then
    say "授予定位/电话权限（对照轮）"
    for p in "${PERMS[@]}"; do "$ADB" -s "$SERIAL" shell pm grant "$PKG" "$p" >/dev/null 2>&1; done
  fi

  "$ADB" -s "$SERIAL" shell am force-stop "$PKG" >/dev/null 2>&1
  "$ADB" -s "$SERIAL" shell rm -f "$PROBE_DEV" >/dev/null 2>&1
  say "启动探针"
  "$ADB" -s "$SERIAL" shell am start -W -n "$ACT" $AUTO 2>&1 | grep -E "Status|Error" || true

  # 等结果落盘
  local i
  for i in $(seq 1 45); do
    if "$ADB" -s "$SERIAL" shell test -s "$PROBE_DEV" 2>/dev/null; then break; fi
    sleep 1
  done
  "$ADB" -s "$SERIAL" shell test -s "$PROBE_DEV" 2>/dev/null || die "探针没有产出文件（应用可能崩溃，看 logcat -s DSHPROBE）"

  "$ADB" -s "$SERIAL" shell cat "$PROBE_DEV" > "$OUT/probe-$tag.txt" 2>/dev/null
  echo "    原始输出 -> $OUT/probe-$tag.txt ($(wc -l < "$OUT/probe-$tag.txt" | tr -d ' ') 行)"
  # opt-in 版本守卫：旧 APK 不认识开关时不要静默无结果
  if [ -n "$RUNTIME_INTEGRITY" ] && ! grep -q '^RI_' "$OUT/probe-$tag.txt"; then
    echo "    [WARN] 探针未输出 RI_*：当前 APK 可能不支持 --runtime-integrity（需 ≥ 1.20.0）"
  fi
  if [ -n "$CAPABILITIES" ] && ! grep -q '^PROBE_OPT_IN=1' "$OUT/probe-$tag.txt"; then
    echo "    [WARN] 探针未标记 PROBE_OPT_IN：当前 APK 可能不支持 --capabilities"
  fi
}

say "第 1 轮：零权限基线"
run_once zero
# ---------- 相机真实性专轮（需 CAMERA 权限，不影响零权限基线）----------
CAMARG=()
if "$ADB" -s "$SERIAL" shell pm grant "$PKG" android.permission.CAMERA >/dev/null 2>&1; then
  "$ADB" -s "$SERIAL" shell am force-stop "$PKG" >/dev/null 2>&1
  "$ADB" -s "$SERIAL" shell rm -f "$PROBE_DEV" >/dev/null 2>&1
  "$ADB" -s "$SERIAL" shell am start -n "$ACT" $AUTO >/dev/null 2>&1
  for i in $(seq 1 20); do
    "$ADB" -s "$SERIAL" shell test -s "$PROBE_DEV" 2>/dev/null && break
    sleep 1
  done
  "$ADB" -s "$SERIAL" shell cat "$PROBE_DEV" 2>/dev/null | grep -m1 '^CAM_FRAMES=' > "$OUT/camera.txt"
  "$ADB" -s "$SERIAL" shell pm revoke "$PKG" android.permission.CAMERA >/dev/null 2>&1
  [ -s "$OUT/camera.txt" ] && CAMARG=(--camera "$OUT/camera.txt") \
    && echo "    相机 -> $(cut -d= -f2- "$OUT/camera.txt")"
else
  echo "    相机：无法授予权限（设备限制），跳过"
fi

python3 score.py "$OUT/probe-zero.txt" "${CAMARG[@]}" --json "$OUT/score-zero.json" --md "$OUT/score-zero.md" || RC=$?
# 检测报告：每次运行都生成，并同步到根目录作为「最近一次」
if [ -f "$OUT/score-zero.json" ]; then
  if python3 report_doc.py "$OUT/probe-zero.txt" "$OUT/score-zero.json" "$OUT/report.md" >"$OUT/report.err" 2>&1; then
    echo "    红蓝对抗报告 -> $OUT/report.md"
  else
    echo "[FAIL] 红蓝对抗报告生成失败（不是设备问题，是报告工具错误）：" >&2
    tail -3 "$OUT/report.err" | sed 's/^/      /' >&2
    RC=3
  fi
fi

# ---------- 真机基线对照（多基线）----------
if [ "$SET_BASELINE" -eq 1 ]; then
  mkdir -p baselines
  MODEL="$(python3 -c "import json,sys;print(json.load(open(sys.argv[1])).get('model','unknown'))" "$OUT/score-zero.json" 2>/dev/null)"
  # 用 printf 避免 echo 的换行被 tr 互补后变成下划线（曾产出 real-PJA110_.json）
  SAFE="$(printf '%s' "$MODEL" | tr -c 'A-Za-z0-9._-' '_')"
  cp "$OUT/score-zero.json" "baselines/real-${SAFE}.json"
  say "已存为基线：baselines/real-${SAFE}.json"
else
  CUR_M="$(python3 -c "import json,sys;print(json.load(open(sys.argv[1])).get('model',''))" "$OUT/score-zero.json" 2>/dev/null)"
  BASES=()
  for f in baselines/*.json; do
    [ -f "$f" ] || continue
    BM="$(python3 -c "import json,sys;print(json.load(open(sys.argv[1])).get('model',''))" "$f" 2>/dev/null)"
    [ "$BM" = "$CUR_M" ] && continue
    BASES+=("$f")
  done
  if [ ${#BASES[@]} -gt 0 ]; then
    cp "$OUT/report.md" "红蓝对抗报告.md" 2>/dev/null
    python3 deliver.py "$OUT/probe-zero.txt" "原始数据.txt" >/dev/null 2>&1
    echo "    检测报告已同步到根目录（${CUR_M}）"
    if python3 compare_multi.py "$OUT/score-zero.json" "${BASES[@]}" --out "$OUT/discriminate.md" > "$OUT/discriminate.summary" 2>&1; then
      cp "$OUT/discriminate.md" "判别力报告.md"
      echo "    判别力报告 -> $OUT/discriminate.md（基线 ${#BASES[@]} 台）"
      sed 's/^/      /' "$OUT/discriminate.summary"
    fi
  else
    
    echo "    当前是基线设备（${CUR_M}）；没有其他基线可比"
  fi
fi

# ---------- 报告一致性校验（不通过则整轮标记失败）----------
if [ -f "$OUT/report.md" ] && [ -f "$OUT/score-zero.json" ]; then
  VARG=(--report "$OUT/report.md" --score "$OUT/score-zero.json" --probe "$OUT/probe-zero.txt")
  [ -f "$OUT/camera.txt" ] && VARG+=(--camera "$OUT/camera.txt")
  [ -f "$OUT/discriminate.md" ] && VARG+=(--discriminate "$OUT/discriminate.md")
  echo "    ---- 报告校验 ----"
  if python3 validate.py "${VARG[@]}" > "$OUT/validate.log" 2>&1; then
    echo "    校验通过（$(grep -c PASS "$OUT/validate.log" | tr -d ' ') 项）"
  else
    echo "    [校验失败] 报告未通过一致性检查："
    grep -E "^  FAIL|校验未通过" "$OUT/validate.log" | sed 's/^/      /'
    RC=3     # 3 = 报告一致性失败（流程问题，不是设备问题）
  fi
fi

if [ "$GRANTED" -eq 1 ]; then
  say "第 2 轮：已授权对照"
  run_once granted
  python3 score.py "$OUT/probe-granted.txt" --json "$OUT/score-granted.json" \
      --md "$OUT/score-granted.md" >/dev/null 2>&1 || true
  echo
  echo "  相机真实性：" $(grep -m1 '^CAM_FRAMES=' "$OUT/probe-granted.txt" | cut -d= -f2-)
  echo "  授权后才可见的关键项："
  grep -E "^(L_PROVIDERS|L_GPS_LAST|PH_LINE_NUMBER|PH_NETWORK_TYPE)" "$OUT/probe-granted.txt" |
      sed 's/^/    /'
fi

echo
say "归档目录 $OUT"
ls -1 "$OUT" | sed 's/^/    /'
exit "${RC:-0}"
