#!/system/bin/sh
set -eu

stage=/tmp/sleepyhead-wlan-vendor
vendor=/dev/block/mapper/vendor
firmware=/etc/firmware/qca6390
config=/vendor/firmware/wlan

# Read the installed handset vendor image without replaying an ext4 journal.
# Copy only the WLAN files into the recovery ramdisk for ueventd and the driver.
if [ ! -r "$firmware/amss20.bin" ] || [ ! -r "$firmware/m3.bin" ]; then
    mkdir -p "$stage"
    if ! mount -t erofs -o ro "$vendor" "$stage"; then
        mount -t ext4 -o ro,noload "$vendor" "$stage"
    fi
    trap 'umount "$stage"' EXIT
    mkdir -p "$firmware" "$config"
    for blob in amss20.bin bdwlan.elf bdwlan.elf1 bdwlan.elf2 m3.bin; do
        cp "$stage/firmware/qca6390/$blob" "$firmware/$blob"
    done
    if [ -r "$stage/firmware/qca6390/regdb.bin" ]; then
        cp "$stage/firmware/qca6390/regdb.bin" "$firmware/regdb.bin"
    fi
    cp "$stage/firmware/wlan/qcom_cfg.ini" "$config/qcom_cfg.ini"
    umount "$stage"
    trap - EXIT
fi

# Use the stable MAC already prepared by the recovery when available.
if [ -r /etc/firmware/wlan/qca_cld/wlan_mac.bin ]; then
    cp /etc/firmware/wlan/qca_cld/wlan_mac.bin /etc/firmware/wlan/wlan_mac.bin
fi
if [ ! -e /sys/class/net/wlan0 ]; then
    printf '1\n' >/sys/devices/platform/qcom,cnss-qca6390/fs_ready
    printf '1\n' >/sys/kernel/boot_wlan/boot_wlan
fi

# The PCIe firmware can still be initializing when boot_wlan returns.
attempts=0
while [ ! -e /sys/class/net/wlan0 ] && [ "$attempts" -lt 60 ]; do
    sleep 0.2
    attempts=$((attempts + 1))
done
test -e /sys/class/net/wlan0
mkdir -p /tmp/recovery/sockets
chown 1010:1010 /tmp/recovery/sockets
chmod 0750 /tmp/recovery/sockets
setprop sys.aera.wlan.prepared 1
