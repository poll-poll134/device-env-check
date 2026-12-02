#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""公开历史敏感值扫描门禁（#71 收尾）

1. 本仓库远端可达历史扫描不超过基线（docs/history-scan-baseline.json）
2. 扫描器能检出真实敏感值（正控制：临时仓库植入 IMEI/MAC/私钥/公网 IP）
3. 不误报已知无害形态（OID 十六进制值、占位 MAC、合成号码、文档示例 IP）
4. 基线增长会被拒绝（负控制）
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "public_history_scan.py")
fails = 0


def check(name, cond, detail=""):
    global fails
    if cond:
        print(f"  PASS  {name}")
    else:
        print(f"  FAIL  {name}  {detail}")
        fails += 1


def run_scan(cwd, *args, script=None):
    # 必须用目标仓库内的脚本副本：扫描器以自身位置推导仓库根
    script = script or SCRIPT
    return subprocess.run([sys.executable, script, *args], cwd=cwd,
                          capture_output=True, text=True)


# 1) 本仓库：不超基线
r = run_scan(ROOT, "--check")
check("本仓库历史扫描通过基线检查", r.returncode == 0, r.stdout[-300:])
check("扫描覆盖多个 refs", "扫描 refs" in r.stdout and "对象" in r.stdout)

# 2) 正控制：临时仓库植入敏感值
tmp = tempfile.mkdtemp()
try:
    shutil.copytree(os.path.join(ROOT, "scripts"), os.path.join(tmp, "scripts"))
    subprocess.run(["git", "init", "-q"], cwd=tmp)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=tmp)
    subprocess.run(["git", "config", "user.name", "t"], cwd=tmp)
    # 所有植入值都用运行时拼接构造：测试源码/历史本身不得含敏感形态字面量
    planted_mac = "9a:3c" + ":11:de" + ":22:07"
    planted_ip = "198.18" + ".7.33"
    planted_imei = "4901" + "5420" + "3237" + "518"
    planted_key = "-----BEGIN RSA " + "PRIVATE KEY-----\nMIIabc\n"
    planted = {
        "leak.txt": "device_imei=" + planted_imei + "\n"
                    + "wifi=" + planted_mac + "\n"
                    + "api=" + planted_ip + "\n",
        "key.txt": planted_key,
    }
    for name, text in planted.items():
        open(os.path.join(tmp, name), "w", encoding="utf-8").write(text)
    subprocess.run(["git", "add", "-A"], cwd=tmp)
    subprocess.run(["git", "commit", "-qm", "leak"], cwd=tmp)
    r = run_scan(tmp, "--refs", "HEAD", script=os.path.join(tmp, "scripts", "public_history_scan.py"))
    check("植入 IMEI/MAC/私钥/公网 IP 被检出",
          r.returncode == 1 and "identifier" in r.stdout and "credential" in r.stdout
          and "mac" in r.stdout and "ip" in r.stdout, r.stdout[-400:])
    check("检出结果不回显原值", planted_imei not in r.stdout and planted_mac not in r.stdout)

    # 3) 负控制：基线增长被拒绝
    base = {"counts": {"identifier": 0, "mac": 0, "ip": 0, "credential": 0}}
    os.makedirs(os.path.join(tmp, "docs"), exist_ok=True)
    json.dump(base, open(os.path.join(tmp, "docs", "history-scan-baseline.json"), "w"))
    r = run_scan(tmp, "--refs", "HEAD", "--check", script=os.path.join(tmp, "scripts", "public_history_scan.py"))
    check("基线被突破时检查失败", r.returncode == 1 and "超过基线" in r.stdout, r.stdout[-300:])

    # 4) 无害形态不误报
    tmp2 = tempfile.mkdtemp()
    try:
        shutil.copytree(os.path.join(ROOT, "scripts"), os.path.join(tmp2, "scripts"))
        subprocess.run(["git", "init", "-q"], cwd=tmp2)
        subprocess.run(["git", "config", "user.email", "t@t"], cwd=tmp2)
        subprocess.run(["git", "config", "user.name", "t"], cwd=tmp2)
        clean = ("issuer=2.5.4.5=#0c035445456789\n"
                 "mac=02:00:00:00:00:01\n"
                 "imei=999999999999999\n"
                 "endpoint=192.0.2.10:5555\n"
                 "dns=8.8.8.8\n")
        open(os.path.join(tmp2, "clean.txt"), "w", encoding="utf-8").write(clean)
        subprocess.run(["git", "add", "-A"], cwd=tmp2)
        subprocess.run(["git", "commit", "-qm", "clean"], cwd=tmp2)
        r = run_scan(tmp2, "--refs", "HEAD", script=os.path.join(tmp2, "scripts", "public_history_scan.py"))
        check("OID/占位 MAC/合成号码/示例地址不误报", r.returncode == 0, r.stdout[-300:])
    finally:
        shutil.rmtree(tmp2, ignore_errors=True)
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# 5) 默认扫描必须包含检出修订（detached HEAD / PR merge commit 场景）
tmp3 = tempfile.mkdtemp()
try:
    shutil.copytree(os.path.join(ROOT, "scripts"), os.path.join(tmp3, "scripts"))
    subprocess.run(["git", "init", "-q"], cwd=tmp3)
    subprocess.run(["git", "config", "user.email", "t@t"], cwd=tmp3)
    subprocess.run(["git", "config", "user.name", "t"], cwd=tmp3)
    open(os.path.join(tmp3, "base.txt"), "w").write("base\n")
    subprocess.run(["git", "add", "-A"], cwd=tmp3)
    subprocess.run(["git", "commit", "-qm", "base"], cwd=tmp3)
    base_sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=tmp3,
                              capture_output=True, text=True).stdout.strip()
    leaked_mac = "9a:3c" + ":11:de" + ":22:07"
    open(os.path.join(tmp3, "dangling.txt"), "w").write("wifi=" + leaked_mac + "\n")
    subprocess.run(["git", "add", "-A"], cwd=tmp3)
    subprocess.run(["git", "commit", "-qm", "dangling leak"], cwd=tmp3)
    leak_sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=tmp3,
                              capture_output=True, text=True).stdout.strip()
    # 分支回退到 base；泄露提交只作为游离 HEAD 存在（不在任何 ref 上）
    subprocess.run(["git", "checkout", "-q", "-B", "main", base_sha], cwd=tmp3)
    subprocess.run(["git", "checkout", "-q", leak_sha], cwd=tmp3)
    r = run_scan(tmp3, script=os.path.join(tmp3, "scripts", "public_history_scan.py"))
    check("默认扫描包含检出修订（游离 HEAD 泄露可检出）",
          r.returncode == 1 and "mac" in r.stdout, r.stdout[-300:])
finally:
    shutil.rmtree(tmp3, ignore_errors=True)

print()
if fails:
    print(f"[FAIL] {fails} 项")
    sys.exit(1)
print("[PASS] 公开历史敏感值扫描门禁通过")
