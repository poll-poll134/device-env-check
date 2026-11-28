package com.dsh.probe;

import java.net.NetworkInterface;
import java.util.Collections;
import java.util.Enumeration;
import java.util.List;

/**
 * 网络接口枚举的防御式封装。
 *
 * 背景：{@link NetworkInterface#getNetworkInterfaces()} 在部分设备（含 OnePlus PJA110）
 * 会返回 null 而不是空枚举，直接 Collections.list(null) 会抛
 * NullPointerException: ... Enumeration.hasMoreElements()（见 #51）。
 * 这里把"平台未返回枚举"表达成明确状态，而不是异常，便于下游区分
 * "没有网络接口" 与 "枚举不可用"。
 */
public final class NetIfaces {

    /** 平台返回 null（枚举不可用）时的明确错误码。 */
    public static final String ERR_NO_IFACES = "ERR:NO_IFACES";

    private NetIfaces() {}

    /**
     * 把接口列表格式化为 "name=mac name2=mac2"。
     * null 表示平台未返回枚举 → {@link #ERR_NO_IFACES}；空列表 → 空字符串（确实没有接口）。
     */
    public static String format(List<NetworkInterface> interfaces) throws Exception {
        if (interfaces == null) return ERR_NO_IFACES;
        StringBuilder sb = new StringBuilder();
        for (NetworkInterface ni : interfaces) {
            if (ni == null) continue;
            sb.append(ni.getName());
            byte[] hw = ni.getHardwareAddress();
            if (hw != null && hw.length == 6) {
                sb.append('=').append(String.format("%02x:%02x:%02x:%02x:%02x:%02x",
                        hw[0], hw[1], hw[2], hw[3], hw[4], hw[5]));
            }
            sb.append(' ');
        }
        return sb.toString().trim();
    }

    /** 采集入口：任何平台异常都转成 ERR:<类名>，不向上抛。 */
    public static String collect() {
        try {
            Enumeration<NetworkInterface> en = NetworkInterface.getNetworkInterfaces();
            if (en == null) return ERR_NO_IFACES;
            return format(Collections.list(en));
        } catch (Throwable t) {
            return "ERR:" + t.getClass().getSimpleName();
        }
    }
}
