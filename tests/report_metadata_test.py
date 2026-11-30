#!/usr/bin/env python3
"""#82 全量报告元数据契约：ID/字段覆盖、生成漂移、错误来源与字面值转义。"""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import generate_suggestions as gen  # noqa: E402

fails = 0
checks = 0


def check(name, condition):
    global fails, checks
    checks += 1
    print(f"  {'PASS' if condition else 'FAIL'}  {name}")
    if not condition:
        fails += 1


def rejected(metadata, ids=None):
    try:
        gen.render(metadata, ids)
    except ValueError:
        return True
    return False


def invoke(*arguments):
    with redirect_stdout(StringIO()):
        return gen.main(list(arguments))


def main():
    ids = [item[0] for item in gen.CHECKS]
    check("元数据覆盖全部检测 ID", set(ids) == set(gen.META))
    for cid in ids:
        check(f"{cid} 方法/查询参考/期望/建议/优先级完整",
              len(gen.META[cid]) == 5 and all(isinstance(value, str) and value.strip()
                                            for value in gen.META[cid]))
    check("Kotlin 生成物与当前来源完全一致", invoke("--check") == 0)

    missing = dict(gen.META)
    del missing[ids[0]]
    check("缺少检测 ID 必须拒绝", rejected(missing))
    extra = dict(gen.META, ZZ99=gen.META[ids[0]])
    check("未知元数据 ID 必须拒绝", rejected(extra))
    check("重复检测 ID 必须拒绝", rejected(gen.META, ids + [ids[0]]))
    malformed = dict(gen.META)
    malformed[ids[0]] = gen.META[ids[0]][:4]
    check("缺少字段必须拒绝", rejected(malformed))
    for index, field in enumerate(gen.FIELDS):
        invalid = dict(gen.META)
        values = list(invalid[ids[0]])
        values[index] = " \t "
        invalid[ids[0]] = tuple(values)
        check(f"空 {field} 必须拒绝", rejected(invalid))
    invalid_priority = dict(gen.META)
    invalid_priority[ids[0]] = (*gen.META[ids[0]][:4], "P99")
    check("未知优先级必须拒绝", rejected(invalid_priority))

    # 这些是生成器的语法边界，不是来自设备的数据；原文必须能安全进入 Kotlin。
    check("美元符号不会执行 Kotlin 模板", gen.kotlin_string("${value}") == '"\\${value}"')
    check("引号和反斜杠转义", gen.kotlin_string('"\\') == '"\\"\\\\"')
    check("换行与控制字符转义",
          gen.kotlin_string("\n\r\t\b\x00\x0c\x7f\x85\x9f\u2028\u2029")
          == '"\\n\\r\\t\\b\\u0000\\u000c\\u007f\\u0085\\u009f\\u2028\\u2029"')
    check("中文与代码操作符不被改写", gen.kotlin_string("查询 a | b < c") == '"查询 a | b < c"')

    with tempfile.TemporaryDirectory(prefix="report-metadata-") as temp:
        output = Path(temp) / "Suggestions.kt"
        check("不存在生成物时检查失败", invoke("--check", "--output", str(output)) == 1)
        check("可在临时路径生成并回读", invoke("--output", str(output)) == 0
              and invoke("--check", "--output", str(output)) == 0)
        pristine = output.read_text(encoding="utf-8")
        output.write_text(pristine.replace("ro.product.ota.host", "ro.product.ota.missing"), encoding="utf-8")
        check("查询入口漂移被拦截", invoke("--check", "--output", str(output)) == 1)
        check("check 模式不会修写文件", "ro.product.ota.missing" in output.read_text(encoding="utf-8"))
        changed = dict(gen.META)
        values = list(changed["N02"])
        values[1] += " /* changed reference */"
        changed["N02"] = tuple(values)
        check("来源字段变化会改变生成物", gen.render(changed) != pristine)

    print(f"[{'FAIL' if fails else 'PASS'}] 报告元数据契约 {checks} 项，失败 {fails} 项")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
