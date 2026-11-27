#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""client_doc.py —— 客户版单页报告
用法: python3 client_doc.py <score.json> <out.md>
"""
import json
import sys
import time

# 检测项 → 业务分类
THEME = {
    "I05": "虚拟 SIM", "I06": "虚拟 SIM", "I07": "虚拟 SIM",
    "I10": "镜像残留", "I04": "镜像残留", "S01": "镜像残留",
    "N03": "镜像残留", "H06": "镜像残留",
    "H01": "硬件指纹不符", "H03": "硬件指纹不符", "H05": "硬件指纹不符",
    "H07": "硬件指纹不符",
    "RG01": "区域配置不一致", "RG02": "区域配置不一致",
    "K03": "系统一致性", "I03": "系统一致性", "I01": "系统一致性",
    "I02": "系统一致性", "I11": "系统一致性",
    "B01": "行为特征", "CAM01": "行为特征",
    "K01": "容器特征", "K02": "容器特征", "K09": "容器特征",
    "ATT01": "设备证明", "ATT02": "设备证明",
    "SI01": "系统完整性", "SI02": "系统完整性", "SI03": "系统完整性",
    "SI04": "系统完整性",
    "N01": "网络特征", "N02": "网络特征",
}

# 业务说明
NOTE = {
    "虚拟 SIM": "系统属性中残留虚拟 SIM 的标识与号码，普通应用可直接读取",
    "镜像残留": "系统中残留与对外宣称机型不符的组件或配置",
    "硬件指纹不符": "CPU、相机、传感器等硬件参数与宣称机型不一致",
    "区域配置不一致": "SIM 归属地、时区、语言的组合不符合正常设备分布",
    "系统一致性": "构建信息内部存在矛盾",
    "行为特征": "传感器与相机数据的统计特征与真实硬件不符",
    "容器特征": "存在容器化运行环境的痕迹",
    "设备证明": "无法提供硬件级设备证明",
    "系统完整性": "存在调试或注入相关痕迹",
    "网络特征": "网络接口地址不符合常规设备特征",
}


def main():
    js = json.load(open(sys.argv[1], encoding="utf-8"))
    out = sys.argv[2]
    rows = js["rows"]
    hits = [r for r in rows if r["verdict"] == "HIT"]
    total = js["total"]

    brand, model = js.get("brand") or "", js.get("model") or ""
    title = model if model.lower().startswith(brand.lower()) else f"{brand} {model}"

    groups = {}
    for r in hits:
        groups.setdefault(THEME.get(r["id"], "其他"), []).append(r)
    ordered = sorted(groups.items(), key=lambda kv: -len(kv[1]))

    L = []
    a = L.append
    a(f"# 设备环境检测报告")
    a("")
    a("| 项 | 值 |")
    a("|---|---|")
    a(f"| 检测对象 | {title} |")
    a(f"| 系统版本 | Android {js.get('raw', {}).get('B_RELEASE', '')} |")
    a(f"| 检测时间 | {time.strftime('%Y-%m-%d %H:%M')} |")
    a("| 检测方式 | 应用进程内读取，未使用 root，未申请定位与电话权限 |")
    a("")
    a("## 结论")
    a("")
    a(f"共 {total} 项检查，检出 **{len(hits)} 项**异常，分布在 **{len(groups)} 类**。")
    a("")
    a("| 类别 | 项数 | 说明 |")
    a("|---|---|---|")
    for name, rs in ordered:
        a(f"| {name} | {len(rs)} | {NOTE.get(name, '')} |")
    a("")
    a("## 主要证据")
    a("")
    a("| 类别 | 实测 |")
    a("|---|---|")
    for name, rs in ordered:
        d = (rs[0]["detail"] or "").replace("|", "\\|")
        a(f"| {name} | `{d[:90]}` |")
    a("")
    a("## 建议处理顺序")
    a("")
    order = []
    if "虚拟 SIM" in groups:
        order.append("**先处理虚拟 SIM 属性**——这组特征最容易读、也最容易修，改属性名与访问权限即可")
    if "镜像残留" in groups:
        order.append("清理镜像中与宣称机型无关的组件（启动器、GApps 残留、厂商私有 feature）")
    if "硬件指纹不符" in groups:
        order.append("按目标机型补齐相机、传感器、马达参数；CPU 拓扑需要伪装文件层")
    if "系统一致性" in groups or "区域配置不一致" in groups:
        order.append("统一构建字段与区域配置（时区、语言、SIM 归属地）")
    if "行为特征" in groups:
        order.append("传感器与相机需要接入真实采集链路，或注入符合物理模型的数据")
    for i, s in enumerate(order, 1):
        a(f"{i}. {s}")
    a("")
    a("## 说明")
    a("")
    a("本报告仅覆盖设备侧、应用可读取的信号。不包含账号、网络信誉与用户行为维度，"
      "不构成对任何第三方平台风控结果的保证。")
    a("")
    a(f"完整逐项数据见同目录附录。")

    open(out, "w", encoding="utf-8").write("\n".join(L) + "\n")
    print(f"written: {out} ({len(L)} 行)")


if __name__ == "__main__":
    main()
