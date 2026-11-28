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
- [ ] Add automated public-repository scanning to CI and review its allowlist.
- [ ] Confirm LICENSE / copyright policy separately; Public visibility does not itself grant a license.
