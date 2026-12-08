#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
score.py —— 解析探针 APK 的输出，给出云机健壮度评分

用法:
    python3 score.py <probe.txt> [--json out.json] [--md out.md]

判定:
    HIT   红队命中（App 零权限即可检出云机 / 自相矛盾）  -> 蓝队失守
    MISS  蓝队守住（App 读不到，或本身正常）
    INFO  仅记录，不参与评分（需人工判读）

评分: 健壮度 = MISS / (HIT + MISS) * 100
"""

import argparse
import inspect
import json
import os
import re
import sys
import time

G, R, Y, DIM, B, CY, RST = "\033[32m", "\033[31m", "\033[33m", "\033[2m", "\033[1m", "\033[36m", "\033[0m"
if not sys.stdout.isatty():
    G = R = Y = DIM = B = CY = RST = ""

CATS = {
    "K": "容器 / 命名空间",
    "I": "身份 / 属性",
    "H": "硬件档案",
    "N": "网络 / 外设",
    "S": "系统 / 软件栈",
    "B": "行为层",
    "R": "区域一致性",
    "A": "设备证明",
}

# 分层：HARD = 无需真机基线即可判定；HEUR = 启发式，需对照组；INFO = 只记录不计分
HARD = {"K01", "K02", "K09", "I05", "I06", "I07", "I10"}
INFO = {"I09", "R01", "K08", "I08", "H02", "S04", "N01", "I02", "I11", "RG02", "ATT02", "B01", "K03"}

# 判据集版本：判据语义、阈值、INFO 条件发生任何变化都必须递增
# 1.3.0：分母稳定化（P0 裁定方案 B+A）——采集可用性类判据移出评分、其余判据固定计入分母
RULESET_VERSION = "1.3.3"
# 计分集合版本（#197）：人工维护的定义版本；跨此版本不可直接比较
SCORED_SET_VERSION = "1.3.0"


def scored_set_id_from_ids(ids):
    """由实际计分 rule IDs 规范化计算 SHA-256（#197）。

    规范化：去重 → 字典序升序 → 以 "\n" 连接 → UTF-8 → SHA-256 小写十六进制。
    这样同一集合无论传入顺序如何，id 都相同；集合内容变化则 id 必变。
    """
    import hashlib
    norm = "\n".join(sorted(set(ids)))
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def scored_set_id():
    return scored_set_id_from_ids(scored_ids())

# 采集可用性类判据（P0 裁定方案 B）：只反映"这次能不能读到"，不反映设备风险，
# 因此移出评分分母，单独在「采集可用性」段展示。
AVAILABILITY = {"K04", "K05", "K06", "K07"}


def scored_ids():
    """固定计分集合（P0 裁定方案 A）：由判据定义决定，不随单次采集可用性变化。

    - 固定 INFO 项不计分
    - 采集可用性项不计分
    - 其余一律计入分母；缺证据时按"未命中"处理，并在「证据缺口」中单独列出
    """
    return [c[0] for c in CHECKS if c[0] not in INFO and c[0] not in AVAILABILITY]

# ---------------- B1 结果模型元数据 ----------------
# 来源声明：与 docs/b1-design.md §14.7 双向一致（tests/b1_model_test.py 校验）
REQUIRES = {
    "ATT01": ['api.keystore'],
    "ATT02": ['api.keystore'],
    "B01": ['api.sensor'],
    "CAM01": ['api.camera2'],
    "H01": ['api.build', 'proc.cpuinfo', 'prop'],
    "H02": ['api.display'],
    "H03": ['api.camera2'],
    "H04": ['api.sensor'],
    "H05": ['api.pkgmanager', 'api.vibrator'],
    "H06": ['api.pkgmanager'],
    "H07": ['api.build', 'api.gles', 'prop'],
    "H09": ['api.sensor'],
    "I01": ['api.build'],
    "I02": ['api.build'],
    "I03": ['prop'],
    "I04": ['prop'],
    "I05": ['prop'],
    "I06": ['prop'],
    "I07": ['prop'],
    "I08": ['api.build', 'prop'],
    "I09": ['api.build', 'prop'],
    "I10": ['prop'],
    "I11": ['proc.cpuinfo', 'prop'],
    "K01": ['proc.mounts'],
    "K02": ['proc.cgroup'],
    "K03": ['api.clock'],
    "K04": ['proc.devicetree'],
    "K05": ['proc.version'],
    "K06": ['fs.dev'],
    "K07": ['proc.input'],
    "K08": ['sys.thermal'],
    "K09": ['native.uname'],
    "N01": ['net.iface'],
    "N02": ['api.settings'],
    "N03": ['api.pkgmanager'],
    "R01": ['api.drm'],
    "RG01": ['api.telephony'],
    "RG02": ['api.telephony'],
    "S01": ['fs.system'],
    "S02": ['fs.system'],
    "S03": ['api.pkgmanager'],
    "S04": ['api.pkgmanager'],
    "SI01": ['api.build'],
    "SI02": ['net.loopback'],
    "SI03": ['api.pkgmanager'],
    "SI04": ['prop'],
}

# 判定对象就是"来源是否可用"的判据：读取失败即观测结果（§14.1）
JUDGES_AVAILABILITY = {"K04", "K05", "K06", "K07"}

# B1 结果分类：chain + category（设计 §2.1；B1 全部为环境链，能力链留给 B2）
CATEGORY_EN = {
    "K": "container", "I": "identity", "H": "hardware", "N": "network",
    "S": "system", "B": "behavior", "R": "region", "A": "attestation",
}
TEST_VERSION = 1

# 运行时 INFO 原因码：与 docs/check-mapping.json 的 info_reason 一致（测试校验）
INFO_REASON = {
    "K03": "legacy_downgraded",
    "K08": "insufficient_evidence",
    "I08": "superseded",
    "I09": "non_discriminative",
    "H02": "non_discriminative",
    "R01": "deferred",
    "B01": "insufficient_evidence",
    "RG02": "non_discriminative",
    "ATT02": "insufficient_evidence",
    "N01": "non_discriminative",
    "S04": "non_discriminative",
    "CAM01": "insufficient_evidence",
    "I02": "non_discriminative",
    "I11": "non_discriminative",
}

CHECKS = []  # (id, cat, name, verdict_fn, detail_fn)


def chk(cid, cat, name, verdict, detail=None):
    CHECKS.append((cid, cat, name, verdict, detail or (lambda kv: "")))


def evaluate(kv):
    """唯一的判定入口：命令行、校验器都调用它，避免各自重实现导致漂移。"""
    rows = []
    for cid, cat, name, fn, df in CHECKS:
        try:
            res = fn(kv)
            if isinstance(res, str) and res == "INFO":
                verdict, hit = "INFO", None
            else:
                hit = bool(res)
                verdict = "HIT" if hit else "MISS"
        except Exception:
            verdict, hit = "INFO", None
        if cid == "CAM01":
            cam = kv.get("CAM_FRAMES", "")
            if cam.startswith("ERR") or any(x in cam for x in ("no-frame", "no-camera", "timeout", "failed")):
                verdict, hit = "INFO", None
        if cid in INFO:
            verdict = "INFO"
        rows.append((cid, cat, name, verdict, df(kv)))
    return rows


def judge_key_map():
    """检查项 → 判定所需采集键（来自 docs/collect-key-map.json 的 role=judge 反查）。

    依赖缺失时返回空表而不是抛错：覆盖率只是可信度提示，不应让评分本身失败。
    """
    import json
    import os
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "docs", "collect-key-map.json")
    try:
        keys = json.load(open(path, encoding="utf-8"))["keys"]
    except Exception:
        return {}
    out = {}
    for key, meta in keys.items():
        if meta.get("role") != "judge":
            continue
        for cid in meta.get("used_by") or []:
            out.setdefault(cid, []).append(key)
    return out


# 一条判据「有证据」的定义：其判定依赖的键中，至少一半是可用值
EVIDENCE_KEY_RATIO = 0.5
# 全局可判定阈值：有证据的判据占比 >= 该值才给出相对指数（#44）
MIN_ASSESSABLE_RATIO = 0.6


def _usable(v):
    if v is None:
        return False
    v = str(v).strip()
    return v != "" and not v.startswith("ERR")


def coverage(kv, rows):
    """采集证据覆盖度（#44）：区分「判据不成立」与「根本没有证据」。

    返回值字段：
      checks_with_keys    有依赖声明的判据数
      checks_with_evidence 其中证据充足的判据数
      ratio               证据覆盖率
      assessable          是否足以给出相对指数（ratio >= MIN_ASSESSABLE_RATIO）
      missing             证据不足的判据 ID（按缺失键数排序）
    """
    jmap = judge_key_map()
    scored_ids = [r[0] for r in rows if r[3] in ("HIT", "MISS", "INFO")]
    with_keys = [cid for cid in scored_ids if jmap.get(cid)]
    with_evidence = 0
    missing = []
    for cid in with_keys:
        keys = jmap[cid]
        ok = sum(1 for k in keys if _usable(kv.get(k)))
        if keys and ok / len(keys) >= EVIDENCE_KEY_RATIO:
            with_evidence += 1
        else:
            missing.append((cid, len(keys) - ok, len(keys)))
    ratio = (with_evidence / len(with_keys)) if with_keys else 0.0
    missing.sort(key=lambda x: (-x[1], x[0]))
    return {
        "checks_with_keys": len(with_keys),
        "checks_with_evidence": with_evidence,
        "ratio": round(ratio, 4),
        "assessable": ratio >= MIN_ASSESSABLE_RATIO,
        "min_assessable_ratio": MIN_ASSESSABLE_RATIO,
        "missing": [{"id": cid, "missing_keys": miss, "total_keys": total}
                    for cid, miss, total in missing],
    }


def ruleset_fingerprint():
    """规则指纹：覆盖判据语义、其依赖的辅助函数与全局常量。

    只哈希判据 lambda 源码不够——修改 SOC_CPU_EXPECT、num() 等不会改变 lambda 源码，
    却会改变判定语义。这里用 AST 收集每条判据引用到的模块级定义，递归纳入哈希。
    """
    import ast
    import hashlib
    import json as _json
    import textwrap

    src = open(__file__, encoding="utf-8").read()

    def module_defs():
        tree = ast.parse(src)
        defs = {}
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                defs[node.name] = ast.get_source_segment(src, node) or ""
            elif isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        defs[t.id] = ast.get_source_segment(src, node) or ""
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                defs[node.target.id] = ast.get_source_segment(src, node) or ""
        return defs

    def names_in(code):
        try:
            tree = ast.parse(textwrap.dedent(code))
        except Exception:
            return set()
        out = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Name):
                out.add(n.id)
        return out

    try:
        defs = module_defs()

        def closure(seed_code):
            """从判据源码出发，递归收集引用到的模块级定义"""
            seen = {}
            queue = list(names_in(seed_code))
            while queue:
                name = queue.pop()
                if name in seen or name not in defs:
                    continue
                code = defs[name]
                seen[name] = code
                queue.extend(names_in(code))
            return seen

        parts = []
        for cid, cat, name, fn, _df in sorted(CHECKS, key=lambda x: x[0]):
            try:
                fn_src = inspect.getsource(fn)
            except Exception:
                fn_src = ""
            deps = closure(fn_src)
            parts.append({
                "id": cid, "cat": cat, "name": name,
                "verdict_src": re.sub(r"\s+", " ", fn_src).strip(),
                "deps": {k: re.sub(r"\s+", " ", v).strip() for k, v in sorted(deps.items())},
                "info": cid in INFO, "hard": cid in HARD,
            })
        # 判定结果还依赖统一执行入口 evaluate() 的语义（异常降级、CAM01 覆盖、
        # INFO 强制覆盖、返回值归一化）。只改执行语义而不改判据也要让指纹变化。
        eval_src = defs.get("evaluate", "")
        eval_deps = closure(eval_src)
        blob = _json.dumps(
            {"version": RULESET_VERSION, "checks": parts,
             "execute": re.sub(r"\s+", " ", eval_src).strip(),
             "execute_deps": {k: re.sub(r"\s+", " ", v).strip()
                              for k, v in sorted(eval_deps.items()) if k != "evaluate"},
             "cats": CATS, "info": sorted(INFO), "hard": sorted(HARD)},
            sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]
    except Exception:
        # 解析失败时回退整文件哈希（宁可频繁失效，也不能漏掉语义变化）
        blob = src + RULESET_VERSION
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def soc_string(kv):
    """统一两侧的 SoC 字符串构造：缺失与 unknown 都视为没有信息。"""
    vals = []
    for key in ("B_SOC_MODEL", "G_ro_board_platform", "B_BOARD"):
        v = (kv.get(key) or "").strip().lower()
        if v and v not in ("unknown", "null", "absent"):
            vals.append(v)
    return " | ".join(vals)


from mask import mask_kv, mask_value


def mask_id(v, keep_head=4, keep_tail=2):
    """设备标识脱敏（保留接口名，内部走统一策略）"""
    return mask_value("G_persist_radio_vsim_dbg_imei", v)


def is_err(v):
    return v is None or v.startswith("ERR:") or v == ""


def num(v, default=0):
    try:
        return int(re.sub(r"[^0-9-]", "", v))
    except Exception:
        return default


# ---------------- K 容器 ----------------
chk("K01", "K", "lxcfs 挂载对 App 可见",
    lambda kv: num(kv.get("F_MOUNTS_LXC_COUNT")) > 0,
    lambda kv: kv.get("F_MOUNTS_LXC_SAMPLE", "")[:90])

chk("K02", "K", "cgroup 暴露 systemd 宿主机",
    lambda kv: kv.get("F_CGROUP_SYSTEMD") == "YES",
    lambda kv: kv.get("F_CGROUP_HEAD", ""))

chk("K03", "K", "累计深度睡眠时长（elapsedRealtime - uptimeMillis，仅记录）",
    lambda kv: (num(kv.get("T_ELAPSED_MS")) - num(kv.get("T_UPTIME_MS"))) > 30 * 86400 * 1000,
    lambda kv: "elapsed=%.1fd uptime=%.1fd delta=%.1fd" % (
        num(kv.get("T_ELAPSED_MS")) / 86400e3,
        num(kv.get("T_UPTIME_MS")) / 86400e3,
        (num(kv.get("T_ELAPSED_MS")) - num(kv.get("T_UPTIME_MS"))) / 86400e3))

chk("K04", "K", "/proc/device-tree 对 App 可读",
    lambda kv: not is_err(kv.get("F_DT_MODEL", "ERR:")),
    lambda kv: kv.get("F_DT_MODEL", ""))

chk("K05", "K", "/proc/version 对 App 可读",
    lambda kv: not is_err(kv.get("F_PROC_VERSION", "ERR:")),
    lambda kv: kv.get("F_PROC_VERSION", "")[:70])

chk("K06", "K", "/dev 目录可枚举",
    lambda kv: not is_err(kv.get("F_DEV_COUNT", "ERR:")),
    lambda kv: "count=%s board_nodes=%s" % (kv.get("F_DEV_COUNT"), kv.get("F_DEV_BOARD_NODES", "")))

chk("K07", "K", "/proc/bus/input/devices 可读",
    lambda kv: not is_err(kv.get("F_INPUT_READ", "ERR:")),
    lambda kv: kv.get("F_INPUT_READ", "")[:70])

chk("K08", "K", "/sys/class/thermal 可读",
    lambda kv: not is_err(kv.get("F_THERMAL_TYPE", "ERR:")),
    lambda kv: kv.get("F_THERMAL_TYPE", ""))

# ---------------- I 身份 / 属性 ----------------
chk("K09", "K", "uname() 系统调用暴露宿主内核与主机名",
    lambda kv: (lambda u: not is_err(u) and bool(re.search(r"_[0-9a-f]{8}-[0-9a-f]{4}", u)))(kv.get("N_UNAME", "ERR:")),
    lambda kv: (kv.get("N_UNAME", "") or "")[:90])

chk("I01", "I", "fingerprint 版本与 RELEASE 不符",
    lambda kv: kv.get("B_FP_SELF_CONSISTENT") == "MISMATCH",
    lambda kv: "%s  vs RELEASE=%s" % (kv.get("B_FINGERPRINT", ""), kv.get("B_RELEASE")))

chk("I02", "I", "Build.DISPLAY 带 test-keys 但 TAGS=release-keys",
    lambda kv: "test-keys" in kv.get("B_DISPLAY", "") and "release-keys" in kv.get("B_TAGS", ""),
    lambda kv: "DISPLAY=%s TAGS=%s" % (kv.get("B_DISPLAY"), kv.get("B_TAGS")))

chk("I03", "I", "安全补丁晚于构建日期",
    lambda kv: (lambda pd, bd: pd and bd and pd[:4] > bd[-4:])(kv.get("G_ro_build_version_security_patch", ""),
                                                              kv.get("G_ro_build_date", "")),
    lambda kv: "patch=%s build=%s" % (kv.get("G_ro_build_version_security_patch"),
                                      kv.get("G_ro_build_date")))

chk("I04", "I", "OTA 指向内网地址",
    lambda kv: bool(re.search(r"(192\.168\.|10\.|172\.(1[6-9]|2\d|3[01])\.|127\.0\.0\.1)", kv.get("G_ro_product_ota_host", ""))),
    lambda kv: kv.get("G_ro_product_ota_host", ""))

# #127：I05 只说 count 无法让使用者理解证据，补"已知键可读性"（不新增采集）
_VSIM_KNOWN_KEYS = ("G_persist_radio_vsim_dbg_imei", "G_persist_radio_vsim_dbg_imsi",
                    "G_persist_radio_vsim_dbg_iccid", "G_persist_radio_vsim_msisdn")


def _vsim_known_readable(kv):
    """已知 vsim 键中"真的读到值"的数量（ABSENT/ERR/空都算不可读）。"""
    count = 0
    for k in _VSIM_KNOWN_KEYS:
        v = (kv.get(k) or "").strip()
        if v and v != "ABSENT" and not is_err(v):
            count += 1
    return count


chk("I05", "I", "虚拟 SIM 属性泄漏（vsim）",
    lambda kv: num(kv.get("G_VSIM_PROP_COUNT")) > 0,
    lambda kv: "getprop 中 vsim 属性行数=%s；已知键可读 %d/4"
                % (kv.get("G_VSIM_PROP_COUNT"), _vsim_known_readable(kv)))

chk("I06", "I", "RIL 实现名自带 vsim",
    lambda kv: "vsim" in kv.get("G_gsm_version_ril-impl", "").lower(),
    lambda kv: "gsm.version.ril-impl=%s%s" % (
        kv.get("G_gsm_version_ril-impl", ""),
        "（值含 vsim）" if "vsim" in kv.get("G_gsm_version_ril-impl", "").lower() else ""))

chk("I07", "I", "App 可直接读到 vsim IMEI",
    lambda kv: bool(re.fullmatch(r"\d{14,16}", (kv.get("G_persist_radio_vsim_dbg_imei") or "").strip() or "-")),
    lambda kv: _i07_detail(kv.get("G_persist_radio_vsim_dbg_imei", "")))


def _i07_detail(v):
    """#127：交付包里显示真实号码会让人误读，改为"可读 + 位数 + 已脱敏"说明。

    注意：不可读分支也不回显原始值——它可能是任意字符串（含敏感/金丝雀值）。
    """
    digits = (v or "").strip()
    if re.fullmatch(r"\d{14,16}", digits or "-"):
        return "可读 · %d 位数字（报告统一脱敏，不展示号码）" % len(digits)
    if not digits:
        return "不可读（空）"
    if digits.startswith("ERR:"):
        return "不可读（采集受限）"
    return "不可读（值不可用作号码）"

chk("I08", "I", "board.platform 与 SOC_MODEL 不属于同一代",
    lambda kv: (lambda p, m: bool(p) and bool(m) and p.replace("sm", "")[:2] != m.replace("SM", "").replace("QTI", "")[:2])(
        kv.get("G_ro_board_platform", "").lower(), kv.get("B_SOC_MODEL", "")),
    lambda kv: "board=%s SOC_MODEL=%s" % (kv.get("G_ro_board_platform"), kv.get("B_SOC_MODEL")))

chk("I09", "I", "first_api_level 被改成 34",
    lambda kv: kv.get("G_ro_product_first_api_level") == "34",
    lambda kv: "first_api_level=%s SDK=%s" % (kv.get("G_ro_product_first_api_level"), kv.get("B_SDK")))

chk("I10", "I", "存在名为 fake_sensor 的属性",
    lambda kv: kv.get("G_persist_sys_fake_sensor", "ABSENT") != "ABSENT",
    lambda kv: "persist.sys.fake_sensor=%s" % (kv.get("G_persist_sys_fake_sensor"),))

def _disp_mismatch(kv):
    w, h = kv.get("G_persist_sys_display_width", ""), kv.get("G_persist_sys_display_height", "")
    r = kv.get("G_persist_vendor_resolution_main", "")
    if not (w.isdigit() and h.isdigit() and r):
        return False
    return r.split("@")[0] != "%sx%s" % (w, h)


chk("I11", "I", "display 属性与 framebuffer 分辨率矛盾",
    _disp_mismatch,
    lambda kv: "%sx%s vs %s" % (kv.get("G_persist_sys_display_width"),
                                kv.get("G_persist_sys_display_height"),
                                kv.get("G_persist_vendor_resolution_main")))

# ---------------- H 硬件 ----------------
# 宣称 SoC -> 期望的 CPU part 拓扑。只收录已核实过的平台；
# 未收录的 SoC 不做判定（返回 INFO），避免把单一平台的经验当成通用规则。
# 同一 SoC 存在多种核心配置变体，因此每个平台记录**可接受的拓扑集合**，
# 命中任一即视为匹配。表中条目均经本仓样本或公开规格核对。
SOC_CPU_EXPECT = {
    # 宿主平台
    "rk3588": [{"0xd0b": 4, "0xd05": 4}],                    # 4x A76 + 4x A55
    # 宣称平台（主场景：RK3588 伪装 SM-A5360）
    "universal8825": [{"0xd41": 2, "0xd05": 6}],             # Exynos 1280: 2x A78 + 6x A55
    "exynos 1280": [{"0xd41": 2, "0xd05": 6}],
    # OnePlus PJA110 实测为 2x X3 + 1x A715，与常见 1+2 变体并存
    "sm8550": [{"0xd4d": 1, "0xd4e": 2, "0xd47": 2, "0xd46": 3},
               {"0xd4d": 2, "0xd4e": 1, "0xd47": 2, "0xd46": 3}],
    "kalama": [{"0xd4d": 1, "0xd4e": 2, "0xd47": 2, "0xd46": 3},
               {"0xd4d": 2, "0xd4e": 1, "0xd47": 2, "0xd46": 3}],
}


def h01(kv):
    soc = soc_string(kv)
    parts = kv.get("F_CPU_PARTS", "")
    if not parts or not soc:
        return "INFO"
    for key, topologies in SOC_CPU_EXPECT.items():
        if key in soc:
            matched = any(
                all(parts.count(part) == cnt for part, cnt in topo.items())
                for topo in topologies
            )
            return not matched
    return "INFO"


chk("H01", "H", "CPU 拓扑与宣称 SoC 不符",
    h01,
    lambda kv: "%s cores=%s soc=%s" % (
        kv.get("F_CPU_PARTS"), kv.get("F_CPU_CORES"), soc_string(kv) or "?"))

chk("H02", "H", "显示设备名为通用中文串",
    lambda kv: any(x in kv.get("D_NAME", "") for x in ("内置屏幕", "内置", "屏幕")),
    lambda kv: "%s  %s" % (kv.get("D_NAME"), kv.get("D_MODE")))

chk("H03", "H", "所有相机分辨率都低于 2MP",
    lambda kv: (lambda m: bool(m) and all(int(x) < 1920 for x in m))(re.findall(r"px=(\d+)x", kv.get("CAM_IDS", ""))),
    lambda kv: "count=%s %s" % (kv.get("CAM_COUNT"), kv.get("CAM_IDS", "")[:80]))

chk("H04", "H", "传感器列表存在重复项",
    lambda kv: (lambda s: len(s) != len(set(s)))(_sen_descs(kv.get("SEN_LIST", ""))),
    lambda kv: "count=%s %s" % (kv.get("SEN_COUNT"), kv.get("SEN_LIST", "")[:80]))

chk("H05", "H", "无马达但宣称有指纹/NFC",
    lambda kv: kv.get("V_HAS_VIBRATOR", "").lower() == "false" and "fingerprint=true" in kv.get("P_FEATURES", ""),
    lambda kv: "hasVibrator=%s fingerprint=%s" % (
        kv.get("V_HAS_VIBRATOR"),
        "fingerprint=true" in kv.get("P_FEATURES", "")))

def _feat(kv, needle):
    for tok in kv.get("P_FEATURES", "").split():
        if needle in tok.lower():
            return tok
    return ""


chk("H06", "H", "厂商私有 feature 泄漏（rockchip=true）",
    lambda kv: _feat(kv, "rockchip").endswith("=true"),
    lambda kv: _feat(kv, "rockchip"))

def _h07_soc_missing(kv):
    """SoC 型号不可用（如 Android ≤11 没有 Build.SOC_MODEL）→ 无法比较，记证据缺口。"""
    m = (kv.get("B_SOC_MODEL") or "").strip().lower()
    return not m or m.startswith("err") or m in ("unknown", "null", "absent")


chk("H07", "H", "GL 渲染器厂商与 SoC 厂商不一致",
    lambda kv: "INFO" if _h07_soc_missing(kv) else
               (lambda r, m: ("adreno" in r.lower() and "qti" not in m.lower() and "sm" not in m.lower()) or
                ("mali" in r.lower() and ("qti" in m.lower() or "sm" in m.lower())))(
                   kv.get("G_RENDERER", ""), kv.get("B_SOC_MODEL", "")),
    lambda kv: "%s | SOC=%s" % (kv.get("G_RENDERER", "")[:40], kv.get("B_SOC_MODEL")))

# ---------------- N 网络 / 外设 ----------------
chk("R01", "H", "Widevine 声称支持但实为不可用",
    lambda kv: kv.get("R_WIDEVINE") == "true" and kv.get("R_WV_LEVEL", "").startswith("ERR"),
    lambda kv: "isCryptoSchemeSupported=%s / new MediaDrm=%s" % (
        kv.get("R_WIDEVINE"), kv.get("R_WV_LEVEL", "")[:70]))

chk("B01", "B", "传感器吞吐/方差不像真实 MEMS",
    lambda kv: (lambda t: bool(t) and (lambda m: m and (int(m.group(1)) < 15 or float(m.group(2)) < 0.0005))(
        re.search(r"accel_n=(\d+) accel_std=([0-9.]+)", t)))(kv.get("M_SENSOR_NOISE", "")),
    lambda kv: kv.get("M_SENSOR_NOISE", "")[:90])

chk("H09", "H", "传感器 vendor 全部相同（非真实器件型号）",
    lambda kv: (lambda v: len(v) >= 3 and len(set(v)) == 1)(_sen_vendors(kv.get("SEN_LIST", ""))),
    lambda kv: "vendors=" + ",".join(sorted(set(_sen_vendors(kv.get("SEN_LIST", ""))))[:4]))

chk("CAM01", "B", "相机两帧字节相同 / 画面纯色（假相机）",
    lambda kv: (lambda t: "identical=true" in t or
                (lambda m: bool(m) and float(m.group(1)) < 0.01)(re.search(r"lum_std=([0-9.]+)", t)))(
        kv.get("CAM_FRAMES", "")),
    lambda kv: kv.get("CAM_FRAMES", "")[:80])

def _tz_ok(country, tz):
    if not country or not tz:
        return True
    country, tz = country.upper(), tz
    if country == "CN":
        return tz.startswith(("Asia/Shanghai", "Asia/Chongqing", "Asia/Urumqi",
                              "Asia/Harbin", "Asia/Taipei", "Asia/Hong_Kong",
                              "Asia/Macau", "PRC"))
    if country == "US":
        return tz.startswith("America/") or tz.startswith("Pacific/Honolulu")
    if country in ("GB", "DE", "FR", "IT", "ES", "NL", "PL", "SE"):
        return tz.startswith("Europe/")
    if country in ("JP", "KR", "SG", "MY", "TH", "VN", "PH", "ID", "IN"):
        return tz.startswith("Asia/")
    return True


chk("RG01", "R", "SIM 国家与系统时区不符",
    lambda kv: not _tz_ok(kv.get("RG_SIM_COUNTRY", ""), kv.get("RG_TZ", "")),
    lambda kv: "sim=%s tz=%s locale=%s" % (kv.get("RG_SIM_COUNTRY"), kv.get("RG_TZ"),
                                           kv.get("RG_LOCALE")))

chk("RG02", "R", "语言区域与系统时区不符",
    lambda kv: not _tz_ok(kv.get("RG_LOCALE_COUNTRY", ""), kv.get("RG_TZ", "")),
    lambda kv: "locale=%s/%s tz=%s" % (kv.get("RG_LOCALE_COUNTRY"), kv.get("RG_LOCALE"),
                                       kv.get("RG_TZ")))

# 设备证明
chk("ATT01", "A", "KeyStore 证明缺失或非硬件级",
    lambda kv: (lambda t: bool(t) and (("ext=False" in t) or ("chain=0" in t) or
                                       ("chain=1 " in t)))(kv.get("ATT_RESULT", "")),
    lambda kv: kv.get("ATT_RESULT", "")[:80])

chk("ATT02", "A", "证明链签发者非可信硬件根",
    lambda kv: (lambda t: "issuer=" in t and not any(
        x in t for x in ("Attestation", "StrongBox", "Keymaster", "TEE")))(kv.get("ATT_RESULT", "")),
    lambda kv: kv.get("ATT_RESULT", "")[:80])

# 系统完整性
chk("SI01", "S", "构建为 test-keys",
    lambda kv: "test-keys" in kv.get("SI_TAGS", ""),
    lambda kv: "tags=%s" % kv.get("SI_TAGS"))

chk("SI02", "S", "本机 Frida 端口开放",
    lambda kv: kv.get("SI_FRIDA_27042") == "open" or kv.get("SI_FRIDA_27043") == "open",
    lambda kv: "27042=%s 27043=%s" % (kv.get("SI_FRIDA_27042"), kv.get("SI_FRIDA_27043")))

chk("SI03", "S", "可见 hook / 多开相关包",
    lambda kv: kv.get("SI_HOOK_PKGS", "none") != "none",
    lambda kv: kv.get("SI_HOOK_PKGS", "")[:70])

chk("SI04", "S", "存在模拟器相关属性",
    lambda kv: kv.get("SI_EMU_PROPS") == "YES",
    lambda kv: "emulator_props=%s" % kv.get("SI_EMU_PROPS"))

chk("N01", "N", "wlan0 使用容器私网地址",
    lambda kv: bool(re.search(r"\b172\.(1[6-9]|2\d|3[01])\.\d+\.\d+", kv.get("N_LINK_ADDR", "")))
                and "wlan0" in kv.get("N_LINK_ADDR", ""),
    lambda kv: kv.get("N_LINK_ADDR", ""))

# 耳机/消费音频品牌与型号词（#49）：清单式是治标，但配合「与设备型号无关」结构判断可显著减少漏检
_HEADPHONE_BRANDS = (
    "jbl", "sony", "bose", "sennheiser", "beats", "realme", "soundcore", "anker",
    "edifier", "marshall", "harman", "akg", "audio-technica", "jabra", "plantronics",
    "skullcandy", "1more", "qcy", "haylou", "fiio", "shure", "final", "moondrop",
    "nothing ear", "oneplus buds", "oppo enco", "vivo tws", "huawei freebuds",
    "xiaomi buds", "redmi buds", "lenovo thinkplus", "baseus", "ugreen", "tozo",
)
_HEADPHONE_PATTERNS = re.compile(
    r"wf-|wh-|wi-|airpods|buds|freebuds|enco|tws|pxc|momentum|quietcomfort|"
    r"soundlink|soundcore|liberty|space a40|charge|flip \d|boombox|"
    r"耳机|headphone|earbud|earphone", re.I)


def is_headphone_name(name, kv=None):
    """判断蓝牙名是否为耳机/音频设备（#49）。

    - 明确型号/品类词直接命中
    - 品牌词命中，且该词不出现在设备型号/品牌里（避免把 "Sony Xperia" 这类手机误判）
    - 采集失败（ERR/空/null）不命中：这是证据不足，不是耳机
    """
    n = (name or "").strip()
    if not n or n.startswith("ERR:") or n.lower() in ("null", "none", "unknown", "n/a"):
        return False
    if _HEADPHONE_PATTERNS.search(n):
        return True
    low = n.lower()
    kv = kv or {}
    device_text = " ".join([
        kv.get("B_BRAND", ""), kv.get("B_MODEL", ""), kv.get("B_MANUFACTURER", ""),
        kv.get("B_DEVICE", ""), kv.get("B_PRODUCT", ""),
    ]).lower()
    for brand in _HEADPHONE_BRANDS:
        if brand in low:
            # 品牌词出现在设备自身标识里（如 Sony 手机的蓝牙名）时不判为耳机
            if brand.replace(" ", "") in device_text.replace(" ", ""):
                return False
            return True
    return False


chk("N02", "N", "蓝牙名是耳机型号",
    lambda kv: bool(is_headphone_name(kv.get("S_BT_NAME", ""), kv)),
    lambda kv: kv.get("S_BT_NAME", ""))

chk("N03", "N", "系统包可见 Launcher3（非厂商桌面）",
    lambda kv: "launcher3" in kv.get("F_PRIVAPP_LAUNCHER", "").lower(),
    lambda kv: kv.get("F_PRIVAPP_LAUNCHER", ""))

# ---------------- S 系统 ----------------
chk("S01", "S", "NikGapps 刷机痕迹",
    lambda kv: num(kv.get("F_PERMS_NIKGAPPS")) > 0,
    lambda kv: "files=%s" % kv.get("F_PERMS_NIKGAPPS"))

chk("S02", "S", "su 二进制对 App 可见",
    lambda kv: any(kv.get(k) == "YES" for k in ("F_SU_SYSTEM_XBIN", "F_SU_SYSTEM_BIN", "F_SU_SBIN", "F_SU_SUPERUSER")),
    lambda kv: "xbin=%s bin=%s" % (kv.get("F_SU_SYSTEM_XBIN"), kv.get("F_SU_SYSTEM_BIN")))

chk("S03", "S", "云机控制端 App 可见",
    lambda kv: kv.get("P_HAS_CLOUDPHONE", "no").startswith("YES"),
    lambda kv: kv.get("P_HAS_CLOUDPHONE", ""))

chk("S04", "S", "系统包数量远低于目标机型",
    lambda kv: num(kv.get("P_PKG_COUNT")) > 0 and num(kv.get("P_PKG_COUNT")) < 200,
    lambda kv: "packages=%s features=%s" % (kv.get("P_PKG_COUNT"), kv.get("P_FEATURE_COUNT")))


def _sen_descs(s):
    """传感器完整描述（含 Wakeup/Non-wakeup 类），用于重复检测。

    真机会同时列出同型号的 Wakeup 与 Non-wakeup 两个条目（合法）；
    只有**完整描述符完全相同**才算重复。
    """
    out = []
    for part in s.split("|"):
        desc = part.split("@")[0].strip()
        if desc:
            out.append(" ".join(desc.split()))
    return out


def _sen_names(s):
    out = []
    for part in s.split("|"):
        part = part.strip()
        if not part:
            continue
        nm = part.split("  ")[0].strip()   # 保留 "type/名称"，去掉 Wakeup 后缀
        if nm:
            out.append(nm)
    return out


def _sen_vendors(s):
    out = []
    for part in s.split("|"):
        if "@" in part:
            v = part.rsplit("@", 1)[1].strip()
            if v:
                out.append(v)
    return out


# 画像字段状态取值（设计 §3.1）
PROFILE_STATUS = ("OK", "UNKNOWN", "NOT_COLLECTED", "DENIED", "NOT_SUPPORTED")


def _profile_field(raw, source):
    """观察事实字段：只存原值 + 来源 + 状态，不猜测、不填 unknown 占位。"""
    v = (raw or "").strip()
    if not v:
        return {"value": None, "source": source, "status": "NOT_COLLECTED"}
    if v.startswith("ERR:"):
        st = "DENIED" if "SecurityException" in v else "UNKNOWN"
        return {"value": None, "source": source, "status": st}
    if "*" in v and len(v) > 2:
        # 已脱敏值（证据副本/测试夹具）不可用于一致性比较
        return {"value": None, "source": source, "status": "UNKNOWN"}
    if v.lower() in ("unknown", "absent", "null", "none", "n/a"):
        return {"value": None, "source": source, "status": "UNKNOWN"}
    return {"value": v, "source": source, "status": "OK"}


def device_profile(kv):
    """设备画像（设计 §3.1）：只存观察事实，字段 = 值 + 来源 + 状态。"""
    return {
        "identity": {
            "model": _profile_field(kv.get("B_MODEL"), "Build.MODEL"),
            "soc_claimed": _profile_field(kv.get("B_SOC_MODEL"), "Build.SOC_MODEL"),
        },
        "system": {
            "android": _profile_field(kv.get("B_RELEASE"), "Build.VERSION.RELEASE"),
            "security_patch": _profile_field(kv.get("B_SECPATCH"),
                                             "ro.build.version.security_patch"),
        },
        "runtime": {
            "selinux": _profile_field(kv.get("PROBE_SELINUX"), "/proc/self/attr/current"),
        },
        "collector": {
            "probe_version": _profile_field(kv.get("PROBE_VERSION"), "probe"),
            "ruleset": {"value": RULESET_VERSION, "source": "score", "status": "OK"},
            "fingerprint": {"value": ruleset_fingerprint(), "source": "score", "status": "OK"},
        },
    }


def environment_assessment():
    """派生画像（设计 §3.2）：B1 只留 schema 不产生值（kind_hint/confidence 不填）。"""
    return {
        "kind_hint": None,
        "confidence": None,
        "rule_version": RULESET_VERSION,
        "evidence": [],
    }


# ---------------- 能力验证（#88，与 App 侧 CapabilityResult 同语义）----------------

CAP_LAYERS = ("declared", "discoverable", "callable", "exercised", "sustained")
CAP_PASS, CAP_FAIL, CAP_UNKNOWN, CAP_NOT_RUN, CAP_NOT_APPLICABLE = (
    "PASS", "FAIL", "UNKNOWN", "NOT_RUN", "NOT_APPLICABLE")


def _cap(cap, layer, status, evidence="", reason="", elapsed_ms=-1):
    return {"capability": cap, "layer": layer, "status": status,
            "evidence": evidence, "reason": reason, "elapsedMs": elapsed_ms}


def _kv_field(raw, key):
    for part in (raw or "").split():
        if part.startswith(key + "="):
            return part.split("=", 1)[1]
    return None


def _cap_int(parts, key, default=0):
    """安全取整：非数字/缺失回默认值（与 Kotlin toIntOrNull 语义一致）。"""
    v = _kv_field(parts, key) if isinstance(parts, str) else None
    if v is None:
        return default
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def capabilities(kv):
    """采集结果 → 能力分层结论（#88）。

    与 App 侧 SensorCapability/CameraCapability/CodecAudioCapability 同语义：
    FAIL（观测到不可用）≠ UNKNOWN（未观测）≠ NOT_RUN（未执行）≠ NOT_APPLICABLE（无此能力）。
    """
    out = []
    out += _cap_sensor(kv)
    out += _cap_camera(kv)
    out += _cap_codec_audio(kv)
    out += _cap_graphics(kv)
    return out


def _cap_sensor(kv):
    out = []
    raw = (kv.get("M_SENSOR_NOISE") or "").strip()
    sen_list = kv.get("SEN_LIST") or ""
    reg_a = _kv_field(raw, "regA")
    reg_g = _kv_field(raw, "regG")
    explicitly_none = raw == "no-sensor" or raw.startswith("ERR:no-sensor")

    def declared_of(cap, keyword, reg, reg_name):
        if keyword.lower() in sen_list.lower():
            return _cap(cap, "declared", CAP_PASS, "sensor 列表含该类型")
        if sen_list.strip():
            return _cap(cap, "declared", CAP_NOT_APPLICABLE, "sensor 列表无该类型")
        if explicitly_none:
            return _cap(cap, "declared", CAP_NOT_APPLICABLE, "系统无该传感器")
        if reg == "true":
            return _cap(cap, "declared", CAP_PASS, reg_name + "=true（列表缺失，按注册结果兜底）")
        if reg == "false":
            return _cap(cap, "declared", CAP_FAIL, reg_name + "=false", "sensor_absent")
        return _cap(cap, "declared", CAP_UNKNOWN, "无传感器列表与注册结果")

    out.append(declared_of("sensor.accel", "Accelerometer", reg_a, "regA"))
    out.append(declared_of("sensor.gyro", "Gyroscope", reg_g, "regG"))

    if not raw or explicitly_none:
        reason = "not_collected" if not raw else "no_sensor"
        for cap in ("sensor.accel", "sensor.gyro"):
            out.append(_cap(cap, "callable", CAP_UNKNOWN, reason=reason))
            out.append(_cap(cap, "exercised", CAP_UNKNOWN, reason=reason))
            out.append(_cap(cap, "sustained", CAP_UNKNOWN, reason=reason))
        return out
    if raw.startswith("ERR:"):
        for cap in ("sensor.accel", "sensor.gyro"):
            out.append(_cap(cap, "callable", CAP_FAIL, raw[:80], "collection_error"))
            out.append(_cap(cap, "exercised", CAP_UNKNOWN, reason="collection_error"))
            out.append(_cap(cap, "sustained", CAP_UNKNOWN, reason="collection_error"))
        return out

    for cap, n_key, std_key, hz_key, reg in (
        ("sensor.accel", "accel_n", "accel_std", "accel_hz", reg_a),
        ("sensor.gyro", "gyro_n", "gyro_std", "gyro_hz", reg_g),
    ):
        callable_status = CAP_PASS if reg == "true" else (CAP_FAIL if reg == "false" else CAP_UNKNOWN)
        reg_name = "regA" if cap == "sensor.accel" else "regG"
        out.append(_cap(cap, "callable", callable_status, "%s=%s" % (reg_name, reg),
                        "register_failed" if reg == "false" else ""))
        n = _cap_int(raw, n_key)
        std = _kv_field(raw, std_key) or "n/a"
        status = CAP_PASS if (n >= 3 and std != "n/a") else (CAP_FAIL if n == 0 else CAP_UNKNOWN)
        out.append(_cap(cap, "exercised", status, "%s=%d %s=%s" % (n_key, n, std_key, std),
                        "no_samples" if status == CAP_FAIL else
                        ("samples_insufficient" if status == CAP_UNKNOWN else "")))
        hz = _kv_field(raw, hz_key)
        if hz is None:
            out.append(_cap(cap, "sustained", CAP_UNKNOWN, "%s=n/a（请求 ≈50Hz）" % hz_key,
                            "rate_not_collected"))
        else:
            try:
                hzv = float(hz)
            except ValueError:
                hzv = None
            if hzv is None:
                out.append(_cap(cap, "sustained", CAP_UNKNOWN, "%s=%s" % (hz_key, hz),
                                "rate_not_collected"))
            elif hzv >= 25.0:
                out.append(_cap(cap, "sustained", CAP_PASS, "%s=%s（请求 ≈50Hz）" % (hz_key, hz)))
            elif hzv <= 0.0:
                out.append(_cap(cap, "sustained", CAP_FAIL, "%s=%s" % (hz_key, hz), "no_callback_rate"))
            else:
                out.append(_cap(cap, "sustained", CAP_UNKNOWN, "%s=%s（请求 ≈50Hz）" % (hz_key, hz),
                                "rate_below_requested"))
    return out


def _cap_camera(kv):
    out = []
    count_raw = (kv.get("CAM_COUNT") or "").strip()
    ids = (kv.get("CAM_IDS") or "").strip()
    frames = (kv.get("CAM_FRAMES") or "").strip()
    burst = (kv.get("CAM_BURST") or "").strip()

    try:
        count = int(count_raw) if count_raw else None
    except ValueError:
        count = None
    if count is not None and count > 0:
        out.append(_cap("camera", "declared", CAP_PASS, "CAM_COUNT=%s" % count_raw))
    elif count == 0:
        out.append(_cap("camera", "declared", CAP_FAIL, "CAM_COUNT=0", "no_camera"))
    elif count_raw.startswith("ERR:"):
        out.append(_cap("camera", "declared", CAP_UNKNOWN, "CAM_COUNT=%s" % count_raw, "enumeration_error"))
    else:
        out.append(_cap("camera", "declared", CAP_NOT_APPLICABLE, "CAM_COUNT 缺失"))

    if ids and not ids.startswith("ERR:") and ids != "no-camera":
        out.append(_cap("camera", "discoverable", CAP_PASS, "CAM_IDS=%s" % ids[:80]))
    elif ids == "no-camera" or not ids:
        out.append(_cap("camera", "discoverable", CAP_NOT_APPLICABLE, "CAM_IDS=%s" % ids))
    else:
        out.append(_cap("camera", "discoverable", CAP_UNKNOWN, "CAM_IDS=%s" % ids[:80]))

    if frames.startswith("ERR:SecurityException"):
        for layer in ("callable", "exercised"):
            out.append(_cap("camera", layer, CAP_NOT_RUN, reason="permission_denied"))
    elif not frames:
        for layer in ("callable", "exercised"):
            out.append(_cap("camera", layer, CAP_UNKNOWN, reason="not_collected"))
    elif "open-timeout" in frames or "session-failed" in frames:
        out.append(_cap("camera", "callable", CAP_FAIL, frames[:80], "open_failed"))
        out.append(_cap("camera", "exercised", CAP_UNKNOWN, reason="open_failed"))
    elif frames == "no-camera":
        for layer in ("callable", "exercised"):
            out.append(_cap("camera", layer, CAP_NOT_APPLICABLE, reason="no_camera"))
    elif frames.startswith("ERR:"):
        out.append(_cap("camera", "callable", CAP_FAIL, frames[:80], "call_error"))
        out.append(_cap("camera", "exercised", CAP_UNKNOWN, reason="call_error"))
    else:
        out.append(_cap("camera", "callable", CAP_PASS, "capture session opened"))
        n = _cap_int(frames, "frames")
        bytes_field = _kv_field(frames, "bytes") or "0/0"
        a, _, b = bytes_field.partition("/")
        def _si(x):
            try:
                return int(x) if x else 0
            except (TypeError, ValueError):
                return 0
        ba, bb = _si(a), _si(b)
        status = CAP_PASS if (n >= 2 and ba > 0 and bb > 0) else (
            CAP_FAIL if n == 0 else CAP_UNKNOWN)
        out.append(_cap("camera", "exercised", status,
                        "frames=%d bytes=%s identical=%s lum_std=%s" % (
                            n, bytes_field, _kv_field(frames, "identical"),
                            _kv_field(frames, "lum_std")),
                        "no_frame" if status == CAP_FAIL else
                        ("frames_insufficient" if status == CAP_UNKNOWN else "")))

    if not burst:
        out.append(_cap("camera", "sustained", CAP_UNKNOWN, reason="not_collected"))
    elif burst.startswith("ERR:SecurityException"):
        out.append(_cap("camera", "sustained", CAP_NOT_RUN, reason="permission_denied"))
    elif burst == "no-camera":
        out.append(_cap("camera", "sustained", CAP_NOT_APPLICABLE, reason="no_camera"))
    elif burst == "no-frame" or burst.startswith("ERR:") or "timeout" in burst or "failed" in burst:
        out.append(_cap("camera", "sustained", CAP_FAIL, "CAM_BURST=%s" % burst[:80], "burst_failed"))
    else:
        # n 与 span_ms 独立解析：缺失/非法不得当成"观测到 0 帧"（与 Kotlin 一致）
        n_raw = _kv_field(burst, "n")
        try:
            bn = int(n_raw) if n_raw is not None else None
        except (TypeError, ValueError):
            bn = None
        span_raw = _kv_field(burst, "span_ms")
        try:
            span = int(span_raw) if span_raw is not None else None
        except (TypeError, ValueError):
            span = None
        if bn is None:
            out.append(_cap("camera", "sustained", CAP_UNKNOWN, "CAM_BURST=%s" % burst[:100],
                            "burst_insufficient"))
        elif bn == 0:
            out.append(_cap("camera", "sustained", CAP_FAIL, "CAM_BURST=%s" % burst[:80], "burst_failed"))
        elif bn >= 4 and (span or 0) >= 1000:
            out.append(_cap("camera", "sustained", CAP_PASS, "CAM_BURST=%s" % burst[:100]))
        else:
            out.append(_cap("camera", "sustained", CAP_UNKNOWN, "CAM_BURST=%s" % burst[:100],
                            "burst_insufficient"))
    return out


def _cap_codec_audio(kv):
    out = []
    for key, cap in (("CODEC_AVC_DEC", "codec.avc.decode"),
                     ("CODEC_HEVC_DEC", "codec.hevc.decode"),
                     ("CODEC_AV1_DEC", "codec.av1.decode"),
                     ("CODEC_AVC_ENC", "codec.avc.encode"),
                     ("CODEC_HEVC_ENC", "codec.hevc.encode")):
        raw = (kv.get(key) or "").strip()
        if not raw:
            for layer in ("declared", "callable", "exercised"):
                out.append(_cap(cap, layer, CAP_UNKNOWN, reason="not_collected"))
            continue
        if raw.startswith("ERR:"):
            for layer in ("declared", "callable", "exercised"):
                out.append(_cap(cap, layer, CAP_UNKNOWN, raw[:80], "enumeration_error"))
            continue
        count = _cap_int(raw, "count", default=0)
        create = _kv_field(raw, "create") or "NO"
        configure = _kv_field(raw, "configure") or "NO"
        declared = CAP_PASS if count > 0 else CAP_FAIL
        out.append(_cap(cap, "declared", declared, raw[:100],
                        "no_decoder" if declared == CAP_FAIL else ""))
        callable_status = CAP_PASS if create == "OK" else (
            CAP_FAIL if (create.startswith("ERR:") or count > 0) else CAP_UNKNOWN)
        out.append(_cap(cap, "callable", callable_status, "create=%s" % create,
                        "create_failed" if callable_status == CAP_FAIL else ""))
        exercised = CAP_PASS if configure == "OK" else (
            CAP_FAIL if (configure.startswith("ERR:") or callable_status == CAP_PASS) else CAP_UNKNOWN)
        out.append(_cap(cap, "exercised", exercised, "configure=%s" % configure,
                        "configure_failed" if exercised == CAP_FAIL else ""))

    raw = (kv.get("AUDIO_OUT_CAPS") or "").strip()
    if not raw:
        for layer in ("declared", "callable", "exercised"):
            out.append(_cap("audio.output", layer, CAP_UNKNOWN, reason="not_collected"))
    elif raw.startswith("ERR:"):
        for layer in ("declared", "callable", "exercised"):
            out.append(_cap("audio.output", layer, CAP_UNKNOWN, raw[:80], "enumeration_error"))
    else:
        outs = _cap_int(raw, "outs", default=0)
        create = _kv_field(raw, "create") or "NO"
        declared = CAP_PASS if outs > 0 else CAP_FAIL
        out.append(_cap("audio.output", "declared", declared,
                        "outs=%s speaker=%s" % (_kv_field(raw, "outs"), _kv_field(raw, "speaker")),
                        "no_output_device" if declared == CAP_FAIL else ""))
        callable_status = CAP_PASS if create == "OK" else (
            CAP_FAIL if (create.startswith("ERR:") or outs > 0) else CAP_UNKNOWN)
        out.append(_cap("audio.output", "callable", callable_status, "create=%s" % create,
                        "track_init_failed" if callable_status == CAP_FAIL else ""))

        # exercised：静音写入后播放头是否推进（真实回放）
        play = (kv.get("AUDIO_PLAY") or "").strip()
        head2 = _kv_field(play, "head2")
        if not play:
            out.append(_cap("audio.output", "exercised", CAP_UNKNOWN, reason="not_collected"))
        elif play.startswith("ERR:") or play == "state=UNINITIALIZED":
            out.append(_cap("audio.output", "exercised", CAP_FAIL, play[:80], "no_playback_progress"))
        elif head2 is None:
            out.append(_cap("audio.output", "exercised", CAP_UNKNOWN, "AUDIO_PLAY=%s" % play[:80],
                            "playback_unknown"))
        else:
            try:
                head_val = int(head2)
            except ValueError:
                head_val = 0
            status = CAP_PASS if head_val > 0 else CAP_FAIL
            out.append(_cap("audio.output", "exercised", status, "AUDIO_PLAY=%s" % play[:80],
                            "" if status == CAP_PASS else "no_playback_progress"))
    return out


def _cap_graphics(kv):
    """GPU 图形能力（#88）：声明 GLES 版本 → EGL 上下文 → 离屏渲染读回颜色。"""
    cap = "graphics.egl"
    raw = (kv.get("GPU_EGL") or "").strip()
    if not raw:
        return [_cap(cap, layer, CAP_UNKNOWN, reason="not_collected")
                for layer in ("declared", "callable", "exercised")]
    if raw.startswith("ERR:"):
        return [_cap(cap, layer, CAP_UNKNOWN, raw[:80], "collection_error")
                for layer in ("declared", "callable", "exercised")]

    gl = _kv_field(raw, "gl")
    if not gl or gl == "?" or gl.startswith("ERR:"):
        declared = _cap(cap, "declared", CAP_UNKNOWN, "gl=%s" % (gl or "?"), "gl_version_unreadable")
    else:
        declared = _cap(cap, "declared", CAP_PASS, "gl=%s" % gl)

    ctx = _kv_field(raw, "ctx")
    egl_init = _kv_field(raw, "egl_init") or "?"
    if ctx == "OK":
        callable_status = CAP_PASS
    elif egl_init == "NO_DISPLAY" or egl_init.startswith("FAIL")             or _kv_field(raw, "config") == "FAIL" or ctx == "FAIL":
        callable_status = CAP_FAIL
    else:
        callable_status = CAP_UNKNOWN
    callable_row = _cap(cap, "callable", callable_status,
                        "egl_init=%s ctx=%s" % (egl_init, ctx or "?"),
                        "egl_context_failed" if callable_status == CAP_FAIL else "")

    clear = _kv_field(raw, "clear")
    if clear == "OK":
        status = CAP_PASS
    elif clear == "MISMATCH":
        status = CAP_FAIL
    elif callable_status == CAP_PASS:
        status = CAP_FAIL
    else:
        status = CAP_UNKNOWN
    exercised = _cap(cap, "exercised", status,
                     "clear=%s px=%s" % (clear or "?", _kv_field(raw, "px") or "?"),
                     {"PASS": "", "FAIL": "render_mismatch"}.get(status, "render_not_reached"))
    return [declared, callable_row, exercised]


def capability_summary(caps):
    """能力状态计数（报告摘要用）。"""
    summary = {}
    for c in caps:
        summary[c["status"]] = summary.get(c["status"], 0) + 1
    return summary


# ---------------- B2 身份一致性（设计 docs/b2-design.md）----------------
# 事实 → 来源键（顺序仅用于报告展示）
IDENTITY_FACTS = {
    "model": ["B_MODEL", "F_DT_MODEL", "N_DT_MODEL", "G_ro_product_model"],
    "device_name": ["S_DEVICE_NAME"],
    "brand": ["B_BRAND", "FP_BRAND", "G_ro_product_brand"],
    "product": ["B_PRODUCT", "FP_PRODUCT", "G_ro_product_name"],
    "device_codename": ["B_DEVICE", "FP_DEVICE", "G_ro_product_device"],
    "android_release": ["B_RELEASE", "FP_RELEASE"],
    "release_sdk": ["B_RELEASE", "B_SDK"],
    "build_id": ["B_ID", "FP_ID"],
    "incremental": ["B_INCREMENTAL", "FP_INCREMENTAL"],
    "build_type": ["B_TYPE", "FP_TYPE"],
    "security_patch": ["B_SECPATCH", "G_ro_build_version_security_patch"],
    "soc_platform": ["B_SOC_MODEL", "G_ro_soc_model", "G_ro_board_platform"],
    "gpu_renderer": ["G_RENDERER", "G_persist_gpu_renderer"],
    "display_resolution": ["SYS_WxH", "G_persist_vendor_resolution_main"],
    "hardware_vendor": ["B_HARDWARE", "G_ro_hardware"],
    # uname(2) 不依赖 /proc 可读性：云机常见 /proc/version 被拒但 uname 仍可读（#76）
    "kernel_version": ["F_PROC_VERSION", "N_PROC_VERSION", "N_UNAME", "SYS_OS_VERSION"],
}

# 平台别名组（同组内视为同一平台；未知平台不强分类）
PLATFORM_ALIASES = {
    "sm7150": {"sm7150", "sm6150"},
    "sm8550": {"sm8550", "kalama"},
    "exynos1280": {"exynos1280", "universal8825", "s5e8825"},
}
# Android 发布版 ↔ SDK 映射（只收录当前支持范围）
RELEASE_SDK = {"12": 31, "13": 33, "14": 34, "15": 35, "16": 36}


def _norm_value(fact, v):
    """按事实归一化：去空白、大小写折叠；内核只取 x.y.z 前缀。"""
    val = (v or "").strip()
    if not val:
        return ""
    if fact == "gpu_renderer":
        # G_RENDERER 形如 "Adreno (TM) 618 | vendor=..."，只比渲染器名
        return val.split("|")[0].strip().lower()
    if fact == "display_resolution":
        return re.sub(r"@\d+", "", val).replace(" ", "").lower()
    if fact == "kernel_version":
        m = re.search(r"(\d+\.\d+(\.\d+)?)", val)
        return m.group(1) if m else val.lower()
    return re.sub(r"\s+", " ", val).lower()


def _fingerprint_parts(kv):
    """把 B_FINGERPRINT 拆成 8 段（brand/product/device:release/id/incremental:type/tags）。"""
    fp = (kv.get("B_FINGERPRINT") or "").strip()
    if not fp:
        return {}
    try:
        head, rest = fp.split(":", 1)
        brand, product, device = head.split("/")
        release_id_inc, rest2 = rest.split(":", 1)
        rel, bid, inc = release_id_inc.split("/")
        typ, tags = (rest2.split("/", 1) + [""])[:2]
    except ValueError:
        return {}
    return {"FP_BRAND": brand, "FP_PRODUCT": product, "FP_DEVICE": device,
            "FP_RELEASE": rel, "FP_ID": bid, "FP_INCREMENTAL": inc,
            "FP_TYPE": typ, "FP_TAGS": tags}


def identity_consistency(kv):
    """B2：同一事实的多来源一致性（派生结论，不计分、不影响 tests[]）"""
    fp = _fingerprint_parts(kv)
    facts = []
    for fact, keys in IDENTITY_FACTS.items():
        sources = {}
        usable = []
        if fact == "display_resolution":
            w = (kv.get("G_persist_sys_display_width") or "").strip()
            h = (kv.get("G_persist_sys_display_height") or "").strip()
            if w.upper() == "ABSENT":
                w = ""
            if h.upper() == "ABSENT":
                h = ""
            syn = f"{w}x{h}" if (w and h) else ""
            for k, raw in (("SYS_WxH", syn),
                           ("G_persist_vendor_resolution_main",
                            kv.get("G_persist_vendor_resolution_main"))):
                field = _profile_field(raw, k)
                sources[k] = {"value": mask_value(k, field["value"]) if field["value"] else None,
                              "source": k, "status": field["status"]}
                if field["status"] == "OK" and field["value"]:
                    usable.append((k, _norm_value(fact, field["value"])))
            vals = {v for _, v in usable}
            conclusion, reason = "insufficient", None
            if not usable:
                reason = "no_usable_source"
            elif len(usable) == 1:
                reason = "single_source"
            elif len(vals) == 1:
                conclusion = "consistent"
            else:
                conclusion = "conflict"
            facts.append({"fact": fact, "conclusion": conclusion,
                          "sources": sources, "reason": reason})
            continue
        masked_sources = []
        for k in keys:
            raw = fp.get(k) if k.startswith("FP_") else kv.get(k)
            field = _profile_field(raw, k)
            if field["status"] == "UNKNOWN" and raw and "*" in str(raw) and len(str(raw).strip()) > 2:
                masked_sources.append(k)
            # 输出层脱敏：比较用原值，JSON/报告里不得出现明文敏感值（canary 会检查）
            sources[k] = {"value": mask_value(k, field["value"]) if field["value"] else None,
                          "source": k, "status": field["status"]}
            if field["status"] == "OK" and field["value"]:
                usable.append((k, _norm_value(fact, field["value"])))
        vals = {v for _, v in usable}
        if fact == "release_sdk":
            rel = (kv.get("B_RELEASE") or "").strip()
            sdk = (kv.get("B_SDK") or "").strip()
            conclusion, reason = "insufficient", None
            if not (rel and sdk):
                reason = "no_usable_source"
            elif rel not in RELEASE_SDK:
                reason = "release_not_in_map"
            elif str(RELEASE_SDK[rel]) == sdk:
                conclusion = "consistent"
            else:
                conclusion = "conflict"
            facts.append({"fact": fact, "conclusion": conclusion,
                          "sources": sources, "reason": reason})
            continue
        conclusion, reason = "insufficient", None
        if not usable:
            # 唯一来源被系统拒绝读取（targetSdk/权限限制）→ 明确"不适用"，
            # 而不是笼统的 no_usable_source（#76 要求缺口有明确结论）
            statuses = [s["status"] for s in sources.values()]
            if masked_sources:
                reason = "value_masked"
            elif statuses and all(st in ("DENIED", "NOT_COLLECTED", "UNKNOWN") for st in statuses):
                reason = "permission_restricted" if "DENIED" in statuses else "no_usable_source"
            else:
                reason = "no_usable_source"
        elif len(usable) == 1:
            reason = "single_source"
        elif len(vals) == 1:
            conclusion = "consistent"
        else:
            if fact == "soc_platform":
                groups = {next((g for g, alias in PLATFORM_ALIASES.items() if v in alias), v)
                          for v in vals}
                if len(groups) == 1:
                    conclusion = "consistent"
                else:
                    conclusion, reason = "conflict", "alias_unknown"
            else:
                conclusion = "conflict"
        facts.append({"fact": fact, "conclusion": conclusion,
                      "sources": sources, "reason": reason})
    summary = {"consistent": 0, "conflict": 0, "insufficient": 0}
    for f in facts:
        summary[f["conclusion"]] += 1
    return {"facts": facts, "summary": summary}


def load_result(path):
    """读取 score JSON 并做最小结构校验；结构不符时抛 ValueError（可读消息）。

    交付与分析工具统一走这里，避免旧版本/损坏 JSON 直接 traceback。
    """
    import json as _json
    try:
        d = _json.load(open(path, encoding="utf-8"))
    except OSError as e:
        raise ValueError(f"无法读取 {path}: {e}")
    except ValueError as e:
        raise ValueError(f"{path} 不是合法 JSON: {e}")
    rows = d.get("rows")
    if not isinstance(rows, list):
        raise ValueError(f"{path} 缺少 rows 列表，请用当前 score.py 重新生成")
    for r in rows:
        if not isinstance(r, dict) or "id" not in r or "verdict" not in r:
            raise ValueError(f"{path} 的 rows 结构不完整，请用当前 score.py 重新生成")
    return d


def legacy_verdict(test):
    """B1 结果 → 旧判定（rows[] 删除前的唯一过渡映射）。"""
    if test.get("execution_status") != "COMPLETED":
        return "INFO"
    return test.get("finding") or "INFO"


def _att01_result(kv, verdict):
    """ATT01 值依赖规则（§14.8）：MISS 时再看 ATT_RESULT 决定 UNKNOWN。"""
    if verdict != "MISS":
        return None
    r = kv.get("ATT_RESULT", "")
    if r.startswith("TIMEOUT"):
        return "UNKNOWN", None, "timeout"
    if r.startswith("ERR:"):
        return "UNKNOWN", None, "platform_error"
    return None


def _cam01_result(kv, verdict):
    """CAM01 动态规则（§14.8）：相机数据不可用 = 证据缺失，按 #44 记 UNKNOWN。

    权限被拒（SecurityException）用 permission_denied；
    其它不可用（no-frame/timeout 等）用 insufficient_evidence。
    """
    if verdict != "INFO":
        return None
    cam = kv.get("CAM_FRAMES", "")
    if cam.startswith("ERR") or any(x in cam for x in ("no-frame", "no-camera", "timeout", "failed")):
        if "SecurityException" in cam:
            return "UNKNOWN", None, "permission_denied"
        return "UNKNOWN", None, "insufficient_evidence"
    return None


def _h01_result(kv, verdict):
    """H01 动态规则（§14.8）：SoC/拓扑缺失导致的 INFO → UNKNOWN。"""
    if verdict != "INFO":
        return None
    reason = "soc_missing" if not soc_string(kv) else "topology_missing"
    return "UNKNOWN", None, reason


COLLECTION_STATUS = ("OK", "MISSING", "DENIED", "ERROR")
PERMISSION_STATE = ("granted", "denied", "unknown")


def _collection_status(cid, status, reason):
    """采集状态（设计 §10）：只有 UNKNOWN 时才不是 OK。"""
    if status != "UNKNOWN":
        return "OK"
    if reason in ("timeout", "platform_error", "parse_error"):
        return "ERROR"
    if reason == "permission_denied":
        return "DENIED"
    if reason in ("soc_missing", "topology_missing", "insufficient_evidence", "source_missing"):
        return "MISSING"
    return "MISSING"


def test_rows(kv, rows=None):
    """生成 B1 `tests[]`：与 rows[] 由同一次 evaluate() 产出（设计 §6 第 2 条）。"""
    if rows is None:
        rows = evaluate(kv)
    out = []
    for cid, cat, name, verdict, detail in rows:
        status, finding, reason = "COMPLETED", verdict, None
        rule_reason = None
        if cid == "ATT01":
            special = _att01_result(kv, verdict)
            if special:
                status, finding, reason = special
        elif cid == "CAM01":
            special = _cam01_result(kv, verdict)
            if special:
                status, finding, reason = special
        elif cid == "H01":
            special = _h01_result(kv, verdict)
            if special:
                status, finding, reason = special
        elif cid == "H07":
            if verdict == "INFO":
                status, finding, reason = "UNKNOWN", None, "soc_missing"
        elif verdict == "INFO":
            rule_reason = INFO_REASON.get(cid)
            if rule_reason is None:
                # 判据执行异常会降级为 INFO（evaluate 的 except 分支），B1 视为本次无有效结果
                status, finding, reason = "UNKNOWN", None, "parse_error"
        out.append(dict(
            test_id=cid,
            test_version=TEST_VERSION,
            chain="environment",
            category="environment/" + CATEGORY_EN.get(cat, cat.lower()),
            cat=cat,
            name=name,
            execution_status=status,
            finding=finding,
            sources=list(REQUIRES.get(cid, [])),
            judges_availability=cid in JUDGES_AVAILABILITY,
            rule_info_reason=rule_reason,
            result_reason=reason,
            legacy_verdict=legacy_verdict(dict(execution_status=status, finding=finding)),
            # B1 不产出结构化 evidence（B2 起逐步填充）；字段保留以便消费者统一处理
            evidence=None,
            collection_status=_collection_status(cid, status, reason),
            permission_state="denied" if reason == "permission_denied" else "unknown",
            applicable=True,
            error_code=None,
            duration_ms=None,
        ))
    return out


def parse(path):
    kv = {}
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.rstrip("\n")
            if "=" not in line or line.startswith("==="):
                continue
            k, _, v = line.partition("=")
            kv[k.strip()] = v.strip()
    return kv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("probe")
    ap.add_argument("--camera")
    ap.add_argument("--json")
    ap.add_argument("--md")
    ap.add_argument("--raw-full", action="store_true",
                    help="受控导出：JSON 中保留未脱敏原始值，仅限取证场景")
    a = ap.parse_args()

    if not os.path.exists(a.probe):
        print(f"{R}找不到探针输出: {a.probe}{RST}")
        return 2
    if not os.path.isfile(a.probe):
        print(f"{R}探针输出路径不是文件: {a.probe}（是不是传了目录？）{RST}")
        return 2
    kv = parse(a.probe)
    if a.camera and os.path.isfile(a.camera):
        for line in open(a.camera, encoding="utf-8", errors="replace"):
            if line.startswith("CAM_FRAMES="):
                kv["CAM_FRAMES"] = line.split("=", 1)[1].strip()
    if not kv.get("B_MODEL"):
        print(f"{R}文件里没有有效数据（B_MODEL 缺失），探针可能没跑起来{RST}")
        return 2

    rows = evaluate(kv)
    # P0 裁定（方案 A+B）：计分分母固定为规则集定义的计分集，不随采集可用性变化；
    # 采集可用性项（AVAILABILITY）与固定 INFO 项不进分母。
    scored_ids_set = set(scored_ids())
    scored = [r for r in rows if r[0] in scored_ids_set]
    hits = sum(1 for r in scored if r[3] == "HIT")
    total = len(scored)
    evidence_gaps = [r for r in scored if r[3] == "INFO"]
    availability_rows = [r for r in rows if r[0] in AVAILABILITY]
    cov = coverage(kv, rows)
    score = (total - hits) / total * 100 if total else 0.0
    # #44：证据覆盖不足时不给相对指数（避免「几乎空采集 = 100 分」）
    score_reported = score if cov["assessable"] else None

    h_rows = [r for r in scored if r[0] in HARD]
    h_hit = sum(1 for r in h_rows if r[3] == "HIT")
    e_rows = [r for r in scored if r[0] not in HARD]
    e_hit = sum(1 for r in e_rows if r[3] == "HIT")

    print(f"\n{B}{'='*78}{RST}")
    print(f"{B} 探针评分 · {kv.get('B_MANUFACTURER','?')} {kv.get('B_MODEL','?')}"
          f"  (uid={kv.get('PROBE_UID','?')}){RST}")
    print(f"{B}{'='*78}{RST}")
    print(f"  身份: {kv.get('B_BRAND')}/{kv.get('B_MODEL')}/{kv.get('B_DEVICE')}"
          f"  Android {kv.get('B_RELEASE')} (SDK {kv.get('B_SDK')})")
    print(f"  探针: {kv.get('PROBE_SELINUX','?')}")
    rows_total = len(rows)
    print(f"\n  采集 {rows_total} 项 / 计分 {total}（规则集固定分母）"
          f"    {R}命中 {hits}{RST}    {G}未命中 {total-hits}{RST}")
    if evidence_gaps:
        print(f"    {Y}证据缺口 {len(evidence_gaps)} 项{RST}（按未命中处理，单独列出："
              f"{'、'.join(r[0] for r in evidence_gaps[:8])}）")
    if cov["assessable"]:
        print(f"  相对指数 {R if score < 60 else Y if score < 85 else G}{score:.1f}/100{RST}")
    else:
        print(f"  相对指数 {Y}证据不足 · 无法判定{RST}"
              f"（可用于判定的证据覆盖 {cov['checks_with_evidence']}/{cov['checks_with_keys']}"
              f" = {cov['ratio']*100:.0f}%，阈值 {cov['min_assessable_ratio']*100:.0f}%）")
        miss_ids = "、".join(m["id"] for m in cov["missing"][:8])
        print(f"    {DIM}证据缺口（前 8 项）：{miss_ids}{RST}")
    print(f"    {B}硬指标{RST}（无需基线，足以判定） {R}{h_hit}{RST}/{len(h_rows)}"
          f"    {DIM}启发式{RST}（未校准，需真机对照） {e_hit}/{len(e_rows)}")

    print(f"\n{B}  按类别{RST}")
    for cat, cname in CATS.items():
        sub = [r for r in scored if r[1] == cat]
        if not sub:
            continue
        h = sum(1 for r in sub if r[3] == "HIT")
        bar = "█" * h + "·" * (len(sub) - h)
        color = R if h else G
        print(f"    {cname:<18s} {h}/{len(sub)}  {color}{bar}{RST}")

    print(f"\n{B}  命中明细{RST}")
    for cid, cat, name, verdict, detail in rows:
        if verdict == "HIT":
            print(f"    {R}✗{RST} {cid} {name}")
            if detail:
                print(f"        {DIM}{detail}{RST}")

    kept = [r for r in scored if r[3] == "MISS"]
    if kept:
        print(f"\n{B}  蓝队守住{RST}")
        for cid, cat, name, _, detail in kept:
            print(f"    {G}✓{RST} {cid} {name}")

    if a.json:
        os.makedirs(os.path.dirname(os.path.abspath(a.json)), exist_ok=True)
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(dict(at=time.strftime("%Y-%m-%dT%H:%M:%S"),
                           model=kv.get("B_MODEL"), brand=kv.get("B_BRAND"),
                           uid=kv.get("PROBE_UID"), score=round(score, 1),
                           assessable=cov["assessable"], coverage=cov,
                           rows_total=len(rows),
                           hard_hit=h_hit, hard_total=len(h_rows),
                           heur_hit=e_hit, heur_total=len(e_rows),
                           hit=hits, total=total,
                           scored_ids=sorted(scored_ids_set),
                           evidence_gaps=[dict(id=r[0], name=r[2], detail=r[4]) for r in evidence_gaps],
                           availability=[dict(id=r[0], name=r[2], verdict=r[3], detail=r[4])
                                         for r in availability_rows],
                           rows=[dict(id=r[0], cat=r[1], name=r[2], verdict=r[3], detail=r[4]) for r in rows],
                           tests=test_rows(kv, rows),
                           device_profile=device_profile(kv),
                           environment_assessment=environment_assessment(),
                           identity_consistency=identity_consistency(kv),
                           capabilities=capabilities(kv),
                           capability_summary=capability_summary(capabilities(kv)),
                           ruleset=dict(version=RULESET_VERSION, fingerprint=ruleset_fingerprint(),
                                        checks=len(CHECKS)),
                           scoring=dict(scored_set_version=SCORED_SET_VERSION,
                                        scored_set_id=scored_set_id(), denominator="fixed",
                                        rounding="one_decimal"),
                           probe=dict(version=kv.get("PROBE_VERSION", "unknown")),
                           raw=mask_kv(kv) if not a.raw_full else kv,
                           raw_masked=not a.raw_full), f, ensure_ascii=False, indent=1)

    if a.md:
        with open(a.md, "w", encoding="utf-8") as f:
            f.write(f"# 探针评分 · {kv.get('B_BRAND')} {kv.get('B_MODEL')}\n\n")
            f.write(f"- 时间：{time.strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"- 探针 UID：{kv.get('PROBE_UID')}　SELinux：`{kv.get('PROBE_SELINUX')}`\n")
            f.write(f"- 规则集：{RULESET_VERSION} / `{ruleset_fingerprint()}`　"
                    f"探针：{kv.get('PROBE_VERSION', 'unknown')}\n")
            if cov["assessable"]:
                f.write(f"- 健壮度：**{score:.1f}/100**（{total} 项，命中 {hits}）\n\n")
            else:
                f.write(f"- 健壮度：**证据不足 · 无法判定**（{total} 项，命中 {hits}；"
                        f"证据覆盖 {cov['checks_with_evidence']}/{cov['checks_with_keys']}）\n\n")
            f.write("| ID | 类别 | 检测点 | 结论 | 实测 |\n|---|---|---|---|---|\n")
            for cid, cat, name, verdict, detail in rows:
                f.write(f"| {cid} | {CATS.get(cat,cat)} | {name} | {verdict} | `{detail[:80]}` |\n")

    print(f"\n{DIM}  {'已写入 ' + a.json if a.json else ''} {' ' + a.md if a.md else ''}{RST}\n")
    return 0 if score >= 85 else 1


if __name__ == "__main__":
    sys.exit(main())
