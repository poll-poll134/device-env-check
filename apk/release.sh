#!/usr/bin/env bash
# 正式构建：从本机私密环境读取签名配置，构建 release APK 并校验
#
# 用法:
#   ./apk/release.sh                     # 使用默认路径下的 env.sh
#   SIGNING_ENV=/path/to/env.sh ./apk/release.sh
set -euo pipefail
cd "$(dirname "$0")/.."

# 默认从用户配置目录读取；不同机器用 SIGNING_ENV 覆盖
SIGNING_ENV="${SIGNING_ENV:-${XDG_CONFIG_HOME:-$HOME/.config}/device-env-check/signing.env}"
[ -f "$SIGNING_ENV" ] || {
  echo "[FAIL] 找不到签名配置：$SIGNING_ENV"
  echo "       需要 RELEASE_KEYSTORE / RELEASE_KEY_ALIAS / RELEASE_STORE_PASS / RELEASE_KEY_PASS"
  echo "       可用 SIGNING_ENV=/path/to/signing.env 指定其他位置"
  exit 2
}
# shellcheck disable=SC1090
source "$SIGNING_ENV"
echo "==> 使用密钥库：${RELEASE_KEYSTORE}（别名 ${RELEASE_KEY_ALIAS}）"
./build_apk.sh --variant release
