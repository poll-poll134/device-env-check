#!/usr/bin/env bash
# 本地一键复现 CI 检查
#
#   ./scripts/check_all.sh            # 全部检查
#   ./scripts/check_all.sh --fast     # 跳过需要 Kotlin 编译的项
#
# 退出码：0 全过；1 有失败
set -uo pipefail
cd "$(dirname "$0")/.."

FAST=0
[ "${1:-}" = "--fast" ] && FAST=1
KOTLINC="${KOTLINC:-kotlinc}"
# 常见安装位置兜底（Android Studio 自带的 kotlinc 不在 PATH 里）
if ! command -v "$KOTLINC" >/dev/null 2>&1; then
  for cand in \
    "/Applications/Android Studio.app/Contents/plugins/Kotlin/kotlinc/bin/kotlinc" \
    "$HOME/Library/Android/sdk/kotlinc/bin/kotlinc"; do
    [ -x "$cand" ] && KOTLINC="$cand" && break
  done
  # 子脚本（parity/mutation/canary）从环境读 KOTLINC，必须导出，否则它们会
  # 因找不到 kotlinc 而 SKIP，随后被误显示为 PASS
  export KOTLINC
fi
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
fails=0
skips=0

step() {
  local name="$1"; shift
  if "$@" >"$TMP/out.log" 2>&1; then
    printf '  PASS  %s\n' "$name"
  else
    printf '  FAIL  %s\n' "$name"
    tail -5 "$TMP/out.log" | sed 's/^/        /'
    fails=$((fails + 1))
  fi
}

echo "==> 文档与规则"
step "文档同步" python3 scripts/sync_docs.py --check
step "文档状态映射" python3 tests/doc_rules_check.py
step "规则指纹" python3 tests/fingerprint_test.py
step "Shell 变量" python3 tests/shell_var_check.py
step "证据完整性" python3 tests/evidence_check.py
step "公开仓卫士" python3 tests/plaintext_ident_test.py
step "证据副本脱敏契约" python3 tests/evidence_mask_test.py
step "样本隐私" python3 tests/fixtures_check.py
step "明文标识扫描" python3 tests/repo_id_check.py
step "解析鲁棒性" python3 tests/robustness_test.py
step "B1 设计来源声明表" python3 tests/design_table_test.py
step "CI 步骤引用" python3 tests/ci_steps_test.py
step "文档引用" python3 tests/doc_paths_test.py
step "Activity 销毁回调接线与断线变异" python3 tests/activity_lifecycle_test.py

echo "==> 交付与双实现"
step "双实现 parity" ./tests/parity.sh
step "变异测试（改坏判据必被发现）" ./tests/mutation_test.sh
step "交付脱敏 canary" ./tests/canary_test.sh
step "分析工具冒烟" python3 tests/tools_smoke_test.py
step "分析工具版本隔离" python3 tests/tools_version_test.py
step "稳定性工具契约" python3 tests/stability_test.py
step "CLI 错误路径" python3 tests/cli_error_test.py
step "报告元数据覆盖" python3 tests/report_meta_test.py
step "App 报告五字段覆盖与生成同步" python3 tests/report_metadata_test.py
step "Redmi 镜像报告回归" python3 tests/redmi_report_test.py
step "工具包自包含性" python3 tests/tooling_bundle_test.py

echo "==> 报告生成与校验"
FIX=tests/fixtures/probe-cloud-a53.txt
python3 score.py "$FIX" --json "$TMP/s.json" --md "$TMP/s.md" >/dev/null 2>&1 || true
python3 report_doc.py "$FIX" "$TMP/s.json" "$TMP/report.md" >/dev/null 2>&1
python3 score.py tests/fixtures/probe-real-pja110.txt --json "$TMP/b.json" >/dev/null 2>&1 || true
python3 compare_multi.py "$TMP/s.json" "$TMP/b.json" --out "$TMP/disc.md" >/dev/null 2>&1
step "校验项数量一致性" python3 tests/validate_count_test.py
step "折叠完整性" python3 tests/fold_markers_test.py
step "B1 结果模型" python3 tests/b1_model_test.py
step "B1 报告三段式" python3 tests/b1_report_test.py
step "B2 身份一致性" python3 tests/b2_identity_test.py
step "报告一致性" python3 validate.py --report "$TMP/report.md" --score "$TMP/s.json" --probe "$FIX" --discriminate "$TMP/disc.md"

echo "==> Gate Android 壳编译（CI 无 android.jar，仅本地）"
ANDROID_JAR="${ANDROID_HOME:-$HOME/Library/Android/sdk}/platforms/android-34/android.jar"
if [ -f "$ANDROID_JAR" ] && command -v "$KOTLINC" >/dev/null 2>&1; then
  step "Gate 全量编译" "$KOTLINC" -classpath "$ANDROID_JAR" -d "$TMP/wrapper" gate/src/com/yourco/gate/*.kt
else
  echo "  SKIP  缺少 android.jar 或 kotlinc"
fi

echo "==> Gate 纯逻辑自测"
if [ "$FAST" -eq 1 ]; then
  echo "  SKIP  已指定 --fast"; skips=$((skips + 1))
elif command -v "$KOTLINC" >/dev/null 2>&1; then
  if "$KOTLINC" -include-runtime -d "$TMP/gate.jar" \
      gate/src/com/yourco/gate/GateCore.kt gate/src/com/yourco/gate/GateSelfTest.kt >"$TMP/kotlinc.log" 2>&1; then
    step "Gate 自测" java -jar "$TMP/gate.jar"
    if "$KOTLINC" -include-runtime -d "$TMP/gate_io.jar" \
        gate/src/com/yourco/gate/GateCore.kt gate/src/com/yourco/gate/GateIoTest.kt >"$TMP/kotlinc_io.log" 2>&1; then
      step "Gate 采集 I/O" java -jar "$TMP/gate_io.jar"
    else
      echo "  FAIL  Gate IO 编译"; tail -5 "$TMP/kotlinc_io.log" | sed 's/^/        /'; fails=$((fails + 1))
    fi
  else
    echo "  FAIL  Gate 编译"; tail -5 "$TMP/kotlinc.log" | sed 's/^/        /'; fails=$((fails + 1))
  fi
else
  if [ -n "${CI:-}" ]; then
    echo "  FAIL  找不到 kotlinc（CI 必须安装）"; fails=$((fails + 1))
  else
    echo "  SKIP  未安装 kotlinc"; skips=$((skips + 1))
  fi
fi

echo "==> App 交付包内容（纯 JVM：渲染 + 脱敏）"
if command -v "$KOTLINC" >/dev/null 2>&1; then
  if "$KOTLINC" -include-runtime -d "$TMP/report-content.jar" \
      apk/src/com/dsh/probe/BuildInfo.kt apk/src/com/dsh/probe/JudgeKeys.kt apk/src/com/dsh/probe/Sensitive.kt \
      apk/src/com/dsh/probe/Scorer.kt apk/src/com/dsh/probe/Consistency.kt \
      apk/src/com/dsh/probe/UiSummary.kt apk/src/com/dsh/probe/CapabilityResult.kt apk/src/com/dsh/probe/SensorCapability.kt apk/src/com/dsh/probe/CameraCapability.kt apk/src/com/dsh/probe/CodecAudioCapability.kt apk/src/com/dsh/probe/Suggestions.kt apk/src/com/dsh/probe/ProbeLifecycle.kt apk/src/com/dsh/probe/ExportFlow.kt \
      apk/src/com/dsh/probe/ReportContent.kt apk/test/com/dsh/probe/ReportContentTest.kt \
      >"$TMP/kotlinc-report.log" 2>&1; then
    step "App 交付包内容" java -jar "$TMP/report-content.jar"
  else
    echo "  FAIL  ReportContent 编译"; tail -5 "$TMP/kotlinc-report.log" | sed 's/^/        /'; fails=$((fails + 1))
  fi
else
  echo "  SKIP  未安装 kotlinc"; skips=$((skips + 1))
fi

echo "==> 检测生命周期与修复建议（纯 JVM，#77）"
if command -v "$KOTLINC" >/dev/null 2>&1; then
  if "$KOTLINC" -include-runtime -d "$TMP/lifecycle.jar" \
      apk/src/com/dsh/probe/BuildInfo.kt apk/src/com/dsh/probe/JudgeKeys.kt \
      apk/src/com/dsh/probe/ProbeLifecycle.kt apk/src/com/dsh/probe/ExportFlow.kt \
      apk/src/com/dsh/probe/Suggestions.kt apk/src/com/dsh/probe/Sensitive.kt \
      apk/src/com/dsh/probe/Scorer.kt apk/src/com/dsh/probe/Consistency.kt \
      apk/src/com/dsh/probe/UiSummary.kt apk/src/com/dsh/probe/CapabilityResult.kt apk/src/com/dsh/probe/SensorCapability.kt apk/src/com/dsh/probe/CameraCapability.kt apk/src/com/dsh/probe/CodecAudioCapability.kt apk/src/com/dsh/probe/ReportContent.kt \
      apk/test/com/dsh/probe/ProbeLifecycleTest.kt \
      >"$TMP/kotlinc-lifecycle.log" 2>&1; then
    step "检测生命周期" java -jar "$TMP/lifecycle.jar"
  else
    echo "  FAIL  ProbeLifecycle 编译"; tail -5 "$TMP/kotlinc-lifecycle.log" | sed 's/^/        /'; fails=$((fails + 1))
  fi
else
  echo "  SKIP  未安装 kotlinc"; skips=$((skips + 1))
fi

echo "==> 能力验证分层（纯 JVM，#88）"
if command -v "$KOTLINC" >/dev/null 2>&1; then
  if "$KOTLINC" -include-runtime -d "$TMP/capability.jar" \
      apk/src/com/dsh/probe/CapabilityResult.kt apk/src/com/dsh/probe/SensorCapability.kt apk/src/com/dsh/probe/CameraCapability.kt apk/src/com/dsh/probe/CodecAudioCapability.kt \
      apk/test/com/dsh/probe/CapabilityTest.kt >"$TMP/kotlinc-capability.log" 2>&1; then
    step "能力分层" java -jar "$TMP/capability.jar"
  else
    echo "  FAIL  CapabilityTest 编译"; tail -5 "$TMP/kotlinc-capability.log" | sed 's/^/        /'; fails=$((fails + 1))
  fi
  if "$KOTLINC" -include-runtime -d "$TMP/camera-capability.jar" \
      apk/src/com/dsh/probe/CapabilityResult.kt apk/src/com/dsh/probe/CameraCapability.kt apk/src/com/dsh/probe/CodecAudioCapability.kt \
      apk/test/com/dsh/probe/CameraCapabilityTest.kt >"$TMP/kotlinc-camera.log" 2>&1; then
    step "相机能力分层" java -jar "$TMP/camera-capability.jar"
  else
    echo "  FAIL  CameraCapabilityTest 编译"; tail -5 "$TMP/kotlinc-camera.log" | sed 's/^/        /'; fails=$((fails + 1))
  fi
  if "$KOTLINC" -include-runtime -d "$TMP/codec-audio.jar" \
      apk/src/com/dsh/probe/CapabilityResult.kt apk/src/com/dsh/probe/CodecAudioCapability.kt \
      apk/test/com/dsh/probe/CodecAudioTest.kt >"$TMP/kotlinc-codec.log" 2>&1; then
    step "codec/audio 能力分层" java -jar "$TMP/codec-audio.jar"
  else
    echo "  FAIL  CodecAudioTest 编译"; tail -5 "$TMP/kotlinc-codec.log" | sed 's/^/        /'; fails=$((fails + 1))
  fi
else
  echo "  SKIP  未安装 kotlinc"; skips=$((skips + 1))
fi

echo "==> 探针采集辅助类（纯 JVM）"
if command -v javac >/dev/null 2>&1; then
  mkdir -p "$TMP/netif"
  if javac -encoding UTF-8 -d "$TMP/netif" apk/src/com/dsh/probe/NetIfaces.java \
      apk/test/com/dsh/probe/NetIfacesTest.java >"$TMP/javac.log" 2>&1; then
    step "N_IFACES 回归" java -cp "$TMP/netif" com.dsh.probe.NetIfacesTest
  else
    echo "  FAIL  编译"; tail -5 "$TMP/javac.log" | sed 's/^/        /'; fails=$((fails + 1))
  fi
else
  echo "  SKIP  未安装 javac"; skips=$((skips + 1))
fi

echo
if [ "$skips" -gt 0 ]; then
  echo "注意：$skips 项被跳过（缺少工具链），跳过的检查不等于通过。"
fi
if [ "$fails" -eq 0 ]; then
  [ "$skips" -eq 0 ] && echo "全部检查通过" || echo "已执行的检查全部通过（有跳过项）"
  exit 0
fi
echo "$fails 项失败"; exit 1
