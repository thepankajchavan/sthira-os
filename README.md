# Sthira OS (alpha)

**Sthira** (स्थिर) is Sanskrit for *stable*. Sthira OS is a free, privacy-first, India-first desktop built as a
**bootable container image (bootc)** on the Universal Blue / Fedora Kinoite base with KDE Plasma.

This repository is the whole OS. GitHub Actions builds it into a signed OS image and a bootable installer ISO.
Every PC that installs Sthira runs exactly the image this repository built. Updates are atomic, and you can roll
back to the previous version with one reboot.

> Status: **0.1 alpha**. It is for testing on spare PCs and VMs only, not for production machines.

## What's inside

| Area | What this alpha adds on top of the base |
|---|---|
| Base | `ghcr.io/ublue-os/kinoite-main:latest`: Fedora Kinoite (KDE Plasma 6) with codecs and the stock Fedora kernel, which works with Secure Boot |
| Branding | OS name "Sthira OS 0.1 Alpha", hostname `sthira`, Sthira wallpaper and icon, dark theme with teal accent on first login |
| India pack | DSC tokens (OpenSC, pcsc-lite, `pcscd` enabled), Indian-language typing (fcitx5 + m17n: InScript/phonetic), Noto + Lohit fonts for 10+ scripts, HP printer drivers (hplip) |
| Switch Kit | On first boot with internet: Firefox, LibreOffice, VLC, Okular, Gwenview, KCalc, Flatseal (app permissions), Bottles (Windows apps). Edit `system_files/usr/share/sthira/default-apps.list` |
| Compatibility check | The Sthira hardware checker is in the app menu as **Sthira Compatibility Check** |
| Updates | Atomic A/B image updates with rollback (`bootc` / `rpm-ostree`), staged automatically by the base image |

Where things live:

```
Containerfile                 the image definition (FROM base, then build.sh)
build_files/build.sh          packages, branding, services
system_files/                 files copied into the image as-is (/usr, /etc)
disk_config/                  settings for local VM disk builds (just build-qcow2)
disk_config/disk.toml         VM disk (qcow2/raw) settings
.github/workflows/build.yml       builds + signs + pushes the OS image (daily and on every push)
.github/workflows/build-iso.yml   builds the live/installer ISO with Titanoboa
live/                         the live-session + installer layer used only for the ISO
Justfile                      the same builds on your own Linux machine
```

## Build it on GitHub (recommended, free)

1. **Create the repository.** On GitHub create a new repository named exactly `sthira-os` under
   `thepankajchavan` (or change `REPO_ORGANIZATION` in `image-template.env` and the image path in
   `disk_config/iso.toml` to your organisation). Push this folder to it:
   ```bash
   git init -b main && git add . && git commit -m "Sthira OS 0.1 alpha"
   git remote add origin git@github.com:thepankajchavan/sthira-os.git
   git push -u origin main
   ```
2. **Create the signing key.** The image build signs every image and fails without a key. On any machine with
   [cosign](https://github.com/sigstore/cosign):
   ```bash
   COSIGN_PASSWORD="" cosign generate-key-pair
   ```
   Add the contents of `cosign.key` as a repository secret named **`SIGNING_SECRET`**
   (Settings → Secrets and variables → Actions). Commit **`cosign.pub`**. Never commit `cosign.key`; it is
   already in `.gitignore`.
3. **Allow Actions to publish.** Under Settings → Actions → General → Workflow permissions, choose
   **Read and write**.
4. **Build the OS image.** Pushing to `main` starts **Build container image**, which takes about 15 to 30
   minutes. The image appears under your GitHub profile → Packages as `sthira-os`. Make that package
   **public** so installers can pull it.
5. **Build the ISO.** Open Actions → **Build ISO** → Run workflow. When it finishes, download the
   `sthira-os-0.1-alpha-iso` artifact (ISO + SHA256SUMS). The ISO boots into a live Sthira desktop with an
   **Install to Hard Drive** icon. The OS image is embedded, so installing works **without internet**;
   after that, updates come from `ghcr.io/thepankajchavan/sthira-os`.

## Build it on your own Linux machine

You need Fedora, or any Linux with `podman` and `just`, about 40 GB of free disk, and root for the disk step.
```bash
just build            # builds localhost/sthira-os:latest
sudo just build-iso   # writes output/bootiso/install.iso
just run-vm-qcow2     # boots a test VM in your browser (needs qemu)
```

## Test it

- **In a VM (fastest):** boot `install.iso` in GNOME Boxes, virt-manager or VirtualBox with UEFI enabled,
  4 GB RAM and a 64 GB disk.
- **On a real PC:** write the ISO to a USB stick (Fedora Media Writer, Ventoy or `dd`). The installer
  **erases the disk you pick**, so use a spare PC or a spare disk.
- **On an existing Fedora Kinoite or Aurora PC:** switch to Sthira without reinstalling:
  ```bash
  sudo bootc switch ghcr.io/thepankajchavan/sthira-os:latest && systemctl reboot
  # back out any time:  sudo bootc rollback && systemctl reboot
  ```

Alpha test checklist (record the results in a GitHub issue per PC):

- [ ] Boots with Secure Boot **on**
- [ ] Installer finishes; disk encryption option works
- [ ] First login: dark theme, teal accent, Sthira wallpaper
- [ ] Wi-Fi, sound, camera, Bluetooth, suspend/resume (run **Sthira Compatibility Check**)
- [ ] Switch Kit apps appear within ~10 minutes of first boot with internet
- [ ] Hindi/Marathi typing: System Settings → Input Method → add *m17n: mr-inscript* or *hi-inscript*
- [ ] ePass2003 token visible: `pkcs11-tool --list-slots`
- [ ] Update + rollback: `sudo bootc upgrade`, reboot, then `sudo bootc rollback`, reboot

## Roadmap after 0.1

- 0.2: Sthira look-and-feel package (Windows-style panel, Start button icon, login and boot splash), Sthira
  welcome app, Tally Wine profile
- 0.3: NVIDIA edition, Canon CAPT printer driver, fleet-console agent (FleetDM), update rings
- 0.4: own Secure Boot shim review, Indian mirror for the image, Server edition (CentOS Stream 10 bootc)

## Credits

Built on [Universal Blue](https://universal-blue.org) and its
[image-template](https://github.com/ublue-os/image-template), Fedora Kinoite and KDE Plasma.
Licensed under Apache-2.0 (see `LICENSE`).
