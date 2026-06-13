"""
Comprehensive device info collector for DroidDash.
Collects maximum available information about device, SIM, network, and system.
"""
import subprocess
import sys
import json
import re


def adb(serial, *args):
    """Execute ADB command and return output."""
    result = subprocess.run(
        ["adb", "-s", serial, *args],
        capture_output=True,
        text=True,
        timeout=30
    )
    return result.stdout.strip(), result.stderr.strip(), result.returncode


def shell(serial, *args):
    """Execute ADB shell command."""
    stdout, stderr, code = adb(serial, "shell", *args)
    return stdout, stderr, code


def getprop(serial, key):
    """Get system property."""
    out, _, _ = shell(serial, "getprop", key)
    return out


def check_root(serial):
    """Check if device has root access."""
    print(f"[{serial}] Checking root access...")
    out, err, code = shell(serial, "su", "-c", "id")
    has_root = code == 0 and "uid=0" in out
    print(f"[{serial}] Root: {'YES' if has_root else 'NO'}")
    return has_root


def get_device_basic(serial):
    """Get basic device information."""
    print(f"\n[{serial}] === DEVICE INFO ===")

    info = {
        "manufacturer": getprop(serial, "ro.product.manufacturer"),
        "brand": getprop(serial, "ro.product.brand"),
        "model": getprop(serial, "ro.product.model"),
        "device": getprop(serial, "ro.product.device"),
        "board": getprop(serial, "ro.product.board"),
        "hardware": getprop(serial, "ro.hardware"),
        "serial": getprop(serial, "ro.serialno"),
        "android_version": getprop(serial, "ro.build.version.release"),
        "sdk_version": getprop(serial, "ro.build.version.sdk"),
        "build_id": getprop(serial, "ro.build.id"),
        "build_display": getprop(serial, "ro.build.display.id"),
        "build_fingerprint": getprop(serial, "ro.build.fingerprint"),
        "build_date": getprop(serial, "ro.build.date"),
        "build_type": getprop(serial, "ro.build.type"),
        "build_tags": getprop(serial, "ro.build.tags"),
    }

    for key, value in info.items():
        if value:
            print(f"[{serial}]   {key}: {value}")

    return info


def get_imei(serial, has_root=False):
    """Get IMEI/MEID."""
    print(f"\n[{serial}] === IMEI/MEID ===")

    # Method 1: service call (works on most devices)
    out, _, _ = shell(serial, "service", "call", "iphonesubinfo", "1")
    imei_match = re.findall(r"'(.+?)'", out)
    if imei_match:
        imei = ''.join(imei_match).replace('.', '').strip()
        if imei and len(imei) >= 14:
            print(f"[{serial}]   IMEI (service call): {imei}")
            return imei

    # Method 2: dumpsys (alternative)
    out, _, _ = shell(serial, "dumpsys", "iphonesubinfo")
    for line in out.splitlines():
        if "Device ID" in line or "IMEI" in line:
            match = re.search(r'=\s*(\d{14,15})', line)
            if match:
                imei = match.group(1)
                print(f"[{serial}]   IMEI (dumpsys): {imei}")
                return imei

    # Root methods - try multiple locations
    if has_root:
        print(f"[{serial}]   Trying root methods...")

        # Method 3: persist properties (Qualcomm/common)
        for prop in ["ril.IMEI", "persist.radio.imei", "persist.radio.device.imei"]:
            out, _, code = shell(serial, "su", "-c", f"getprop {prop}")
            if code == 0 and out and len(out) >= 14:
                print(f"[{serial}]   IMEI (root:{prop}): {out}")
                return out

        # Method 4: /data/property files
        for path in [
            "/data/property/persist.radio.imei",
            "/data/property/persist.radio.device.imei"
        ]:
            out, _, code = shell(serial, "su", "-c", f"cat {path}")
            if code == 0 and out and len(out.strip()) >= 14:
                print(f"[{serial}]   IMEI (root:{path}): {out.strip()}")
                return out.strip()

        # Method 5: /mnt/vendor/persist (Qualcomm devices like Xiaomi)
        out, _, code = shell(serial, "su", "-c", "find /mnt/vendor/persist -type f -iname '*imei*' 2>/dev/null")
        if code == 0 and out:
            files = out.strip().splitlines()
            print(f"[{serial}]   Found {len(files)} IMEI-related files in persist:")
            for f in files[:5]:  # Try first 5 files
                print(f"[{serial}]     Checking: {f}")
                content, _, code = shell(serial, "su", "-c", f"cat {f}")
                if code == 0 and content:
                    # Try to extract IMEI pattern
                    imei_match = re.search(r'(\d{14,15})', content)
                    if imei_match:
                        imei = imei_match.group(1)
                        print(f"[{serial}]   IMEI (root:{f}): {imei}")
                        return imei

        # Method 6: /efs partition (Samsung and some others)
        out, _, code = shell(serial, "su", "-c", "cat /efs/imei/mps_code.dat 2>/dev/null")
        if code == 0 and out:
            imei_match = re.search(r'(\d{14,15})', out)
            if imei_match:
                imei = imei_match.group(1)
                print(f"[{serial}]   IMEI (root:/efs): {imei}")
                return imei

        # Method 7: nvram (MTK devices)
        out, _, code = shell(serial, "su", "-c", "cat /data/nvram/APCFG/APRDEB/IMEI 2>/dev/null")
        if code == 0 and out:
            imei_match = re.search(r'(\d{14,15})', out)
            if imei_match:
                imei = imei_match.group(1)
                print(f"[{serial}]   IMEI (root:nvram): {imei}")
                return imei

        # Method 8: modem partition dumps (Qualcomm)
        out, _, code = shell(serial, "su", "-c", "strings /dev/block/bootdevice/by-name/modem 2>/dev/null | grep -E '^[0-9]{14,15}$' | head -1")
        if code == 0 and out:
            imei = out.strip()
            if len(imei) >= 14:
                print(f"[{serial}]   IMEI (root:modem partition): {imei}")
                return imei

        # Method 9: Check all persist partitions
        out, _, code = shell(serial, "su", "-c", "ls -la /mnt/vendor/persist/")
        if code == 0:
            print(f"[{serial}]   /mnt/vendor/persist/ contents:")
            for line in out.splitlines()[:20]:
                if line.strip():
                    print(f"[{serial}]     {line.strip()}")

    print(f"[{serial}]   IMEI: Not available (tried all methods)")
    return None


def get_sim_info(serial, has_root=False):
    """Get SIM card information."""
    print(f"\n[{serial}] === SIM CARD INFO ===")

    sim_info = {}

    # ICCID
    out, _, _ = shell(serial, "service", "call", "iphonesubinfo", "11")
    iccid_match = re.findall(r"'(.+?)'", out)
    if iccid_match:
        iccid = ''.join(iccid_match).replace('.', '').strip()
        if iccid:
            sim_info['iccid'] = iccid
            print(f"[{serial}]   ICCID: {iccid}")

    # IMSI
    out, _, _ = shell(serial, "service", "call", "iphonesubinfo", "7")
    imsi_match = re.findall(r"'(.+?)'", out)
    if imsi_match:
        imsi = ''.join(imsi_match).replace('.', '').strip()
        if imsi:
            sim_info['imsi'] = imsi
            print(f"[{serial}]   IMSI: {imsi}")

    # Phone number (MSISDN)
    out, _, _ = shell(serial, "service", "call", "iphonesubinfo", "13")
    phone_match = re.findall(r"'(.+?)'", out)
    if phone_match:
        phone = ''.join(phone_match).replace('.', '').strip()
        if phone and phone != "null":
            sim_info['phone_number'] = phone
            print(f"[{serial}]   Phone: {phone}")

    # Alternative: dumpsys
    out, _, _ = shell(serial, "dumpsys", "telephony.registry")
    for line in out.splitlines():
        if "mCallIncomingNumber" in line:
            match = re.search(r'=(.+)', line)
            if match and match.group(1).strip():
                sim_info['phone_number_alt'] = match.group(1).strip()

    # SIM state
    sim_state = getprop(serial, "gsm.sim.state")
    print(f"[{serial}]   SIM State: {sim_state}")
    sim_info['sim_state'] = sim_state

    # Operator info
    operator = getprop(serial, "gsm.operator.alpha")
    operator_numeric = getprop(serial, "gsm.operator.numeric")
    operator_iso = getprop(serial, "gsm.operator.iso-country")

    if operator:
        print(f"[{serial}]   Operator: {operator} ({operator_numeric}, {operator_iso})")
        sim_info['operator'] = operator
        sim_info['operator_numeric'] = operator_numeric
        sim_info['operator_iso'] = operator_iso

    if not sim_info:
        print(f"[{serial}]   No SIM data available")

    return sim_info


def get_network_info(serial):
    """Get network information."""
    print(f"\n[{serial}] === NETWORK INFO ===")

    net_info = {}

    # Network type
    out, _, _ = shell(serial, "dumpsys", "telephony.registry")
    for line in out.splitlines():
        if "mDataConnectionState" in line:
            print(f"[{serial}]   {line.strip()}")
        if "mServiceState" in line:
            print(f"[{serial}]   {line.strip()}")
        if "mSignalStrength" in line:
            print(f"[{serial}]   {line.strip()}")

    # IP address
    out, _, _ = shell(serial, "ip", "-f", "inet", "addr", "show", "wlan0")
    for line in out.splitlines():
        line = line.strip()
        if line.startswith("inet "):
            ip = line.split()[1].split("/")[0]
            net_info['ip_wlan0'] = ip
            print(f"[{serial}]   IP (wlan0): {ip}")

    # MAC address
    mac = getprop(serial, "ro.boot.wifimacaddr")
    if mac:
        net_info['wifi_mac'] = mac
        print(f"[{serial}]   WiFi MAC: {mac}")

    return net_info


def get_battery_info(serial):
    """Get battery information."""
    print(f"\n[{serial}] === BATTERY INFO ===")

    out, _, _ = shell(serial, "dumpsys", "battery")
    battery = {}

    for line in out.splitlines():
        line = line.strip()
        if line.startswith("level:"):
            battery['level'] = line.split(":", 1)[1].strip()
        elif line.startswith("temperature:"):
            temp_raw = line.split(":", 1)[1].strip()
            battery['temperature'] = f"{int(temp_raw)/10:.1f}°C"
        elif line.startswith("voltage:"):
            battery['voltage'] = line.split(":", 1)[1].strip() + "mV"
        elif line.startswith("status:"):
            battery['status'] = line.split(":", 1)[1].strip()
        elif line.startswith("health:"):
            battery['health'] = line.split(":", 1)[1].strip()
        elif line.startswith("technology:"):
            battery['technology'] = line.split(":", 1)[1].strip()

    for key, value in battery.items():
        print(f"[{serial}]   {key}: {value}")

    return battery


def get_storage_info(serial):
    """Get storage information."""
    print(f"\n[{serial}] === STORAGE INFO ===")

    out, _, _ = shell(serial, "df", "/data")
    lines = out.strip().splitlines()
    if len(lines) >= 2:
        headers = lines[0].split()
        data = lines[1].split()
        if len(data) >= 6:
            print(f"[{serial}]   Filesystem: {data[0]}")
            print(f"[{serial}]   Total: {data[1]}")
            print(f"[{serial}]   Used: {data[2]}")
            print(f"[{serial}]   Available: {data[3]}")
            print(f"[{serial}]   Use%: {data[4]}")


def get_memory_info(serial):
    """Get RAM information."""
    print(f"\n[{serial}] === MEMORY INFO ===")

    out, _, _ = shell(serial, "cat", "/proc/meminfo")
    for line in out.splitlines()[:5]:
        if line.strip():
            print(f"[{serial}]   {line.strip()}")


def get_cpu_info(serial):
    """Get CPU information."""
    print(f"\n[{serial}] === CPU INFO ===")

    out, _, _ = shell(serial, "cat", "/proc/cpuinfo")
    cpu_info = {}
    for line in out.splitlines():
        if "Hardware" in line or "Processor" in line or "model name" in line:
            print(f"[{serial}]   {line.strip()}")


def get_display_info(serial):
    """Get display information."""
    print(f"\n[{serial}] === DISPLAY INFO ===")

    out, _, _ = shell(serial, "wm", "size")
    print(f"[{serial}]   {out}")

    out, _, _ = shell(serial, "wm", "density")
    print(f"[{serial}]   {out}")


def get_root_data(serial):
    """Get data that requires root access."""
    print(f"\n[{serial}] === ROOT-ONLY DATA ===")

    # System certificates
    out, _, code = shell(serial, "su", "-c", "ls /system/etc/security/cacerts/ | wc -l")
    if code == 0:
        print(f"[{serial}]   System certificates: {out}")

    # SELinux status
    out, _, code = shell(serial, "su", "-c", "getenforce")
    if code == 0:
        print(f"[{serial}]   SELinux: {out}")

    # Kernel version
    out, _, code = shell(serial, "su", "-c", "uname -a")
    if code == 0:
        print(f"[{serial}]   Kernel: {out}")

    # Boot slot (A/B partitions)
    out, _, code = shell(serial, "su", "-c", "getprop ro.boot.slot_suffix")
    if code == 0 and out:
        print(f"[{serial}]   Boot slot: {out}")


def collect_all(serial):
    """Collect all available information."""
    print(f"\n{'='*60}")
    print(f"COMPREHENSIVE DEVICE INFO COLLECTOR")
    print(f"Device: {serial}")
    print(f"{'='*60}")

    # Check root first
    has_root = check_root(serial)

    # Basic info
    device_info = get_device_basic(serial)

    # IMEI
    imei = get_imei(serial, has_root)

    # SIM info
    sim_info = get_sim_info(serial, has_root)

    # Network
    network_info = get_network_info(serial)

    # Battery
    battery_info = get_battery_info(serial)

    # Storage
    get_storage_info(serial)

    # Memory
    get_memory_info(serial)

    # CPU
    get_cpu_info(serial)

    # Display
    get_display_info(serial)

    # Root-only data
    if has_root:
        get_root_data(serial)

    print(f"\n[{serial}] === SUMMARY ===")
    summary = {
        "device": device_info,
        "imei": imei,
        "sim": sim_info,
        "network": network_info,
        "battery": battery_info,
        "has_root": has_root
    }

    print(f"[{serial}] JSON Summary:")
    print(json.dumps(summary, indent=2, ensure_ascii=False))

    print(f"\n[{serial}] Collection complete!")


def main():
    devices = sys.argv[1:]
    if not devices:
        print("ERROR: No devices specified")
        print("Usage: python device_info.py <serial1> [serial2] ...")
        return 1

    for serial in devices:
        try:
            collect_all(serial)
        except Exception as e:
            print(f"\n[{serial}] ERROR: {e}")
            import traceback
            traceback.print_exc()

    return 0


if __name__ == "__main__":
    sys.exit(main())
