#!/usr/bin/env python3
"""从 CLI 的 redblue_doc.META 生成 App 检测说明，避免两份手写数据漂移。

用法：
    python3 scripts/generate_suggestions.py
    python3 scripts/generate_suggestions.py --check
"""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from redblue_doc import META  # noqa: E402
from score import CHECKS  # noqa: E402

OUTPUT = ROOT / "apk/src/com/dsh/probe/Suggestions.kt"
FIELDS = ("method", "reference", "expected", "fix", "priority")


def validate_metadata(metadata, ids=None):
    """要求当前每个判据都有完整说明；不允许静默使用空字段或遗漏条目。"""
    ids = list(ids if ids is not None else (check[0] for check in CHECKS))
    if len(ids) != len(set(ids)):
        raise ValueError("检测 ID 重复")
    missing = sorted(set(ids) - set(metadata))
    extra = sorted(set(metadata) - set(ids))
    if missing or extra:
        raise ValueError(f"元数据 ID 不一致：missing={missing}, extra={extra}")
    for cid in ids:
        values = metadata[cid]
        if not isinstance(values, (tuple, list)) or len(values) != len(FIELDS):
            raise ValueError(f"{cid} 必须包含 {len(FIELDS)} 个元数据字段")
        for field, value in zip(FIELDS, values):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{cid}.{field} 必须是非空字符串")
        if values[4] not in {"P0", "P1", "P2", "P3", "OK"}:
            raise ValueError(f"{cid}.priority 未知：{values[4]}")
    return ids


def kotlin_string(value):
    """普通 Kotlin 字符串字面值；尤其不能让 $ 被解释为模板。"""
    escapes = {"\\": "\\\\", '"': '\\"', "$": "\\$", "\n": "\\n",
               "\r": "\\r", "\t": "\\t", "\b": "\\b"}
    parts = []
    for char in value:
        if char in escapes:
            parts.append(escapes[char])
        elif ord(char) < 32 or 127 <= ord(char) <= 159 or char in "\u2028\u2029":
            parts.append(f"\\u{ord(char):04x}")
        else:
            parts.append(char)
    return '"' + "".join(parts) + '"'


def render(metadata=None, ids=None):
    metadata = META if metadata is None else metadata
    ids = validate_metadata(metadata, ids)
    lines = [
        "package com.dsh.probe", "",
        "/**",
        " * 检测说明与修复建议；来源为 CLI 同用的 redblue_doc.META。",
        " * 由 python3 scripts/generate_suggestions.py 生成，请修改来源后重新生成。",
        " * 查询字段保留原参考实现，不代表所有片段都可直接作为命令执行。",
        " */",
        "object Suggestions {", "",
        "    data class Detail(",
        "        val method: String,",
        "        val reference: String,",
        "        val expected: String,",
        "        val fix: String,",
        "        val priority: String",
        "    )", "",
        "    private val DETAILS: Map<String, Detail> = linkedMapOf(",
    ]
    for index, cid in enumerate(ids):
        lines.append(f"        {kotlin_string(cid)} to Detail(")
        for field_index, (field, value) in enumerate(zip(FIELDS, metadata[cid])):
            comma = "," if field_index < len(FIELDS) - 1 else ""
            lines.append(f"            {field} = {kotlin_string(value)}{comma}")
        lines.append("        )" + ("," if index < len(ids) - 1 else ""))
    lines.extend([
        "    )", "",
        "    /** 未登记 ID 的明确兜底；现有检测项必须由生成检查保证完整。 */",
        '    const val FALLBACK = "按该项命中的字段核对机型档案与容器配置"', "",
        "    fun detailOf(id: String): Detail? = DETAILS[id]", "",
        "    fun ids(): Set<String> = DETAILS.keys.toSet()", "",
        "    fun fixOf(id: String): String = detailOf(id)?.fix ?: FALLBACK", "",
        '    fun priorityOf(id: String): String = detailOf(id)?.priority ?: "P2"', "",
        "    fun has(id: String): Boolean = DETAILS.containsKey(id)",
        "}",
    ])
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="只检查生成物是否与来源一致")
    parser.add_argument("--output", type=Path, default=OUTPUT, help="输出路径（默认 Suggestions.kt）")
    args = parser.parse_args(argv)
    try:
        expected = render()
        if args.check:
            actual = args.output.read_text(encoding="utf-8") if args.output.exists() else ""
            if actual != expected:
                print("[FAIL] Suggestions.kt 与元数据不一致，请运行 python3 scripts/generate_suggestions.py")
                return 1
            print(f"[PASS] App 检测说明与 CLI 元数据一致（{len(CHECKS)} 个 ID，5 个字段）")
            return 0
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(expected, encoding="utf-8")
        print(f"written: {args.output}（{len(CHECKS)} 个 ID）")
        return 0
    except (OSError, ValueError) as error:
        print(f"[FAIL] {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
