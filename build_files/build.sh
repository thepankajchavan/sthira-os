#!/bin/bash
# Sthira OS image build. Runs inside the Containerfile build (as root).
set -ouex pipefail

# 1. Sthira files: branding, wallpaper, first-boot services, compatibility checker
cp -avf "/ctx/system_files"/. /
chmod 0755 /usr/libexec/sthira/*

# 2. India pack + tools (Fedora repos). --skip-unavailable keeps the build
#    going if a package is renamed; check the build log for "No match".
dnf5 install -y --skip-unavailable \
  opensc pcsc-lite pcsc-lite-ccid nss-tools \
  fcitx5 fcitx5-m17n fcitx5-qt fcitx5-gtk kcm-fcitx5 m17n-db \
  google-noto-sans-devanagari-fonts google-noto-serif-devanagari-fonts \
  google-noto-sans-gujarati-fonts google-noto-sans-gurmukhi-fonts \
  google-noto-sans-bengali-fonts google-noto-sans-tamil-fonts \
  google-noto-sans-telugu-fonts google-noto-sans-kannada-fonts \
  google-noto-sans-malayalam-fonts google-noto-sans-oriya-fonts \
  lohit-marathi-fonts lohit-devanagari-fonts \
  hplip cups-filters \
  pciutils usbutils python3

# 3. Branding: keep ID=fedora so updates and tools keep working; change the
#    names people see.
sed -i \
  -e 's/^NAME=.*/NAME="Sthira OS"/' \
  -e 's/^PRETTY_NAME=.*/PRETTY_NAME="Sthira OS 0.1 Alpha"/' \
  -e 's/^DEFAULT_HOSTNAME=.*/DEFAULT_HOSTNAME="sthira"/' \
  /usr/lib/os-release
grep -q '^DEFAULT_HOSTNAME=' /usr/lib/os-release || echo 'DEFAULT_HOSTNAME="sthira"' >> /usr/lib/os-release
grep -q '^VARIANT=' /usr/lib/os-release && sed -i 's/^VARIANT=.*/VARIANT="Desktop Alpha"/' /usr/lib/os-release || echo 'VARIANT="Desktop Alpha"' >> /usr/lib/os-release

# 4. Services
systemctl enable pcscd.socket            # DSC tokens and smart cards
systemctl enable sthira-default-apps.service   # installs the Switch Kit apps on first boot

# 5. Clean package-manager state so 'bootc container lint' stays clean
dnf5 clean all
rm -rf /var/lib/dnf /run/dnf
