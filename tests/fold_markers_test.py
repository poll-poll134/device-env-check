#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""折叠完整性：被收敛 PR 的关键改动必须仍在代码里

背景：18 个 PR 收敛成一个集成 PR 时，MainActivity 的冲突解决（取 #59 版本）
把先合并的 #55（ATT_RESULT 区分 TIMEOUT_OURS / ERR）静默丢掉了。
逐 PR diff 审计只能靠人做，这里把关键标记固化为断言：任何一次合并/重构丢失都会失败。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARKERS = [
    # (来源 PR, 文件, 必须出现的内容或 None 表示文件必须存在)
    ("#37", "docs/b1-design.md", "14.7 46 条判据的来源声明"),
    ("#37", "tests/design_table_test.py", None),
    ("#40", "scripts/check_all.sh", None),
    ("#46", "gate/src/com/yourco/gate/GateIoTest.kt", None),
    ("#47", "tests/tools_smoke_test.py", None),
    ("#52", "apk/src/com/dsh/probe/NetIfaces.java", "ERR_NO_IFACES"),
    ("#52", "apk/src/com/dsh/probe/MainActivity.java", "NetIfaces::collect"),
    ("#53", "scripts/stability.py", None),
    ("#54", "run.sh", "printf '%s' \"$MODEL\""),
    ("#55", "apk/src/com/dsh/probe/MainActivity.java", 'new String[]{"TIMEOUT_OURS"}'),
    ("#56", "scripts/sync_docs.py", "superseded"),
    ("#57", "tests/evidence_check.py", "证据规则指纹"),
    ("#58", "tests/ci_steps_test.py", None),
    ("#59", "apk/src/com/dsh/probe/MainActivity.java", "ERR:NO_SENSOR_SERVICE"),
    ("#61", "trend.py", "ruleset"),
    ("#62", "run.sh", "INSTALL_FAILED_UPDATE_INCOMPATIBLE"),
    ("#63", "run.sh", "-nt \"$APK\""),
    ("#63", "build_apk.sh", "保留已构建的 app-*.apk"),
    ("#64", "deliver.py", "_iter_files"),
    ("#65", "apk/src/com/dsh/probe/MainActivity.java", "GATE_RESULT"),
    ("#65", "build_apk.sh", "GATE_SRC"),
]
fails = 0
for pr, rel, token in MARKERS:
    path = os.path.join(ROOT, rel)
    if not os.path.exists(path):
        print(f"  FAIL  {pr} 的 {rel} 不存在")
        fails += 1
        continue
    if token is None:
        continue
    text = open(path, encoding="utf-8", errors="replace").read() if not rel.endswith((".kt", ".java", ".py", ".sh", ".md", ".c")) else open(path, encoding="utf-8", errors="replace").read()
    if token not in text:
        print(f"  FAIL  {pr} 的标记丢失：{rel} 中找不到 {token!r}")
        fails += 1

if fails:
    print(f"[FAIL] {fails} 项关键改动丢失")
    sys.exit(1)
print(f"[PASS] {len(MARKERS)} 项折叠标记均存在")
