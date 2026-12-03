#!/usr/bin/env python3
"""Per-module accept/reject matrix for the four boot x vendor combinations.

Kernels:  A = stock Samsung 4.9.227-24347433 (its Module.symvers is not published; the official
              reference build `off-reference`, proven CRC-identical for all 1942 symbols the stock
              modules use, is used as a PROXY and flagged as such),
          B = DS Full (`off-cand-ds-full`).
Vendors:  A = 28 stock modules, B = DS Full vendor modules (26).

For each module the kernel's load_module() order is reproduced offline:
  1. signature (CONFIG_MODULE_SIG_FORCE=y): PKCS#7 must verify against a cert the kernel trusts
     (A trusts only the Samsung build key; B trusts the Samsung key + the local v0.3.0 key);
  2. vermagic: with MODVERSIONS only the part after the release string must match;
  3. CRCs of every __versions entry against the kernel and the modules accepted before it;
  4. unresolved symbols, depends= resolution and modules.load order.
Output: out/module-matrix/{module-matrix.json,module-matrix.md}. Offline evidence only: it shows
the kernel WOULD reject a module; it does not prove anything about runtime memory safety.
"""
import os, json, struct, subprocess, tempfile
from pathlib import Path

W = Path(os.environ.get('MODULE_MATRIX_WORKSPACE', '.')).resolve()
MAGIC = b'~Module signature appended~\n'


def sections(b):
    shoff, = struct.unpack_from('<Q', b, 0x28); es, n, si = struct.unpack_from('<HHH', b, 0x3a)
    H = [struct.unpack_from('<IIQQQQII', b, shoff + i * es) for i in range(n)]; so = H[si][4]
    return H, {b[so + h[0]:b.index(b'\0', so + h[0])].decode(): h for h in H}


def meta(path):
    b = Path(path).read_bytes()
    H, s = sections(b)
    data = lambda n: b[s[n][4]:s[n][4] + s[n][5]] if n in s else b''
    mi = [x.decode(errors='replace') for x in data('.modinfo').split(b'\0') if x]
    vers = {}
    raw = data('__versions')
    for i in range(0, len(raw), 64):
        vers[raw[i + 8:i + 64].split(b'\0', 1)[0].decode()] = struct.unpack_from('<Q', raw, i)[0] & 0xffffffff
    und, exp = set(), {}
    for h in H:
        if h[1] != 2: continue
        st = H[h[6]][4]
        for j in range(0, h[5], 24):
            nm_off, info, other, shndx = struct.unpack_from('<IBBH', b, h[4] + j)
            nm = b[st + nm_off:b.index(b'\0', st + nm_off)].decode(errors='replace')
            if shndx == 0 and nm and (info >> 4) == 1: und.add(nm)
            if nm.startswith('__crc_'):
                exp[nm[6:]] = struct.unpack_from('<Q', b, h[4] + j + 8)[0] & 0xffffffff
    name = data('.gnu.linkonce.this_module')[0x18:0x18 + 56].split(b'\0')[0].decode()
    return dict(name=name, vermagic=next((x[9:] for x in mi if x.startswith('vermagic=')), ''),
                depends=[d for d in next((x[8:] for x in mi if x.startswith('depends=')), '').split(',') if d],
                vers=vers, und=und, exp=exp, blob=b)


def sig_ok(blob, certs):
    if not blob.endswith(MAGIC): return False, 'unsigned'
    ms = blob[-len(MAGIC) - 12:-len(MAGIC)]
    sig_len = struct.unpack('>I', ms[8:12])[0]
    end = len(blob) - len(MAGIC) - 12
    with tempfile.TemporaryDirectory() as t:
        Path(t, 's').write_bytes(blob[end - sig_len:end]); Path(t, 'b').write_bytes(blob[:end - sig_len])
        for label, pem in certs:
            r = subprocess.run(['openssl', 'cms', '-verify', '-binary', '-inform', 'DER', '-in', f'{t}/s',
                                '-content', f'{t}/b', '-certfile', pem, '-noverify', '-nointern', '-out', '/dev/null'],
                               capture_output=True)
            if r.returncode == 0: return True, label
    return False, 'no trusted key'


def symvers(path):
    out = {}
    for line in Path(path).read_text().splitlines():
        p = line.split('\t'); out[p[1]] = int(p[0], 16)
    return out


def vendor_modules(img, dest):
    """Extract /lib/modules/*.ko and modules.load from a vendor ext4 image (read-only)."""
    dest.mkdir(parents=True, exist_ok=True)
    env = {'E2FSPROGS_FAKE_TIME': '1199145600', 'TZ': 'UTC', 'PATH': '/usr/sbin:/usr/bin:/sbin:/bin'}
    run = lambda r: subprocess.run(['debugfs', '-R', r, str(img)], capture_output=True, text=True, env=env, check=True).stdout
    load = run('cat /lib/modules/modules.load').split()
    for m in load + ['modules.dep']:
        run(f'dump /lib/modules/{m} {dest / m}')
    return load


def kernel_entry(variant, proxy, local_key):
    k = W / 'out' / variant
    certs = [('samsung-stock', str(W / 'stock/samsung-stock-module-cert.pem'))]
    if local_key:
        pem = k / 'certs/signing_key.x509.pem'
        subprocess.run(['openssl', 'x509', '-inform', 'DER', '-in', str(k / 'certs/signing_key.x509'), '-out', str(pem)],
                       check=True)
        certs.append(('local-v0.3.0', str(pem)))
    release = (k / 'include/config/kernel.release').read_text().strip()
    return dict(symvers=symvers(k / 'Module.symvers'), proxy=proxy, certs=certs, variant=variant,
                vermagic=f'{release} SMP preempt mod_unload modversions aarch64')


def main():
    # r2 usage: 12-module-matrix.py <vendor A image> <vendor B image> [B variant] [A' variant]
    import sys
    vimg_a, vimg_b = Path(sys.argv[1]), Path(sys.argv[2])
    var_b = sys.argv[3] if len(sys.argv) > 3 else 'off-ds-full-r2'
    var_a2 = sys.argv[4] if len(sys.argv) > 4 else 'off-rollback-r2'
    kernels = {
        # Stock kernel: its Module.symvers is not published; off-reference is the proxy.
        'A': dict(kernel_entry('off-reference', True, False),
                  vermagic='4.9.227-24347433 SMP preempt mod_unload modversions aarch64'),
        # A' (rollback kernel): stock ABI + reclaim fix; trusts Samsung + local key.
        "A'": kernel_entry(var_a2, False, True),
        'B': kernel_entry(var_b, False, True),
    }
    tmpd = Path(tempfile.mkdtemp(prefix='matrix-'))
    vendors = {'A': (tmpd / 'A', vendor_modules(vimg_a, tmpd / 'A')),
               'B': (tmpd / 'B', vendor_modules(vimg_b, tmpd / 'B'))}
    rows, summary = [], {}
    for kb, K in kernels.items():
        for vb, (vdir, order) in vendors.items():
            loaded_exp, loaded_names, acc, rej = {}, set(), 0, 0
            metas = {f: meta(vdir / f) for f in order}
            by_name = {m['name']: f for f, m in metas.items()}
            # modprobe semantics (Android loads modules.load through modules.dep): dependencies first.
            seq, seen = [], set()
            # Stock modules carry an empty depends= (Samsung's build did not pass inter-module
            # symvers); the stock vendor's modules.dep is what modprobe follows for them.
            # modules.dep read from the same vendor image (what modprobe follows on the device).
            depmap = {}
            for line in (vdir / 'modules.dep').read_text().splitlines():
                k, _, v = line.partition(':')
                if k:
                    depmap[Path(k).name] = [Path(x).name for x in v.split()]

            def visit(f):
                if f in seen: return
                seen.add(f)
                deps = depmap.get(f) or [by_name[d] for d in metas[f]['depends'] if d in by_name]
                for d in reversed(deps):
                    if d in metas: visit(d)
                seq.append(f)
            for f in order: visit(f)
            for f in seq:
                m = metas[f]
                ok_sig, signer = sig_ok(m['blob'], K['certs'])
                vm_ok = m['vermagic'].split(' ', 1)[1:] == K['vermagic'].split(' ', 1)[1:]
                bad_crc = []
                for sym, crc in m['vers'].items():
                    have = K['symvers'].get(sym, loaded_exp.get(sym))
                    if have is not None and have != crc: bad_crc.append(sym)
                unresolved = sorted(s for s in m['und'] if s not in K['symvers'] and s not in loaded_exp)
                deps_ok = all(d in loaded_names for d in m['depends'])
                if not ok_sig: verdict = 'REJECT signature'
                elif not vm_ok: verdict = 'REJECT vermagic'
                elif bad_crc: verdict = f'REJECT CRC ({len(bad_crc)}; {bad_crc[0]})'
                elif unresolved: verdict = f'REJECT unresolved ({unresolved[0]})'
                elif not deps_ok: verdict = 'REJECT dependency not loaded'
                else: verdict = 'ACCEPT'
                if verdict == 'ACCEPT':
                    acc += 1; loaded_names.add(m['name']); loaded_exp.update(m['exp'])
                else:
                    rej += 1
                rows.append(dict(kernel=kb, vendor=vb, module=f, signer=signer if ok_sig else 'none',
                                 vermagic_ok=vm_ok, crc_mismatch=len(bad_crc), unresolved=len(unresolved),
                                 deps_ok=deps_ok, verdict=verdict))
            summary[f'boot {kb} + vendor {vb}'] = dict(accepted=acc, rejected=rej, kernel_A_is_proxy=K['proxy'])
    out = W / 'out/module-matrix'
    out.mkdir(exist_ok=True)
    (out / 'module-matrix.json').write_text(json.dumps(dict(summary=summary, rows=rows), indent=2))
    md = ['| boot | vendor | módulo | assinante | vermagic | CRC divergentes | não resolvidos | deps | veredito |',
          '|---|---|---|---|---|---|---|---|---|']
    md += [f"| {r['kernel']} | {r['vendor']} | {r['module']} | {r['signer']} | {r['vermagic_ok']} | {r['crc_mismatch']} | "
           f"{r['unresolved']} | {r['deps_ok']} | {r['verdict']} |" for r in rows]
    (out / 'module-matrix.md').write_text('\n'.join(md) + '\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
