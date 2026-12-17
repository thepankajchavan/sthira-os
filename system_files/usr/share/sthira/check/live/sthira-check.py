#!/usr/bin/env python3
"""Sthira OS live compatibility test.

Run this from a live Linux session booted from the Sthira USB stick
(for example Fedora KDE Plasma Live). It looks at the drivers that are
actually running on this PC, writes an HTML report to SthiraCheck/reports
and changes nothing on the PC's disks.

    python3 sthira-check.py              # quick test
    python3 sthira-check.py --interactive  # also asks you to confirm sound
    python3 sthira-check.py --out DIR --no-open --sys-root DIR (testing)

Needs only Python 3 (standard library). lspci, lsusb, nmcli, lpstat and
journalctl are used when present.
"""
import argparse, datetime, glob, json, os, re, shutil, socket, subprocess, sys

KIT_VERSION = "1.0.0"
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
SYS = "/"
IPU = {"9a19", "9a39", "465d", "462e", "a75d", "7d19", "645d", "a71d"}
FP_VENDORS = {"27c6", "06cb", "138a", "04f3", "10a5", "1c7a"}
ID_NAMES = re.compile(r"Mantra|MFS ?1[01]0|Morpho|MSO ?1300|IDEMIA|Startek|FM220|SecuGen|Precision PB|Evolute|Tatvik|Aratek|ePass|Feitian|ProxKey|mToken|HyperPKI|Watchdata|SafeNet|eToken|Longmai|Trust ?Key", re.I)


def P(*parts):
    return os.path.join(SYS, *[p.lstrip("/") for p in parts])


def rd(path, default=""):
    try:
        with open(path, "r", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return default


def run(cmd, timeout=15):
    if not shutil.which(cmd[0]):
        return ""
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except Exception:
        return ""


def say(t):
    print("  " + t, flush=True)


# ---------------- machine ----------------
def machine():
    dmi = P("sys/class/dmi/id")
    cpu = ""
    flags = set()
    for line in rd(P("proc/cpuinfo")).splitlines():
        if not cpu and line.startswith("model name"):
            cpu = line.split(":", 1)[1].strip()
        if not flags and line.startswith("flags"):
            flags = set(line.split(":", 1)[1].split())
    mem_kb = 0
    m = re.search(r"MemTotal:\s+(\d+)", rd(P("proc/meminfo")))
    if m:
        mem_kb = int(m.group(1))
    disks = []
    for b in sorted(glob.glob(P("sys/block/*"))):
        n = os.path.basename(b)
        if re.match(r"(loop|ram|zram|sr|dm-|md|fd)", n):
            continue
        size = int(rd(os.path.join(b, "size"), "0") or 0) * 512
        if size < 1e9:
            continue
        rem = rd(os.path.join(b, "removable"), "0") == "1"
        usb = "usb" in os.path.realpath(b)
        disks.append({
            "name": n,
            "model": rd(os.path.join(b, "device/model")) or n,
            "size_gb": round(size / 1e9),
            "type": ("NVMe SSD" if n.startswith("nvme") else ("HDD" if rd(os.path.join(b, "queue/rotational")) == "1" else "SSD")) + (" (USB)" if usb or rem else ""),
            "external": usb or rem,
        })
    osr = dict(re.findall(r'^(\w+)="?([^"\n]*)"?', rd(P("etc/os-release")), re.M))
    return {
        "manufacturer": rd(os.path.join(dmi, "sys_vendor")),
        "model": (rd(os.path.join(dmi, "product_name")) + " " + rd(os.path.join(dmi, "product_version"))).strip(),
        "cpu": re.sub(r"\s+", " ", cpu),
        "cores": os.cpu_count(),
        "ram_gb": round(mem_kb / 1048576 + 0.5) if mem_kb else 0,
        "os": "Live session: " + osr.get("PRETTY_NAME", "Linux") + " · kernel " + os.uname().release,
        "disks": [d for d in disks if not d["external"]] or disks,
        "_flags": sorted(flags),
        "_all_disks": disks,
    }


# ---------------- PCI ----------------
def pci_names():
    names = {}
    for line in run(["lspci", "-mm"]).splitlines():
        m = re.match(r'(\S+) "([^"]*)" "([^"]*)" "([^"]*)"', line)
        if m:
            names[m.group(1)] = f"{m.group(3)} {m.group(4)}".strip()
    return names


def pci_category(cls, ven, dev):
    c = cls[:4]
    if c in ("0300", "0302", "0380"):
        return "display"
    if c == "0200":
        return "ethernet"
    if c == "0280":
        return "wifi"
    if c in ("0401", "0403"):
        return "audio"
    if c == "0480":
        return "camera" if ven == "8086" and dev in IPU else "other"
    if c.startswith("01"):
        return "storage"
    if c == "0c03":
        return "usbctl"
    if c == "0d11":
        return "bluetooth"
    return "other"


def sound_cards():
    t = rd(P("proc/asound/cards"))
    return 0 if (not t or "no soundcards" in t) else len(re.findall(r"^\s*\d+ \[", t, re.M))


def pci_devices():
    names = pci_names()
    out = []
    cards = sound_cards()
    for d in sorted(glob.glob(P("sys/bus/pci/devices/*"))):
        addr = os.path.basename(d)
        ven = rd(os.path.join(d, "vendor")).replace("0x", "").lower()
        dev = rd(os.path.join(d, "device")).replace("0x", "").lower()
        cls = rd(os.path.join(d, "class")).replace("0x", "").lower()
        cat = pci_category(cls, ven, dev)
        drv_link = os.path.join(d, "driver")
        drv = os.path.basename(os.path.realpath(drv_link)) if os.path.exists(drv_link) else ""
        name = names.get(addr.split(":", 1)[1] if addr.count(":") == 2 else addr, "") or names.get(addr, "") or f"PCI device {ven}:{dev}"
        obs = None
        if cat != "other":
            if not drv and ((ven == "10de" and cat == "display") or (ven == "14e4" and cat == "wifi")):
                obs = {"working": None, "driver": "", "detail": "No open driver loaded in live mode; Sthira installs the vendor driver from its driver pack."}
            elif not drv:
                obs = {"working": False, "driver": "", "detail": "No driver loaded in live mode."}
            elif cat == "wifi":
                ifs = [os.path.basename(x) for x in glob.glob(os.path.join(d, "net/*")) if os.path.isdir(os.path.join(x, "wireless")) or os.path.exists(os.path.join(x, "phy80211"))]
                obs = {"working": bool(ifs), "driver": drv, "detail": (f"Driver {drv} loaded; wireless interface {', '.join(ifs)} is up." if ifs else f"Driver {drv} loaded but no wireless interface appeared (often missing firmware).")}
            elif cat == "audio":
                obs = {"working": cards > 0, "driver": drv, "detail": f"Driver {drv} loaded; {cards} sound card(s) found." if cards else f"Driver {drv} loaded but no sound card was created."}
            elif cat == "display" and drv == "nouveau":
                obs = {"working": True, "driver": drv, "detail": "Working with the open nouveau driver. Install the NVIDIA driver pack for full speed."}
            elif cat == "camera":
                obs = {"working": None, "driver": drv, "detail": f"Driver {drv} loaded; open the Camera app to confirm a picture."}
            else:
                obs = {"working": True, "driver": drv, "detail": f"Driver {drv} loaded and active."}
        out.append({"bus": "pci", "vendor": ven, "device": dev, "category": cat, "name": name, "observed": obs})
    return out


# ---------------- USB ----------------
def usb_devices():
    out = []
    for d in sorted(glob.glob(P("sys/bus/usb/devices/*"))):
        if not os.path.exists(os.path.join(d, "idVendor")):
            continue
        ven = rd(os.path.join(d, "idVendor")).lower()
        dev = rd(os.path.join(d, "idProduct")).lower()
        if rd(os.path.join(d, "bDeviceClass")) == "09":
            continue  # hubs
        name = " ".join(x for x in (rd(os.path.join(d, "manufacturer")), rd(os.path.join(d, "product"))) if x) or f"USB device {ven}:{dev}"
        intfs = []
        for i in glob.glob(d + ":*"):
            ic = rd(os.path.join(i, "bInterfaceClass")).lower()
            sc = rd(os.path.join(i, "bInterfaceSubClass")).lower()
            pr = rd(os.path.join(i, "bInterfaceProtocol")).lower()
            dl = os.path.join(i, "driver")
            intfs.append((ic, sc, pr, os.path.basename(os.path.realpath(dl)) if os.path.exists(dl) else ""))
        classes = {x[0] for x in intfs}
        cat = None
        if ven in FP_VENDORS and not classes & {"0e", "e0", "01", "03"}:
            cat = "biometric"
        elif "0e" in classes:
            cat = "camera"
        elif any(x[0] == "e0" and x[1] == "01" and x[2] == "01" for x in intfs):
            cat = "bluetooth"
        elif "0b" in classes:
            cat = "smartcard"
        elif "07" in classes:
            cat = "printer_usb"
        elif "01" in classes and "03" not in classes:
            cat = "audio"
        elif ID_NAMES.search(name):
            cat = "other"
        if not cat:
            continue
        drivers = sorted({x[3] for x in intfs if x[3] and x[3] != "usbfs"})
        obs = None
        if cat == "camera":
            ok = bool(drivers) and bool(glob.glob(P("dev/video*")))
            obs = {"working": ok, "driver": ", ".join(drivers), "detail": "Camera driver loaded; open the Camera app to see the picture." if ok else "No camera driver loaded."}
        elif cat == "bluetooth":
            ok = bool(glob.glob(P("sys/class/bluetooth/hci*")))
            obs = {"working": ok, "driver": ", ".join(drivers), "detail": "Bluetooth adapter is up." if ok else "Bluetooth adapter did not start (often missing firmware)."}
        elif cat == "audio":
            obs = {"working": bool(drivers), "driver": ", ".join(drivers), "detail": "USB audio device active." if drivers else "No driver loaded."}
        elif cat == "biometric":
            obs = {"working": None, "driver": "libfprint", "detail": "Fingerprint readers have no kernel driver; open System Settings > Users > Fingerprint to test enrolment."}
        if cat == "printer_usb":
            cat = "printer"
        out.append({"bus": "usb" if cat != "printer" else "printer", "vendor": ven if cat != "printer" else "", "device": dev if cat != "printer" else "", "category": cat, "name": name, "observed": obs})
    return out


def printers(existing):
    out = []
    names = {d["name"].lower() for d in existing}
    for line in run(["lpstat", "-v"]).splitlines():
        m = re.match(r"device for (\S+):\s*(\S+)", line)
        if m and m.group(1).lower() not in names:
            out.append({"bus": "printer", "vendor": "", "device": "", "category": "printer", "name": m.group(1).replace("_", " "), "observed": {"working": True, "driver": "CUPS", "detail": "Printer queue is set up; print a test page to confirm."}})
    return out


# ---------------- checks ----------------
def checks(mach, devices, interactive):
    c = []
    flags = set(mach.get("_flags", []))
    if flags:
        v2 = {"cx16", "lahf_lm", "popcnt", "sse4_1", "sse4_2", "ssse3"} <= flags
        v3 = v2 and {"avx", "avx2", "bmi1", "bmi2", "f16c", "fma", "movbe"} <= flags
        c.append({"title": "Processor level", "status": "pass" if "lm" in flags else "fail",
                  "detail": ("64-bit (x86-64)" + (", x86-64-v3" if v3 else (", x86-64-v2" if v2 else "")) + ". " +
                             ("Desktop and Server editions supported." if v3 else "Desktop edition supported. The Server edition (EL10 base) needs x86-64-v3 (AVX2)."))
                  if "lm" in flags else "Sthira needs a 64-bit processor."})
    ram = mach.get("ram_gb", 0)
    if ram:
        st = "pass" if ram >= 4 else ("warn" if ram >= 2 else "fail")
        c.append({"title": "Memory", "status": st, "detail": f"{ram} GB. " + ("Local AI needs 8 GB or more." if ram < 8 else "Enough for every profile, including local AI.") if ram >= 4 else f"{ram} GB: use the Lightweight profile." if ram >= 2 else f"{ram} GB is below the 2 GB minimum."})
    internal = [d for d in mach.get("_all_disks", []) if not d["external"]]
    c.append({"title": "Internal disk visible", "status": "pass" if internal else "fail",
              "detail": ", ".join(f'{d["model"]} {d["size_gb"]} GB' for d in internal) if internal else "No internal disk found. If the PC uses Intel RST/VMD, set storage mode to AHCI in the BIOS (save the BitLocker key first)."})
    efi = os.path.isdir(P("sys/firmware/efi"))
    c.append({"title": "UEFI firmware", "status": "pass" if efi else "warn", "detail": "Booted in UEFI mode." if efi else "Booted in legacy BIOS mode: Secure Boot and TPM disk unlock are unavailable."})
    sb = glob.glob(P("sys/firmware/efi/efivars/SecureBoot-*"))
    if sb:
        try:
            on = open(sb[0], "rb").read()[-1] == 1
            c.append({"title": "Secure Boot", "status": "pass" if on else "info", "detail": "On, and the live system booted with it on." if on else "Off. Works either way; turn it on later for extra protection."})
        except OSError:
            pass
    tv = rd(P("sys/class/tpm/tpm0/tpm_version_major"))
    c.append({"title": "TPM 2.0", "status": "pass" if tv == "2" else "info", "detail": "TPM 2.0 found: automatic encrypted-disk unlock available." if tv == "2" else ("TPM " + tv + "." if tv else "No TPM found; disk encryption still works with a password.")})
    ms = rd(P("sys/power/mem_sleep"))
    if ms:
        c.append({"title": "Sleep (suspend)", "status": "pass", "detail": "Supported modes: " + ms.replace("[", "").replace("]", " (default)")})
    for bat in glob.glob(P("sys/class/power_supply/BAT*")):
        full = rd(os.path.join(bat, "energy_full")) or rd(os.path.join(bat, "charge_full"))
        design = rd(os.path.join(bat, "energy_full_design")) or rd(os.path.join(bat, "charge_full_design"))
        cap = rd(os.path.join(bat, "capacity"))
        if full and design and int(design) > 0:
            h = round(100 * int(full) / int(design))
            c.append({"title": "Battery", "status": "pass" if h >= 60 else "warn", "detail": f"Detected, {cap}% charged, health {h}% of original capacity."})
        else:
            c.append({"title": "Battery", "status": "pass", "detail": f"Detected, {cap}% charged."})
        break
    inp = rd(P("proc/bus/input/devices"))
    if re.search(r"touchpad|trackpad", inp, re.I):
        c.append({"title": "Touchpad", "status": "pass", "detail": "Touchpad detected; gestures handled by libinput."})
    if shutil.which("nmcli"):
        ssids = [s for s in run(["nmcli", "-t", "-f", "SSID", "dev", "wifi", "list", "--rescan", "yes"], timeout=25).splitlines() if s.strip()]
        if any(d["category"] == "wifi" for d in devices):
            c.append({"title": "Wi-Fi networks visible", "status": "pass" if ssids else "warn", "detail": f"{len(set(ssids))} networks in range." if ssids else "No networks found. Check the Wi-Fi switch, or the adapter needs firmware."})
    log = run(["journalctl", "-k", "-b", "--no-pager", "-q"]) or run(["dmesg"])
    fw = sorted(set(re.findall(r"(?:Direct firmware load for|firmware: failed to load) (\S+)", log)))
    if fw:
        c.append({"title": "Missing firmware", "status": "warn", "detail": "The kernel asked for firmware that is not on the live image: " + ", ".join(fw[:8]) + ". Sthira's firmware pack usually includes these."})
    if interactive and sound_cards():
        player = shutil.which("pw-play") or shutil.which("paplay") or shutil.which("aplay")
        snd = next(iter(glob.glob(P("usr/share/sounds/freedesktop/stereo/complete.oga")) + glob.glob(P("usr/share/sounds/alsa/Front_Center.wav"))), None)
        if player and snd:
            input("\n  Sound test: turn the volume up and press Enter...")
            subprocess.run([player, snd], capture_output=True)
            ans = input("  Did you hear a sound? [y/n] ").strip().lower()
            c.append({"title": "Speakers (your test)", "status": "pass" if ans.startswith("y") else "fail", "detail": "You heard the test sound." if ans.startswith("y") else "No sound heard. Try headphones; some laptops need a newer SOF firmware."})
    return c


def main():
    global SYS
    ap = argparse.ArgumentParser(description="Sthira OS live compatibility test")
    ap.add_argument("--interactive", "-i", action="store_true", help="ask you to confirm sound")
    ap.add_argument("--out", help="folder for the report")
    ap.add_argument("--no-open", action="store_true")
    ap.add_argument("--sys-root", default="/", help=argparse.SUPPRESS)
    a = ap.parse_args()
    SYS = a.sys_root
    print("\n  Sthira OS live compatibility test")
    print("  Nothing on this PC's disks is changed. Nothing is sent over the network.\n")
    say("Reading system information...")
    mach = machine()
    say("Checking devices and drivers...")
    devs = pci_devices() + usb_devices()
    devs += printers(devs)
    say("Running system checks...")
    ck = checks(mach, devs, a.interactive)
    hw = open(os.path.join(DATA, "compat-hardware.json"), encoding="utf-8").read()
    apdb = open(os.path.join(DATA, "compat-apps.json"), encoding="utf-8").read()
    tpl = open(os.path.join(DATA, "report-template.html"), encoding="utf-8").read()
    mach_out = {k: v for k, v in mach.items() if not k.startswith("_")}
    report = {"tool": "live", "kit_version": KIT_VERSION, "rules_version": json.loads(hw).get("version"),
              "generated": datetime.datetime.now().strftime("%d %b %Y, %H:%M"),
              "machine": mach_out, "devices": devs, "apps": [], "data": [], "checks": ck}
    js = json.dumps(report, ensure_ascii=False)
    safe = lambda t: t.replace("</", "<\\/").replace("<!--", "<\\!--")
    html = tpl.replace("__STHIRA_DATA__", safe(js)).replace("__STHIRA_HW__", safe(hw)).replace("__STHIRA_APPS__", safe(apdb))
    out = a.out or os.path.join(ROOT, "reports")
    try:
        os.makedirs(out, exist_ok=True)
        t = os.path.join(out, "sthira-write-test.tmp")
        open(t, "w").write("x"); os.remove(t)
    except OSError:
        out = os.path.expanduser("~")
    host = re.sub(r"[^A-Za-z0-9-]", "", (mach_out.get("model") or socket.gethostname()).replace(" ", "-"))[:40] or "pc"
    base = os.path.join(out, f"{host}-live-{datetime.datetime.now():%Y%m%d-%H%M}")
    open(base + ".html", "w", encoding="utf-8").write(html)
    open(base + ".json", "w", encoding="utf-8").write(js)
    print(f"\n  Report saved: {base}.html\n")
    if not a.no_open and shutil.which("xdg-open"):
        subprocess.Popen(["xdg-open", base + ".html"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
