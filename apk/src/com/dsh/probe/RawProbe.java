package com.dsh.probe;

/** 原生层：直接 svc #0 系统调用，绕过 Java / libc 层 */
public final class RawProbe {
    private static boolean ok = false;

    static {
        try {
            System.loadLibrary("rawprobe");
            ok = true;
        } catch (Throwable t) {
            ok = false;
        }
    }

    private RawProbe() {}

    public static boolean available() {
        return ok;
    }

    public static native String read(String path);

    public static native String uname();

    public static native String list(String path);

    public static native String stat(String path);
}
