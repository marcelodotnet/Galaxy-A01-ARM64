#!/usr/bin/env python3
"""Offline ABI check: do the stock SM-A015M vendor modules match a built kernel?

Usage: 04-modcheck.py <stock-modules-dir> <Module.symvers>

For every *.ko in the stock directory, reads the __versions table (CRC + symbol,
struct modversion_info {unsigned long crc; char name[56];}) and compares it with
the CRCs exported by the candidate build (Module.symvers). Symbols exported by
another stock module (same Samsung build) are counted as satisfied.
Exit code: 0 all symbols match, 1 mismatches or missing symbols.
Reads files only.
"""
import os, struct, sys

def headers(data):
    assert data[:4] == b'\x7fELF' and data[4] == 2 and data[5] == 1, 'need ELF64 LE'
    shoff, = struct.unpack_from('<Q', data, 0x28)
    shentsize, shnum, shstrndx = struct.unpack_from('<HHH', data, 0x3a)
    return [struct.unpack_from('<IIQQQQII', data, shoff + i * shentsize) for i in range(shnum)], shstrndx

def cstr(data, off):
    return data[off:data.index(b'\0', off)].decode(errors='replace')

def section(data, want):
    hdrs, shstrndx = headers(data)
    stroff = hdrs[shstrndx][4]
    for h in hdrs:
        if cstr(data, stroff + h[0]) == want:
            return data[h[4]:h[4] + h[5]]
    return b''

def versions(data):
    raw = section(data, '__versions')
    res = {}
    for i in range(0, len(raw), 64):
        crc, = struct.unpack_from('<Q', raw, i)
        res[raw[i + 8:i + 64].split(b'\0', 1)[0].decode()] = crc & 0xffffffff
    return res

def exported(data):
    hdrs, _ = headers(data)
    out = set()
    for name, typ, flags, addr, off, size, link, info in hdrs:
        if typ != 2:  # SHT_SYMTAB
            continue
        stroff = hdrs[link][4]
        for j in range(0, size, 24):
            n = cstr(data, stroff + struct.unpack_from('<I', data, off + j)[0])
            if n.startswith('__crc_'):
                out.add(n[6:])
    return out

def main():
    mods, symvers = sys.argv[1], sys.argv[2]
    kernel = {}
    for line in open(symvers):
        p = line.split('\t')
        kernel[p[1]] = int(p[0], 16)
    kos = sorted(f for f in os.listdir(mods)
                 if f.endswith('.ko') and not os.path.islink(os.path.join(mods, f)))
    blobs = {f: open(os.path.join(mods, f), 'rb').read() for f in kos}
    by_mods = set().union(*(exported(b) for b in blobs.values()))
    total = ok = 0
    bad, missing = [], []
    for f in kos:
        for sym, crc in versions(blobs[f]).items():
            total += 1
            if sym in kernel:
                if kernel[sym] == crc:
                    ok += 1
                else:
                    bad.append((f, sym, crc, kernel[sym]))
            elif sym in by_mods:
                ok += 1
            else:
                missing.append((f, sym))
    print(f'modules={len(kos)} required_symbols={total} match={ok} '
          f'crc_mismatch={len(bad)} missing={len(missing)} '
          f'distinct_bad={len(set(s for _, s, _, _ in bad))}')
    for f, s, a, b in bad:
        print(f'CRC  {f:32s} {s:40s} stock=0x{a:08x} build=0x{b:08x}')
    for f, s in missing:
        print(f'MISS {f:32s} {s}')
    return 0 if not bad and not missing else 1

if __name__ == '__main__':
    sys.exit(main())
