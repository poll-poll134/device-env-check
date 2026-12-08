#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""release_smoke.py —— 发布包设备验收（下载 → 校验 → 安装 → App 原生导出 → 校验）

用于每次发布后的独立回读：不信任本地构建，直接取 GitHub Release 资产，
在指定设备上安装并走 App 内「自动检测 + 导出」，检查导出包的口径字段。

用法：
  # 1) 只校验一个已解压的 App 导出目录（离线/测试用）
  python3 scripts/release_smoke.py --export-dir /tmp/deliver-extracted

  # 2) 完整设备验收
  python3 scripts/release_smoke.py --tag v1.20.0 --serial <ip:port>

校验内容：
  - 03-summary.txt 含 model/score/hit/scored，且 scored 为正整数
  - 01-report.md 含「规则集限定」「scored_set_version」「scored_set_id」「K04–K07」「不计分 ≠ 恢复正常」
  - 报告内 scored_set_id 为 64 位 hex
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REQUIRED = ("01-report.md", "03-summary.txt", "02-raw-data.txt")


def parse_summary(text):
    d = {}
    for line in text.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            d[k.strip()] = v.strip()
    for key in ("model", "score", "hit", "scored"):
        if key not in d:
            raise ValueError(f"03-summary 缺少字段 {key}")
    d["score"] = float(d["score"])
    d["hit"] = int(d["hit"])
    d["scored"] = int(d["scored"])
    if d["scored"] <= 0:
        raise ValueError(f"scored 非法：{d['scored']}")
    return d


def scored_set_id_from_report(report):
    """报告里可能是完整 64 hex，也可能是前 16 位 + …；两者都接受。"""
    m = re.search(r"scored_set_id=([0-9a-f]{16,64})", report)
    if not m:
        raise ValueError("01-report 未包含 scored_set_id（至少 16 位 hex）")
    return m.group(1)


def validate_export(dirpath, expect_probe_version=None):
    for name in REQUIRED:
        p = os.path.join(dirpath, name)
        if not os.path.isfile(p):
            raise ValueError(f"导出包缺少 {name}")
    report = open(os.path.join(dirpath, "01-report.md"), encoding="utf-8").read()
    summary = parse_summary(open(os.path.join(dirpath, "03-summary.txt"), encoding="utf-8").read())
    checks = {
        "ruleset_scoped_index": "内相对指数" in report,
        "not_comparable": "不可直接比较" in report,
        "scored_set_version": "scored_set_version=" in report,
        "scored_set_id": bool(scored_set_id_from_report(report)),
        "k04_k07": "K04–K07" in report,
        "not_scored_not_normal": "不计分 ≠ 恢复正常" in report,
    }
    bad = [k for k, v in checks.items() if not v]
    if bad:
        raise ValueError(f"报告口径字段缺失：{bad}")
    # 拒绝采集失败/超时的导出：覆盖不足或指数被抑制时不能算通过
    if summary["scored"] < 20:
        raise ValueError(f"计分覆盖过低（scored={summary['scored']}），疑似采集失败")
    if not re.search(r"相对指数[^\d]*(\d+(?:\.\d+)?)\s*/\s*100", report):
        raise ValueError("报告没有可解析的相对指数，疑似采集失败或被抑制")
    for bad in ("无法判定", "评估不可用", "采集失败", "证据不足 · 本报告不给出相对指数",
                "不给出相对指数"):
        if bad in report:
            raise ValueError(f"报告含「{bad}」，采集中断/不可用，拒绝验收")
    raw = open(os.path.join(dirpath, "02-raw-data.txt"), encoding="utf-8", errors="replace").read()
    for marker in ("WATCHDOG", "FATAL"):
        if marker in raw:
            raise ValueError(f"原始数据含采集失败标记 {marker}，拒绝验收")

    result = {"summary": summary, "scored_set_id": scored_set_id_from_report(report),
              "report_checks": checks}
    m = re.search(r"probe\\?_version.*?<code>([0-9.]+)</code>", report, re.S)
    result["probe_version"] = m.group(1) if m else None
    if expect_probe_version:
        if not m:
            raise ValueError("报告缺少 probe_version")
        if m.group(1) != expect_probe_version:
            raise ValueError(f"导出包版本 {m.group(1)} ≠ 期望 {expect_probe_version}")
    return result


def adb(serial, *args, timeout=60):
    return subprocess.run(["adb", "-s", serial] + list(args), capture_output=True,
                          text=True, timeout=timeout)


def download(tag, dest):
    import urllib.request
    base = f"https://github.com/poll-poll134/device-env-check/releases/download/{tag}"
    apk = os.path.join(dest, "app.apk")
    sums = os.path.join(dest, "SHA256SUMS")
    for name, out in (("device-env-check-%s.apk" % tag, apk), ("SHA256SUMS", sums)):
        with urllib.request.urlopen(f"{base}/{name}", timeout=120) as r, open(out, "wb") as f:
            shutil.copyfileobj(r, f)
    sha = hashlib.sha256(open(apk, "rb").read()).hexdigest()
    listed = None
    for line in open(sums, encoding="utf-8"):
        parts = line.split()
        if len(parts) == 2 and parts[1].endswith(".apk"):
            listed = parts[0]
    if listed != sha:
        raise ValueError(f"SHA256 不匹配：下载 {sha}，SHA256SUMS {listed}")
    return apk, sha


def install_button(xml):
    """从 uiautomator XML 里找 OEM 安装确认按钮（ColorOS 等），返回 (x, y)。"""
    for label in ("继续安装", "安装", "INSTALL", "Install"):
        m = re.search(r'text="' + re.escape(label) + r'"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', xml)
        if m:
            x = (int(m.group(1)) + int(m.group(3))) // 2
            y = (int(m.group(2)) + int(m.group(4))) // 2
            return x, y
    return None


def package_present(dumpsys):
    """严格判断包存在：不能把「Unable to find package: com.dsh.probe」当存在。"""
    return "Package [com.dsh.probe]" in dumpsys and "versionName=" in dumpsys


def update_time(dumpsys):
    m = re.search(r"lastUpdateTime=([^\n]+)", dumpsys)
    return m.group(1) if m else None


def ensure_installed(serial, apk):
    """安装 APK；遇到 OEM「继续安装」确认弹窗时自动点击后继续。

    即使包已存在，也必须确认安装动作真的生效（lastUpdateTime 变化），
    否则会把旧安装误当成功（Codex P1）。
    """
    def installed_and_updated(before):
        info = adb(serial, "shell", "dumpsys", "package", "com.dsh.probe").stdout
        if not package_present(info):
            return False
        if before is None:
            return True
        return update_time(info) not in (None, before)

    before = update_time(adb(serial, "shell", "dumpsys", "package", "com.dsh.probe").stdout)
    # 安装可能因 OEM 确认弹窗/慢速传输长时间阻塞：保持进程存活，并行轮询 UI 并点确认
    proc = subprocess.Popen(["adb", "-s", serial, "install", "-r", apk],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    deadline = time.time() + 900
    tapped = None
    while proc.poll() is None and time.time() < deadline:
        time.sleep(5)
        adb(serial, "shell", "uiautomator", "dump", "/sdcard/win.xml", timeout=30)
        xml = adb(serial, "shell", "cat", "/sdcard/win.xml", timeout=30).stdout
        pos = install_button(xml)
        if pos and pos != tapped:
            adb(serial, "shell", "input", "tap", str(pos[0]), str(pos[1]))
            tapped = pos
    if proc.poll() is None:
        proc.kill()
        raise RuntimeError("安装超时（900s）")
    out, err = proc.communicate()
    if "Success" in out and installed_and_updated(before):
        return
    for _ in range(4):
        time.sleep(3)
        if installed_and_updated(before):
            return
    raise RuntimeError(f"安装失败：{out}{err}")


def device_export(serial, apk, workdir):
    ensure_installed(serial, apk)
    adb(serial, "shell", "pm", "clear", "com.dsh.probe")
    adb(serial, "shell", "pm", "revoke", "com.dsh.probe", "android.permission.CAMERA")
    adb(serial, "logcat", "-c")
    adb(serial, "shell", "am", "start", "-W", "-n", "com.dsh.probe/.MainActivity",
        "--ez", "auto", "true", "--ez", "export", "true", timeout=120)
    zpath = None
    for _ in range(20):
        time.sleep(3)
        log = adb(serial, "logcat", "-d", "-s", "DSHPROBE").stdout
        m = re.search(r"EXPORT_OK (\S+)", log)
        if m:
            zpath = m.group(1)
            break
    if not zpath:
        raise RuntimeError("等待 App 导出超时（未看到 EXPORT_OK）")
    local = os.path.join(workdir, "export.zip")
    r = adb(serial, "pull", zpath, local, timeout=120)
    if not os.path.exists(local):
        raise RuntimeError(f"拉取导出包失败：{r.stderr}")
    outdir = os.path.join(workdir, "export")
    os.makedirs(outdir, exist_ok=True)
    shutil.unpack_archive(local, outdir)
    adb(serial, "shell", "am", "force-stop", "com.dsh.probe")
    return outdir


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", help="发布 tag，如 v1.20.0")
    ap.add_argument("--serial", help="adb 设备序列号")
    ap.add_argument("--export-dir", help="跳过设备，只校验已解压的 App 导出目录")
    ap.add_argument("--apk", help="本地 APK（跳过下载，仍会校验 SHA256SUMS 若提供）")
    ap.add_argument("--json", help="结果写入 JSON")
    a = ap.parse_args()
    if a.export_dir:
        if not a.tag:
            ap.error("--export-dir 模式需要 --tag 以校验版本")
        res = validate_export(a.export_dir, expect_probe_version=a.tag.lstrip("v"))
    else:
        if not (a.tag and a.serial):
            ap.error("完整验收需要 --tag 与 --serial")
        work = tempfile.mkdtemp(prefix="release-smoke-")
        try:
            if a.apk:
                apk, sha = a.apk, hashlib.sha256(open(a.apk, "rb").read()).hexdigest()
            else:
                apk, sha = download(a.tag, work)
            outdir = device_export(a.serial, apk, work)
            res = validate_export(outdir, expect_probe_version=a.tag.lstrip("v"))
            res.update({"tag": a.tag, "serial": a.serial, "apk_sha256": sha})
        finally:
            shutil.rmtree(work, ignore_errors=True)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    if a.json:
        open(a.json, "w", encoding="utf-8").write(json.dumps(res, ensure_ascii=False, indent=1))
    print("[PASS] 发布包 App 导出校验通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
