# Public data review and remediation

## Scope

This change sanitizes identifiable values in the current public working tree's legacy evidence and archived reports. It also removes two screenshots that have not been independently reviewed for embedded device identifiers.

## Actions in this branch

- Replaced observed subscriber/device identifiers in archived text evidence with explicit redaction markers.
- Replaced observed network endpoints with documentation-only address `192.0.2.1` or a redacted network marker.
- Replaced observed MAC addresses with the locally administered placeholder `02:00:00:00:00:00`.
- Removed unreviewed comparison screenshots from the public working tree.
- Kept the technical narrative and test observations where possible; redaction does not imply those historical samples are suitable as current baselines.

## Verification

The changed text files were re-scanned for:
- 15–20 digit identifier-like values;
- phone-number-like values;
- non-documentation IPv4 addresses;
- Android ID values in labeled fields;
- MAC addresses (remaining `02:00:00:00:00:00` values are intentional placeholders).

This is a targeted pattern scan, not proof that every possible personal or confidential datum has been found. A human review is still required before declaring the public repository free of sensitive information.

## Important limitation: Git history

This change only sanitizes the current working tree in this PR. Previous public commits may still contain the original values. Merging this PR does **not** erase those values from Git history, forks, caches, clones, or external mirrors.

A history rewrite (for example, `git filter-repo` followed by a coordinated force-push) is a separate, disruptive operation. It changes commit IDs, invalidates existing branch ancestry, and requires all contributors to re-clone or carefully rebase. Do not perform it without an explicit repository-owner decision and a coordinated plan.

If any exposed value is an authentication secret or credential, rotate/revoke it; history rewriting alone is not sufficient.

## Publication checklist

- [ ] Merge this current-tree cleanup PR after review.
- [ ] Repository owner decides whether to perform coordinated history rewrite.
- [ ] Rotate any credential found in history, if applicable.
- [x] Add automated public-repository scanning to CI and review its allowlist（`tests/public_history_scan_test.py`）
- [ ] Confirm LICENSE / copyright policy separately; Public visibility does not itself grant a license.

## History rewrite status and ongoing scan

- The coordinated history rewrite (#71) was executed before this review; current refs point at rewritten history.
- **Automated history scan added**: `scripts/public_history_scan.py` scans every text blob reachable from
  remote refs (`origin/*` + tags) for identifier / MAC / public IP / coordinates / credential patterns.
  It prints only category counts and locations, never the values.
- Gate: `tests/public_history_scan_test.py` (also in `check_all.sh` and CI) enforces that counts never grow
  beyond `docs/history-scan-baseline.json`, and includes positive controls (planted IMEI/MAC/private key/public IP
  must be detected) and negative controls (placeholder MAC, synthetic IMEI, OID hex, documentation IPs must not fire).
- Current findings: **0 credential, 0 device-identifier, 0 MAC, 0 coordinates** in reachable history;
  44 historical occurrences of public test-endpoint IPs remain in archived evidence (documented as accepted
  residual in the baseline). The current tree has replaced those endpoints with documentation address `192.0.2.10`.
- **Limitations (not covered by the scan)**: GitHub PR refs, caches, forks, and existing clones may still contain
  pre-rewrite objects. No credential was found; if one is ever found, rotate it — rewriting history is not a
  substitute for rotation.

## 证据/夹具隐私扫描（第二道门禁）

`scripts/evidence_privacy_scan.py` 扫描 `docs/evidence/data/*.txt` 与 `tests/fixtures/*.txt`，
检出真实形态的 MAC / IMEI 明文；占位值（`02:00:00:*`、全零 MAC、全同数字）不误报。

- 基线：`docs/evidence-privacy-baseline.json`（当前为空）
- 当前结果：**0 处可疑明文**（67 份证据样本 + 全部夹具）
- 门禁：`tests/evidence_privacy_test.py`（含运行时拼接的植入反例，不回显原值）

与 `docs/history-scan-baseline.json`（提交历史扫描）互补：前者管工作区文件，后者管 git 历史。
