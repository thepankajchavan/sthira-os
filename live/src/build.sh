#!/usr/bin/bash
# Turns the Sthira OS image into a live system with an installer.
# Based on the Titanoboa examples (github.com/ublue-os/titanoboa/tree/main/examples).
set -exo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
IMAGE="${STHIRA_IMAGE:-ghcr.io/thepankajchavan/sthira-os:latest}"

mkdir -p "$(realpath /root)"
mount -o remount,rw /proc/sys || :

# Embed the OS image so the ISO installs without internet
podman pull "$IMAGE"

dnf install -y jq

# Live boot support in the initramfs
dnf install -y dracut-live
kernel=$(kernel-install list --json pretty | jq -r '.[] | select(.has_kernel == true) | .version')
DRACUT_NO_XATTR=1 dracut -v --force --zstd --reproducible --no-hostonly \
    --add "dmsquash-live dmsquash-live-autooverlay" \
    "/usr/lib/modules/${kernel}/initramfs.img" "${kernel}"

# Live session (auto-login to KDE as liveuser)
dnf install -y livesys-scripts
sed -i "s/^livesys_session=.*/livesys_session=kde/" /etc/sysconfig/livesys
systemctl enable livesys.service livesys-late.service

# Installer and live-session tweaks
STHIRA_IMAGE="$IMAGE" "$SCRIPT_DIR/postrootfs.sh"

# What the ISO builder needs for UEFI boot
dnf install -y grub2-efi-x64-cdboot xorriso isomd5sum
mkdir -p /boot/efi
cp -av /usr/lib/efi/*/*/EFI /boot/efi/
cp -v /boot/efi/EFI/fedora/grubx64.efi /boot/efi/EFI/BOOT/fbx64.efi

# India-first default time zone for the live session
rm -f /etc/localtime
systemd-firstboot --timezone Asia/Kolkata

# ostree needs more temporary space than /run offers in a live session
rm -rf /var/tmp || :
mkdir -p /var/tmp
cat >/etc/systemd/system/var-tmp.mount <<'UNIT'
[Unit]
Description=Larger tmpfs for /var/tmp on the live system

[Mount]
What=tmpfs
Where=/var/tmp
Type=tmpfs
Options=size=50%%,nr_inodes=1m,x-systemd.graceful-option=usrquota

[Install]
WantedBy=local-fs.target
UNIT
systemctl enable var-tmp.mount

# ISO label and boot menu
mkdir -p /usr/lib/bootc-image-builder
cp "$SCRIPT_DIR/iso.yaml" /usr/lib/bootc-image-builder/iso.yaml

dnf clean all
