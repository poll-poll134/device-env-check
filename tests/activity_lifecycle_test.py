#!/usr/bin/env python3
"""#80 Activity 接线守卫：与 JVM 晚到回调行为测试配套，不代替设备重建实测。

检查销毁门禁确实接入 Activity，且先于写文件/导出；忽略注释与字符串，
不能仅靠在注释中添加 onDestroy 等方法名让检查通过。
"""
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "apk/src/com/dsh/probe/MainActivity.java"
TOKENS = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|//[^\n]*|/\*[\s\S]*?\*/')


def code_only(source):
    return TOKENS.sub(lambda m: '""' if m.group()[0] in "\"'" else " ", source)


def method(code, name):
    declaration = re.search(
        r"\b(?:private|protected|public)\s+(?:static\s+)?[\w<>., ?\[\]]+\s+"
        + re.escape(name) + r"\s*\([^)]*\)\s*\{", code)
    if declaration is None:
        return ""
    start = declaration.end()
    depth = 1
    for index in range(start, len(code)):
        depth += (code[index] == "{") - (code[index] == "}")
        if depth == 0:
            return code[start:index]
    raise AssertionError(f"{name}: 方法体没有闭合")


def validate(source):
    code = code_only(source)
    destroy = method(code, "onDestroy")
    terminal = method(code, "renderTerminal")
    begin = method(code, "beginProbe")
    gate = re.search(r"if\s*\(\s*!lifecycle\.finish\(gen,\s*outcome\)\s*\)\s*return\s*;", terminal)
    persist = terminal.find("persist();")
    checks = {
        "onDestroy 先使实例永久失效": destroy.lstrip().startswith("lifecycle.destroy();"),
        "销毁后清理本实例队列": "uiHandler.removeCallbacksAndMessages(null);" in destroy,
        "销毁清理仍调用父类": "super.onDestroy();" in destroy,
        "持有专属 final Handler": bool(re.search(
            r"private\s+final\s+(?:android\.os\.)?Handler\s+uiHandler\s*=", code)),
        "worker 完成与 watchdog 共用可清理队列":
            "uiHandler.post(" in begin and "uiHandler.postDelayed(" in begin
            and "runOnUiThread(" not in begin,
        "写文件前必须先接受当前 generation":
            gate is not None and persist > gate.end(),
    }
    for name in ("beginProbe", "restartProbe", "renderTerminalUi", "renderExportStatus", "export"):
        checks[f"{name} 先拒绝已销毁实例"] = bool(re.match(
            r"\s*if\s*\(lifecycle\.isDestroyed\(\)\)\s*return\s*;", method(code, name)))
    return checks


def main():
    source = SOURCE.read_text(encoding="utf-8")
    checks = validate(source)
    for name, passed in checks.items():
        print(f"  {'PASS' if passed else 'FAIL'}  {name}")

    # 反向校验：断开真实 Activity 的销毁/终态门禁必须被发现。
    mutations = {
        "删除销毁失效调用": source.replace("lifecycle.destroy();", "", 1),
        "删除写文件前终态门禁": source.replace(
            "if (!lifecycle.finish(gen, outcome)) return;", "", 1),
    }
    for name, mutant in mutations.items():
        caught = mutant != source and not all(validate(mutant).values())
        checks[name] = caught
        print(f"  {'PASS' if caught else 'FAIL'}  反向校验：{name}")

    if not all(checks.values()):
        raise SystemExit(1)
    print("[PASS] Activity 销毁门禁接线检查通过（设备重建验证另行记录）")


if __name__ == "__main__":
    main()
