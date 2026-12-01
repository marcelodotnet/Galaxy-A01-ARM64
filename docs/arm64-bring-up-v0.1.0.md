# ARM64 bring-up for v0.1.0

On 1 December 2026, the Galaxy A01 SM-A015M/DS completed the first crDroid 10.13 ARM64 boot on the stock 4.9.227 kernel. ADB confirmed an AArch64 userspace executable, `sys.boot_completed=1`, SELinux Enforcing, and the credential-encrypted storage of user 0 available. The active experimental vbmeta still uses flags 3. The observed SELinux state and the offline AVB footer check cover different stages of boot integrity.

## Adreno PFP change

With the vendor labels corrected, the 64-bit Adreno driver ran. The next failure occurred at GPU initialization. KGSL recorded an IOMMU page fault and a command processor timeout, after which EGL returned `EGL_BAD_ALLOC` and SurfaceFlinger aborted.

The booted candidate replaces only `/vendor/firmware/a530_pfp.fw` inside the vendor filesystem, using the bytes from the recovery firmware for stock build `A015MUBS5CWI3`. The PFP version changes from `0x5FF112` to `0x5FF114`. The file retains its inode, extent, ownership, mode and SELinux label. The offline audit found differences only in five file blocks and the inode-table block in the filesystem. The vendor AVB footer was regenerated locally. Both logical-partition slots and all bytes outside the vendor extent matched the previous candidate. The Galaxy A01 completed boot without the previous KGSL fault in the captured logs. The exact internal mechanism of that fault remains unproven.

The [patch manifest](../patches/a01q-kgsl-pfp-stock.json) contains the expected fingerprints and layout. The [offline helper](../scripts/apply_kgsl_pfp.py) takes the previously validated vendor image and the locally obtained stock vendor image. Run it in an ext4 workspace with Python 3.10+, `debugfs`, and `e2fsck`.

```sh
python3 scripts/apply_kgsl_pfp.py \
  --base-vendor /path/to/previous-vendor.img \
  --stock-vendor /path/to/a015m-stock-vendor.img \
  --output /path/to/new-vendor.ext4
```

The helper verifies the exact inputs, runs a read-only filesystem check, and creates a new raw ext4 file. The historical super image also contains local AVB and LP packaging. The [licensing policy](../LICENSING.md) covers the separate local firmware inputs.

## Runtime findings

- The working boot still logged SELinux directory-search denials on `sysfs_kgsl` for composer, graphics allocator, camera, and boot animation. SurfaceFlinger used the Adreno 505 with OpenGL ES 3.2 and hardware composer device composition. The offline library scan found references to `gpu_model`, `gpuclk`, and KGSL snapshots. The directory-level AVCs do not identify the attribute each client attempted to open. Tying a specific attribute to a functional failure remains the prerequisite for a policy change.
- ADB's `shell` is denied read access to `bpf_progs_loaded_prop`. That denial explains the blank `getprop bpf.progs_loaded` result. The loader ran, and the network consumer logged successful BPF program detection and map initialization. Kernel-version and JIT warnings remain in the boot logs. [Bionic property lookup](https://android.googlesource.com/platform/bionic/+/master/libc/system_properties/system_properties.cpp) and [AOSP network BPF consumer](https://android.googlesource.com/platform/packages/modules/Connectivity/+/5f020a5ab853acf2a5a3ece263de716987c3f0d0/bpf/netd/BpfHandler.cpp).
- One subsequent normal reboot was validated with a new boot ID, `sys.boot_completed=1`, Enforcing, ARM64, and CE available. Four observations over 60 seconds showed a stable System Server. The second reboot was already requested when the operator ended the rounds. Its result was outside the captured observation window.
- The idle snapshots showed 1,880,496 KiB RAM total and 427,020 to 509,304 KiB available. Battery temperature was 33.5 to 33.6 °C and the Android thermal status was 0 in both samples. The snapshots cover short idle observation.

The read-only boot snapshot command prints selected boot, graphics, FBE, memory, and battery values. Use it with a single authorized Android device connected over ADB.

```sh
python3 scripts/check_android_boot.py --adb adb
```

| Area | Evidence at this milestone |
| --- | --- |
| Wi-Fi | Association and Android network validation observed over ADB. The local gateway did not answer ICMP probes. |
| Bluetooth | Service present and adapter off during the baseline snapshot. The operator reported apparent functionality in the interactive checks without a pairing trace. |
| Telephony and Dual SIM | DSDS mode reported with both slots absent. Calls, SMS and per-slot cellular data remain untested. |
| Audio, cameras, GPS and sensors | Audio endpoints, two cameras, the GPS provider and sensors enumerated. The operator reported apparent functionality without per-item measurements or a recorded GPS fix. |
| Storage and FBE | F2FS mounted. An 8 MiB temporary file passed synchronized write and SHA-256 readback, then was removed. CE availability was confirmed after the validated reboot. The first boot logged a policy mismatch for `/data/data` and a successful policy application to `/data/data.new`. |
| Graphics | SurfaceFlinger reported Adreno 505 and OpenGL ES 3.2. Hardware composition operated in the initial display test. |

The booted raw and sparse images, firmware, backing images, and raw logs are retained in private local storage. The publication candidate contains original scripts, the text-only patch manifest, and this sanitized record.
