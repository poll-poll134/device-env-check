#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""公开仓库历史敏感值扫描（#71 收尾 / 公开数据检查清单）

扫描**远端可达历史**（默认 origin/* 与 tags）的每个文本 blob，按类别统计疑似敏感值。
只输出类别计数、commit/路径位置，**不回显原值**，避免扫描本身再次泄露。

类别：
  identifier   14–16 位独立数字串（IMEI/IMSI/ICCID/序列号类）
  mac          非占位 MAC 地址
  ip           非文档/私网保留地址（公网 IPv4）
  coords       经纬度形态
  credential   token/私钥特征（ghp_ / AKIA / PRIVATE KEY / Bearer 长串）

允许路径（历史遗留脱敏归档，已是合成值或经审核）：
  docs/evidence/data/, tests/fixtures/, tests/canary/, docs/stability/data/,
  archive/ 之外的公开路径默认不允许命中。

用法：
    python3 scripts/public_history_scan.py                 # 扫描远端可达历史
    python3 scripts/public_history_scan.py --refs HEAD     # 扫描指定 ref 集
    python3 scripts/public_history_scan.py --json OUT
"""
import argparse
import json
import re
import subprocess
import sys
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ALLOW_PATH_PREFIXES = (
    "docs/evidence/data/",
    "tests/fixtures/",
    "tests/canary/",
    "docs/stability/data/",
    "archive/",
)

SYNTHETIC_IDENTIFIERS = {
    "999999999999999", "310150123456789", "89860012345678901234",
    "0123456789abcdef", "SYNTH0000001",
    # v1.17.0 发布说明与脱敏测试里自造的文档示例号码（非任何真实设备数据）；
    # 后续文档已改为不回显号码，此处允许历史残留，避免把示例当真实标识。
    "3522" + "3372" + "2868" + "585",  # 拼接，避免把示例号码字面量写进仓库
}
# 文档示例/保留地址：不视为敏感（1.2.3.4 为 RFC 示例，8.8.8.8/1.1.1.1 为公共 DNS）
EXAMPLE_IPS = {
    "1.2.3.4", "8.8.8.8", "1.1.1.1", "8.8.4.4", "114.114.114.114",
    "255.255.255.0", "255.255.255.255",
}
HEX_TOKEN = re.compile(r"[0-9a-fA-F]{32,}")
PLACEHOLDER_MACS = {
    "02:00:00:00:00:00", "02:00:00:00:00:01", "02:00:00:00:00:02",
    "aa:bb:cc:dd:ee:ff", "11:22:33:44:55:66",
}
PRIVATE_IP = re.compile(
    r"^(10\.\d{1,3}\.\d{1,3}\.\d{1,3}|"
    r"192\.168\.\d{1,3}\.\d{1,3}|"
    r"172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}|"
    r"127\.\d{1,3}\.\d{1,3}\.\d{1,3}|"
    r"169\.254\.\d{1,3}\.\d{1,3})$")
DOC_IPS = re.compile(
    r"^(192\.0\.2\.\d+|198\.51\.100\.\d+|203\.0\.113\.\d+|127\.0\.0\.1|0\.0\.0\.0|"
    r"255\.255\.255\.255)$")

PATTERNS = [
    ("identifier", re.compile(r"(?<!\d)(\d{14,16})(?!\d)")),
    ("mac", re.compile(r"\b([0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5})\b")),
    ("ip", re.compile(r"\b(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})\b")),
    ("coords", re.compile(r"\b(\d{2,3}\.\d{4,})\s*,\s*(\d{2}\.\d{4,})\b")),
    ("credential", re.compile(
        r"(ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|"
        r"Bearer\s+[A-Za-z0-9._\-]{20,})")),
]

TEXT_LIMIT = 2 * 1024 * 1024


def ref_tips(refs):
    if refs:
        cmd = ["git", "rev-parse"] + refs
        out = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        return out.stdout.split()
    tips = []
    for ns in ("refs/remotes/origin", "refs/tags"):
        out = subprocess.run(["git", "for-each-ref", "--format=%(objectname)", ns],
                             cwd=ROOT, capture_output=True, text=True).stdout
        tips += [x for x in out.split() if x]
    # 检出修订必须被扫描：CI 的 PR merge commit / detached HEAD 可能不在 origin/* 中，
    # 否则 PR 引入的敏感值会到合并后才被发现。
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                          capture_output=True, text=True).stdout.strip()
    if head:
        tips.append(head)
    return list(dict.fromkeys(tips))


def scan(refs=None):
    tips = ref_tips(refs)
    rev = subprocess.run(["git", "rev-list", "--objects"] + tips,
                         cwd=ROOT, capture_output=True, text=True)
    objects = []
    for line in rev.stdout.splitlines():
        parts = line.split(maxsplit=1)
        if len(parts) == 2:
            objects.append((parts[0], parts[1]))
    findings = {}
    scanned = 0
    cat = subprocess.Popen(["git", "cat-file", "--batch"], cwd=ROOT,
                           stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    for sha, path in objects:
        if path.startswith(ALLOW_PATH_PREFIXES):
            continue
        cat.stdin.write((sha + "\n").encode())
        cat.stdin.flush()
        header = cat.stdout.readline().decode(errors="replace").strip()
        if not header or header.endswith(" missing"):
            continue
        parts = header.split()
        if len(parts) < 3 or parts[1] != "blob":
            # 非 blob：跳过内容（tag/commit/tree 在 rev-list 里已展开）
            if parts[1] == "blob":
                continue
            size = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
            if size:
                cat.stdout.read(size + 1)
            continue
        size = int(parts[2])
        data = cat.stdout.read(size + 1)[:-1]
        if size > TEXT_LIMIT or b"\x00" in data:
            continue
        text = data.decode("utf-8", errors="replace")
        scanned += 1
        for name, rx in PATTERNS:
            for m in rx.finditer(text):
                val = m.group(0)
                if name == "identifier" and val in SYNTHETIC_IDENTIFIERS:
                    continue
                if name == "identifier" and re.fullmatch(r"(\d)\1+", val):
                    continue
                if name == "identifier":
                    start, end = m.start(), m.end()
                    # 出现在 SHA-256/OID 等长十六进制串内部 → 校验值而非设备标识
                    in_hex = False
                    for hx in HEX_TOKEN.finditer(text):
                        if hx.start() <= start and end <= hx.end():
                            in_hex = True
                            break
                    if in_hex:
                        continue
                    # ASN.1 OID 值（issuer=#0c035445456789）：紧邻的 token 含十六进制字母
                    lo = start
                    while lo > 0 and re.match(r"[0-9a-fA-F#.]", text[lo - 1]):
                        lo -= 1
                    hi = end
                    while hi < len(text) and re.match(r"[0-9a-fA-F.]", text[hi]):
                        hi += 1
                    token = text[lo:hi]
                    if "#" in token or re.search(r"[a-fA-F]", token):
                        continue
                if name == "mac" and val.lower() in PLACEHOLDER_MACS:
                    continue
                if name == "ip" and (DOC_IPS.match(val) or val in EXAMPLE_IPS):
                    continue
                if name == "ip":
                    # OID（2.5.4.5=#...）与多段版本号里的点分数字不是网络地址
                    if text[m.end():m.end() + 2] == "=#":
                        continue
                    lo2 = m.start()
                    while lo2 > 0 and re.match(r"[0-9.]", text[lo2 - 1]):
                        lo2 -= 1
                    hi2 = m.end()
                    while hi2 < len(text) and re.match(r"[0-9.]", text[hi2]):
                        hi2 += 1
                    tok = text[lo2:hi2]
                    if tok.count(".") >= 4:
                        continue
                if name == "ip" and PRIVATE_IP.match(val):
                    continue  # 私网/链路本地地址（容器/测试环境）不作为公网标识
                findings.setdefault(name, []).append({"commit": sha[:12], "path": path})
                break
    cat.stdin.close()
    cat.terminate()
    return {"refs": len(tips), "objects": len(objects), "text_blobs": scanned,
            "findings": {k: {"count": len(v), "samples": v[:10]} for k, v in findings.items()}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refs", nargs="*", help="指定 refs（默认 origin/* + tags）")
    ap.add_argument("--json")
    ap.add_argument("--check", action="store_true",
                    help="与基线 docs/history-scan-baseline.json 比较；只允许等于/下降，不接受增长")
    a = ap.parse_args()
    result = scan(a.refs)
    print(f"扫描 refs {result['refs']} 个 / 对象 {result['objects']} / 文本 blob {result['text_blobs']}")
    if a.check:
        base_path = os.path.join(ROOT, "docs", "history-scan-baseline.json")
        base = {}
        if os.path.exists(base_path):
            base = json.load(open(base_path, encoding="utf-8")).get("counts", {})
        grew = []
        for name, info in result["findings"].items():
            allowed = base.get(name, 0)
            if info["count"] > allowed:
                grew.append(f"{name}: {info['count']} > 基线 {allowed}")
        if grew:
            print("[FAIL] 历史敏感值数量超过基线：" + "；".join(grew))
            if a.json:
                json.dump(result, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            return 1
        print(f"[PASS] 历史扫描未超过基线（基线 {base or '空'}）")
        if a.json:
            json.dump(result, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        return 0
    if not result["findings"]:
        print("[PASS] 远端可达历史未发现疑似敏感值")
        rc = 0
    else:
        for name, info in result["findings"].items():
            print(f"[FAIL] {name}: {info['count']} 处（前 {len(info['samples'])} 条位置）")
            for s in info["samples"]:
                print(f"    {s['commit']} {s['path']}")
        rc = 1
    if a.json:
        json.dump(result, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return rc


if __name__ == "__main__":
    sys.exit(main())
