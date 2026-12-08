# 发布资产校验（供应链核对）

> 目的：让任何人能独立核对「GitHub Release 上的 APK」与「正式签名证书 / 版本号 / SHA256SUMS」一致。
> 工具：`scripts/verify_release_assets.py`（只读网络与临时目录，不改仓库）。

## 正式签名证书

```
SHA-256: 607129b4bbf820800f37ed8c5938664fee83f0722bb988129cb0c0f91cb41495
```

任何 release APK 的签名证书都必须是该值；不匹配即视为**非正式交付**。

## 用法

```bash
# 校验最近 3 个 release（下载 APK 并核对哈希/签名/版本）
python3 scripts/verify_release_assets.py

# 指定 tag
python3 scripts/verify_release_assets.py --tag v1.19.0

# 无网络下载时：只核对 API digest 与 SHA256SUMS 内容
python3 scripts/verify_release_assets.py --no-download --tag v1.19.0
```

校验项：

1. 下载文件的 SHA-256 == GitHub API 资产 `digest`
2. 下载文件的 SHA-256 == `SHA256SUMS` 中该 APK 的值
3. `apksigner` 证书 SHA-256 == 上表正式证书
4. `aapt2 badging` 的 `versionName` == tag（去掉前导 `v`）

## 最近一次核对结果（2026-12-08）

| Tag | 版本 | 证书 | 结果 |
|---|---|---|---|
| **v1.23.0** | 1.23.0 | `607129b4…1495` | **PASS** |
| v1.22.0 | 1.22.0 | `607129b4…1495` | PASS |
| v1.21.0 | 1.21.0 | `607129b4…1495` | PASS |
| v1.20.0 | 1.20.0 | `607129b4…1495` | PASS |
| v1.19.0 | 1.19.0 | `607129b4…1495` | PASS |
| v1.18.0 | 1.18.0 | `607129b4…1495` | PASS |
| v1.7.5 | 1.7.5 | `607129b4…1495` | PASS |

补充核对：

- v1.19.0 与 v1.18.0 的 APK 体积相同（766,477 B），但 `classes.dex` 不同
  （2,428,020 vs 2,426,980 B），且 v1.19.0 的 dex 确含 UI 图例文案「未命中（正常）/ 命中（异常）」，
  v1.18.0 不含——排除"发错包"的可能。
- v1.7.5 / v1.18.0 的 digest 与 #156 客户现场对照表中引用的值一致。

## 何时运行

- 每次 `gh release create` 之后（发布纪律要求在回读校验中执行）；
- 客户报告"装的是某版本"时，用 digest 核对是否同一发布资产；
- 历史审计（例如 P0 归因）需要确认旧版本二进制来源时。

## 历史发布记录审计（离线）

`scripts/release_record_audit.py` 核对 `docs/releases/*.md` 与 `docs/evidence/*-manifest.json`：

- 记录声明的 APK SHA-256 == manifest
- 版本号 == manifest.probe_version
- 记录里的规则集版本/指纹 == manifest
- manifest.git_commit 存在；若该版本有 tag，commit 必须是 tag 的祖先
- 记录引用的证据文件存在

2026-12-03 全量结果：**25 份记录，0 问题**。门禁：`tests/release_record_audit_test.py`。
