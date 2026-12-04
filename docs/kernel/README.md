# A01Q DS Full r3d kernel

Linux 4.9.227, ARM64, Samsung Galaxy A01 SM-A015M/DS. This development snapshot contains the frozen source and remains experimental. The B3 r3d boot runs on the reference device with the v0.2.0 super preserved. See the [r3d review and runtime evidence](../development-history/v0.3.0-r3d.md), [historical r3c validation](../development-history/03-r3c-validation.md), [known issues](../development-history/04-findings-and-limitations.md) and [deployment scope](../deployment/README.md).

## Source provenance

The source base is the [Samsung Open Source Release Center SM-A015F/G Android 12 series](https://opensource.samsung.com/uploadSearch?searchValue=SM-A015). The CWI3 SM-A015M device artifacts were used as the independent ABI and boot reference. The community [ravindu644 tree](https://github.com/Kernels-by-ravindu644/samsung_kernel_a015f) was investigated during bring-up. It is a historical comparison source.

| Source / modification | Recorded revision or input |
| --- | --- |
| CVK5 source baseline | SM-A015F_12_Opensource.zip / Kernel.tar.gz, SHA-256 17ef53015d3c97c5cfa1d165c5cd6db3a851b15514b6cd205fca1894ab80a514, local source revision c0e3ec93459148642dcbf29f4700ad2daab1909a |
| CWB2 incremental source | A015FXXS5CWB2_kernel.tar.gz, SHA-256 6e0ae8729e4f834a19ee31c3c69f7ac06033f8b3cacef48cfe37cfcc77295046, local revision 54d3e8c95e1bf9cb484d26d12175a3df496df280 |
| CWG1/CWH2 incremental source | A015FXXS6CWG1_kernel.tar.gz, SHA-256 880f089b23ec3960598f3916820add5efb5344a893c6870fd70a31a9307a48b4, local revision ecc6dbe7036d174ee77efe81f5004f424f97febf |
| A01Q project patch base | v030/candidate 90f684e9c94005992b0529ff7a89a20cb5bcacb9 |
| Reclaim fix already in base | 3ebb755e92bc528cc8928b2400b4d4450423bbc2, passes the initialized reclaim parameter in the whole-mm path |
| BakaSU kernel plus shared UAPI | [239e1e8871b8fcd51a6e5b3002e0ba522fdd99fb](https://github.com/Baka-SU/BakaSU/tree/239e1e8871b8fcd51a6e5b3002e0ba522fdd99fb), plus frozen patches 0003, 0004, 0006 and 0008–0010 |

The tree under [kernel/](../../kernel/) already contains [0001–0004](../../patches/candidate-r2/), [0005–0006](../../patches/candidate-r3/) [0007–0008](../../patches/candidate-r3c/) and [0009–0010](../../patches/candidate-r3d/). The patch files record the exact change series. Applying them again to this tree is unnecessary. The project imported the checked source tree and patch series without importing upstream Git objects or submodules. See [Licensing](../../LICENSING.md) for scope and notices.

The [Samsung defconfig](../../kernel/arch/arm64/configs/a01q_eur_open_defconfig), [project kernel fragments](../../kernel/arch/arm64/configs/) and [r2/r3 kABI fragments](../../profiles/a01q/) trace the configuration lineage. The [effective r3c config](../../profiles/a01q/r3c.config) comes from the frozen build. Its signing input paths were cleared and must be supplied at build time. Checked requirements include MODVERSIONS, MODULE_SIG_FORCE, stock trust and disabled forced loading.

## Local build and pack

The current r3d source adds [patches 0009 and 0010](../../patches/candidate-r3d/) on top of the frozen r3c baseline. The [r3d profile](../../profiles/a01q/r3d.config), [build adapter](../../scripts/build_kernel_r3d.sh) and [evidence manifest](r3d-evidence.json) pin the updated source configuration and recorded outputs. The old r3c adapter is retained for use on the historical r3c tree.

Use Linux or WSL on a Linux filesystem. Install kernel build prerequisites, including Bash, GNU Make, host GCC, Python 3.11+, binutils, OpenSSL and its development headers, flex, bison and libelf. Obtain the AOSP clang and GCC cross-toolchain revisions pinned in [TOOLCHAIN.lock](../../profiles/a01q/TOOLCHAIN.lock). The repository carries the lock and the build harness. It expects locally acquired verified toolchains, whose regular-file contents it verifies against the pinned tree hashes, and a locally extracted Samsung module verification certificate. The private module signing PEM stays outside Git. The harness checks that the supplied public certificate is embedded in the finished image. Verify that it is the one corresponding to the stock signed modules before treating a rebuilt kernel as a candidate.

The [local-input manifest](../../profiles/a01q/local-inputs.json) records withheld firmware and host tools with exact names and digests. For r3c and r3d, restore 13 FocalTech includes, the Goodix DSP ISP payload and the historical DTC from a lawfully obtained, reconstructed source tree. They are required inputs to both build recipes. Use a private checkout for the build and obtain pending inputs from their applicable upstream sources. The restoration script fails if a digest differs. Unused legacy firmware and the other two host tools are recorded for traceability.

From the root of that private checkout:

~~~bash
python3 scripts/restore_kernel_inputs.py kernel --from-tree /private/authorized-kernel-inputs
bash scripts/build_kernel_r3d.sh /private/new-output /private/toolchain \
  /private/stock-module-cert.pem /private/local-signing.pem
~~~

Add --configure-only to validate the effective Kconfig without running a full kernel build. The harness supplies the frozen BakaSU version metadata directly to Kbuild and fixes the build identity, time and prefix maps. The original project build produced byte-identical outputs in two directories using identical private inputs. A different signing key or toolchain changes artifact identity and requires fresh compatibility checks. Public CI runs source and regression checks.

The offline [packing tool](../../scripts/pack_boot_r3c.py) accepts the hash-pinned boot A, Image.gz, the AOSP mkbootimg/avbtool vendor tool directory from android-tools 37.0.0p1, and a fresh output path:

~~~bash
python3 scripts/pack_boot_r3c.py /private/boot-A.img /private/new-output/arch/arm64/boot/Image.gz \
  /private/android-tools/vendor /private/new-output/boot.img
~~~

The packer verifies unchanged ramdisk, DTB and header arguments, and verifies the new kernel payload and 64 MiB envelope. The experimental AVB hash footer uses algorithm NONE as in the reference configuration. Acceptance by a locked bootloader or a fully enforced AVB chain is outside this snapshot.

## Audit tools and evidence

- [r3c-evidence.json](r3c-evidence.json) records the 78 historical manifest entries without local paths or payloads.
- [Module CRC check](../../scripts/04-modcheck.py), [stock-vs-build comparison](../../scripts/08-modcompare.py), [layout comparison](../../scripts/09-module-layout-diff.py) and [kABI audit](../../scripts/15-kabi-layout-audit.py) consume locally obtained modules and build outputs.
- [Module matrix](../../scripts/12-module-matrix.py) takes two local vendor images and optional candidate/rollback variant names in a private MODULE_MATRIX_WORKSPACE with out/ and stock/. The stock reference build is a disclosed proxy. [Init dependency check](../../scripts/14-init-modprobe-check.py) inspects a local vendor image.
- Set LLVM_DWARFDUMP to the pinned toolchain executable for the DWARF checks. Never commit the input vendor, modules, certificates extracted from a device or raw outputs.
