package com.dsh.probe;

import android.app.Activity;
import android.bluetooth.BluetoothAdapter;
import android.content.Context;
import android.content.pm.PackageManager;
import android.hardware.Sensor;
import android.hardware.SensorManager;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraCaptureSession;
import android.hardware.camera2.CameraDevice;
import android.hardware.camera2.CameraManager;
import android.hardware.camera2.CaptureRequest;
import android.hardware.display.DisplayManager;
import android.location.Location;
import android.location.LocationManager;
import android.media.ImageReader;
import android.media.MediaDrm;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.wifi.WifiManager;
import android.opengl.EGL14;
import android.opengl.EGLConfig;
import android.opengl.EGLContext;
import android.opengl.EGLDisplay;
import android.opengl.EGLSurface;
import android.opengl.GLES20;
import android.security.keystore.KeyGenParameterSpec;
import android.system.ErrnoException;
import android.system.Os;
import android.system.OsConstants;
import android.security.keystore.KeyProperties;

import java.security.KeyPairGenerator;
import java.security.KeyStore;
import java.security.cert.Certificate;
import java.security.cert.X509Certificate;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.provider.Settings;
import android.telephony.TelephonyManager;
import android.util.Log;
import android.view.Display;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileDescriptor;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStreamReader;
import java.net.NetworkInterface;
import java.util.Collections;
import java.util.List;
import java.util.UUID;

public class MainActivity extends Activity {

    private static final String TAG = "DSHPROBE";
    private final StringBuilder out = new StringBuilder(16384);
    private final Object lock = new Object();
    private static String propCache;

    private interface Get { String get() throws Throwable; }

    private void kv(String k, String v) {
        synchronized (lock) {
            out.append(k).append('=').append(v == null ? "null" : v.replace('\n', ' ')).append('\n');
        }
    }

    private void safe(String k, Get g) {
        try {
            String v = g.get();
            kv(k, v);
        } catch (Throwable t) {
            kv(k, "ERR:" + t.getClass().getSimpleName() + ":" + trim(t.getMessage()));
        }
    }

    private static String trim(String s) {
        if (s == null) return "";
        s = s.replace('\n', ' ');
        return s.length() > 140 ? s.substring(0, 140) : s;
    }

    private String readFile(String path) {
        try (FileInputStream fis = new FileInputStream(path);
             BufferedReader br = new BufferedReader(new InputStreamReader(fis))) {
            StringBuilder sb = new StringBuilder();
            String line;
            int n = 0;
            while ((line = br.readLine()) != null && n++ < 400) {
                sb.append(line).append('\n');
            }
            return sb.toString();
        } catch (Throwable t) {
            return "ERR:" + t.getClass().getSimpleName() + ":" + trim(t.getMessage());
        }
    }

    private static final int RI_MAX_LINES = 4000;

    /** 按行流式读取并按上限截断；返回值带 capped 标记。

     * 用 {@link Os#open} 保留 errno：EACCES 才是权限拒绝，ENOENT 才是不存在——
     * FileInputStream 把两者都抛成 FileNotFoundException，无法区分（Codex P2）。
     */
    private String[] readLinesCapped(String path, int maxLines) {
        FileDescriptor fd = null;
        try {
            fd = Os.open(path, OsConstants.O_RDONLY, 0);
        } catch (ErrnoException e) {
            String reason;
            if (e.errno == OsConstants.EACCES || e.errno == OsConstants.EPERM) {
                reason = "PERMISSION_DENIED";
            } else if (e.errno == OsConstants.ENOENT) {
                reason = "NOT_FOUND";
            } else {
                reason = "OPEN_ERROR";
            }
            return new String[]{"", "0", reason};
        } catch (Throwable t) {
            return new String[]{"", "0", "OPEN_ERROR"};
        }
        try (FileInputStream fis = new FileInputStream(fd);
             BufferedReader br = new BufferedReader(new InputStreamReader(fis))) {
            java.util.ArrayList<String> lines = new java.util.ArrayList<>();
            String line;
            boolean capped = false;
            while ((line = br.readLine()) != null) {
                if (lines.size() >= maxLines) { capped = true; break; }
                lines.add(line);
            }
            return new String[]{String.join("\n", lines), capped ? "1" : "0", "OK"};
        } catch (Throwable t) {
            return new String[]{"", "0", "PARSE_ERROR"};
        } finally {
            try { Os.close(fd); } catch (Throwable ignored) { }
        }
    }

    /** /proc/self/status 结构化字段（只取存在且语义明确的）。 */
    private String riStatus() {
        String[] r = readLinesCapped("/proc/self/status", 256);
        if (!"OK".equals(r[2])) return "status=" + r[2];
        String tracer = "absent", seccomp = "absent", nnp = "absent", state = "absent";
        for (String l : r[0].split("\n")) {
            if (l.startsWith("TracerPid:")) tracer = l.substring(10).trim();
            else if (l.startsWith("Seccomp:")) seccomp = l.substring(8).trim();
            else if (l.startsWith("NoNewPrivs:")) nnp = l.substring(11).trim();
            else if (l.startsWith("State:")) state = l.substring(6).trim();
        }
        return "tracer=" + tracer + " seccomp=" + seccomp + " nonewprivs=" + nnp
                + " state=" + state;
    }

    /** maps 分类计数：总数 / 可执行 / 匿名可执行 / 文件映射类型 / 可疑路径（去重 ≤10）。 */
    private String riMaps() {
        String[] r = readLinesCapped("/proc/self/maps", RI_MAX_LINES);
        if (!"OK".equals(r[2])) return "maps=" + r[2];
        int total = 0, exec = 0, anonExec = 0;
        java.util.LinkedHashMap<String, Integer> fileTypes = new java.util.LinkedHashMap<>();
        java.util.LinkedHashSet<String> suspects = new java.util.LinkedHashSet<>();
        for (String l : r[0].split("\n")) {
            if (l.isEmpty()) continue;
            total++;
            String[] parts = l.split("\\s+");
            if (parts.length < 2) continue;
            String perms = parts[1];
            String path = parts.length >= 6 ? parts[5] : "";
            boolean isExec = perms.length() > 2 && perms.charAt(2) == 'x';
            if (isExec) exec++;
            if (isExec && (path.isEmpty() || path.startsWith("["))) anonExec++;
            if (!path.isEmpty() && !path.startsWith("[")) {
                String type;
                if (path.contains("/system/lib") || path.contains("/system/framework")) type = "system_lib";
                else if (path.contains("/data/app")) type = "app_lib";
                else if (path.contains("/jit-cache") || path.contains("jit")) type = "jit";
                else if (path.contains("/data/dalvik-cache")) type = "dalvik";
                else type = "other";
                fileTypes.merge(type, 1, Integer::sum);
                // D6：可疑路径只针对**可执行映射**——属性文件/数据文件即使名字含 hook 也不会执行，
                // 把它们当 hook 是误报（实测 /dev/__properties__/…vendor_socket_hook_prop）。
                String low = path.toLowerCase();
                boolean keyword = low.contains("hook") || low.contains("shim") || low.contains("inject")
                        || low.contains("xposed") || low.contains("frida") || low.contains("substrate")
                        || low.contains("sandhook") || low.contains("dobby") || low.contains("whale");
                if (isExec && keyword && !isKnownSystemExec(path)) {
                    if (suspects.size() < 10) suspects.add(path);
                }
            }
        }
        StringBuilder sb = new StringBuilder();
        sb.append("total=").append(total).append(" exec=").append(exec)
          .append(" anonExec=").append(anonExec)
          .append(" capped=").append(r[1]);
        for (var e : fileTypes.entrySet()) sb.append(' ').append(e.getKey()).append('=').append(e.getValue());
        sb.append(" suspect=").append(suspects.isEmpty() ? "none" : String.join(",", suspects));
        return sb.toString();
    }

    /** 合法系统可执行路径反例（D6）：这些目录下的库即使是厂商实现也不是 hook 框架。 */
    private static boolean isKnownSystemExec(String path) {
        String[] allow = {
                "/system/lib", "/system/framework", "/apex/", "/vendor/lib", "/vendor/framework",
                "/odm/lib", "/product/lib", "/system_ext/lib", "/data/dalvik-cache/",
                "/memfd:", "/dev/ashmem"
        };
        for (String a : allow) if (path.startsWith(a)) return true;
        return false;
    }

    /** 自身 mount namespace 可见性：只给分档，不导出 mountinfo 原文。 */
    private String riMountInfo() {
        String[] r = readLinesCapped("/proc/self/mountinfo", RI_MAX_LINES);
        if (!"OK".equals(r[2])) return "mountinfo=" + r[2];
        int n = r[0].isEmpty() ? 0 : r[0].split("\n").length;
        String bucket = n < 100 ? "lt100" : n < 400 ? "100to400" : "ge400";
        return "mountinfo=" + bucket + " lines=" + n + " capped=" + r[1];
    }

    /** 连续性身份键：只存每键 SHA-256 前缀（不落盘原文），比较跨运行是否同一环境。 */
    private static final String[] EC_KEYS = {
            "B_FINGERPRINT", "B_MODEL", "B_DEVICE", "B_BOARD", "B_MANUFACTURER",
            "B_SOC_MODEL", "B_DISPLAY", "B_SDK", "CAM_IDS", "CAM_COUNT",
            "SEN_LIST", "P_FEATURE_COUNT", "F_CPU_PARTS", "F_CPU_CORES",
            "M_SVC_COUNT", "G_ro_build_date", "B_TAGS"
    };

    private static String sha16(String s) {
        try {
            java.security.MessageDigest md = java.security.MessageDigest.getInstance("SHA-256");
            byte[] d = md.digest(s.getBytes(java.nio.charset.StandardCharsets.UTF_8));
            StringBuilder sb = new StringBuilder();
            for (int i = 0; i < 8; i++) sb.append(String.format("%02x", d[i]));
            return sb.toString();
        } catch (Throwable t) {
            return "ERR";
        }
    }

    /**
     * 环境连续性（opt-in，不计分）：记录本次身份哈希/时钟，并与上次运行比较。
     *
     * 输出：EC_STATUS / EC_RUN_COUNT / EC_IDENTITY(FIRST|SAME|CHANGED) / EC_CHANGED_KEYS /
     * EC_CLOCK_DRIFT_MS / EC_CLOCK_STATUS(OK|JUMP|UNKNOWN) / EC_LAST_AGE_MS（可选 EC_ELAPSED_RESET）。
     * 隐私：只持久化每键 SHA-256 前缀，不存属性原文；不读取其他应用数据。
     */
    private void collectContinuity() {
        try {
            java.util.Map<String, String> kvMap = parseOut();
            android.content.SharedPreferences sp =
                    getSharedPreferences("probe_continuity", MODE_PRIVATE);
            long wall = System.currentTimeMillis();
            long el = android.os.SystemClock.elapsedRealtime();
            String prevIdentity = sp.getString("identity", null);
            StringBuilder lines = new StringBuilder();
            java.util.List<String> changed = new java.util.ArrayList<>();
            for (String k : EC_KEYS) {
                String v = kvMap.containsKey(k) ? kvMap.get(k) : "ABSENT";
                String h = sha16(v == null ? "null" : v);
                lines.append(k).append('=').append(h).append('\n');
                String ph = sp.getString("h_" + k, null);
                if (prevIdentity != null && ph != null && !ph.equals(h) && changed.size() < 8) {
                    changed.add(k);
                }
                sp.edit().putString("h_" + k, h).apply();
            }
            String id = sha16(lines.toString());
            // 跨重启的 elapsed 不属于同一时基：用 boot_id 哈希确认是否同一次开机
            String bootRaw = readTrim("/proc/sys/kernel/random/boot_id");
            String boot = bootRaw.startsWith("ERR:") || bootRaw.isEmpty() ? "unknown" : sha16(bootRaw);
            String prevBoot = sp.getString("boot", null);
            String bootChanged = (prevBoot == null || prevBoot.equals("unknown") || boot.equals("unknown"))
                    ? "UNKNOWN" : (prevBoot.equals(boot) ? "NO" : "YES");
            kv("EC_BOOT_CHANGED", bootChanged);
            int run = sp.getInt("runs", 0) + 1;
            long pEl = sp.getLong("elapsed", -1L);
            long pWall = sp.getLong("wall", -1L);

            kv("EC_STATUS", "OK");
            kv("EC_RUN_COUNT", String.valueOf(run));
            String identity = prevIdentity == null ? "FIRST"
                    : (prevIdentity.equals(id) ? "SAME" : "CHANGED");
            kv("EC_IDENTITY", identity);
            kv("EC_CHANGED_KEYS", changed.isEmpty() ? "none" : String.join(",", changed));
            if ("YES".equals(bootChanged)) {
                kv("EC_CLOCK_DRIFT_MS", "NA");
                kv("EC_CLOCK_STATUS", "UNKNOWN");
                kv("EC_ELAPSED_RESET", "YES");
            } else if ("NO".equals(bootChanged) && pEl >= 0 && el >= pEl) {
                long drift = (wall - pWall) - (el - pEl);
                kv("EC_CLOCK_DRIFT_MS", String.valueOf(drift));
                kv("EC_CLOCK_STATUS", Math.abs(drift) > 60000L ? "JUMP" : "OK");
                kv("EC_LAST_AGE_MS", String.valueOf(wall - pWall));
            } else {
                kv("EC_CLOCK_DRIFT_MS", "NA");
                kv("EC_CLOCK_STATUS", "UNKNOWN");
                if (pEl >= 0 && el < pEl) kv("EC_ELAPSED_RESET", "YES");
            }
            sp.edit().putString("identity", id).putString("boot", boot)
                    .putInt("runs", run).putLong("elapsed", el).putLong("wall", wall).apply();
        } catch (Throwable t) {
            kv("EC_STATUS", "ERR:" + t.getClass().getSimpleName() + ":" + trim(t.getMessage()));
        }
    }

    private static String sha256File(java.io.File f) {
        try (java.io.FileInputStream in = new java.io.FileInputStream(f)) {
            java.security.MessageDigest md = java.security.MessageDigest.getInstance("SHA-256");
            byte[] buf = new byte[64 * 1024];
            int n;
            while ((n = in.read(buf)) > 0) md.update(buf, 0, n);
            StringBuilder sb = new StringBuilder();
            for (byte b : md.digest()) sb.append(String.format("%02x", b));
            return sb.toString();
        } catch (Throwable t) {
            return "ERR:" + t.getClass().getSimpleName();
        }
    }

    /**
     * 探针自身制品身份（opt-in，不计分）：包身份 + 安装 APK 摘要。
     *
     * 信任边界：本地可自报信息可被高权限环境伪造，不构成硬件证明；
     * 运行时 DEX/native 与制品一致性没有普通 App 可靠接口，明确不实现。
     * 预算：最多 8 个 APK 文件、总计 64MB；超出记 AI_LIMIT_EXCEEDED=YES 并停止读取。
     */
    private void collectArtifactIdentity() {
        try {
            android.content.pm.PackageManager pm = getPackageManager();
            android.content.pm.PackageInfo pi = pm.getPackageInfo(
                    getPackageName(), android.content.pm.PackageManager.GET_SIGNING_CERTIFICATES);
            kv("AI_STATUS", "OK");
            kv("AI_PKG", getPackageName());
            kv("AI_VERSION", (pi.versionName == null ? "?" : pi.versionName)
                    + "(" + pi.getLongVersionCode() + ")");
            java.util.List<String> signers = new java.util.ArrayList<>();
            if (pi.signingInfo != null && pi.signingInfo.getApkContentsSigners() != null) {
                for (android.content.pm.Signature sig : pi.signingInfo.getApkContentsSigners()) {
                    try {
                        java.security.MessageDigest md = java.security.MessageDigest.getInstance("SHA-256");
                        byte[] d = md.digest(sig.toByteArray());
                        StringBuilder sb = new StringBuilder();
                        for (byte b : d) sb.append(String.format("%02x", b));
                        signers.add(sb.toString());
                    } catch (Throwable ignored) { }
                }
            }
            kv("AI_SIGNER_SHA256", signers.isEmpty() ? "unknown" : String.join(",", signers));
            String installer = "unsupported";
            if (android.os.Build.VERSION.SDK_INT >= 30) {
                try {
                    android.content.pm.InstallSourceInfo src = pm.getInstallSourceInfo(getPackageName());
                    installer = src.getInstallingPackageName() == null ? "unknown"
                            : src.getInstallingPackageName();
                } catch (Throwable t) {
                    installer = "unknown";
                }
            }
            kv("AI_INSTALLER", installer);

            android.content.pm.ApplicationInfo ai = getApplicationInfo();
            java.util.List<java.io.File> files = new java.util.ArrayList<>();
            if (ai.sourceDir != null) files.add(new java.io.File(ai.sourceDir));
            if (ai.splitSourceDirs != null) {
                for (String sp : ai.splitSourceDirs) if (sp != null) files.add(new java.io.File(sp));
            }
            long total = 0;
            int count = 0;
            java.util.List<String> digests = new java.util.ArrayList<>();
            boolean limited = false;
            for (java.io.File f : files) {
                if (count >= 8) { limited = true; break; }
                long len = f.length();
                if (total + len > 64L * 1024 * 1024) { limited = true; break; }
                digests.add(f.getName() + "=" + sha256File(f));
                total += len;
                count++;
            }
            kv("AI_APK_FILES", String.valueOf(count));
            kv("AI_APK_TOTAL_BYTES", String.valueOf(total));
            kv("AI_BASE_SHA256", digests.isEmpty() ? "unknown" : digests.get(0));
            kv("AI_SPLITS_SHA256", digests.size() <= 1 ? "none" : String.join(",", digests.subList(1, digests.size())));
            kv("AI_LIMIT_EXCEEDED", limited ? "YES" : "NO");
            kv("AI_RUNTIME_CODE", "not_observable");
        } catch (Throwable t) {
            kv("AI_STATUS", "PARSE_ERROR");
            kv("AI_ERROR", t.getClass().getSimpleName());
        }
    }

    private String readTrim(String path) {
        String s = readFile(path);
        if (s.startsWith("ERR:")) return s;
        return s.replace("\u0000", "").trim();
    }

    private String ls(String path) {
        try {
            File d = new File(path);
            String[] a = d.list();
            if (a == null) return "ERR:null";
            return String.valueOf(a.length) + "|" + String.join(" ", a);
        } catch (Throwable t) {
            return "ERR:" + t.getClass().getSimpleName();
        }
    }

    private String count(String path) {
        try {
            String[] a = new File(path).list();
            return a == null ? "ERR:null" : String.valueOf(a.length);
        } catch (Throwable t) {
            return "ERR:" + t.getClass().getSimpleName();
        }
    }

    private String has(String path) {
        try { return new File(path).exists() ? "YES" : "no"; }
        catch (Throwable t) { return "ERR:" + t.getClass().getSimpleName(); }
    }

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        sInst = this;
        restoreLaunchFlags(b);
        consumeLaunchFlags();
        boolean auto = getIntent() != null && getIntent().getBooleanExtra("auto", false);
        if (sSuppressNextAuto) {
            sSuppressNextAuto = false;
            auto = false;
            Log.w(TAG, "SIM_RECREATE 新实例抑制自动检测（隔离旧实例副作用）");
        }
        if (auto) {
            beginProbe();
        } else {
            setContentView(Ui.idle(this, this::beginProbe));
        }
    }

    private void run() {
        // ---------------- 0. 上下文 ----------------
        kv("PROBE_UID", String.valueOf(android.os.Process.myUid()));
        kv("PROBE_VERSION", BuildInfo.PROBE_VERSION);
        kv("PROBE_PID", String.valueOf(android.os.Process.myPid()));
        safe("PROBE_SELINUX", () -> readTrim("/proc/self/attr/current"));

        // ---------------- 1. Build 身份 ----------------
        safe("B_MANUFACTURER", () -> Build.MANUFACTURER);
        safe("B_BRAND", () -> Build.BRAND);
        safe("B_MODEL", () -> Build.MODEL);
        safe("B_DEVICE", () -> Build.DEVICE);
        safe("B_PRODUCT", () -> Build.PRODUCT);
        safe("B_BOARD", () -> Build.BOARD);
        safe("B_HARDWARE", () -> Build.HARDWARE);
        safe("B_FINGERPRINT", () -> Build.FINGERPRINT);
        safe("B_ID", () -> Build.ID);
        safe("B_DISPLAY", () -> Build.DISPLAY);
        safe("B_TAGS", () -> Build.TAGS);
        safe("B_TYPE", () -> Build.TYPE);
        safe("B_HOST", () -> Build.HOST);
        safe("B_USER", () -> Build.USER);
        safe("B_RELEASE", () -> Build.VERSION.RELEASE);
        safe("B_SDK", () -> String.valueOf(Build.VERSION.SDK_INT));
        safe("B_CODENAME", () -> Build.VERSION.CODENAME);
        safe("B_SECPATCH", () -> Build.VERSION.SECURITY_PATCH);
        safe("B_INCREMENTAL", () -> Build.VERSION.INCREMENTAL);
        safe("B_ABIS", () -> String.join(",", Build.SUPPORTED_ABIS));
        safe("B_SERIAL", () -> Build.SERIAL);
        safe("B_SOC_MANUFACTURER", () -> Build.SOC_MANUFACTURER);
        safe("B_SOC_MODEL", () -> Build.SOC_MODEL);
        safe("B_FP_SELF_CONSISTENT",
                () -> Build.FINGERPRINT.contains(":" + Build.VERSION.RELEASE + "/") ? "OK" : "MISMATCH");

        // ---------------- 2. 文件 / procfs（本项最关键） ----------------
        safe("F_MOUNTS_LXC_COUNT", () -> {
            String m = readFile("/proc/self/mounts");
            int c = 0;
            for (String l : m.split("\n")) if (l.contains("lxcfs")) c++;
            return String.valueOf(c);
        });
        safe("F_MOUNTS_LXC_SAMPLE", () -> {
            String m = readFile("/proc/self/mounts");
            for (String l : m.split("\n")) if (l.contains("lxcfs")) return l;
            return "none";
        });
        safe("F_MOUNTS_TOTAL", () -> String.valueOf(readFile("/proc/self/mounts").split("\n").length));
        safe("F_PROC_VERSION", () -> readTrim("/proc/version"));
        safe("F_OSRELEASE", () -> readTrim("/proc/sys/kernel/osrelease"));
        safe("F_HOSTNAME", () -> readTrim("/proc/sys/kernel/hostname"));
        safe("F_DT_MODEL", () -> readTrim("/proc/device-tree/model"));
        safe("F_DT_COMPAT", () -> readTrim("/proc/device-tree/compatible"));
        safe("F_CMDLINE", () -> readTrim("/proc/cmdline"));
        safe("F_CGROUP_HEAD", () -> {
            String s = readTrim("/proc/self/cgroup");
            String[] l = s.split("\n");
            return l.length > 0 ? l[0] : s;
        });
        safe("F_CGROUP_SYSTEMD", () -> readFile("/proc/self/cgroup").contains("systemd") ? "YES" : "no");
        safe("F_INPUT_RK805", () -> {
            String s = readFile("/proc/bus/input/devices");
            int c = 0;
            for (String l : s.split("\n")) if (l.contains("rk805")) c++;
            return String.valueOf(c);
        });
        safe("F_INPUT_READ", () -> {
            String s = readFile("/proc/bus/input/devices");
            return s.length() > 120 ? s.substring(0, 120) : s;
        });
        safe("F_INPUT_NAMES", () -> {
            String s = readFile("/proc/bus/input/devices");
            StringBuilder sb = new StringBuilder();
            for (String l : s.split("\n")) if (l.startsWith("N: Name=")) sb.append(l.substring(8).trim()).append(" | ");
            return sb.toString();
        });
        safe("F_CPU_PARTS", () -> {
            String s = readFile("/proc/cpuinfo");
            StringBuilder sb = new StringBuilder();
            for (String l : s.split("\n"))
                if (l.startsWith("CPU part")) sb.append(l.replaceAll(".*:", "").trim()).append(',');
            return sb.length() > 0 ? sb.toString() : "none";
        });
        safe("F_CPU_CORES", () -> {
            String s = readFile("/proc/cpuinfo");
            int c = 0;
            for (String l : s.split("\n")) if (l.startsWith("processor")) c++;
            return String.valueOf(c);
        });
        safe("F_THERMAL_TYPE", () -> readTrim("/sys/class/thermal/thermal_zone0/type"));
        safe("F_THERMAL_TEMP", () -> readTrim("/sys/class/thermal/thermal_zone0/temp"));
        safe("F_DEV_COUNT", () -> count("/dev"));
        safe("F_DEV_BOARD_NODES", () -> {
            String[] a = new File("/dev").list();
            if (a == null) return "ERR:null";
            StringBuilder sb = new StringBuilder();
            for (String n : a)
                if (n.equals("mpp_service") || n.equals("rga") || n.equals("tee0")
                        || n.equals("mma8452_daemon") || n.equals("gyrosensor")
                        || n.equals("compass") || n.equals("humidity") || n.equals("pressure")
                        || n.equals("psensor") || n.equals("lightsensor") || n.equals("temperature")
                        || n.equals("step"))
                    sb.append(n).append(' ');
            return sb.length() == 0 ? "none" : sb.toString();
        });
        safe("F_DEV_LOOP_COUNT", () -> {
            String[] a = new File("/dev").list();
            if (a == null) return "ERR:null";
            int c = 0;
            for (String n : a) if (n.startsWith("loop")) c++;
            return String.valueOf(c);
        });
        safe("F_DEV_MMCBLK_COUNT", () -> {
            String[] a = new File("/dev").list();
            if (a == null) return "ERR:null";
            int c = 0;
            for (String n : a) if (n.startsWith("mmcblk")) c++;
            return String.valueOf(c);
        });
        safe("F_SU_SYSTEM_XBIN", () -> has("/system/xbin/su"));
        safe("F_SU_SYSTEM_BIN", () -> has("/system/bin/su"));
        safe("F_SU_SBIN", () -> has("/sbin/su"));
        safe("F_SU_SUPERUSER", () -> has("/system/app/Superuser.apk"));
        safe("F_PRIVAPP_COUNT", () -> count("/system/priv-app"));
        safe("F_PRIVAPP_LAUNCHER", () -> {
            String[] a = new File("/system/priv-app").list();
            if (a == null) return "ERR:null";
            StringBuilder sb = new StringBuilder();
            for (String n : a) if (n.toLowerCase().contains("launcher")) sb.append(n).append(' ');
            return sb.length() == 0 ? "none" : sb.toString();
        });
        safe("F_PERMS_NIKGAPPS", () -> {
            String[] a = new File("/system/etc/permissions").list();
            if (a == null) return "ERR:null";
            int c = 0;
            for (String n : a) if (n.toLowerCase().contains("nikgapps")) c++;
            return String.valueOf(c);
        });
        safe("F_PROC_UPTIME", () -> readTrim("/proc/uptime").split(" ")[0]);
        safe("F_BTIME", () -> {
            String s = readFile("/proc/stat");
            for (String l : s.split("\n")) if (l.startsWith("btime")) return l.split(" ")[1];
            return "none";
        });
        safe("F_MEMTOTAL_KB", () -> {
            String s = readFile("/proc/meminfo");
            for (String l : s.split("\n")) if (l.startsWith("MemTotal")) return l.replaceAll("[^0-9]", "");
            return "none";
        });

        // ---------------- 3. 时钟 ----------------
        safe("T_ELAPSED_MS", () -> String.valueOf(SystemClock.elapsedRealtime()));
        safe("T_WALL_MS", () -> String.valueOf(System.currentTimeMillis()));
        safe("T_UPTIME_MS", () -> String.valueOf(SystemClock.uptimeMillis()));
        safe("T_UPTIME_VS_PROC", () -> {
            String u = readTrim("/proc/uptime").split(" ")[0];
            double proc = Double.parseDouble(u);
            double el = SystemClock.elapsedRealtime() / 1000.0;
            return String.format("proc=%.0f elapsed=%.0f diff=%.0f", proc, el, proc - el);
        });

        // ---------------- 4. Settings ----------------
        safe("S_DEVICE_NAME", () -> Settings.Global.getString(getContentResolver(), Settings.Global.DEVICE_NAME));
        safe("S_ANDROID_ID", () -> Settings.Secure.getString(getContentResolver(), Settings.Secure.ANDROID_ID));
        safe("S_BT_ADDRESS", () -> Settings.Secure.getString(getContentResolver(), "bluetooth_address"));
        safe("S_BT_NAME", () -> Settings.Secure.getString(getContentResolver(), "bluetooth_name"));
        safe("S_WIFI_ON", () -> String.valueOf(Settings.Global.getInt(getContentResolver(), Settings.Global.WIFI_ON, -1)));
        safe("S_BOOT_COUNT", () -> String.valueOf(Settings.Global.getInt(getContentResolver(), "boot_count", -1)));
        safe("S_TIMEZONE", () -> Settings.Global.getString(getContentResolver(), "time_zone"));

        // ---------------- 5. PackageManager ----------------
        safe("P_PKG_COUNT", () -> String.valueOf(getPackageManager().getInstalledPackages(0).size()));
        safe("P_HAS_CLOUDPHONE", () -> {
            for (android.content.pm.PackageInfo pi : getPackageManager().getInstalledPackages(0))
                if (pi.packageName.contains("cloudphone")) return "YES:" + pi.packageName;
            return "no";
        });
        safe("P_HAS_VENDING", () -> String.valueOf(getPackageManager().getInstalledPackages(0).stream()
                .anyMatch(p -> p.packageName.equals("com.android.vending"))));
        StringBuilder feat = new StringBuilder();
        for (String f : new String[]{
                "android.hardware.touchscreen", "android.hardware.touchscreen.multitouch",
                "android.hardware.telephony", "android.hardware.sensor.accelerometer",
                "android.hardware.sensor.gyroscope", "android.hardware.sensor.compass",
                "android.hardware.location.gps", "android.hardware.camera",
                "android.hardware.camera.autofocus", "android.hardware.camera.flash",
                "android.hardware.nfc", "android.hardware.fingerprint",
                "android.hardware.vibrator", "android.hardware.bluetooth",
                "android.hardware.wifi", "android.hardware.faketouch",
                "rockchip.software.display"}) {
            feat.append(f.replace("android.hardware.", "")).append('=')
                .append(getPackageManager().hasSystemFeature(f)).append(' ');
        }
        kv("P_FEATURES", feat.toString());
        safe("P_FEATURE_COUNT", () -> {
            android.content.pm.FeatureInfo[] fi = getPackageManager().getSystemAvailableFeatures();
            return String.valueOf(fi == null ? -1 : fi.length);
        });

        // ---------------- 6. 传感器 ----------------
        safe("SEN_COUNT", () -> {
            SensorManager sm = sys(Context.SENSOR_SERVICE);
            if (sm == null) return "ERR:NO_SENSOR_SERVICE";
            return String.valueOf(sm.getSensorList(Sensor.TYPE_ALL).size());
        });
        safe("SEN_LIST", () -> {
            SensorManager sm = sys(Context.SENSOR_SERVICE);
            if (sm == null) return "ERR:NO_SENSOR_SERVICE";
            StringBuilder sb = new StringBuilder();
            int n = 0;
            for (Sensor s : sm.getSensorList(Sensor.TYPE_ALL)) {
                if (n++ >= 8) break;
                sb.append(s.getType()).append('/').append(s.getName()).append('@').append(s.getVendor()).append(" | ");
            }
            return sb.toString();
        });
        safe("SEN_AOSP_STUB", () -> {
            SensorManager sm = sys(Context.SENSOR_SERVICE);
            if (sm == null) return "ERR:NO_SENSOR_SERVICE";
            for (Sensor s : sm.getSensorList(Sensor.TYPE_ALL))
                if (s.getVendor() != null && s.getVendor().contains("Open Source Project")) return "YES";
            return "no";
        });

        // ---------------- 7. 相机 ----------------
        safe("CAM_COUNT", () -> {
            CameraManager cm = sys(Context.CAMERA_SERVICE);
            if (cm == null) return "ERR:NO_CAMERA_SERVICE";
            return String.valueOf(cm.getCameraIdList().length);
        });
        safe("CAM_IDS", () -> {
            CameraManager cm = sys(Context.CAMERA_SERVICE);
            if (cm == null) return "ERR:NO_CAMERA_SERVICE";
            StringBuilder sb = new StringBuilder();
            for (String id : cm.getCameraIdList()) {
                CameraCharacteristics c = cm.getCameraCharacteristics(id);
                Integer face = c.get(CameraCharacteristics.LENS_FACING);
                Boolean flash = c.get(CameraCharacteristics.FLASH_INFO_AVAILABLE);
                android.util.Size sz = c.get(CameraCharacteristics.SENSOR_INFO_PIXEL_ARRAY_SIZE);
                float[] fl = c.get(CameraCharacteristics.LENS_INFO_AVAILABLE_FOCAL_LENGTHS);
                sb.append(id).append(":face=").append(face).append(",flash=").append(flash)
                        .append(",px=").append(sz).append(",fl=").append(fl == null ? "null" : fl[0]).append(' ');
            }
            return sb.toString();
        });

        // ---------------- 8. 显示 ----------------
        safe("D_NAME", () -> {
            DisplayManager dm = (DisplayManager) getSystemService(Context.DISPLAY_SERVICE);
            Display d = dm.getDisplay(Display.DEFAULT_DISPLAY);
            return d == null ? "null" : d.getName();
        });
        safe("D_MODE", () -> {
            DisplayManager dm = (DisplayManager) getSystemService(Context.DISPLAY_SERVICE);
            Display d = dm == null ? null : dm.getDisplay(Display.DEFAULT_DISPLAY);
            if (d == null) return "ERR:NO_DISPLAY";
            Display.Mode m = d.getMode();
            return m.getPhysicalWidth() + "x" + m.getPhysicalHeight() + "@" + m.getRefreshRate();
        });
        safe("D_MODES", () -> {
            DisplayManager dm = (DisplayManager) getSystemService(Context.DISPLAY_SERVICE);
            Display d = dm == null ? null : dm.getDisplay(Display.DEFAULT_DISPLAY);
            if (d == null) return "ERR:NO_DISPLAY";
            StringBuilder sb = new StringBuilder();
            for (Display.Mode m : d.getSupportedModes())
                sb.append(m.getPhysicalWidth()).append('x').append(m.getPhysicalHeight())
                        .append('@').append(m.getRefreshRate()).append(' ');
            return sb.toString();
        });
        safe("D_SIZE", () -> {
            DisplayManager dm = (DisplayManager) getSystemService(Context.DISPLAY_SERVICE);
            Display d = dm == null ? null : dm.getDisplay(Display.DEFAULT_DISPLAY);
            if (d == null) return "ERR:NO_DISPLAY";
            android.util.DisplayMetrics m = new android.util.DisplayMetrics();
            d.getRealMetrics(m);
            return m.widthPixels + "x" + m.heightPixels + " dpi=" + m.densityDpi;
        });
        safe("D_HDR", () -> {
            DisplayManager dm = (DisplayManager) getSystemService(Context.DISPLAY_SERVICE);
            Display d = dm == null ? null : dm.getDisplay(Display.DEFAULT_DISPLAY);
            if (d == null || d.getHdrCapabilities() == null) return "ERR:NO_DISPLAY";
            int[] t = d.getHdrCapabilities().getSupportedHdrTypes();
            return String.valueOf(t.length);
        });
        safe("D_IDENTIFICATION", () -> {
            DisplayManager dm = (DisplayManager) getSystemService(Context.DISPLAY_SERVICE);
            Display d = dm.getDisplay(Display.DEFAULT_DISPLAY);
            return d.getDeviceProductInfo() == null ? "null" : String.valueOf(d.getDeviceProductInfo());
        });

        // ---------------- 9. 网络 ----------------
        safe("N_WIFI_ENABLED", () -> {
            WifiManager wm = (WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE);
            if (wm == null) return "ERR:NO_WIFI_SERVICE";
            return String.valueOf(wm.isWifiEnabled());
        });
        safe("N_CONN_TRANSPORTS", () -> {
            ConnectivityManager cm = sys(Context.CONNECTIVITY_SERVICE);
            if (cm == null) return "ERR:NO_CONNECTIVITY_SERVICE";
            Network n = cm.getActiveNetwork();
            if (n == null) return "no-active-network";
            NetworkCapabilities c = cm.getNetworkCapabilities(n);
            if (c == null) return "no-caps";
            StringBuilder sb = new StringBuilder();
            if (c.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) sb.append("WIFI,");
            if (c.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR)) sb.append("CELLULAR,");
            if (c.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET)) sb.append("ETHERNET,");
            if (c.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) sb.append("VPN,");
            return sb.length() == 0 ? "none" : sb.toString();
        });
        safe("N_LINK_ADDR", () -> {
            ConnectivityManager cm = sys(Context.CONNECTIVITY_SERVICE);
            if (cm == null) return "ERR:NO_CONNECTIVITY_SERVICE";
            Network n = cm.getActiveNetwork();
            if (n == null) return "no-network";
            android.net.LinkProperties lp = cm.getLinkProperties(n);
            if (lp == null) return "no-linkprops";
            StringBuilder sb = new StringBuilder();
            for (android.net.LinkAddress la : lp.getLinkAddresses()) sb.append(la).append(' ');
            sb.append("iface=").append(lp.getInterfaceName());
            return sb.toString();
        });
        // 防御 getNetworkInterfaces() 返回 null（#51）；实现与回归测试见 NetIfaces
        safe("N_IFACES", NetIfaces::collect);

        // ---------------- 10. 蓝牙 ----------------
        safe("BT_ADDRESS_API", () -> {
            BluetoothAdapter a = BluetoothAdapter.getDefaultAdapter();
            return a == null ? "null-adapter" : a.getAddress();
        });
        safe("BT_NAME_API", () -> {
            BluetoothAdapter a = BluetoothAdapter.getDefaultAdapter();
            return a == null ? "null-adapter" : a.getName();
        });

        // ---------------- 11. 定位 ----------------
        safe("L_PROVIDERS", () -> {
            LocationManager lm = sys(Context.LOCATION_SERVICE);
            if (lm == null) return "ERR:NO_LOCATION_SERVICE";
            return String.join(",", lm.getProviders(true));
        });
        safe("L_GPS_LAST", () -> {
            LocationManager lm = sys(Context.LOCATION_SERVICE);
            if (lm == null) return "ERR:NO_LOCATION_SERVICE";
            Location l = lm.getLastKnownLocation(LocationManager.GPS_PROVIDER);
            if (l == null) return "null";
            return String.format("%.6f,%.6f hAcc=%.1f alt=%.1f t=%d", l.getLatitude(), l.getLongitude(),
                    l.getAccuracy(), l.getAltitude(), l.getTime());
        });
        safe("L_NET_LAST", () -> {
            LocationManager lm = sys(Context.LOCATION_SERVICE);
            if (lm == null) return "ERR:NO_LOCATION_SERVICE";
            Location l = lm.getLastKnownLocation(LocationManager.NETWORK_PROVIDER);
            if (l == null) return "null";
            return String.format("%.6f,%.6f hAcc=%.1f", l.getLatitude(), l.getLongitude(), l.getAccuracy());
        });

        // ---------------- 12. 电话 ----------------
        safe("PH_PHONE_TYPE", () -> {
            TelephonyManager tm = sys(Context.TELEPHONY_SERVICE);
            return tm == null ? "ERR:NO_TELEPHONY_SERVICE" : String.valueOf(tm.getPhoneType());
        });
        safe("PH_SIM_STATE", () -> {
            TelephonyManager tm = sys(Context.TELEPHONY_SERVICE);
            return tm == null ? "ERR:NO_TELEPHONY_SERVICE" : String.valueOf(tm.getSimState());
        });
        safe("PH_OPERATOR", () -> {
            TelephonyManager tm = sys(Context.TELEPHONY_SERVICE);
            return tm == null ? "ERR:NO_TELEPHONY_SERVICE" : tm.getNetworkOperatorName();
        });
        safe("PH_NETWORK_TYPE", () -> {
            TelephonyManager tm = sys(Context.TELEPHONY_SERVICE);
            return tm == null ? "ERR:NO_TELEPHONY_SERVICE" : String.valueOf(tm.getNetworkType());
        });
        safe("PH_IMEI", () -> {
            TelephonyManager tm = sys(Context.TELEPHONY_SERVICE);
            return tm == null ? "ERR:NO_TELEPHONY_SERVICE" : tm.getImei();
        });
        safe("PH_SUBSCRIBER_ID", () -> {
            TelephonyManager tm = sys(Context.TELEPHONY_SERVICE);
            return tm == null ? "ERR:NO_TELEPHONY_SERVICE" : tm.getSubscriberId();
        });
        safe("PH_LINE_NUMBER", () -> {
            TelephonyManager tm = sys(Context.TELEPHONY_SERVICE);
            return tm == null ? "ERR:NO_TELEPHONY_SERVICE" : tm.getLine1Number();
        });

        // ---------------- 13. GPU ----------------
        safe("G_RENDERER", () -> {
            EGLDisplay dpy = EGL14.eglGetDisplay(EGL14.EGL_DEFAULT_DISPLAY);
            int[] ver = new int[2];
            if (!EGL14.eglInitialize(dpy, ver, 0, ver, 1)) return "eglInitFail";
            int[] cfgAttr = {
                    EGL14.EGL_RENDERABLE_TYPE, EGL14.EGL_OPENGL_ES2_BIT,
                    EGL14.EGL_SURFACE_TYPE, EGL14.EGL_PBUFFER_BIT,
                    EGL14.EGL_RED_SIZE, 8, EGL14.EGL_NONE};
            EGLConfig[] cfgs = new EGLConfig[1];
            int[] n = new int[1];
            if (!EGL14.eglChooseConfig(dpy, cfgAttr, 0, cfgs, 0, 1, n, 0) || n[0] == 0) return "noConfig";
            int[] ctxAttr = {EGL14.EGL_CONTEXT_CLIENT_VERSION, 2, EGL14.EGL_NONE};
            EGLContext ctx = EGL14.eglCreateContext(dpy, cfgs[0], EGL14.EGL_NO_CONTEXT, ctxAttr, 0);
            int[] pb = {EGL14.EGL_WIDTH, 1, EGL14.EGL_HEIGHT, 1, EGL14.EGL_NONE};
            EGLSurface surf = EGL14.eglCreatePbufferSurface(dpy, cfgs[0], pb, 0);
            if (!EGL14.eglMakeCurrent(dpy, surf, surf, ctx)) return "makeCurrentFail";
            String r = GLES20.glGetString(GLES20.GL_RENDERER) + " | vendor="
                    + GLES20.glGetString(GLES20.GL_VENDOR) + " | ver="
                    + GLES20.glGetString(GLES20.GL_VERSION);
            EGL14.eglMakeCurrent(dpy, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_CONTEXT);
            EGL14.eglTerminate(dpy);
            return r;
        });

        // ---------------- 14. DRM ----------------
        safe("R_WIDEVINE", () -> String.valueOf(MediaDrm.isCryptoSchemeSupported(
                UUID.fromString("edef8ba9-79d6-4ace-a3c8-27dcd51d21ed"))));
        safe("R_CLEARKEY", () -> String.valueOf(MediaDrm.isCryptoSchemeSupported(
                UUID.fromString("e2719d58-a985-b3c9-781a-b030af78d30e"))));
        safe("R_WV_LEVEL", () -> {
            MediaDrm md = null;
            try {
                md = new MediaDrm(UUID.fromString("edef8ba9-79d6-4ace-a3c8-27dcd51d21ed"));
                String vendor = "?", ver = "?", level = "?";
                try { vendor = md.getPropertyString("vendor"); } catch (Throwable t) { vendor = "ERR"; }
                try { ver = md.getPropertyString("version"); } catch (Throwable t) { ver = "ERR"; }
                try { level = md.getPropertyString("securityLevel"); }
                catch (Throwable t) { level = "ERR:" + t.getClass().getSimpleName(); }
                byte[] sid = md.openSession();
                md.closeSession(sid);
                return "vendor=" + vendor + " ver=" + ver + " level=" + level + " session=OK";
            } catch (Throwable t) {
                return "ERR:" + t.getClass().getSimpleName() + ":" + trim(t.getMessage());
            } finally {
                if (md != null) { try { md.release(); } catch (Throwable ignored) {} }
            }
        });

        // ---------------- 15. 执行能力 ----------------
        safe("X_EXEC_GETPROP", () -> exec(new String[]{"/system/bin/getprop", "ro.build.version.release"}));
        safe("X_EXEC_SU", () -> exec(new String[]{"/system/xbin/su", "-c", "id"}));
        safe("X_EXEC_WHICH_SU", () -> exec(new String[]{"/system/bin/sh", "-c", "which su || echo NONE"}));

        // ---------------- 15a. 原生 syscall 层（绕过 Java / libc） ----------------
        safe("N_AVAILABLE", () -> String.valueOf(RawProbe.available()));
        safe("N_PROC_VERSION", () -> oneLine(RawProbe.read("/proc/version")));
        safe("N_DT_MODEL", () -> trimNul(RawProbe.read("/proc/device-tree/model")));
        safe("N_DT_COMPAT", () -> trimNul(RawProbe.read("/proc/device-tree/compatible")));
        safe("N_UNAME", () -> RawProbe.uname());
        // Java 系统属性：与 /proc、uname 互为独立来源，用于内核版本交叉验证（#76）
        safe("SYS_OS_VERSION", () -> System.getProperty("os.version"));
        safe("N_MOUNTS_LXC", () -> countOcc(RawProbe.read("/proc/self/mounts"), "lxcfs"));
        safe("N_CGROUP_SYSTEMD", () -> countOcc(RawProbe.read("/proc/self/cgroup"), "systemd"));
        safe("N_CPU_PARTS", () -> cpuParts(RawProbe.read("/proc/cpuinfo")));
        safe("N_THERMAL", () -> oneLine(RawProbe.read("/sys/class/thermal/thermal_zone0/type")));
        safe("N_INPUT_RK805", () -> countOcc(RawProbe.read("/proc/bus/input/devices"), "rk805"));
        safe("N_DEV_LIST", () -> RawProbe.list("/dev"));
        safe("N_STAT_SU", () -> RawProbe.stat("/system/xbin/su"));
        safe("N_STAT_SYSTEM", () -> RawProbe.stat("/system/build.prop"));

        // 三路对拍：Java File / exec cat / 原生 svc
        safe("X_TRI_VERSION", () -> {
            String j = oneLine(readFile("/proc/version"));
            String e = oneLine(exec(new String[]{"/system/bin/cat", "/proc/version"}));
            String n = oneLine(RawProbe.read("/proc/version"));
            return "java=" + head(j, 30) + " || exec=" + head(e, 30) + " || native=" + head(n, 30);
        });
        safe("X_TRI_MOUNTS", () -> {
            String j = countOcc(readFile("/proc/self/mounts"), "lxcfs");
            String e = countOcc(exec(new String[]{"/system/bin/grep", "-c", "lxcfs", "/proc/self/mounts"}), "lxcfs");
            String n = countOcc(RawProbe.read("/proc/self/mounts"), "lxcfs");
            return "java=" + j + " || native=" + n;
        });

        // ---------------- 15b. 通过 getprop 读系统属性（App 可用） ----------------
        safe("X_GETPROP_OK", () -> {
            String all = propDump();
            if (all == null || all.isEmpty()) return "EMPTY";
            String[] keys = {
                "ro.product.ota.host", "ro.odm.build.id", "ro.product.first_api_level",
                "gsm.version.ril-impl", "dalvik.vm.isa.arm.variant", "persist.gpu.renderer",
                "persist.sys.fake_sensor", "ro.board.platform", "ro.hardware",
                "persist.radio.vsim.dbg.imei", "persist.radio.vsim.dbg.imsi",
                "persist.radio.vsim.dbg.iccid", "persist.radio.vsim.msisdn",
                "persist.sys.display.width", "persist.sys.display.height",
                "persist.sys.display.dpi", "persist.vendor.resolution.main",
                "ro.build.version.security_patch", "ro.build.date",
                // 身份多来源（#76）：getprop 与 Build.* 是不同读取路径，可交叉验证
                "ro.product.model", "ro.product.brand", "ro.product.device", "ro.product.name",
                "ro.soc.model", "ro.soc.manufacturer"
            };
            for (String k : keys) kv("G_" + k.replace('.', '_'), prop(all, k));
            int vsim = 0;
            for (String l : all.split("\n")) if (l.contains("persist.radio.vsim")) vsim++;
            kv("G_VSIM_PROP_COUNT", String.valueOf(vsim));
            return String.valueOf(all.split("\n").length);
        });

        // ---------------- 15z. 相机连拍取帧 ----------------
        // CAM_FRAMES 供核心环境判据 CAM01 使用（假相机识别），默认采集。
        safe("CAM_FRAMES", MainActivity::cameraFrames);

        // ---------------- 15z-OPT. 可选专项诊断（#88 产品裁定：默认关闭） ----------------
        // Camera burst / Audio / Codec / Graphics 属于 optional diagnostic，不属于核心风控围栏主线；
        // 仅在显式 --ez capabilities true 时执行，避免默认启动泛硬件探测。
        final boolean optIn = getIntent() != null && getIntent().getBooleanExtra("capabilities", false);
        if (optIn) {
            kv("PROBE_OPT_IN", "1");   // 可选专项诊断标记：报告据此决定是否渲染专项分节
            // 多帧连拍（#88 camera sustained）：独立键，不改变 CAM_FRAMES 语义与 CAM01 判据
            safe("CAM_BURST", MainActivity::cameraBurst);
            // 能力验证采集（#88）：codec / audio 的声明与可调用性（无需运行时权限）
            safe("CODEC_AVC_DEC", () -> codecCapability("video/avc"));
            safe("CODEC_HEVC_DEC", () -> codecCapability("video/hevc"));
            safe("CODEC_AV1_DEC", () -> codecCapability("video/av01"));
            safe("CODEC_AVC_ENC", () -> codecCapability("video/avc", true));
            safe("CODEC_HEVC_ENC", () -> codecCapability("video/hevc", true));
            safe("AUDIO_OUT_CAPS", MainActivity::audioOutCaps);
            // 音频真实回放（#88）：写入静音样本并检查播放头是否推进 —— 无权限、无声音
            safe("AUDIO_PLAY", MainActivity::audioPlay);
            // GPU 真实渲染（#88 graphics）：EGL 初始化 → 创建上下文 → pbuffer → glClear → 读像素
            safe("GPU_EGL", MainActivity::gpuEgl);
        }

        // ---------------- 15z-RI. opt-in 运行时完整性诊断（#162 Phase 1B） ----------------
        // 默认关闭：--ez runtime_integrity true。只做自身进程观察，不进评分/首页/摘要；
        // 与 #88 的 capabilities 开关独立，避免把运行时完整性混入泛硬件专项诊断。
        final boolean runtimeIntegrity =
                getIntent() != null && getIntent().getBooleanExtra("runtime_integrity", false);
        if (runtimeIntegrity) {
            kv("PROBE_RI_OPT_IN", "1");
            // 结构化状态：TracerPid / Seccomp / NoNewPrivs / State；失败给 reason code
            safe("RI_STATUS", this::riStatus);
            // maps：单次读取、独立 4000 行上限；只导出计数与分类，不导出原文
            safe("RI_MAPS", this::riMaps);
            // 自身 mount namespace 可见性（分档，不导出原文）
            safe("RI_MOUNTINFO", this::riMountInfo);
        }

        // ---------------- 16. 机制自省（本轮新增） ----------------
        safe("M_STATUS_SECCOMP", () -> {
            String str = readFile("/proc/self/status");
            if (str.startsWith("ERR:")) return str;
            for (String l : str.split("\n")) if (l.startsWith("Seccomp")) return l.trim();
            return "absent";
        });
        safe("M_SELF_CMDLINE", () -> oneLine(readFile("/proc/self/cmdline")));
        safe("M_MAPS_LINES", () -> {
            String str = readFile("/proc/self/maps");
            return str.startsWith("ERR:") ? str : String.valueOf(str.split("\n").length);
        });
        safe("M_MAPS_SUSPECT", () -> {
            String str = readFile("/proc/self/maps");
            if (str.startsWith("ERR:")) return str;
            StringBuilder sb = new StringBuilder();
            for (String l : str.split("\n")) {
                String low = l.toLowerCase();
                if (low.contains("hook") || low.contains("shim") || low.contains("inject")
                        || low.contains("xposed") || low.contains("frida") || low.contains("substrate")
                        || low.contains("sandhook") || low.contains("dobby") || low.contains("whale")) {
                    int i = l.lastIndexOf(' ');
                    sb.append(l.substring(i + 1)).append(' ');
                }
            }
            return sb.length() == 0 ? "none" : sb.toString();
        });
        safe("M_WLAN_MAC_SYSFS", () -> readTrim("/sys/class/net/wlan0/address"));
        safe("M_BAT_CYCLE", () -> readTrim("/sys/class/power_supply/battery/cycle_count"));
        safe("M_BAT_HEALTH", () -> readTrim("/sys/class/power_supply/battery/health"));
        safe("M_BAT_CAPACITY", () -> readTrim("/sys/class/power_supply/battery/capacity"));
        safe("M_VENDOR_PROP", () -> {
            String str = readFile("/vendor/build.prop");
            return str.startsWith("ERR:") ? str : head(oneLine(str), 90);
        });
        safe("M_SVC_COUNT", () -> {
            Object arr = Class.forName("android.os.ServiceManager").getMethod("listServices").invoke(null);
            return String.valueOf(java.lang.reflect.Array.getLength(arr));
        });
        safe("M_SVC_ALL", () -> {
            Object arr = Class.forName("android.os.ServiceManager").getMethod("listServices").invoke(null);
            int n = java.lang.reflect.Array.getLength(arr);
            StringBuilder sb = new StringBuilder();
            for (int i = 0; i < n; i++) {
                sb.append(String.valueOf(java.lang.reflect.Array.get(arr, i)));
                if (i < n - 1) sb.append(',');
            }
            return sb.toString();
        });
        safe("M_SVC_SUSPECT", () -> {
            Object arr = Class.forName("android.os.ServiceManager").getMethod("listServices").invoke(null);
            int n = java.lang.reflect.Array.getLength(arr);
            StringBuilder sb = new StringBuilder();
            for (int i = 0; i < n; i++) {
                String nm = String.valueOf(java.lang.reflect.Array.get(arr, i)).toLowerCase();
                if (nm.contains("vsim") || nm.contains("gfx") || nm.contains("mp_")
                        || nm.contains("vcluster") || nm.contains("cloud")) sb.append(nm).append(' ');
            }
            return sb.length() == 0 ? "none" : sb.toString();
        });

        // ---------------- 16b. 行为层：传感器噪声 ----------------
        safe("M_SENSOR_NOISE", MainActivity::sensorNoise);

        // ---------------- 16b-AI. opt-in 探针制品身份（#162 Phase 2 候选 B） ----------------
        // 默认关闭：--ez artifact_identity true。只读取自身包身份与安装制品摘要；
        // 运行时内存/DEX 一致性没有普通 App 可靠接口，明确不实现（AI_RUNTIME_CODE=not_observable）。
        if (getIntent() != null && getIntent().getBooleanExtra("artifact_identity", false)) {
            kv("PROBE_AI_OPT_IN", "1");
            collectArtifactIdentity();
        }

        // ---------------- 16b-EC. opt-in 环境连续性（#246 检测能力升级） ----------------
        // 默认关闭：--ez environment_continuity true。跨运行记录环境身份（仅哈希）与时钟关系，
        // 用于识别"同一设备在两次检测之间被重建/迁移/快照回滚"等红队环境切换。
        if (getIntent() != null && getIntent().getBooleanExtra("environment_continuity", false)) {
            kv("PROBE_EC_OPT_IN", "1");
            collectContinuity();
        }

        kv("_PHASE", "region");
        // ---------------- 16c. 区域一致性 ----------------
        safe("RG_SIM_COUNTRY", () -> {
            TelephonyManager tm = sys(Context.TELEPHONY_SERVICE);
            return tm == null ? "ERR:NO_TELEPHONY_SERVICE" : tm.getSimCountryIso();
        });
        safe("RG_NET_COUNTRY", () -> {
            TelephonyManager tm = sys(Context.TELEPHONY_SERVICE);
            return tm == null ? "ERR:NO_TELEPHONY_SERVICE" : tm.getNetworkCountryIso();
        });
        safe("RG_LOCALE", () -> java.util.Locale.getDefault().toString());
        safe("RG_LOCALE_COUNTRY", () -> java.util.Locale.getDefault().getCountry());
        safe("RG_TZ", () -> java.util.TimeZone.getDefault().getID());
        safe("RG_TZ_OFFSET_H", () -> String.valueOf(java.util.TimeZone.getDefault().getRawOffset() / 3600000));

        kv("_PHASE", "attestation");
        // ---------------- 16d. 设备证明 ----------------
        // dev 构建编入 Gate SDK 时，顺带验证 SDK 的真实采集路径；release 下该键不出现
        try {
            String gate = GateBridge.summary(current());
            if (gate != null) kv("GATE_RESULT", gate);
        } catch (Throwable t) {
            kv("GATE_RESULT", "ERR:" + t.getClass().getSimpleName() + ":" + trim(t.getMessage()));
        }
        safe("ATT_RESULT", () -> attestationTimed(2000));

        kv("_PHASE", "sysintegrity");
        // ---------------- 16e. 系统完整性 ----------------
        safe("SI_TAGS", () -> Build.TAGS);
        safe("SI_DEBUGGABLE", () -> String.valueOf((current().getApplicationInfo().flags
                & android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE) != 0));
        safe("SI_FRIDA_27042", () -> portOpen(27042));
        safe("SI_FRIDA_27043", () -> portOpen(27043));
        safe("SI_HOOK_PKGS", () -> {
            StringBuilder sb = new StringBuilder();
            for (android.content.pm.PackageInfo pi : current().getPackageManager().getInstalledPackages(0)) {
                String n = pi.packageName.toLowerCase();
                if (n.contains("xposed") || n.contains("frida") || n.contains("substrate")
                        || n.contains("magisk") || n.contains("lsposed") || n.contains("virtualxposed")) {
                    sb.append(pi.packageName).append(' ');
                }
            }
            return sb.length() == 0 ? "none" : sb.toString();
        });
        safe("SI_EMU_PROPS", () -> {
            String p = propDump();
            if (p.contains("[ro.kernel.qemu]: [1]")) return "YES:kernel.qemu";
            if (p.contains("[ro.hardware]: [goldfish]") || p.contains("[ro.hardware]: [ranchu]")) return "YES:hardware";
            if (p.matches("(?s).*\\[ro\\.build\\.characteristics\\]: \\[[^\\]]*emulator.*")) return "YES:characteristics";
            if (p.contains("[init.svc.qemud]: [running]")) return "YES:qemud";
            if (p.contains("[ro.boot.qemu]: [1]")) return "YES:boot.qemu";
            return "no";
        });

        // ---------------- 16f. 设备指纹（仅采集，不评分） ----------------
        safe("FP_UA", () -> android.webkit.WebSettings.getDefaultUserAgent(current()));
        safe("FP_WEBVIEW", () -> {
            android.content.pm.PackageInfo pi = android.webkit.WebView.getCurrentWebViewPackage();
            return pi == null ? "null" : pi.packageName + "@" + pi.versionName;
        });
        safe("FP_CODECS", () -> {
            android.media.MediaCodecInfo[] infos =
                    new android.media.MediaCodecList(android.media.MediaCodecList.ALL_CODECS).getCodecInfos();
            StringBuilder sb = new StringBuilder();
            for (android.media.MediaCodecInfo ci : infos) sb.append(ci.getName()).append(',');
            return infos.length + ":" + Integer.toHexString(sb.toString().hashCode());
        });
        safe("FP_AUDIO", () -> {
            android.media.AudioManager am = (android.media.AudioManager)
                    current().getSystemService(Context.AUDIO_SERVICE);
            android.media.AudioDeviceInfo[] ds = am.getDevices(android.media.AudioManager.GET_DEVICES_OUTPUTS);
            StringBuilder sb = new StringBuilder();
            for (android.media.AudioDeviceInfo d : ds) sb.append(d.getType()).append(',');
            return ds.length + ":" + sb;
        });
        safe("FP_BATTERY", () -> {
            android.content.Intent i = current().registerReceiver(null,
                    new android.content.IntentFilter(android.content.Intent.ACTION_BATTERY_CHANGED));
            if (i == null) return "null";
            return "tech=" + i.getStringExtra(android.os.BatteryManager.EXTRA_TECHNOLOGY)
                    + " volt=" + i.getIntExtra(android.os.BatteryManager.EXTRA_VOLTAGE, -1)
                    + " temp=" + i.getIntExtra(android.os.BatteryManager.EXTRA_TEMPERATURE, -1)
                    + " health=" + i.getIntExtra(android.os.BatteryManager.EXTRA_HEALTH, -1);
        });
        safe("FP_SYSLIB", () -> listHash("/system/lib64"));
        safe("FP_FRAMEWORK", () -> listHash("/system/framework"));
        safe("FP_PKGS", () -> {
            StringBuilder sb = new StringBuilder();
            for (android.content.pm.PackageInfo pi : current().getPackageManager().getInstalledPackages(0))
                sb.append(pi.packageName).append(',');
            return sb.length() + ":" + Integer.toHexString(sb.toString().hashCode());
        });
        safe("FP_GPU", MainActivity::gpuFingerprint);
        safe("FP_SENSOR_HASH", () -> {
            android.hardware.SensorManager sm = (android.hardware.SensorManager)
                    current().getSystemService(Context.SENSOR_SERVICE);
            java.util.List<android.hardware.Sensor> all = sm.getSensorList(android.hardware.Sensor.TYPE_ALL);
            StringBuilder sb = new StringBuilder();
            for (android.hardware.Sensor x : all) {
                sb.append(x.getType()).append('|').append(x.getName()).append('|')
                  .append(x.getVendor()).append('|').append(x.getVersion()).append('|')
                  .append(x.getMaximumRange()).append(';');
            }
            return all.size() + ":" + md5(sb.toString().getBytes());
        });
        safe("FP_OAID", () -> {
            for (String l : propDump().split("\n")) if (l.toLowerCase().contains("oaid")) return l.trim();
            return "absent";
        });

        // ---------------- 17. 震动 ----------------
        safe("V_HAS_VIBRATOR", () -> {
            android.os.Vibrator v = (android.os.Vibrator) getSystemService(Context.VIBRATOR_SERVICE);
            return String.valueOf(v != null && v.hasVibrator());
        });
        safe("V_AMPLITUDE", () -> {
            android.os.Vibrator v = (android.os.Vibrator) getSystemService(Context.VIBRATOR_SERVICE);
            return v == null ? "null" : String.valueOf(v.hasAmplitudeControl());
        });
    }

    private static String oneLine(String s) {
        return s == null ? "null" : s.replace('\n', ' ').trim();
    }

    private static String head(String s, int n) {
        if (s == null) return "null";
        return s.length() > n ? s.substring(0, n) : s;
    }

    private static String trimNul(String s) {
        return s == null ? "null" : s.replace("\u0000", "").trim();
    }

    private static String countOcc(String hay, String needle) {
        if (hay == null) return "0";
        int c = 0, i = 0;
        while ((i = hay.indexOf(needle, i)) >= 0) { c++; i += needle.length(); }
        return String.valueOf(c);
    }

    private static String cpuParts(String cpuinfo) {
        if (cpuinfo == null) return "null";
        int a76 = 0, a55 = 0;
        for (String l : cpuinfo.split("\n")) {
            if (!l.startsWith("CPU part")) continue;
            if (l.contains("0xd0b")) a76++;
            else if (l.contains("0xd05")) a55++;
        }
        return "d0b=" + a76 + " d05=" + a55;
    }

    private String prop(String all, String key) {
        String tag = "[" + key + "]: [";
        for (String l : all.split("\n")) {
            if (l.startsWith(tag)) {
                int e = l.lastIndexOf("]");
                return e > tag.length() ? l.substring(tag.length(), e) : "";
            }
        }
        return "ABSENT";
    }

    private static synchronized String propDump() {
        if (propCache == null) propCache = execLong(new String[]{"/system/bin/getprop"});
        return propCache;
    }

    private static String execLong(String[] cmd) {
        try {
            Process p = Runtime.getRuntime().exec(cmd);
            BufferedReader r = new BufferedReader(new InputStreamReader(p.getInputStream()));
            StringBuilder sb = new StringBuilder();
            String l;
            while ((l = r.readLine()) != null) sb.append(l).append('\n');
            p.waitFor();
            return sb.toString();
        } catch (Throwable t) {
            return "";
        }
    }

    private String exec(String[] cmd) {
        try {
            Process p = Runtime.getRuntime().exec(cmd);
            BufferedReader r = new BufferedReader(new InputStreamReader(p.getInputStream()));
            StringBuilder sb = new StringBuilder();
            String l;
            while ((l = r.readLine()) != null && sb.length() < 300) sb.append(l.trim()).append(' ');
            p.waitFor();
            return sb.length() == 0 ? "(empty)" : sb.toString();
        } catch (Throwable t) {
            return "ERR:" + t.getClass().getSimpleName() + ":" + trim(t.getMessage());
        }
    }

    private static String md5(byte[] data) {
        try {
            byte[] d = java.security.MessageDigest.getInstance("MD5").digest(data);
            StringBuilder sb = new StringBuilder();
            for (byte x : d) sb.append(String.format("%02x", x));
            return sb.substring(0, 12);
        } catch (Throwable t) {
            return "ERR";
        }
    }

    /** 离屏渲染一个固定着色器，读回像素做哈希——不同 GPU 的浮点舍入会产生不同结果 */
    private static String gpuFingerprint() {
        EGLDisplay dpy = EGL14.eglGetDisplay(EGL14.EGL_DEFAULT_DISPLAY);
        int[] ver = new int[2];
        if (!EGL14.eglInitialize(dpy, ver, 0, ver, 1)) return "eglInitFail";
        int[] cfgAttr = {
                EGL14.EGL_RENDERABLE_TYPE, EGL14.EGL_OPENGL_ES2_BIT,
                EGL14.EGL_SURFACE_TYPE, EGL14.EGL_PBUFFER_BIT,
                EGL14.EGL_RED_SIZE, 8, EGL14.EGL_GREEN_SIZE, 8,
                EGL14.EGL_BLUE_SIZE, 8, EGL14.EGL_ALPHA_SIZE, 8, EGL14.EGL_NONE};
        EGLConfig[] cfgs = new EGLConfig[1];
        int[] n = new int[1];
        if (!EGL14.eglChooseConfig(dpy, cfgAttr, 0, cfgs, 0, 1, n, 0) || n[0] == 0) return "noConfig";
        int[] ctxAttr = {EGL14.EGL_CONTEXT_CLIENT_VERSION, 2, EGL14.EGL_NONE};
        EGLContext ctx = EGL14.eglCreateContext(dpy, cfgs[0], EGL14.EGL_NO_CONTEXT, ctxAttr, 0);
        int[] pb = {EGL14.EGL_WIDTH, 32, EGL14.EGL_HEIGHT, 32, EGL14.EGL_NONE};
        EGLSurface surf = EGL14.eglCreatePbufferSurface(dpy, cfgs[0], pb, 0);
        if (!EGL14.eglMakeCurrent(dpy, surf, surf, ctx)) return "makeCurrentFail";
        try {
            int vs = GLES20.glCreateShader(GLES20.GL_VERTEX_SHADER);
            GLES20.glShaderSource(vs, "attribute vec2 aPos; varying vec2 vPos;"
                    + "void main(){ vPos=aPos; gl_Position=vec4(aPos,0.0,1.0); }");
            GLES20.glCompileShader(vs);
            int fs = GLES20.glCreateShader(GLES20.GL_FRAGMENT_SHADER);
            GLES20.glShaderSource(fs, "precision mediump float; varying vec2 vPos;"
                    + "void main(){ gl_FragColor=vec4(vPos.x*0.5+0.5, vPos.y*0.5+0.5,"
                    + "fract(vPos.x*vPos.y*7.0), 1.0); }");
            GLES20.glCompileShader(fs);
            int prog = GLES20.glCreateProgram();
            GLES20.glAttachShader(prog, vs);
            GLES20.glAttachShader(prog, fs);
            GLES20.glLinkProgram(prog);
            GLES20.glUseProgram(prog);

            float[] verts = {-1f, -1f, 1f, -1f, -1f, 1f, 1f, 1f};
            java.nio.FloatBuffer vb = java.nio.ByteBuffer.allocateDirect(verts.length * 4)
                    .order(java.nio.ByteOrder.nativeOrder()).asFloatBuffer();
            vb.put(verts).position(0);
            int aPos = GLES20.glGetAttribLocation(prog, "aPos");
            GLES20.glEnableVertexAttribArray(aPos);
            GLES20.glVertexAttribPointer(aPos, 2, GLES20.GL_FLOAT, false, 0, vb);

            GLES20.glViewport(0, 0, 32, 32);
            GLES20.glClearColor(0f, 0f, 0f, 1f);
            GLES20.glClear(GLES20.GL_COLOR_BUFFER_BIT);
            GLES20.glDrawArrays(GLES20.GL_TRIANGLE_STRIP, 0, 4);

            java.nio.ByteBuffer px = java.nio.ByteBuffer.allocateDirect(32 * 32 * 4);
            GLES20.glReadPixels(0, 0, 32, 32, GLES20.GL_RGBA, GLES20.GL_UNSIGNED_BYTE, px);
            byte[] b = new byte[32 * 32 * 4];
            px.get(b);
            int sums = 0;
            for (byte x : b) sums += (x & 0xff);

            // 单靠像素不够：补上 GL 常量与扩展列表，才能真正区分 GPU
            String ext = GLES20.glGetString(GLES20.GL_EXTENSIONS);
            int[] tex = new int[1];
            GLES20.glGetIntegerv(GLES20.GL_MAX_TEXTURE_SIZE, tex, 0);
            int[] attrs = new int[1];
            GLES20.glGetIntegerv(GLES20.GL_MAX_VERTEX_ATTRIBS, attrs, 0);
            int[] units = new int[1];
            GLES20.glGetIntegerv(GLES20.GL_MAX_TEXTURE_IMAGE_UNITS, units, 0);
            String caps = GLES20.glGetString(GLES20.GL_RENDERER) + "|"
                    + GLES20.glGetString(GLES20.GL_VENDOR) + "|"
                    + tex[0] + "|" + attrs[0] + "|" + units[0];
            return md5(b) + ":" + sums + ":" + md5(caps.getBytes())
                    + ":" + Integer.toHexString(ext == null ? 0 : ext.hashCode());
        } catch (Throwable t) {
            return "ERR:" + t.getClass().getSimpleName();
        } finally {
            EGL14.eglMakeCurrent(dpy, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_SURFACE, EGL14.EGL_NO_CONTEXT);
            EGL14.eglTerminate(dpy);
        }
    }

    private static String listHash(String dir) {
        String[] a = new File(dir).list();
        if (a == null) return "ERR";
        java.util.Arrays.sort(a);
        StringBuilder sb = new StringBuilder();
        for (String x : a) sb.append(x).append(',');
        return a.length + ":" + Integer.toHexString(sb.toString().hashCode());
    }

    /** 带超时的证明请求：硬件密钥生成可能长时间阻塞，超时则放弃 */
    /** 安全获取系统服务：部分设备（容器/精简 ROM/无该硬件）会返回 null，直接解引用会 NPE。 */
    @SuppressWarnings("unchecked")
    private <T> T sys(String name) {
        try {
            return (T) getSystemService(name);
        } catch (Throwable t) {
            return null;
        }
    }

    /**
     * 带超时的证明链采集，并区分两类失败（#50）：
     * - TIMEOUT_OURS：我方预算到期，平台仍未响应（可能是真机慢，也可能是平台挂起）
     * - ERR:<类名>:<消息>：平台明确抛错（结构性问题）
     * 两者语义不同，B1 的证据可用性模型需要据此决定 UNKNOWN 还是保留既有结论。
     */
    private static String attestationTimed(final long ms) {
        final String[] box = new String[]{"TIMEOUT_OURS"};
        final boolean[] done = new boolean[]{false};
        Thread t = new Thread(() -> {
            try {
                box[0] = attestation();
            } catch (Throwable th) {
                box[0] = "ERR:" + th.getClass().getSimpleName();
            } finally {
                synchronized (done) { done[0] = true; }
            }
        }, "probe-att");
        t.setDaemon(true);
        t.start();
        try { t.join(ms); } catch (InterruptedException ignored) {}
        synchronized (done) {
            return done[0] ? box[0] : "TIMEOUT_OURS";
        }
    }

    /** 尝试生成本机密钥并向 TEE 申请证明 */
    private static String attestation() {
        String alias = "probe_att_" + System.currentTimeMillis();
        try {
            KeyStore ks = KeyStore.getInstance("AndroidKeyStore");
            ks.load(null);
            KeyPairGenerator kpg = KeyPairGenerator.getInstance(
                    KeyProperties.KEY_ALGORITHM_EC, "AndroidKeyStore");
            kpg.initialize(new KeyGenParameterSpec.Builder(alias, KeyProperties.PURPOSE_SIGN)
                    .setAttestationChallenge(new byte[]{1, 2, 3, 4})
                    .build());
            kpg.generateKeyPair();
            Certificate[] chain = ks.getCertificateChain(alias);
            String out;
            if (chain == null || chain.length == 0) {
                out = "chain=0";
            } else {
                X509Certificate leaf = (X509Certificate) chain[0];
                byte[] ext = leaf.getExtensionValue("1.3.6.1.4.1.11129.2.1.17");
                out = "chain=" + chain.length + " ext=" + (ext != null && ext.length > 0)
                        + " issuer=" + leaf.getIssuerX500Principal().getName();
            }
            try { ks.deleteEntry(alias); } catch (Throwable ignored) {}
            return out;
        } catch (Throwable t) {
            return "ERR:" + t.getClass().getSimpleName() + ":" + trim(t.getMessage());
        }
    }

    private static String portOpen(int port) {
        try (java.net.Socket s = new java.net.Socket()) {
            s.connect(new java.net.InetSocketAddress("127.0.0.1", port), 250);
            return "open";
        } catch (Throwable t) {
            return "closed";
        }
    }

    /** 连拍两帧，比较 JPEG 字节与亮度方差。假相机通常返回相同画面或纯色 */
    private static String cameraFrames() {
        android.os.HandlerThread ht = null;
        CameraDevice dev = null;
        ImageReader reader = null;
        try {
            CameraManager cm = (CameraManager) current().getSystemService(Context.CAMERA_SERVICE);
            String[] ids = cm.getCameraIdList();
            if (ids == null || ids.length == 0) return "no-camera";
            String id = ids[0];
            CameraCharacteristics ch = cm.getCameraCharacteristics(id);
            android.hardware.camera2.params.StreamConfigurationMap map =
                    ch.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
            android.util.Size[] sizes = map == null ? null : map.getOutputSizes(android.graphics.ImageFormat.JPEG);
            android.util.Size sz = new android.util.Size(640, 480);
            if (sizes != null) {
                for (android.util.Size c : sizes) {
                    if (c.getWidth() >= 640 && c.getWidth() * c.getHeight() < sz.getWidth() * sz.getHeight()) sz = c;
                }
            }

            ht = new android.os.HandlerThread("probe-cam");
            ht.start();
            android.os.Handler h = new android.os.Handler(ht.getLooper());
            final java.util.List<byte[]> frames = java.util.Collections.synchronizedList(new java.util.ArrayList<byte[]>());
            final java.util.concurrent.CountDownLatch done = new java.util.concurrent.CountDownLatch(2);
            reader = ImageReader.newInstance(sz.getWidth(), sz.getHeight(), android.graphics.ImageFormat.JPEG, 3);
            reader.setOnImageAvailableListener(r -> {
                try (android.media.Image img = r.acquireLatestImage()) {
                    if (img == null) return;
                    java.nio.ByteBuffer buf = img.getPlanes()[0].getBuffer();
                    byte[] b = new byte[buf.remaining()];
                    buf.get(b);
                    synchronized (frames) {
                        if (frames.size() < 2) { frames.add(b); done.countDown(); }
                    }
                } catch (Throwable ignored) {
                }
            }, h);

            final CameraDevice[] holder = new CameraDevice[1];
            cm.openCamera(id, new CameraDevice.StateCallback() {
                public void onOpened(CameraDevice d) { holder[0] = d; }
                public void onDisconnected(CameraDevice d) {}
                public void onError(CameraDevice d, int e) {}
            }, h);
            for (int i = 0; i < 60 && holder[0] == null; i++) Thread.sleep(100);
            dev = holder[0];
            if (dev == null) return "open-timeout";

            final CameraCaptureSession[] sess = new CameraCaptureSession[1];
            final java.util.concurrent.CountDownLatch cfg = new java.util.concurrent.CountDownLatch(1);
            dev.createCaptureSession(java.util.Collections.singletonList(reader.getSurface()),
                    new CameraCaptureSession.StateCallback() {
                        public void onConfigured(CameraCaptureSession s) { sess[0] = s; cfg.countDown(); }
                        public void onConfigureFailed(CameraCaptureSession s) { cfg.countDown(); }
                    }, h);
            cfg.await(3, java.util.concurrent.TimeUnit.SECONDS);
            if (sess[0] == null) return "session-failed";

            for (int k = 0; k < 2; k++) {
                CaptureRequest.Builder b = dev.createCaptureRequest(CameraDevice.TEMPLATE_STILL_CAPTURE);
                b.addTarget(reader.getSurface());
                sess[0].capture(b.build(), null, h);
                Thread.sleep(500);
            }
            done.await(4, java.util.concurrent.TimeUnit.SECONDS);

            byte[] f1, f2 = null;
            synchronized (frames) {
                if (frames.isEmpty()) return "no-frame";
                f1 = frames.get(0);
                if (frames.size() > 1) f2 = frames.get(1);
            }
            boolean same = f2 != null && java.util.Arrays.equals(f1, f2);
            double std = -1;
            android.graphics.Bitmap bmp = android.graphics.BitmapFactory.decodeByteArray(f1, 0, f1.length);
            if (bmp != null) {
                int w = bmp.getWidth(), hh = bmp.getHeight();
                int stepX = Math.max(1, w / 64), stepY = Math.max(1, hh / 64);
                long sum = 0, sum2 = 0; int n = 0;
                for (int y = 0; y < hh; y += stepY) {
                    for (int x = 0; x < w; x += stepX) {
                        int p = bmp.getPixel(x, y);
                        int lum = (int) (0.299 * ((p >> 16) & 0xff) + 0.587 * ((p >> 8) & 0xff) + 0.114 * (p & 0xff));
                        sum += lum; sum2 += (long) lum * lum; n++;
                    }
                }
                double mean = (double) sum / n;
                std = Math.sqrt(Math.max(0, (double) sum2 / n - mean * mean));
            }
            return String.format("frames=%d identical=%s bytes=%d/%d lum_std=%.2f",
                    frames.size(), same, f1.length, f2 == null ? -1 : f2.length, std);
        } catch (Throwable t) {
            return "ERR:" + t.getClass().getSimpleName() + ":" + trim(t.getMessage());
        } finally {
            try { if (reader != null) reader.close(); } catch (Throwable ignored) {}
            try { if (dev != null) dev.close(); } catch (Throwable ignored) {}
            try { if (ht != null) ht.quitSafely(); } catch (Throwable ignored) {}
        }
    }

    /**
     * 多帧连拍统计（#88 camera sustained）。
     *
     * 与 CAM_FRAMES（两帧判真伪，供 CAM01）分离：这里只测"能否在时间窗内持续出帧"，
     * 输出 n / span_ms / avg_gap_ms / identical_pairs / bytes / lum_std 范围。
     * 需要 CAMERA 权限；无权限时返回 ERR:SecurityException（能力层记 NOT_RUN）。
     */
    private static String cameraBurst() {
        android.os.HandlerThread ht = null;
        CameraDevice dev = null;
        ImageReader reader = null;
        try {
            CameraManager cm = (CameraManager) current().getSystemService(Context.CAMERA_SERVICE);
            String[] ids = cm.getCameraIdList();
            if (ids == null || ids.length == 0) return "no-camera";
            String id = ids[0];
            CameraCharacteristics ch = cm.getCameraCharacteristics(id);
            android.hardware.camera2.params.StreamConfigurationMap map =
                    ch.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
            android.util.Size[] sizes = map == null ? null : map.getOutputSizes(android.graphics.ImageFormat.JPEG);
            android.util.Size sz = new android.util.Size(640, 480);
            if (sizes != null) {
                for (android.util.Size c : sizes) {
                    if (c.getWidth() >= 640 && c.getWidth() * c.getHeight() < sz.getWidth() * sz.getHeight()) sz = c;
                }
            }
            ht = new android.os.HandlerThread("probe-cam-burst");
            ht.start();
            android.os.Handler h = new android.os.Handler(ht.getLooper());
            final java.util.List<byte[]> frames =
                    java.util.Collections.synchronizedList(new java.util.ArrayList<byte[]>());
            final java.util.List<Long> stamps =
                    java.util.Collections.synchronizedList(new java.util.ArrayList<Long>());
            reader = ImageReader.newInstance(sz.getWidth(), sz.getHeight(), android.graphics.ImageFormat.JPEG, 4);
            reader.setOnImageAvailableListener(r -> {
                try (android.media.Image img = r.acquireLatestImage()) {
                    if (img == null) return;
                    java.nio.ByteBuffer buf = img.getPlanes()[0].getBuffer();
                    byte[] b = new byte[buf.remaining()];
                    buf.get(b);
                    synchronized (frames) {
                        if (frames.size() < 6) { frames.add(b); stamps.add(System.nanoTime()); }
                    }
                } catch (Throwable ignored) {
                }
            }, h);

            final CameraDevice[] holder = new CameraDevice[1];
            cm.openCamera(id, new CameraDevice.StateCallback() {
                public void onOpened(CameraDevice d) { holder[0] = d; }
                public void onDisconnected(CameraDevice d) {}
                public void onError(CameraDevice d, int e) {}
            }, h);
            for (int i = 0; i < 60 && holder[0] == null; i++) Thread.sleep(100);
            dev = holder[0];
            if (dev == null) return "open-timeout";

            final CameraCaptureSession[] sess = new CameraCaptureSession[1];
            final java.util.concurrent.CountDownLatch cfg = new java.util.concurrent.CountDownLatch(1);
            dev.createCaptureSession(java.util.Collections.singletonList(reader.getSurface()),
                    new CameraCaptureSession.StateCallback() {
                        public void onConfigured(CameraCaptureSession s2) { sess[0] = s2; cfg.countDown(); }
                        public void onConfigureFailed(CameraCaptureSession s2) { cfg.countDown(); }
                    }, h);
            cfg.await(3, java.util.concurrent.TimeUnit.SECONDS);
            if (sess[0] == null) return "session-failed";

            // 3 秒窗口内最多 6 帧
            long deadline = System.nanoTime() + 3_000_000_000L;
            int sent = 0;
            while (sent < 6 && System.nanoTime() < deadline) {
                CaptureRequest.Builder b = dev.createCaptureRequest(CameraDevice.TEMPLATE_STILL_CAPTURE);
                b.addTarget(reader.getSurface());
                sess[0].capture(b.build(), null, h);
                sent++;
                Thread.sleep(400);
            }
            for (int i = 0; i < 20 && frames.size() < 2; i++) Thread.sleep(100);

            int n;
            long span = 0;
            java.util.List<byte[]> got;
            java.util.List<Long> ts;
            synchronized (frames) {
                n = frames.size();
                got = new java.util.ArrayList<>(frames);
                ts = new java.util.ArrayList<>(stamps);
            }
            // 返回可解析的 n=0，能力层据此判 FAIL(burst_failed)（Codex P2）
            if (n == 0) return "n=0 span_ms=0 avg_gap_ms=0 identical_pairs=0/0 bytes=- lum_std=n/a-n/a";
            if (n >= 2) span = (ts.get(n - 1) - ts.get(0)) / 1_000_000L;
            int identicalPairs = 0;
            for (int i = 1; i < n; i++) {
                if (java.util.Arrays.equals(got.get(i - 1), got.get(i))) identicalPairs++;
            }
            int bmin = Integer.MAX_VALUE, bmax = 0;
            double lmin = 999.0, lmax = -1.0;
            for (byte[] f : got) {
                bmin = Math.min(bmin, f.length);
                bmax = Math.max(bmax, f.length);
                double std = frameLumStd(f);
                if (std >= 0) { lmin = Math.min(lmin, std); lmax = Math.max(lmax, std); }
            }
            long avgGap = (n >= 2) ? span / (n - 1) : 0;
            String lminStr = (lmax < 0) ? "n/a" : String.format(java.util.Locale.US, "%.2f", lmin);
            String lmaxStr = (lmax < 0) ? "n/a" : String.format(java.util.Locale.US, "%.2f", lmax);
            return "n=" + n + " span_ms=" + span + " avg_gap_ms=" + avgGap
                    + " identical_pairs=" + identicalPairs + "/" + Math.max(0, n - 1)
                    + " bytes=" + bmin + "-" + bmax
                    + " lum_std=" + lminStr + "-" + lmaxStr;
        } catch (Throwable t) {
            return "ERR:" + t.getClass().getSimpleName() + ":" + t.getMessage();
        } finally {
            try { if (reader != null) reader.close(); } catch (Throwable ignored) {}
            try { if (dev != null) dev.close(); } catch (Throwable ignored) {}
            try { if (ht != null) ht.quitSafely(); } catch (Throwable ignored) {}
        }
    }

    /** 单帧亮度标准差（0~255 尺度）；解码失败返回 -1。 */
    private static double frameLumStd(byte[] jpeg) {
        try {
            android.graphics.Bitmap bmp = android.graphics.BitmapFactory.decodeByteArray(jpeg, 0, jpeg.length);
            if (bmp == null) return -1;
            int w = bmp.getWidth(), hh = bmp.getHeight();
            long sum = 0, sum2 = 0;
            int stepX = Math.max(1, w / 64), stepY = Math.max(1, hh / 64);
            int cnt = 0;
            for (int y = 0; y < hh; y += stepY) {
                for (int x = 0; x < w; x += stepX) {
                    int p = bmp.getPixel(x, y);
                    int lum = (int) (0.299 * ((p >> 16) & 0xff) + 0.587 * ((p >> 8) & 0xff) + 0.114 * (p & 0xff));
                    sum += lum; sum2 += (long) lum * lum; cnt++;
                }
            }
            bmp.recycle();
            if (cnt == 0) return -1;
            double mean = sum / (double) cnt;
            double var = sum2 / (double) cnt - mean * mean;
            return var <= 0 ? 0 : Math.sqrt(var);
        } catch (Throwable t) {
            return -1;
        }
    }

    /**
     * AVC 解码器能力（#88 codec）：枚举 → 创建 → 配置 三步分离。
     *
     * 无运行时权限；云机常见"能枚举但创建/配置失败"，允许分层暴露真实能力。
     */
    private static String codecCapability(String mime) {
        return codecCapability(mime, false);
    }

    /**
     * 解码/编码器能力探测（#88）：枚举 → 创建 → 配置 三步分离。
     *
     * @param encoder true 表示探测编码器；false 探测解码器
     */
    private static String codecCapability(String mime, boolean encoder) {
        try {
            int count = 0, hw = 0, sw = 0;
            android.media.MediaCodecList list =
                    new android.media.MediaCodecList(android.media.MediaCodecList.ALL_CODECS);
            for (android.media.MediaCodecInfo ci : list.getCodecInfos()) {
                if (ci.isEncoder() != encoder) continue;
                boolean supports = false;
                for (String t : ci.getSupportedTypes()) {
                    if (t.equalsIgnoreCase(mime)) { supports = true; break; }
                }
                if (!supports) continue;
                count++;
                if (ci.isHardwareAccelerated()) hw++; else sw++;
            }
            android.media.MediaCodec c = null;
            String create = "NO";
            try {
                c = encoder ? android.media.MediaCodec.createEncoderByType(mime)
                        : android.media.MediaCodec.createDecoderByType(mime);
                create = (c == null) ? "NO" : "OK";
            } catch (Throwable t) {
                create = "ERR:" + t.getClass().getSimpleName();
            }
            String configure = "NO";
            if (c != null) {
                try {
                    android.media.MediaFormat f = android.media.MediaFormat.createVideoFormat(mime, 640, 480);
                    if (encoder) {
                        // 编码器必须显式指定支持的输入色度格式，否则 ACodec 直接 INVALID_OPERATION
                        // （缺 KEY_COLOR_FORMAT 会把"可用编码器"误报成配置失败，Codex P2）
                        int colorFormat = pickColorFormat(c, mime);
                        if (colorFormat > 0) f.setInteger(android.media.MediaFormat.KEY_COLOR_FORMAT, colorFormat);
                    }
                    if (encoder) {
                        f.setInteger(android.media.MediaFormat.KEY_BIT_RATE, 2_000_000);
                        f.setInteger(android.media.MediaFormat.KEY_FRAME_RATE, 30);
                        f.setInteger(android.media.MediaFormat.KEY_I_FRAME_INTERVAL, 1);
                        c.configure(f, null, null, android.media.MediaCodec.CONFIGURE_FLAG_ENCODE);
                    } else {
                        c.configure(f, null, null, 0);
                    }
                    configure = "OK";
                } catch (Throwable t) {
                    configure = "ERR:" + t.getClass().getSimpleName();
                } finally {
                    try { c.release(); } catch (Throwable ignored) {}
                }
            }
            return "count=" + count + " hw=" + hw + " sw=" + sw
                    + " create=" + create + " configure=" + configure;
        } catch (Throwable t) {
            return "ERR:" + t.getClass().getSimpleName();
        }
    }

    /** 选择编码器支持的输入色度格式：优先 YUV420Flexible，其次第一个可用值。 */
    private static int pickColorFormat(android.media.MediaCodec codec, String mime) {
        try {
            android.media.MediaCodecInfo info = codec.getCodecInfo();
            if (info == null) return 0;
            int[] fmts = info.getCapabilitiesForType(mime).colorFormats;
            if (fmts == null || fmts.length == 0) return 0;
            final int FLEXIBLE = 0x7F420888;  // COLOR_FormatYUV420Flexible
            for (int f : fmts) if (f == FLEXIBLE) return f;
            // 排除 surface/半平面等不适合 ByteBuffer 输入的值，优先平面 YUV420
            for (int f : fmts) if (f == android.graphics.ImageFormat.YUV_420_888) return f;
            for (int f : fmts) if (f == 19) return f;  // COLOR_FormatYUV420Planar
            return fmts[0];
        } catch (Throwable t) {
            return 0;
        }
    }

    /**
     * GPU 图形能力实测（#88 graphics）。
     *
     * 声明的 GLES 版本是否真的能用：EGL 初始化 → 创建上下文 → 建 pbuffer surface →
     * glClear 指定颜色 → glReadPixels 校验颜色是否真的写进去了。
     * 无运行时权限；失败按层返回，便于区分"无 GLES""EGL 失败""上下文失败""渲染失败"。
     */
    private static String gpuEgl() {
        android.opengl.EGLDisplay dpy = android.opengl.EGL14.EGL_NO_DISPLAY;
        android.opengl.EGLContext ctx = android.opengl.EGL14.EGL_NO_CONTEXT;
        android.opengl.EGLSurface surf = android.opengl.EGL14.EGL_NO_SURFACE;
        try {
            String gl = glVersionString();

            dpy = android.opengl.EGL14.eglGetDisplay(android.opengl.EGL14.EGL_DEFAULT_DISPLAY);
            if (dpy == android.opengl.EGL14.EGL_NO_DISPLAY) return "gl=" + gl + " egl_init=NO_DISPLAY";
            int[] ver = new int[2];
            boolean init = android.opengl.EGL14.eglInitialize(dpy, ver, 0, ver, 1);
            if (!init) {
                return "gl=" + gl + " egl_init=FAIL(0x"
                        + Integer.toHexString(android.opengl.EGL14.eglGetError()) + ")";
            }
            int[] cfgAttr = {
                    android.opengl.EGL14.EGL_RENDERABLE_TYPE, android.opengl.EGL14.EGL_OPENGL_ES2_BIT,
                    android.opengl.EGL14.EGL_SURFACE_TYPE, android.opengl.EGL14.EGL_PBUFFER_BIT,
                    android.opengl.EGL14.EGL_RED_SIZE, 8,
                    android.opengl.EGL14.EGL_GREEN_SIZE, 8,
                    android.opengl.EGL14.EGL_BLUE_SIZE, 8,
                    android.opengl.EGL14.EGL_ALPHA_SIZE, 8,
                    android.opengl.EGL14.EGL_NONE};
            android.opengl.EGLConfig[] cfgs = new android.opengl.EGLConfig[1];
            int[] n = new int[1];
            if (!android.opengl.EGL14.eglChooseConfig(dpy, cfgAttr, 0, cfgs, 0, 1, n, 0) || n[0] < 1) {
                return "gl=" + gl + " egl_init=OK config=FAIL";
            }
            int[] ctxAttr = {android.opengl.EGL14.EGL_CONTEXT_CLIENT_VERSION, 2,
                    android.opengl.EGL14.EGL_NONE};
            ctx = android.opengl.EGL14.eglCreateContext(dpy, cfgs[0],
                    android.opengl.EGL14.EGL_NO_CONTEXT, ctxAttr, 0);
            if (ctx == null || ctx == android.opengl.EGL14.EGL_NO_CONTEXT) {
                return "gl=" + gl + " egl_init=OK config=OK ctx=FAIL";
            }
            int[] surfAttr = {android.opengl.EGL14.EGL_WIDTH, 16, android.opengl.EGL14.EGL_HEIGHT, 16,
                    android.opengl.EGL14.EGL_NONE};
            surf = android.opengl.EGL14.eglCreatePbufferSurface(dpy, cfgs[0], surfAttr, 0);
            if (surf == null || surf == android.opengl.EGL14.EGL_NO_SURFACE) {
                return "gl=" + gl + " egl_init=OK ctx=OK surface=FAIL";
            }
            if (!android.opengl.EGL14.eglMakeCurrent(dpy, surf, surf, ctx)) {
                return "gl=" + gl + " egl_init=OK ctx=OK surface=OK makecurrent=FAIL";
            }
            android.opengl.GLES20.glViewport(0, 0, 16, 16);
            android.opengl.GLES20.glClearColor(0f, 1f, 0f, 1f);
            android.opengl.GLES20.glClear(android.opengl.GLES20.GL_COLOR_BUFFER_BIT);
            java.nio.ByteBuffer px = java.nio.ByteBuffer.allocateDirect(4);
            android.opengl.GLES20.glReadPixels(0, 0, 1, 1, android.opengl.GLES20.GL_RGBA,
                    android.opengl.GLES20.GL_UNSIGNED_BYTE, px);
            byte[] p = new byte[4];
            px.get(p);
            int err = android.opengl.GLES20.glGetError();
            String hex = String.format(java.util.Locale.US, "%02x%02x%02x%02x",
                    p[0] & 0xff, p[1] & 0xff, p[2] & 0xff, p[3] & 0xff);
            boolean green = (p[1] & 0xff) > 200 && (p[0] & 0xff) < 60 && (p[2] & 0xff) < 60;
            return "gl=" + gl + " egl_init=OK config=OK ctx=OK surface=OK clear="
                    + (green ? "OK" : "MISMATCH") + " px=" + hex
                    + (err != 0 ? " glerr=" + err : "");
        } catch (Throwable t) {
            return "ERR:" + t.getClass().getSimpleName() + ":" + t.getMessage();
        } finally {
            try {
                if (dpy != android.opengl.EGL14.EGL_NO_DISPLAY) {
                    android.opengl.EGL14.eglMakeCurrent(dpy, android.opengl.EGL14.EGL_NO_SURFACE,
                            android.opengl.EGL14.EGL_NO_SURFACE, android.opengl.EGL14.EGL_NO_CONTEXT);
                    if (surf != android.opengl.EGL14.EGL_NO_SURFACE) android.opengl.EGL14.eglDestroySurface(dpy, surf);
                    if (ctx != android.opengl.EGL14.EGL_NO_CONTEXT) android.opengl.EGL14.eglDestroyContext(dpy, ctx);
                    android.opengl.EGL14.eglTerminate(dpy);
                }
            } catch (Throwable ignored) {}
        }
    }

    /** 通过 ActivityManager 读取设备声明的 GLES 版本（无权限）。 */
    private static String glVersionString() {
        try {
            android.app.ActivityManager am = (android.app.ActivityManager)
                    current().getSystemService(Context.ACTIVITY_SERVICE);
            if (am == null) return "?";
            android.content.pm.ConfigurationInfo ci = am.getDeviceConfigurationInfo();
            if (ci == null) return "?";
            return ci.getGlEsVersion();
        } catch (Throwable t) {
            return "ERR:" + t.getClass().getSimpleName();
        }
    }

    /**
     * 音频回放实测（#88 audio exercised）。
     *
     * 用 MODE_STREAM 写入约 200ms 的**静音** PCM（无声音输出），然后看 playbackHeadPosition
     * 是否推进：推进说明音频通路真的在消费数据；不推进说明"能创建但不出声"。
     */
    private static String audioPlay() {
        android.media.AudioTrack track = null;
        try {
            final int rate = 44100;
            int minBuf = android.media.AudioTrack.getMinBufferSize(
                    rate, android.media.AudioFormat.CHANNEL_OUT_MONO,
                    android.media.AudioFormat.ENCODING_PCM_16BIT);
            int bufBytes = Math.max(minBuf, rate / 5 * 2);   // ≈200ms 的 16bit mono
            track = new android.media.AudioTrack.Builder()
                    .setAudioAttributes(new android.media.AudioAttributes.Builder()
                            .setUsage(android.media.AudioAttributes.USAGE_MEDIA)
                            .setContentType(android.media.AudioAttributes.CONTENT_TYPE_MUSIC)
                            .build())
                    .setAudioFormat(new android.media.AudioFormat.Builder()
                            .setEncoding(android.media.AudioFormat.ENCODING_PCM_16BIT)
                            .setSampleRate(rate)
                            .setChannelMask(android.media.AudioFormat.CHANNEL_OUT_MONO)
                            .build())
                    .setBufferSizeInBytes(bufBytes)
                    .setTransferMode(android.media.AudioTrack.MODE_STREAM)
                    .build();
            if (track.getState() != android.media.AudioTrack.STATE_INITIALIZED) return "state=UNINITIALIZED";
            track.play();
            // 实际缓冲区可能大于请求值，且启动阈值=缓冲区容量：按实际容量足量填充，
            // 否则可用设备也会 head=0 而被误判 FAIL（Codex P2）
            int actualBuf = Math.max(track.getBufferSizeInFrames() * 2, bufBytes);  // 16bit mono = 2B/帧
            byte[] silence = new byte[actualBuf];
            int wrote = track.write(silence, 0, silence.length);
            Thread.sleep(300);
            int head = track.getPlaybackHeadPosition();
            Thread.sleep(250);
            int head2 = track.getPlaybackHeadPosition();
            String playState = track.getPlayState() == android.media.AudioTrack.PLAYSTATE_PLAYING
                    ? "PLAYING" : String.valueOf(track.getPlayState());
            return "wrote=" + wrote + " head=" + head + " head2=" + head2
                    + " state=" + playState;
        } catch (Throwable t) {
            return "ERR:" + t.getClass().getSimpleName() + ":" + t.getMessage();
        } finally {
            try { if (track != null) { track.stop(); track.release(); } } catch (Throwable ignored) {}
        }
    }

    /**
     * 音频输出能力（#88 audio）：枚举输出设备 → 创建 AudioTrack。
     *
     * 播放不需要运行时权限；录音才需要 RECORD_AUDIO，本项刻意只用输出侧。
     */
    private static String audioOutCaps() {
        try {
            android.media.AudioManager am =
                    (android.media.AudioManager) current().getSystemService(Context.AUDIO_SERVICE);
            int outs = 0, speaker = 0;
            if (am != null) {
                for (android.media.AudioDeviceInfo d : am.getDevices(android.media.AudioManager.GET_DEVICES_OUTPUTS)) {
                    outs++;
                    if (d.getType() == android.media.AudioDeviceInfo.TYPE_BUILTIN_SPEAKER) speaker++;
                }
            }
            String create = "NO";
            android.media.AudioTrack track = null;
            try {
                int minBuf = android.media.AudioTrack.getMinBufferSize(
                        44100, android.media.AudioFormat.CHANNEL_OUT_MONO,
                        android.media.AudioFormat.ENCODING_PCM_16BIT);
                int buf = Math.max(minBuf, 2048);
                track = new android.media.AudioTrack.Builder()
                        .setAudioAttributes(new android.media.AudioAttributes.Builder()
                                .setUsage(android.media.AudioAttributes.USAGE_MEDIA)
                                .setContentType(android.media.AudioAttributes.CONTENT_TYPE_MUSIC)
                                .build())
                        .setAudioFormat(new android.media.AudioFormat.Builder()
                                .setEncoding(android.media.AudioFormat.ENCODING_PCM_16BIT)
                                .setSampleRate(44100)
                                .setChannelMask(android.media.AudioFormat.CHANNEL_OUT_MONO)
                                .build())
                        .setBufferSizeInBytes(buf)
                        .setTransferMode(android.media.AudioTrack.MODE_STREAM)
                        .build();
                create = (track.getState() == android.media.AudioTrack.STATE_INITIALIZED) ? "OK" : "NO";
            } catch (Throwable t) {
                create = "ERR:" + t.getClass().getSimpleName();
            } finally {
                try { if (track != null) track.release(); } catch (Throwable ignored) {}
            }
            return "outs=" + outs + " speaker=" + speaker + " create=" + create;
        } catch (Throwable t) {
            return "ERR:" + t.getClass().getSimpleName();
        }
    }

    /** 只注册加速度计与陀螺仪，回调走独立线程，测 3 秒 */
    private static String sensorNoise() {
        try {
            SensorManager sm = (SensorManager) current().getSystemService(Context.SENSOR_SERVICE);
            Sensor accS = sm.getDefaultSensor(Sensor.TYPE_ACCELEROMETER);
            Sensor gyrS = sm.getDefaultSensor(Sensor.TYPE_GYROSCOPE);
            if (accS == null && gyrS == null) return "no-sensor";
            final java.util.List<float[]> aD = java.util.Collections.synchronizedList(new java.util.ArrayList<float[]>());
            final java.util.List<float[]> gD = java.util.Collections.synchronizedList(new java.util.ArrayList<float[]>());
            // 采样时刻（长整型 list）：用于计算实测 Hz，支撑 sustained 层证据（#88）
            final java.util.List<Long> aT = java.util.Collections.synchronizedList(new java.util.ArrayList<Long>());
            final java.util.List<Long> gT = java.util.Collections.synchronizedList(new java.util.ArrayList<Long>());
            android.hardware.SensorEventListener l = new android.hardware.SensorEventListener() {
                public void onSensorChanged(android.hardware.SensorEvent e) {
                    float[] v = new float[]{e.values[0], e.values[1], e.values[2]};
                    if (e.sensor.getType() == Sensor.TYPE_ACCELEROMETER) {
                        if (aD.size() < 800) { aD.add(v); aT.add(e.timestamp); }
                    } else {
                        if (gD.size() < 800) { gD.add(v); gT.add(e.timestamp); }
                    }
                }
                public void onAccuracyChanged(Sensor s, int a) {}
            };
            android.os.HandlerThread ht = new android.os.HandlerThread("probe-sensor");
            ht.start();
            android.os.Handler h = new android.os.Handler(ht.getLooper());
            boolean ra = accS != null && sm.registerListener(l, accS, 20000, h);
            boolean rg = gyrS != null && sm.registerListener(l, gyrS, 20000, h);
            Thread.sleep(2000);
            sm.unregisterListener(l);
            ht.quitSafely();
            return "regA=" + ra + " regG=" + rg + " accel_n=" + aD.size() + " accel_std=" + std3(aD)
                    + " accel_hz=" + hz(aT) + " gyro_n=" + gD.size() + " gyro_std=" + std3(gD)
                    + " gyro_hz=" + hz(gT);
        } catch (Throwable t) {
            return "ERR:" + t.getClass().getSimpleName();
        }
    }

    /**
     * 由回调时间戳计算实测采样率（Hz，保留 1 位小数）（#88）。
     *
     * - 采集窗口内 **0 回调** → 返回 "0.0"（真实测得"没有回调"，对应 FAIL(no_callback_rate)）
     * - 有 1~2 个回调 → "n/a"（样本不足，无法算速率 → UNKNOWN）
     * 这样能把"测得 0 速率"和"历史证据从未采集速率"区分开（Codex P2）
     */
    private static String hz(java.util.List<Long> ts) {
        synchronized (ts) {
            if (ts.isEmpty()) return "0.0";
            if (ts.size() < 3) return "n/a";
            long first = ts.get(0), last = ts.get(ts.size() - 1);
            if (last <= first) return "n/a";
            double sec = (last - first) / 1e9;
            if (sec <= 0) return "n/a";
            return String.format(java.util.Locale.US, "%.1f", (ts.size() - 1) / sec);
        }
    }

    private static String std3(java.util.List<float[]> d) {
        synchronized (d) {
            if (d.size() < 3) return "n/a";
            double[] mean = new double[3];
            for (float[] v : d) for (int i = 0; i < 3; i++) mean[i] += v[i];
            for (int i = 0; i < 3; i++) mean[i] /= d.size();
            double[] var = new double[3];
            for (float[] v : d) for (int i = 0; i < 3; i++) var[i] += (v[i] - mean[i]) * (v[i] - mean[i]);
            for (int i = 0; i < 3; i++) var[i] /= d.size();
            return String.format("%.6f,%.6f,%.6f", Math.sqrt(var[0]), Math.sqrt(var[1]), Math.sqrt(var[2]));
        }
    }

    private static MainActivity sInst;

    private static MainActivity current() { return sInst; }

    /** 看门狗时限：超过即强制收敛为 TIMEOUT 终态（#77） */
    private static final long PROBE_DEADLINE_MS = 25000L;

    /** 生命周期与导出流程都是**按实例**状态（Codex P2：进程级单例会让多实例互相作废） */
    private final ProbeLifecycle lifecycle = new ProbeLifecycle();
    private final ExportFlow exportFlow = new ExportFlow();

    /**
     * 启动意图中的一次性开关：读取后立刻从 Intent 移除（consume-once）。
     * 否则「重试」会反复读到 sim_fail / export，导致永远失败或重复导出（#77 回归）。
     */
    private boolean exportMode = false;
    private boolean simTimeout = false;
    private boolean simFail = false;
    /** #80 设备复现：3s 后 recreate()，确定性验证销毁后旧回调不得写入/导出 */
    private boolean simRecreate = false;
    /** #80 设备复现：重建后的实例不自动检测，隔离旧实例副作用 */
    private static volatile boolean sSuppressNextAuto = false;

    // 只承载本实例的完成/超时回调，销毁时可整体清理，不影响新 Activity。
    private final android.os.Handler uiHandler =
            new android.os.Handler(android.os.Looper.getMainLooper());

    private void beginProbe() {
        if (lifecycle.isDestroyed()) return;
        final int gen = lifecycle.begin();
        showingProgress = true;
        setContentView(Ui.progress(this));
        // 在主线程消费，避免 onSaveInstanceState 与 worker 同时读写一次性开关。
        final boolean injectTimeout = simTimeout;
        final boolean injectFailure = simFail;
        simTimeout = false;
        simFail = false;
        final Thread worker = new Thread(() -> {
            ProbeLifecycle.Outcome outcome = ProbeLifecycle.Outcome.SUCCESS;
            try {
                // 诊断钩子（#77）：consume-once 标志，仅本次启动的第一次检测生效，
                // 重试不会再次注入；正常使用绝不触发。
                if (injectTimeout) {
                    Log.w(TAG, "SIM_TIMEOUT 注入：模拟数据源卡死");
                    Thread.sleep(120000L);
                }
                if (injectFailure) {
                    throw new IllegalStateException("SIM_FAIL 注入：模拟采集异常");
                }
                run();
            } catch (Throwable t) {
                outcome = ProbeLifecycle.Outcome.FAILURE;
                kv("FATAL", t.getClass().getSimpleName() + ":" + String.valueOf(t.getMessage()));
                android.util.Log.e(TAG, "PROBE_FATAL " + t, t);
            } finally {
                final ProbeLifecycle.Outcome o = outcome;
                if (lifecycle.isCurrent(gen)) {
                    // destroy 可能在检查后发生；renderTerminal 的门禁仍是最终保证。
                    uiHandler.post(() -> renderTerminal(gen, o));
                }
            }
        }, "probe-run");
        worker.setDaemon(true);
        worker.start();
        // 无论 worker 是否卡死，都必须在时限内把界面收敛到明确终态（#77）
        uiHandler.postDelayed(() -> {
            if (lifecycle.isCurrent(gen)) {
                kv("WATCHDOG", "run() exceeded " + (PROBE_DEADLINE_MS / 1000) + "s, partial output");
                android.util.Log.w(TAG, "PROBE_TIMEOUT gen=" + gen + " workerAlive=" + worker.isAlive());
            }
            renderTerminal(gen, ProbeLifecycle.Outcome.TIMEOUT);
        }, PROBE_DEADLINE_MS);
        if (simRecreate) {
            simRecreate = false;
            Log.w(TAG, "SIM_RECREATE 注入：3s 后 recreate()");
            uiHandler.postDelayed(() -> {
                Log.w(TAG, "SIM_RECREATE 执行 recreate()");
                sSuppressNextAuto = true;
                recreate();
            }, 3000L);
        }
    }

    private java.util.Map<String, String> parseOut() {
        java.util.Map<String, String> m = new java.util.LinkedHashMap<>();
        synchronized (lock) {
            for (String line : out.toString().split("\n")) {
                int i = line.indexOf('=');
                if (i > 0) m.put(line.substring(0, i), line.substring(i + 1));
            }
        }
        return m;
    }

    /**
     * 唯一终态出口（#77）：成功 / 异常 / 超时都必须渲染出可理解界面，绝不留在 loading。
     *
     * 注意：早先 export 分支在写完交付包后直接 return，界面停在
     * 「正在检测…」永不结束；且同一 Activity 被再次打开时仍显示 loading。
     * 现在 export 也渲染终态页，并把 export 意图标记为只执行一次。
     */
    private void renderTerminal(final int gen, final ProbeLifecycle.Outcome outcome) {
        if (!lifecycle.finish(gen, outcome)) return;   // 过期/重复回调直接丢弃
        uiHandler.removeCallbacksAndMessages(null);
        persist();
        final java.util.Map<String, String> kv = parseOut();
        lastKv = kv;
        lastOutcome = outcome;
        renderTerminalUi(kv, outcome);
    }

    /** 渲染终态界面（幂等，可被 onResume 自愈重复调用） */
    private void renderTerminalUi(final java.util.Map<String, String> kv,
                                  final ProbeLifecycle.Outcome outcome) {
        if (lifecycle.isDestroyed()) return;
        showingProgress = false;
        final Scorer.Result r = Scorer.score(kv);

        if (consumeExportIntent()) {
            renderExportStatus(kv, r);
            return;
        }
        if (outcome == ProbeLifecycle.Outcome.TIMEOUT) {
            setContentView(Ui.status(this, "检测超时",
                    "部分数据源未在 " + (PROBE_DEADLINE_MS / 1000) + " 秒内返回，已保留已采集结果。",
                    "重试", () -> restartProbe()));
            return;
        }
        if (outcome == ProbeLifecycle.Outcome.FAILURE) {
            setContentView(Ui.status(this, "检测失败",
                    String.valueOf(kv.get("FATAL")),
                    "重试", () -> restartProbe()));
            return;
        }
        setContentView(Ui.result(this, kv, r,
                () -> export(kv, r),
                () -> restartProbe()));
    }

    private boolean consumeExportIntent() {
        if (!exportMode) return false;
        exportMode = false;
        return true;
    }

    /**
     * Activity 重建（旋转/被回收）后恢复尚未消费的开关（Codex P2）：
     * export 等在 onCreate 就被从 Intent 移除，若不保存，重建后会静默丢失。
     */
    private void restoreLaunchFlags(android.os.Bundle b) {
        if (b == null) return;
        if (b.getBoolean("pending_export", false)) exportMode = true;
        if (b.getBoolean("pending_sim_timeout", false)) simTimeout = true;
        if (b.getBoolean("pending_sim_fail", false)) simFail = true;
        if (b.getBoolean("pending_sim_recreate", false)) simRecreate = true;
    }

    @Override
    protected void onSaveInstanceState(android.os.Bundle b) {
        super.onSaveInstanceState(b);
        b.putBoolean("pending_export", exportMode);
        b.putBoolean("pending_sim_timeout", simTimeout);
        b.putBoolean("pending_sim_fail", simFail);
        b.putBoolean("pending_sim_recreate", simRecreate);
    }

    /** 读取并从 Intent 移除一次性开关（export / sim_timeout / sim_fail） */
    private void consumeLaunchFlags() {
        android.content.Intent it = getIntent();
        if (it == null) return;
        if (it.getBooleanExtra("export", false)) {
            exportMode = true;
            it.removeExtra("export");
        }
        if (it.getBooleanExtra("sim_timeout", false)) {
            simTimeout = true;
            it.removeExtra("sim_timeout");
        }
        if (it.getBooleanExtra("sim_fail", false)) {
            simFail = true;
            it.removeExtra("sim_fail");
        }
        if (it.getBooleanExtra("sim_recreate", false)) {
            simRecreate = true;
            it.removeExtra("sim_recreate");
        }
    }

    /** 无人值守导出也必须有终态界面（以前直接 return → 永久 loading） */
    private void renderExportStatus(final java.util.Map<String, String> kv, final Scorer.Result r) {
        if (lifecycle.isDestroyed()) return;
        exportFlow.begin();
        try {
            java.io.File zip = Report.export(this, kv, r);
            exportFlow.succeeded();
            android.util.Log.i(TAG, "EXPORT_OK " + zip.getAbsolutePath());
            setContentView(Ui.status(this, "导出完成", zip.getAbsolutePath(), "完成", null));
        } catch (Throwable t) {
            // 失败时保持 pending：重试直接重新导出，而不是重新检测（Codex P2）
            exportFlow.failed();
            android.util.Log.e(TAG, "EXPORT_ERR " + t, t);
            setContentView(Ui.status(this, "导出失败", t.toString(), "重试导出",
                    () -> renderExportStatus(kv, r)));
        }
    }

    private void restartProbe() {
        if (lifecycle.isDestroyed()) return;
        synchronized (lock) { out.setLength(0); }
        propCache = null;
        beginProbe();
    }

    private void export(java.util.Map<String, String> kv, Scorer.Result r) {
        if (lifecycle.isDestroyed()) return;
        try {
            java.io.File zip = Report.export(this, kv, r);
            new android.app.AlertDialog.Builder(this)
                    .setTitle("导出成功")
                    .setMessage("已导出：\n" + zip + "\n\n可直接用文件管理器取走。")
                    .setPositiveButton("知道了", null)
                    .show();
        } catch (Throwable t) {
            new android.app.AlertDialog.Builder(this)
                    .setTitle("导出失败").setMessage(t.toString())
                    .setPositiveButton("知道了", null).show();
        }
    }

    @Override
    public void onBackPressed() {
        if (lifecycle.isDestroyed()) return;
        if (lifecycle.isTerminal()) {
            setContentView(Ui.idle(this, this::beginProbe));
            return;
        }
        super.onBackPressed();
    }

    /**
     * 再次打开已存在的 Activity（launcher 复用任务栈）时自愈（#77）：
     * 若上次遗留 loading，必须重新进入待机或重新开始，不能停留在转圈页。
     */
    @Override
    protected void onNewIntent(android.content.Intent intent) {
        super.onNewIntent(intent);
        if (lifecycle.isDestroyed()) return;
        setIntent(intent);
        consumeLaunchFlags();
        if (lifecycle.isRunning()) return;
        if (intent != null && intent.getBooleanExtra("auto", false)) {
            restartProbe();
            return;
        }
        lifecycle.reset();
        showingProgress = false;
        setContentView(Ui.idle(this, this::beginProbe));
    }

    /** 兜底自愈：#77 —— 处于终态却仍停留在 loading 时，恢复为终态界面 */
    @Override
    protected void onResume() {
        super.onResume();
        if (showingProgress && lifecycle.isTerminal() && lastKv != null) {
            android.util.Log.w(TAG, "SELF_HEAL stale loading -> " + lastOutcome);
            renderTerminalUi(lastKv, lastOutcome);
        }
    }

    @Override
    protected void onDestroy() {
        // 必须先失效再清队列：worker 可能在清理之后才投递完成回调。
        lifecycle.destroy();
        uiHandler.removeCallbacksAndMessages(null);
        exportMode = false;
        exportFlow.reset();
        showingProgress = false;
        lastKv = null;
        // 不强行 interrupt 采集：让其释放自有资源，晚到结果由生命周期拒绝。
        super.onDestroy();
    }

    private volatile boolean showingProgress = false;
    private volatile java.util.Map<String, String> lastKv;
    private volatile ProbeLifecycle.Outcome lastOutcome = ProbeLifecycle.Outcome.SUCCESS;

    private void persist() {
        String payload = "===BEGIN===\n" + out + "===END===\n";
        for (File dir : new File[]{
                getExternalFilesDir(null),
                new File("/sdcard/Android/data/com.dsh.probe/files"),
                getFilesDir()}) {
            if (dir == null) continue;
            try {
                if (!dir.exists()) dir.mkdirs();
                File f = new File(dir, "probe.txt");
                try (FileOutputStream fos = new FileOutputStream(f)) {
                    fos.write(payload.getBytes("UTF-8"));
                }
                Log.i(TAG, "WROTE:" + f.getAbsolutePath());
            } catch (Throwable t) {
                Log.i(TAG, "WRITEFAIL:" + String.valueOf(dir) + " " + t.getClass().getSimpleName());
            }
        }
    }
}
