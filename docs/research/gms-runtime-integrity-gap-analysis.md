# GMS → Runtime Integrity 转化：差距分析（#162 Phase 1 交付物 1）

> 研究来源：`docs/research/sources/gms-syscall-observations.md`（脱敏摘录，非完整 trace）
> 代码基线：`main` @ 2026-12-08，规则集 1.3.2，探针 1.21.0
> 边界：只做**自身进程**低成本观察；不复制 GMS/DroidGuard 私有实现，不做全量 syscall 录制，
> 不读取其他应用数据，不把任何单字段直接当风险 HIT。

## 1. 当前实现与生命周期（审计结论）

| 键 | 采集内容 | 开关 | 上限/预算 | 失败语义 |
|---|---|---|---|---|
| `PROBE_RI_OPT_IN` | 标记本次 opt-in | `--ez runtime_integrity true` | — | 默认不出现 |
| `RI_STATUS` | TracerPid / Seccomp / NoNewPrivs / State | opt-in | `/proc/self/status` ≤256 行 | `status=PERMISSION_DENIED/NOT_FOUND/OPEN_ERROR` |
| `RI_MAPS` | 总数 / 可执行 / 匿名可执行 / 文件映射分类 / 可疑可执行路径（去重 ≤10） | opt-in | `/proc/self/maps` ≤4000 行 | `maps=PERMISSION_DENIED/NOT_FOUND/OPEN_ERROR`，超限用 `capped=1` |
| `RI_MOUNTINFO` | 自身 mount namespace 行数分档 | opt-in | `/proc/self/mountinfo` ≤4000 行 | `mountinfo=PERMISSION_DENIED/...` |
| `M_STATUS_SECCOMP` | 仅 Seccomp 行 | **默认** | `readFile`（400 行截断） | `ERR:...` |
| `M_SELF_CMDLINE` | 自身 cmdline | **默认** | 400 行截断 | `ERR:...` |
| `M_MAPS_LINES` | maps 行数 | **默认** | `readFile` 400 行截断 → 恒为 400 | `ERR:...` |
| `M_MAPS_SUSPECT` | 路径关键词（hook/frida/xposed…） | **默认** | 同一 400 行截断；未限制输出数量 | `ERR:...` |

生命周期结论：

- 默认路径（`M_*`）**不增加**新读取：复用既有 `/proc/self/status`、`/proc/self/maps` 读取；
  但存在已知缺陷：`M_MAPS_LINES` 恒 400（D1）、maps 被读两次（D2）、`M_MAPS_SUSPECT`
  对全行而非仅可执行映射匹配（D6 修复后 RI 版本已改正，默认版仍保留旧语义以兼容历史）。
- opt-in 路径（`RI_*`）只在 intents 显式打开时执行，单次同步读取、行数上限 4000、
  不导出 maps/mountinfo 原文；失败返回原因码，不会转成"正常"或"命中"。
- 所有 `RI_*` 均已进入 `docs/collect-key-map.json`（`role=diagnostic`、`opt_in=true`），
  不进评分、不进首页、不进 `03-summary`、不改变规则指纹。

## 2. GMS trace 逐项映射

| GMS trace 观察 | 本仓库现状 | 增量 | 结论 |
|---|---|---|---|
| `openat /proc/self/maps` | `M_MAPS_*`（默认，400 行截断）+ `RI_MAPS`（opt-in，4000 行结构化） | 有：分类统计 + 仅可执行路径的去重 suspect + capped 语义 | 保留为诊断；不评分 |
| `openat /proc/self/status` | `M_STATUS_SECCOMP`（默认）+ `RI_STATUS`（TracerPid/Seccomp/NoNewPrivs/State） | 有：结构化 4 字段 + 原因码 | 保留为诊断；单字段不判风险 |
| `openat /proc/self/cmdline` | `M_SELF_CMDLINE` | 无新增 | 不重复采集 |
| `openat /proc/self/stat` | 未实现 | 无独立判别证据；State 已由 `RI_STATUS` 覆盖 | **不实施** |
| `prctl PR_GET_DUMPABLE` | 未实现（Java 层无 prctl；项目无 NDK/JNI） | 无：`ret=1` 是普通应用常见值，且与 debuggable/`TracerPid` 语义重叠 | **不实施**，理由记录 |
| `uname` | 既有 `N_UNAME`（评分判据 K09 关联） | 无新增 | 不重复 |
| `openat /proc/self/mounts` + `mountinfo` | 既有 `F_MOUNTS_*`/`F_CGROUP_*`（评分）+ `RI_MOUNTINFO`（opt-in 分档） | 有：自身 namespace 行数分档，补充但不替代 K01/K02 | 保留诊断；不评分 |
| `openat /sys/fs/selinux/enforce` | 未实现 | 未取得区分性证据（enforcing=1 是正常基线） | **不实施**，留作后续 |
| `faccessat /system/xbin/su` 等 | 既有 `S02` 评分判据（`F_SU_*`） | 无：RI 不重复 su 探测 | 不重复 |
| `faccessat /data/local/tmp/plugin/bin` | 未实现（路径存在≠风险） | 无：无证据支持目录存在即风险 | **不实施** |
| `openat /proc/modules` 等 EACCES | 既有 `K04–K07` 采集可用性观察（不计分） | 无新增 | 不重复 |
| GMS 私有 db/cache/socket | 不读、不依赖 | — | 明确排除 |

## 3. 与现有评分判据的重复/增量

| 现有判据 | 覆盖 | RI 是否有独立增量 |
|---|---|---|
| `K01` lxcfs / `K02` cgroup / `K09` uname | 容器与宿主痕迹 | RI_MOUNTINFO 与 mounts/cgroup 重叠，仅自身 namespace 视角 → **无独立评分增量** |
| `S02` su 可见 / `SI02` Frida 端口 / `S03/SI03` 包管理器 | root/hook 框架直接证据 | RI_STATUS/MAPS 是**间接**观察，不能替代 → 不新增判据 |
| `M_*` 默认机制自省 | 已覆盖 maps 行数/关键词/status | RI 只提升结构化和上限 → 工程改进，非新判据 |

**结论**：当前数据不足以证明 RI 具备超出现有判据的独立判别增益；按 #162 验收标准，
以「验证后不进入评分」接受，保持独立 opt-in 诊断证据。

## 4. 反例与负例覆盖

| 类别 | 样本 | 结论 |
|---|---|---|
| 真机 Android 16 | OnePlus PJA110 release + debuggable | 仅 `app_lib`/`total` 差异，`suspect=none` |
| 真机 Android 11 | Redmi M2101K6G（App 原生导出） | `H01/H07/CAM01` 证据缺口，无 RI 风险结论 |
| 真机 Android 10 | OnePlus 8 IN2010（Magisk） | `S02` 真阳性来自 root，RI 未额外误报 |
| 云机 Android 14 | SM-A5360 3878/3718 | `exec/anonExec/system_lib/jit` 稳定，三轮抖动 0 |
| 容器 Android 10 | QTI Kona | RI opt-in 正常工作，`seccomp=0` 记为环境事实 |
| 调试构建 | 四环境 release vs debuggable | `suspect=none`，无可疑信号 |
| 失败负例 | 权限拒绝/字段缺失 | 返回原因码，不转正/不判风险 |

## 5. 未实施项与决策理由

1. **`RI_DUMPABLE`**：Java 无 `prctl`，引入 JNI 为单字段不划算；`PR_GET_DUMPABLE=1`
   在普通应用常见，不能单独构成风险。若未来需要，优先以 NDK 小库 + opt-in 重新评估。
2. **`RI_SELINUX_ENFORCE`**：enforcing 是正常基线；须先有"非 enforcing 只在异常样本出现"
   的证据再实施。
3. **`RI_TIMEOUT` 原因码**：当前同步读取有行数上限，无独立超时线程；`capped` 即上限语义。
   若后续读取超出预算，再引入耗时预算与 TIMEOUT。
4. **完整 maps/mountinfo 原文**：隐私与体积原因不导出；只给计数、分类与去重路径候选。

## 6. #162 交付物对照

| # | 交付物 | 状态 |
|---|---|---|
| 1 | 本差距分析文档 | ✅ 本文件 |
| 2 | 机器可读字段定义 | ✅ `docs/research/runtime-integrity-fields.json` |
| 3 | 最小实现（opt-in，不改评分） | ✅ `RI_*` + `run.sh --runtime-integrity` |
| 4 | 反例/负例与双实现一致性 | ✅ 审计 §11/§12、§4 表；`tests/ri_report_test.py`、`tests/runtime_integrity_optin_test.py` |
| 5 | 真实设备/云机证据 | ✅ 四环境 + 真机三台（见 §4） |
| 6 | 增量价值判断 | ✅ 无独立评分增量 → 诊断专用，不纳入核心评分 |

## 7. 最终建议

- 保持 `RI_*` 为 **opt-in 诊断**，默认关闭、不计分、不进首页/摘要。
- 不因 GMS trace 新增评分判据；不把 syscall/单字段直接转成 HIT。
- 后续若要在产品中强化运行时完整性，优先方向是 `#158` 的证据状态模型（UNKNOWN 不计入分母），
  而不是继续堆采集字段。
