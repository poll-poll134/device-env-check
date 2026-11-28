package com.dsh.probe;

import android.content.Context;

/**
 * 可选桥接：dev 构建会把 Gate SDK 编进 APK，用于在真实设备上验证 SDK 的真实采集路径。
 * release 构建不包含 gate 类，此时返回 null，探针输出保持不变。
 */
final class GateBridge {
    private GateBridge() {}

    /** 返回 "level=... score=... coverage=... signals=... errors=..."；无 Gate 时返回 null。 */
    static String summary(Context ctx) {
        try {
            Class<?> cls = Class.forName("com.yourco.gate.CloudPhoneGate");
            Object inst = cls.getField("INSTANCE").get(null);
            Object res = cls.getMethod("evaluate", Context.class).invoke(inst, ctx);
            Class<?> rc = res.getClass();
            Object level = rc.getMethod("getLevel").invoke(res);
            Object score = rc.getMethod("getScore").invoke(res);
            Object cov = rc.getMethod("getCoverage").invoke(res);
            Object signals = rc.getMethod("getSignals").invoke(res);
            Object errors = rc.getMethod("getErrors").invoke(res);
            return "level=" + level + " score=" + score + " coverage=" + cov
                    + " signals=" + signals + " errors=" + errors;
        } catch (ClassNotFoundException e) {
            return null;   // release 构建：未编入 Gate
        } catch (Throwable t) {
            return "ERR:" + t.getClass().getSimpleName() + ":" + t.getMessage();
        }
    }
}
