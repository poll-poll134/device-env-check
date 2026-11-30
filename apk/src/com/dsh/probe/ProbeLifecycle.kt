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
 */
object ProbeLifecycle {

    enum class State { IDLE, RUNNING, SUCCESS, FAILED, TIMEOUT }

    enum class Outcome { SUCCESS, FAILURE, TIMEOUT }

    private var state: State = State.IDLE
    private var gen: Int = 0

    /** 开始一次新检测，返回本次的 generation token */
    @JvmStatic
    @Synchronized
    fun begin(): Int {
        gen++
        state = State.RUNNING
        return gen
    }

    @JvmStatic
    @Synchronized
    fun state(): State = state

    @JvmStatic
    @Synchronized
    fun generation(): Int = gen

    @JvmStatic
    @Synchronized
    fun isRunning(): Boolean = state == State.RUNNING

    @JvmStatic
    @Synchronized
    fun isTerminal(): Boolean =
        state == State.SUCCESS || state == State.FAILED || state == State.TIMEOUT

    /** 进入终态；仅当前 run 有效，返回是否真正发生了状态迁移 */
    @JvmStatic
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

    @JvmStatic
    @Synchronized
    fun timeout(generation: Int): Boolean = finish(generation, Outcome.TIMEOUT)

    /** 回到待机（新建/结束一次会话，测试用） */
    @JvmStatic
    @Synchronized
    fun reset() {
        state = State.IDLE
    }

    /** 本次 run 是否仍然有效（用于丢弃过期回调） */
    @JvmStatic
    @Synchronized
    fun isCurrent(generation: Int): Boolean = generation == gen && state == State.RUNNING
}
