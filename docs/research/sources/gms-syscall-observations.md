# GMS syscall trace：可复核观察摘录

关联：PR #126、Issue #88
原始来源与 SHA-256：见 [DroidGuard research source register](README.md)。
本文件是脱敏摘录，不是完整 trace，也不代表所有 GMS 版本的通用行为。

## 1. 进程与运行时观察

原始 trace 中存在以下调用/对象（PID/TID、时间戳、内存指针已省略）：

```text
openat path="/proc/self/maps" ret=60
openat path="/proc/self/status" ret=60
openat path="/proc/self/cmdline" ret=60
openat path="/proc/self/stat" ret=60
prctl name=PR_GET_DUMPABLE ret=1
uname ret=0
```

可支持的结论：该次 trace 中相关进程尝试读取自身进程状态、内存映射、命令行，并查询 dumpable 状态/系统 uname 信息。

不能直接推出：读取到的 maps 内容必然发现 Hook；PR_GET_DUMPABLE=1 本身必然代表恶意；所有 GMS 都会以同样方式执行这些检查。

## 2. 挂载与安全策略观察

```text
openat path="/proc/self/mounts" ret=60
openat path="/proc/self/mountinfo" ret=60
openat path="/sys/fs/selinux/enforce" ret=60
```

可支持的结论：该次 trace 中相应路径的 open 成功返回文件描述符。它没有单独证明读取内容或最终检查结论；仍需结合 read、返回值和后续处理。

## 3. Root / 系统路径探测

```text
faccessat path="/system/xbin/su" ret=-2
faccessat path="/vendor/bin/su" ret=-2
faccessat path="/data/local/tmp/plugin/bin" ret=0
openat path="/data/local/tmp/plugin/bin" ret=60
getdents64 ret=104
```

解释：
- `ret=-2` 通常对应 ENOENT：该路径不存在。
- `ret=0` 表示对应 faccessat 检查成功。
- `getdents64 ret=104` 表示目录枚举返回数据长度，不等同于目录中存在恶意内容。

可支持的结论：trace 观察到对已知 su 路径及一个临时 plugin 目录的检查。不能仅凭目录存在就断言 Root/Hook。

## 4. 被拒绝的观察

```text
openat path="/proc/modules" ret=-13
openat path="/proc/bus/pci/devices" ret=-13
openat path="/proc/interrupts" ret=-13
openat path="/sys/devices/virtual/android_usb/android0/state" ret=-13
```

`ret=-13` 对应 EACCES。正确语义是权限拒绝/不可观测，不是“对象不存在”，也不是“设备通过检查”。

## 5. GMS 私有状态与 IPC/网络

trace 中可见：
- `com.google.android.gms/databases/dg.db`
- `com.google.android.gms/databases/phenotype.db`
- `com.google.android.gms/app_dg_cache/.../the.apk`
- `com.google.android.gms/app_dgp/*.b` / `*.d`
- Unix domain socket `/dev/socket/dnsproxyd`、`/dev/socket/fwmarkd`
- Binder 相关 ioctl 与 sendmsg/SCM_RIGHTS。

本仓库只将其视为该次 trace 的观察结果。不得将 GMS 私有数据库、缓存文件名或内部协议复制成产品依赖，也不得声称已逆向其内容或准确知道每项任务用途。

## 6. 转化为本项目研究问题

| 观察面 | 候选研究问题 | 需要的本项目证据 |
|---|---|---|
| self/maps | 普通 App 能否稳定读取自身 maps？可识别哪些非预期可执行映射？ | Android 版本矩阵、正常 App/调试构建反例、映射分类 |
| status/cmdline/stat | 哪些字段在普通 App 下可见？ | 权限与 SELinux 上下文、字段级结果 |
| mountinfo | 是否能补强现有 cgroup/mount 证据？ | 与现有 K01/K02 的增量判别价值，避免重复计分 |
| SELinux enforce | 读取成功/拒绝分别能说明什么？ | 真实系统样本及访问控制状态 |
| su/plugin 路径 | 已知路径检测是否有新增覆盖？ | 正常设备误报、路径覆盖、变体测试 |
| syscall return/errno | 如何区分成功、不存在、拒绝、超时？ | 统一事件模型和可复算测试 |

## 7. 采集与隐私边界

- 本项目当前不做无边界 syscall 全量录制。
- 不读取其他 App 私有数据、账号内容或 GMS 数据库内容。
- 优先在自身进程内做低成本、定向、可解释的观察。
- 如需专项 syscall 取证，必须明确授权、设备范围、保留周期和脱敏策略。
- 不将 syscall 名称直接转化为风险 HIT；必须验证实际对象、返回值、语义和正常设备反例。
