#!/system/bin/sh
# 严格 App 视角探针：在 uid=10xxx + u:r:untrusted_app:s0 下运行
# 输出格式：###KEY 换行 VALUE，便于解析

p() { printf '%s\n' "$1"; }

p "###ID"; id 2>&1
p "###SELINUX"; getenforce 2>&1

p "###PROC_VERSION"; cat /proc/version 2>&1
p "###DT_MODEL"; cat /proc/device-tree/model 2>&1 | tr -d '\000'
p "###DT_COMPAT"; cat /proc/device-tree/compatible 2>&1 | tr -d '\000' | tr '\000' ' '
p "###DT_SERIAL"; cat /proc/device-tree/serial-number 2>&1 | tr -d '\000'
p "###MOUNTS_LXC"; grep -c lxcfs /proc/self/mounts 2>&1
p "###MOUNTS_HEAD"; grep -m2 lxcfs /proc/self/mounts 2>&1
p "###CGROUP_SYSTEMD"; grep -c systemd /proc/self/cgroup 2>&1
p "###INPUT_RK805"; grep -c rk805 /proc/bus/input/devices 2>&1
p "###INPUT_NAMES"; grep '^N: Name' /proc/bus/input/devices 2>&1 | head -4
p "###THERMAL_TYPE"; cat /sys/class/thermal/thermal_zone0/type 2>&1
p "###THERMAL_TEMP"; cat /sys/class/thermal/thermal_zone0/temp 2>&1
p "###CMDLINE"; cat /proc/cmdline 2>&1
p "###UPTIME"; cat /proc/uptime 2>&1
p "###BTIME"; grep btime /proc/stat 2>&1
p "###CPUINFO_CORES"; grep -c ^processor /proc/cpuinfo 2>&1
p "###CPUINFO_PART"; grep -m2 'CPU part' /proc/cpuinfo 2>&1

p "###DEV_COUNT"; ls /dev 2>/dev/null | wc -l
p "###DEV_LIST"; ls /dev 2>/dev/null | tr '\n' ' '
p "###DEV_LOOP"; ls /dev 2>/dev/null | grep -c '^loop'
p "###DEV_BOARD"; ls /dev 2>/dev/null | grep -cE 'mpp_service|^rga$|mma8452|^tee0$|^ve$'

p "###SU"; ls -lZ /system/xbin/su 2>&1
p "###SU_TEST"; test -e /system/xbin/su && echo EXISTS || echo NONE
p "###PRIVAPP"; ls /system/priv-app 2>&1 | tr '\n' ' '
p "###PERMS"; ls /system/etc/permissions 2>&1 | tr '\n' ' '
p "###BACKLIGHT"; ls /sys/class/backlight 2>&1 | tr '\n' ' '
p "###SND"; ls /dev/snd 2>&1 | tr '\n' ' '
p "###POWER"; ls /sys/class/power_supply 2>&1 | tr '\n' ' '
p "###LEDS"; ls /sys/class/leds 2>&1 | tr '\n' ' '
p "###DRI"; ls /dev/dri 2>&1 | tr '\n' ' '

p "###GETPROP_RELEASE"; getprop ro.build.version.release 2>&1
p "###GETPROP_FP"; getprop ro.build.fingerprint 2>&1
p "###GETPROP_GPU"; getprop persist.gpu.renderer 2>&1
p "###GETPROP_ROCHIP"; getprop ro.hardware 2>&1
p "###GETPROP_VSIM"; getprop 2>/dev/null | grep -c 'persist.radio.vsim'
p "###GETPROP_VSIM_SAMPLE"; getprop 2>/dev/null | grep -m1 'persist.radio.vsim.dbg.imei'

p "###PM_TEST"; pm list packages 2>&1 | head -3
p "###DUMPSYS_TEST"; dumpsys SurfaceFlinger 2>&1 | head -3
p "###SETTINGS_TEST"; settings get global device_name 2>&1
p "###SVC_TEST"; service list 2>&1 | head -2
p "###WM_TEST"; wm size 2>&1 | head -2

p "###END"
