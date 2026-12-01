"""Read an Android boot snapshot over ADB and print device-neutral diagnostics."""

import argparse
import json
import re
import subprocess


def adb(tool, *args):
    return subprocess.check_output([tool, *args], stderr=subprocess.PIPE, timeout=25)


def shell(tool, command):
    return adb(tool, "shell", command).decode("utf-8", errors="replace").strip()


def snapshot(tool):
    if adb(tool, "get-state").strip() != b"device":
        raise ValueError("Connect one authorized Android device over ADB.")

    props = {
        "boot_complete": "sys.boot_completed",
        "boot_animation_exit": "service.bootanim.exit",
        "abi64": "ro.product.cpu.abilist64",
        "crypto_state": "ro.crypto.state",
        "crypto_type": "ro.crypto.type",
        "user0_ce_available": "sys.user.0.ce_available",
    }
    command = "; ".join(f"printf '{name}='; getprop {prop}" for name, prop in props.items())
    result = dict(line.split("=", 1) for line in shell(tool, command).splitlines() if "=" in line)
    result["selinux"] = shell(tool, "getenforce")
    elf = adb(tool, "exec-out", "dd if=/proc/self/exe bs=20 count=1 2>/dev/null")
    result["elf64_aarch64"] = elf[:5] == b"\x7fELF\x02" and elf[18:20] == b"\xb7\x00"

    memory = shell(tool, "cat /proc/meminfo")
    result["memory_kib"] = {
        key: int(value) for key, value in re.findall(
            r"^(MemTotal|MemAvailable|SwapTotal|SwapFree):\s+(\d+) kB", memory, re.MULTILINE,
        )
    }
    battery = shell(tool, "dumpsys battery")
    temperature = re.search(r"^\s*temperature:\s*(-?\d+)\s*$", battery, re.MULTILINE)
    result["battery_celsius"] = int(temperature[1]) / 10 if temperature else None
    renderer = re.search(
        r"GLES: Qualcomm, (Adreno \(TM\) \d+), OpenGL ES ([0-9.]+)",
        shell(tool, "dumpsys SurfaceFlinger"),
    )
    result["gles_renderer"] = renderer[1] if renderer else None
    result["gles_version"] = renderer[2] if renderer else None
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adb", default="adb", help="path to the local ADB executable")
    args = parser.parse_args()
    try:
        result = snapshot(args.adb)
    except (ValueError, OSError, subprocess.SubprocessError):
        parser.exit(1, "Could not collect one authorized Android device over ADB.\n")
    print(json.dumps(result, indent=2))
    if result.get("boot_complete") != "1" or result["selinux"] != "Enforcing" or not result["elf64_aarch64"]:
        parser.exit(1, "The ARM64, boot-complete, and Enforcing criteria were not all met.\n")


if __name__ == "__main__":
    main()
