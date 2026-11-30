# 设计：检测生命周期必须收敛（#77 / v1.6.2）

状态：已实现
关联：Issue #77（P1 发布阻断）

## 1. 缺陷

v1.6.1 在两台云机上表现为「执行检测后界面一直转圈」。
根因（代码 + 日志 + 截图证据）：

1. **export 分支未渲染终态**：`showResult()` 中 `--ez export true` 写完交付包后直接
   `return`，界面停留在 `Ui.progress()`（「正在检测…」）。日志已出现 `EXPORT_OK`，
   但界面永不结束 —— 自动化/验收路径 100% 复现。
2. **Activity 复用时状态粘滞**：同一 Activity 被任务栈复用（再次点图标）时
   `onCreate` 不再执行，仍显示上一次的 loading，且没有 `onNewIntent` 处理。
3. **生命周期无显式状态机**：只有一个 `AtomicBoolean finished`，无法表达
   成功/失败/超时，也无法丢过期回调；导出自定义路径绕过终态渲染。

复现证据：`EXPORT_OK` 已记录，35s 后界面截图仍为进度页
（724x1280，≈18KB；结果页约 131KB），两台云机（3878 / 3718）一致。

## 2. 设计

`ProbeLifecycle`（纯 Kotlin，可 JVM 测试）作为唯一状态机：

```
IDLE --begin()--> RUNNING --finish(SUCCESS)--> SUCCESS
                        \--finish(FAILURE)--> FAILED
                        \--timeout()-------> TIMEOUT
```

不变量：

1. 每次 `begin()` 递增 generation；只有**当前** generation 且仍 RUNNING 才能进入终态
   → 过期/重复回调被丢弃，旧 run 不能覆盖新结果
2. 终态互斥且只进入一次
3. 看门狗（25s）调用 `timeout(gen)`：即使 worker 永久阻塞，也强制进入 TIMEOUT
4. **每个终态都必须渲染可理解界面**：SUCCESS → 结果页；FAILURE → 检测失败 + 重试；
   TIMEOUT → 检测超时 + 重试；导出模式 → 导出完成/导出失败终态页

状态按**实例**持有（Codex review P2）：`ProbeLifecycle` / `ExportFlow` 都是每个 Activity
一份，两个实例同时开始检测不会互相作废 generation。

导出失败重试（Codex review P2）：失败时保持 pending，点「重试导出」直接重新导出，
而不是重新检测；成功后清除 pending。

兜底自愈：

- `onNewIntent`：任务栈复用且不在运行时，回到待机（或按 `auto` 重新开始）
- `onResume`：若仍显示进度页但状态已终态，用快照重新渲染终态（记录 `SELF_HEAL` 日志）

## 3. 回归测试

`apk/test/com/dsh/probe/ProbeLifecycleTest.kt`（CI `gate-tests` + 本地 `check_all`）：

- 成功 / 异常 / 超时三条路径都进入终态
- 卡死数据源：RUNNING → 看门狗 timeout → TIMEOUT，worker 迟到回调被丢弃
- 重复回调只生效一次
- 旧 generation 回调不影响新 run
- reset 后可重新开始

## 4. 附带修复：交付包丢失「修复建议」

v1.6.0 重构导出报告时漏掉整改建议。v1.6.2 恢复：

- 检出明细新增「修复建议」列
- 新增「修复建议（按优先级）」章节（P0/P1/P2/P3）
- 数据源 `Suggestions.kt` 与 Python `redblue_doc.META` 同源；未登记项用统一兜底文案

## 5. 设备级验证钩子（仅 adb 可触发）

为在真实设备上验证「超时 / 异常」也收敛到终态，App 提供两个惰性诊断开关：

| 开关 | 行为 | 用途 |
|---|---|---|
| `--ez sim_timeout true` | 采集线程阻塞 120s，看门狗 25s 触发 TIMEOUT | 验证超时页与重试 |
| `--ez sim_fail true` | 采集线程抛出异常，进入 FAILED | 验证失败页与 `FATAL` 字段 |

两者都只在 adb 显式传入时生效，正常点击检测不会触发；日志分别记录
`SIM_TIMEOUT` 与 `PROBE_FATAL`，便于证据追溯。

## 6. Activity 销毁（#80）

销毁并不等于安全：Android 只保证 `onDestroy` 被调用，不保证后台线程立刻停止
（线程可能卡在不可中断的 IO / binder 调用里）。因此：

- `onDestroy()` 调用 `lifecycle.destroy()`：**generation 递增、状态回到 IDLE、标记 destroyed**
  → 旧实例晚到的成功/异常/超时回调 `finish(gen, …)` 一律返回 false，
  不会执行 `persist()`、导出或 UI 更新
- `interrupt()` worker 与 `removeCallbacks()` watchdog 只是辅助，不能作为唯一保证
- 重建后的新 Activity 是新实例、新状态机，正常检测不受旧实例影响

回归：`ProbeLifecycleTest` 的「Activity 销毁后旧回调失效」用例覆盖
成功/异常/超时三类回调被拒、重建后互不影响、同一实例销毁后可重新 begin。
