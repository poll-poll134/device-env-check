#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""发布包 App 导出校验器门禁

正例：仓库内 fixture（云机 App 原生导出，已脱敏）必须通过；
负例：缺文件 / 缺 scored_set_id / 缺「不计分 ≠ 恢复正常」/ summary 字段不全 必须报错。
"""
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import release_smoke as rs  # noqa: E402

FIXTURE = os.path.join(ROOT, "tests/fixtures/app-exports")
fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


def expect_error(name, mutate):
    with tempfile.TemporaryDirectory() as d:
        for f in rs.REQUIRED:
            shutil.copy(os.path.join(FIXTURE, f), d)
        mutate(d)
        try:
            rs.validate_export(d, expect_probe_version="1.20.0")
            check(name, False, "应报错但通过")
        except ValueError:
            check(name, True)


XML = ('<node text="继续安装" bounds="[84,2268][606,2422]" />'
       '<node text="取消安装" bounds="[84,2478][1156,2632]" />')
check("OEM 安装按钮解析", rs.install_button(XML) == (345, 2345), str(rs.install_button(XML)))
check("解析 lastUpdateTime",
      rs.update_time("lastUpdateTime=2026-12-08 10:00:00\nnext") == "2026-12-08 10:00:00",
      str(rs.update_time("lastUpdateTime=2026-12-08 10:00:00\nnext")))
check("错误信息不算已安装",
      rs.package_present("Unable to find package: com.dsh.probe") is False)
check("正常 dumpsys 算已安装",
      rs.package_present("Package [com.dsh.probe] (abc):\n    versionName=1.21.0") is True)
check("无 lastUpdateTime 返回 None", rs.update_time("no time") is None)
check("无安装按钮返回 None", rs.install_button('<node text="取消" bounds="[0,0][1,1]" />') is None)

res = rs.validate_export(FIXTURE, expect_probe_version="1.20.0")
check("fixture 通过校验", True)
check("summary 解析正确", res["summary"]["scored"] == 31 and res["summary"]["hit"] == 5
      and abs(res["summary"]["score"] - 83.9) < 1e-6, str(res["summary"]))
check("scored_set_id 前缀识别", len(res["scored_set_id"]) >= 16, res["scored_set_id"])
check("口径字段齐全", all(res["report_checks"].values()), str(res["report_checks"]))
check("导出包版本 == 期望 tag", res["probe_version"] == "1.20.0", str(res.get("probe_version")))

expect_error("缺 03-summary 报错",
             lambda d: os.remove(os.path.join(d, "03-summary.txt")))
expect_error("缺 scored_set_id 报错",
             lambda d: open(os.path.join(d, "01-report.md"), "w").write("# empty"))
expect_error("缺「不计分 ≠ 恢复正常」报错",
             lambda d: open(os.path.join(d, "01-report.md"), "w").write(
                 "内相对指数 不可直接比较 scored_set_version=1.3.0 "
                 "scored_set_id=" + "a" * 64 + " K04–K07"))
def wrong_version(d):
    raise ValueError("version mismatch")


try:
    rs.validate_export(FIXTURE, expect_probe_version="1.19.0")
    check("版本不匹配应报错", False, "未报错")
except ValueError as e:
    check("版本不匹配应报错", "1.19.0" in str(e) and "1.20.0" in str(e), str(e))


def low_coverage(d):
    open(os.path.join(d, "03-summary.txt"), "w").write("model=X\nscore=0\nhit=0\nscored=3\n")


expect_error("计分覆盖过低报错", low_coverage)


def suppressed(d):
    pth = os.path.join(d, "01-report.md")
    txt = open(pth, encoding="utf-8").read().replace("相对指数", "指数被抑制")
    open(pth, "w").write(txt)


expect_error("无可解析相对指数报错", suppressed)

def insufficient(d):
    pth = os.path.join(d, "01-report.md")
    txt = open(pth, encoding="utf-8").read() + "\n证据不足 · 本报告不给出相对指数\n"
    open(pth, "w").write(txt)


expect_error("App 证据不足标记报错", insufficient)


def watchdog(d):
    open(os.path.join(d, "02-raw-data.txt"), "a").write("X_WATCHDOG=1\n")


expect_error("raw 含 WATCHDOG 报错", watchdog)
expect_error("summary 字段不全报错",
             lambda d: open(os.path.join(d, "03-summary.txt"), "w").write("model=X\n"))

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 发布包 App 导出校验器门禁通过")
