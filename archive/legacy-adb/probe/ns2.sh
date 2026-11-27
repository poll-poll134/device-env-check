#!/system/bin/sh
echo "---MNT---";      readlink /proc/self/ns/mnt
echo "---LXC---";      grep -c lxcfs /proc/self/mounts
echo "---VER---";      cat /proc/version | cut -c1-60
echo "---UNAME---";    uname -r
echo "---DT---";       cat /proc/device-tree/model | tr -d '\000'
echo "---INPUT---";    grep -c rk805 /proc/bus/input/devices
echo "---CGROUP---";   cat /proc/self/cgroup | head -3
echo "---THERMAL---";  cat /sys/class/thermal/thermal_zone0/type
echo "---SU---";       ls /system/xbin/su 2>/dev/null || echo NONE
echo "---DEVCOUNT---"; ls /dev | wc -l
echo "---DEV---";      ls /dev | tr '\n' ' '
echo "---PRIVAPP---";  ls /system/priv-app 2>&1 | wc -l
echo "---PERMS---";    ls /system/etc/permissions 2>&1 | wc -l
echo "---PROPREL---";  getprop ro.build.version.release
echo "---PROPGPU---";  getprop persist.gpu.renderer
echo "---END---"
