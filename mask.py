# -*- coding: utf-8 -*-
"""mask.py —— 统一的字段级脱敏策略（Python 侧唯一实现）

与 Android 侧 apk/src/com/dsh/probe/Sensitive.kt 保持同一份键表与掩码规则。
测试：tests/canary_test.sh 会写入唯一 canary 值，断言任何交付物都不含原值。
"""
import re

# 键名 -> 掩码策略
SENSITIVE_KEYS = {
    # 订阅/设备身份
    "G_persist_radio_vsim_dbg_imei": "numeric",
    "G_persist_radio_vsim_imei": "numeric",
    "G_persist_radio_vsim_imsi": "numeric",
    "G_persist_radio_vsim_iccid": "numeric",
    "G_persist_radio_vsim_msisdn": "numeric",
    "G_gsm_sim_operator_numeric": "numeric",
    "G_ril_serialno": "numeric",
    "S_ANDROID_ID": "id",
    "S_SERIAL": "id",
    "S_BT_ADDRESS": "mac",
    "N_MAC": "mac",
    "S_DEVICE_NAME": "tail",
    "FP_OAID": "prop",
    "B_SERIAL": "id",
}

# 键名包含以下片段的一律按敏感处理（覆盖厂商自定义属性）
SENSITIVE_PATTERNS = (
    "imei", "imsi", "iccid", "msisdn", "meid", "serialno", "serial_no",
    "android_id", "bt_address", "bluetooth_address", "macaddr", "mac_address",
    "oaid", "vaid", "aaid", "serial",
)


def is_sensitive(key):
    k = key.lower()
    if key in SENSITIVE_KEYS:
        return True
    return any(p in k for p in SENSITIVE_PATTERNS)


def _mask(v, head, tail):
    if not v:
        return v
    if len(v) <= head + tail:
        return "*" * max(1, len(v))
    # Python 里 v[-0:] 等于整个字符串，tail=0 必须显式处理
    keep_tail = v[-tail:] if tail > 0 else ""
    return v[:head] + "*" * (len(v) - head - tail) + keep_tail


def mask_value(key, value):
    """按字段返回掩码后的值；非敏感字段原样返回。"""
    if not is_sensitive(key) or not value:
        return value
    style = SENSITIVE_KEYS.get(key, "numeric")
    if style == "prop":
        # 形如 "[persist.oaid]: [abc123]" -> 只打码方括号内的载荷
        import re as _re
        m = _re.match(r"^(.*\[)([^\]]+)(\]\s*)$", value)
        if m:
            return m.group(1) + _mask(m.group(2), 4, 2) + m.group(3)
        return _mask(value, 4, 2)
    if style == "mac":
        return _mask(value, 5, 2)
    if style == "id":
        return _mask(value, 4, 2)
    if style == "tail":
        return _mask(value, 2, 0)
    # numeric（IMEI/IMSI/ICCID 等）：替换为等长全 9 占位。
    # 理由：保留"可读 + 长度"语义，使依赖号码形状的判据（如 I07 vsim IMEI 可读）
    # 在脱敏后仍可复算；否则真实样本入库后证据复算会与记录不一致。
    if style == "numeric" and re.fullmatch(r"\d{6,}", value or ""):
        return "9" * len(value)
    return _mask(value, 4, 2)


def mask_kv(kv):
    """返回脱敏后的新字典，不修改入参。"""
    return {k: mask_value(k, v) for k, v in kv.items()}


def mask_line(line):
    """处理 key=value 文本行；非 key=value 行原样返回。"""
    if "=" not in line:
        return line
    k, v = line.split("=", 1)
    return k + "=" + mask_value(k.strip(), v)


def mask_text(text):
    """对整段 key=value 文本脱敏。"""
    return "\n".join(mask_line(l) for l in text.splitlines())
