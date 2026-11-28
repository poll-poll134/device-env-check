#!/usr/bin/env bash
# 正式构建：从本机私密环境读取签名配置，构建 release APK 并校验
#
# 用法:
#   SIGNING_ENV=/path/to/env.sh ./apk/release.sh
#   SIGNING_ENV=/path/to/env.sh ./apk/release.sh
set -euo pipefail
cd "$(dirname "$0")/.."

SIGNING_ENV="${SIGNING_ENV:?请通过 SIGNING_ENV 指定签名配置文件（见文件头用法）}"
[ -f "$SIGNING_ENV" ] || {
  echo "[FAIL] 找不到签名配置：$SIGNING_ENV"
  echo "       需要 RELEASE_KEYSTORE / RELEASE_KEY_ALIAS / RELEASE_STORE_PASS / RELEASE_KEY_PASS"
  exit 2
}
# shellcheck disable=SC1090
source "$SIGNING_ENV"
echo "==> 使用密钥库：${RELEASE_KEYSTORE}（别名 ${RELEASE_KEY_ALIAS}）"
./build_apk.sh --variant release
