#!/usr/bin/env python3
"""Compare stock vendor modules with rebuilt ones, module by module.

Usage: 08-modcompare.py <stock-dir> <rebuilt-dir>
For every module present in both dirs prints: vermagic, signature trailer,
section sizes (.text/.data/.rodata/.bss), exported symbols, imported
(undefined) symbols, __versions symbol set, and modinfo keys other than
vermagic/srcversion. Reads files only.
"""
import os, struct, sys

def hdrs(b):
    shoff, = struct.unpack_from('<Q', b, 0x28)
    es, n, si = struct.unpack_from('<HHH', b, 0x3a)
    H = [struct.unpack_from('<IIQQQQII', b, shoff + i * es) for i in range(n)]
    so = H[si][4]
    name = lambda o: b[so + o:b.index(b'\0', so + o)].decode()
    return H, name

def info(path):
    b = open(path, 'rb').read()
    signed = b.endswith(b'~Module signature appended~\n')
    H, name = hdrs(b)
    secs = {name(h[0]): h for h in H}
    def data(s):
        h = secs.get(s); return b[h[4]:h[4] + h[5]] if h else b''
    mi = [x.decode(errors='replace') for x in data('.modinfo').split(b'\0') if x]
    sizes = {s: secs[s][5] if s in secs else 0 for s in ('.text', '.data', '.rodata', '.bss')}
    vers = set()
    raw = data('__versions')
    for i in range(0, len(raw), 64):
        vers.add(raw[i + 8:i + 64].split(b'\0', 1)[0].decode())
    exp, und = set(), set()
    for h in H:
        if h[1] != 2:
            continue
        stroff = H[h[6]][4]
        for j in range(0, h[5], 24):
            st_name, st_info, st_other, st_shndx = struct.unpack_from('<IBBH', b, h[4] + j)
            n = b[stroff + st_name:b.index(b'\0', stroff + st_name)].decode(errors='replace')
            if n.startswith('__ksymtab_'):
                exp.add(n[len('__ksymtab_'):])
            if st_shndx == 0 and n and (st_info >> 4) == 1:
                und.add(n)
    return dict(signed=signed, mi=mi, sizes=sizes, vers=vers, exp=exp, und=und)

def main():
    sd, bd = sys.argv[1:3]
    common = sorted(set(os.listdir(sd)) & set(os.listdir(bd)))
    for f in common:
        if not f.endswith('.ko'):
            continue
        a, c = info(os.path.join(sd, f)), info(os.path.join(bd, f))
        vm = lambda m: next((x for x in m if x.startswith('vermagic=')), '')
        keys = lambda m: set(x for x in m if not x.startswith(('vermagic=', 'srcversion=')))
        print(f'== {f}')
        print(f'   vermagic stock={vm(a["mi"])!r} build={vm(c["mi"])!r} signed stock={a["signed"]} build={c["signed"]}')
        print('   sizes ' + ' '.join(f'{s}={a["sizes"][s]}/{c["sizes"][s]}' for s in a['sizes']))
        for k, label in (('exp', 'exported'), ('und', 'imported'), ('vers', '__versions')):
            ma, mb = a[k] - c[k], c[k] - a[k]
            print(f'   {label}: stock={len(a[k])} build={len(c[k])} only_stock={sorted(ma)[:12]} only_build={sorted(mb)[:12]}')
        ka, kb = keys(a['mi']), keys(c['mi'])
        if ka != kb:
            print(f'   modinfo only_stock={sorted(ka - kb)[:8]} only_build={sorted(kb - ka)[:8]}')

if __name__ == '__main__':
    main()
