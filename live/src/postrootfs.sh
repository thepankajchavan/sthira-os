#!/usr/bin/env bash
# Sthira installer (Anaconda) and live-session settings.
set -exo pipefail
source /etc/os-release
IMAGE="${STHIRA_IMAGE:?}"
IMAGE_NOTAG="${IMAGE%:*}"
TAG="${IMAGE##*:}"

dnf -y versionlock clear || :

# Anaconda Web UI runs in Firefox inside the live session
dnf install -y --allowerasing firefox anaconda-live libblockdev-btrfs libblockdev-lvm libblockdev-dm
mkdir -p /var/lib/rpm-state

# Installer profile: Btrfs with compression, no root password page, no network page
mkdir -p /etc/anaconda/profile.d
cat >/etc/anaconda/profile.d/sthira.conf <<CONF
# Anaconda profile for Sthira OS
[Profile]
profile_id = sthira

[Profile Detection]
os_id = ${ID}

[Network]
default_on_boot = FIRST_WIRED_WITH_LINK

[Bootloader]
efi_dir = fedora
menu_auto_hide = True

[Storage]
default_scheme = BTRFS
btrfs_compression = zstd:1
default_partitioning =
    /     (min 1 GiB, max 70 GiB)
    /home (min 500 MiB, free 50 GiB)
    /var  (btrfs)

[User Interface]
hidden_spokes =
    NetworkSpoke
    PasswordSpoke
hidden_webui_pages =
    root-password
    network

[Localization]
use_geolocation = False
CONF

# Install the embedded image (offline), then point updates at the registry
mkdir -p /usr/share/anaconda/post-scripts
cat >>/usr/share/anaconda/interactive-defaults.ks <<KS

ostreecontainer --url=${IMAGE} --transport=containers-storage --no-signature-verification
%include /usr/share/anaconda/post-scripts/sthira-update-source.ks
KS

cat >/usr/share/anaconda/post-scripts/sthira-update-source.ks <<KS
%post --erroronfail --log=/tmp/sthira-update-source.log
# Future updates come from the Sthira registry image
sed -i 's|container-image-reference=.*|container-image-reference=ostree-unverified-registry:${IMAGE_NOTAG}:${TAG}|' /ostree/deploy/default/deploy/*.origin
%end
KS

# Nothing should update or install apps inside the live session itself
for s in sthira-default-apps.service rpm-ostreed-automatic.timer uupd.timer \
         rpm-ostree-countme.service bootloader-update.service ublue-system-setup.service; do
    systemctl disable "$s" 2>/dev/null || :
done
for s in ublue-flatpak-manager.service ublue-user-setup.service podman-auto-update.timer; do
    systemctl --global disable "$s" 2>/dev/null || :
done
