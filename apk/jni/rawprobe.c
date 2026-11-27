// rawprobe.c —— 用内联汇编直接发系统调用，绕过 libc 与 Java 层
// 目的：如果厂商在 Java/libc 层做过滤，这一层会看到未经过滤的真实结果。
#include <jni.h>
#include <string.h>
#include <stdio.h>
#include <stdint.h>
#include <sys/stat.h>

// aarch64 syscall numbers
#define SYS_openat      56
#define SYS_close       57
#define SYS_read        63
#define SYS_getdents64  61
#define SYS_uname      160
#define SYS_newfstatat  79
#define AT_FDCWD       -100
#define O_RDONLY        0
#define BUF 65536

static long rs(long n, long a, long b, long c, long d) {
    register long x8 __asm__("x8") = n;
    register long x0 __asm__("x0") = a;
    register long x1 __asm__("x1") = b;
    register long x2 __asm__("x2") = c;
    register long x3 __asm__("x3") = d;
    __asm__ volatile("svc #0"
                     : "+r"(x0)
                     : "r"(x8), "r"(x1), "r"(x2), "r"(x3)
                     : "memory");
    return x0;
}

static char g_buf[BUF];

// 返回读到的字节数；负数为 -errno
static long read_all(const char *path) {
    long fd = rs(SYS_openat, AT_FDCWD, (long) path, O_RDONLY, 0);
    if (fd < 0) return fd;
    long total = 0;
    while (total < BUF - 1) {
        long n = rs(SYS_read, fd, (long) (g_buf + total), BUF - 1 - total, 0);
        if (n <= 0) break;
        total += n;
    }
    rs(SYS_close, fd, 0, 0, 0);
    g_buf[total] = 0;
    return total;
}

static jstring jstr(JNIEnv *env, const char *s) {
    return (*env)->NewStringUTF(env, s);
}

JNIEXPORT jstring JNICALL
Java_com_dsh_probe_RawProbe_read(JNIEnv *env, jclass c, jstring jpath) {
    const char *path = (*env)->GetStringUTFChars(env, jpath, NULL);
    long n = read_all(path);
    jstring r;
    if (n < 0) {
        char err[128];
        snprintf(err, sizeof(err), "ERR:errno=%ld:%s", -n,
                 (-n == 2) ? "ENOENT" : (-n == 13) ? "EACCES" : (-n == 1) ? "EPERM" : "other");
        r = jstr(env, err);
    } else {
        r = jstr(env, g_buf);
    }
    (*env)->ReleaseStringUTFChars(env, jpath, path);
    return r;
}

JNIEXPORT jstring JNICALL
Java_com_dsh_probe_RawProbe_uname(JNIEnv *env, jclass c) {
    struct {
        char sysname[65];
        char nodename[65];
        char release[65];
        char version[65];
        char machine[65];
        char domainname[65];
    } u;
    memset(&u, 0, sizeof(u));
    long r = rs(SYS_uname, (long) &u, 0, 0, 0);
    if (r < 0) return jstr(env, "ERR:uname");
    char out[340];
    snprintf(out, sizeof(out), "%s|%s|%s|%s", u.sysname, u.nodename, u.release, u.machine);
    return jstr(env, out);
}

JNIEXPORT jstring JNICALL
Java_com_dsh_probe_RawProbe_list(JNIEnv *env, jclass c, jstring jpath) {
    const char *path = (*env)->GetStringUTFChars(env, jpath, NULL);
    long fd = rs(SYS_openat, AT_FDCWD, (long) path, O_RDONLY | 0x10000 /*O_DIRECTORY*/, 0);
    if (fd < 0) {
        char err[64];
        snprintf(err, sizeof(err), "ERR:errno=%ld", -fd);
        (*env)->ReleaseStringUTFChars(env, jpath, path);
        return jstr(env, err);
    }
    static char buf[8192];
    long n = rs(SYS_getdents64, fd, (long) buf, sizeof(buf), 0);
    rs(SYS_close, fd, 0, 0, 0);
    if (n <= 0) {
        (*env)->ReleaseStringUTFChars(env, jpath, path);
        return jstr(env, "ERR:empty");
    }
    // 建一个临时结果串：name1 name2 ...
    static char out[16384];
    int o = 0;
    long off = 0;
    while (off < n && o < (int) sizeof(out) - 80) {
        unsigned short reclen = *(unsigned short *) (buf + off + 16);
        const char *name = buf + off + 19;
        if (name[0] && !(name[0] == '.' && name[1] == 0)) {
            int l = snprintf(out + o, sizeof(out) - o, "%s ", name);
            if (l > 0) o += l;
        }
        off += reclen;
    }
    out[o] = 0;
    (*env)->ReleaseStringUTFChars(env, jpath, path);
    return jstr(env, out);
}

JNIEXPORT jstring JNICALL
Java_com_dsh_probe_RawProbe_stat(JNIEnv *env, jclass c, jstring jpath) {
    const char *path = (*env)->GetStringUTFChars(env, jpath, NULL);
    struct stat st;
    memset(&st, 0, sizeof(st));
    long r = rs(SYS_newfstatat, AT_FDCWD, (long) path, (long) &st, 0);
    (*env)->ReleaseStringUTFChars(env, jpath, path);
    if (r < 0) {
        char err[64];
        snprintf(err, sizeof(err), "ERR:errno=%ld", -r);
        return jstr(env, err);
    }
    char out[160];
    snprintf(out, sizeof(out), "mode=%o ino=%llu dev=%llu size=%lld",
             (unsigned) (st.st_mode & 07777),
             (unsigned long long) st.st_ino,
             (unsigned long long) st.st_dev,
             (long long) st.st_size);
    return jstr(env, out);
}
