package com.dsh.probe

/**
 * 检测生命周期状态机（#77 / v1.6.2）
 *
 * 目标：一次检测**必然收敛到终态**，不允许无限 loading。
 *
 * 不变量：
 * 1. 每次 `begin()` 产生新的 generation；只有当前 generation 且仍在 RUNNING 时才允许进入终态
 *    → 晚到的 worker 回调、重复回调都不会覆盖新结果
 * 2. 终态只能进入一次（SUCCESS / FAILED / TIMEOUT 互斥）
 * 3. 超时由看门狗通过 `timeout(gen)` 强制收敛，即使 worker 永久阻塞
 * 4. 任何终态都必须由调用方渲染出可理解界面（由 MainActivity 保证）
 * 5. **状态按实例隔离**：每个 Activity 持有一份，避免两个实例互相使 generation 失效
 *    （Codex review P2：进程级单例会让第一个实例永久停在进度页）
 */
class ProbeLifecycle {

    enum class State { IDLE, RUNNING, SUCCESS, FAILED, TIMEOUT, DESTROYED }

    enum class Outcome { SUCCESS, FAILURE, TIMEOUT }

    private var state: State = State.IDLE
    private var gen: Int = 0

    /** 开始一次新检测；销毁的实例不能被晚到的 UI 回调重新启动。 */
    @Synchronized
    fun begin(): Int {
        if (state == State.DESTROYED) return gen
        gen++
        state = State.RUNNING
        return gen
    }

    @Synchronized
    fun state(): State = state

    @Synchronized
    fun generation(): Int = gen

    @Synchronized
    fun isRunning(): Boolean = state == State.RUNNING

    @Synchronized
    fun isDestroyed(): Boolean = state == State.DESTROYED

    @Synchronized
    fun isTerminal(): Boolean =
        state == State.SUCCESS || state == State.FAILED || state == State.TIMEOUT

    /** 进入终态；仅当前 run 有效，返回是否真正发生了状态迁移 */
    @Synchronized
    fun finish(generation: Int, outcome: Outcome): Boolean {
        if (generation != gen || state != State.RUNNING) return false
        state = when (outcome) {
            Outcome.SUCCESS -> State.SUCCESS
            Outcome.FAILURE -> State.FAILED
            Outcome.TIMEOUT -> State.TIMEOUT
        }
        return true
    }

    @Synchronized
    fun timeout(generation: Int): Boolean = finish(generation, Outcome.TIMEOUT)

    /** 回到待机（新建/结束一次会话，测试用） */
    @Synchronized
    fun reset() {
        if (state == State.DESTROYED) return
        state = State.IDLE
    }

    /** Activity 销毁是不可逆边界：已排队和稍后才到达的回调都失效（#80）。 */
    @Synchronized
    fun destroy() {
        if (state == State.DESTROYED) return
        gen++
        state = State.DESTROYED
    }

    /** 本次 run 是否仍然有效（用于丢弃过期回调） */
    @Synchronized
    fun isCurrent(generation: Int): Boolean = generation == gen && state == State.RUNNING
}
