package com.dsh.probe;

import java.net.NetworkInterface;
import java.util.ArrayList;
import java.util.List;

/**
 * NetIfaces 的回归测试（纯 JVM，不依赖 Android）。
 *
 * 复现 #51：真机上 NetworkInterface.getNetworkInterfaces() 返回 null，
 * 旧实现直接 Collections.list(null) → NPE。这里固定 null 的语义。
 */
public final class NetIfacesTest {

    private static int pass = 0;
    private static int fail = 0;

    private static void check(String name, boolean ok, String detail) {
        if (ok) { pass++; System.out.println("  PASS  " + name); }
        else { fail++; System.out.println("  FAIL  " + name + "  " + detail); }
    }

    public static void main(String[] args) throws Exception {
        // 1) 平台返回 null：必须给出明确状态，且不得抛异常
        String nullCase = NetIfaces.format(null);
        check("format(null) → ERR:NO_IFACES",
                NetIfaces.ERR_NO_IFACES.equals(nullCase), "got=" + nullCase);

        // 2) 空列表：确实没有接口，应为空字符串
        String empty = NetIfaces.format(new ArrayList<NetworkInterface>());
        check("format(空列表) → 空字符串", "".equals(empty), "got=" + empty);

        // 3) 元素为 null 时跳过，不崩溃
        List<NetworkInterface> withNull = new ArrayList<>();
        withNull.add(null);
        String skipped = NetIfaces.format(withNull);
        check("format([null]) → 空字符串", "".equals(skipped), "got=" + skipped);

        // 4) collect() 在任何平台都返回非 null 字符串，且不会抛 NPE
        String collected = NetIfaces.collect();
        check("collect() 返回非 null", collected != null, "got=null");
        check("collect() 不是裸 NPE",
                !collected.contains("NullPointerException"), "got=" + collected);
        System.out.println("  INFO  collect() = " + collected);

        System.out.println();
        System.out.println("通过 " + pass + "  失败 " + fail);
        if (fail > 0) System.exit(1);
    }
}
