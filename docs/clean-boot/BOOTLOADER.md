# Bootloader and Samsung startup visuals

GCB-01 and GCB-02 are planned independent investigations. The reference phone displays warnings about unofficial software and an unlocked bootloader during startup. Preserve the Samsung logo.

## Questions to resolve

- Identify which boot stage draws each warning and owns any wait or key prompt.
- Measure the interval from the operator-authorized reboot trigger to kernel startup using a defined external reference.
- Establish the origin and integrity requirements of any relevant display asset or configuration before proposing a change.
- Evaluate whether visual removal is feasible while retaining an accurate, inspectable unlocked and experimental Verified Boot state.

Visual changes must preserve truthful security reporting, integrity checks and documented recovery. This investigation excludes relocking the bootloader. Techniques for Exynos or MediaTek need separate evidence before they can inform a Snapdragon 439 approach. Any future partition or bootloader operation needs specific authorization and preservation checks.

## r3d evidence

The external monitor observed Android ADB after 52.7 seconds, when kernel uptime was 33.95 seconds. Subtraction suggests an interval of approximately 19 seconds before the kernel clock, including measurement and polling uncertainty. A single sample cannot assign that interval to a bootloader delay.

The kernel log reported `orange`. Android properties reported `green/locked`. The VBMeta reference has flags `3`. The [technical context](../../CONTEXTO_PROJETO.md) and development history retain these security limitations. Cosmetic work must preserve an accurate operator-facing account of them.

Bootloader questions may remain open while independent [kernel](KERNEL-OPTIMIZATION.md) and [Android](ANDROID-OPTIMIZATION.md) optimizations proceed.

## Resumo em português

Investigar os dois avisos Samsung e a espera anterior ao kernel, preservando o logo Samsung, as verificações de integridade e o relato do estado real de segurança. O plano exclui relock. Técnicas de Exynos ou MediaTek exigem evidência específica para Snapdragon 439. A estimativa inicial de cerca de 19 segundos inclui incerteza e requer investigação própria, independente das otimizações de kernel e Android.
