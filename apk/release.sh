#!/usr/bin/env bash
# 正式构建：从本机私密环境读取签名配置，构建 release APK 并校验
#
# 用法:
#   ./apk/release.sh                     # 使用默认路径下的 env.sh
#   SIGNING_ENV=/path/to/env.sh ./apk/release.sh
set -euo pipefail
cd "$(dirname "$0")/.."

SIGNING_ENV="${SIGNING_ENV:-/Users/jerrett/work/ai/DeepSeek_work/.secrets/device-env-check/env.sh}"
[ -f "$SIGNING_ENV" ] || {
  echo "[FAIL] 找不到签名配置：$SIGNING_ENV"
  echo "       需要 RELEASE_KEYSTORE / RELEASE_KEY_ALIAS / RELEASE_STORE_PASS / RELEASE_KEY_PASS"
  exit 2
}
# shellcheck disable=SC1090
source "$SIGNING_ENV"
echo "==> 使用密钥库：$RELEASE_KEYSTORE（别名 $RELEASE_KEY_ALIAS）"
./build_apk.sh --variant release
