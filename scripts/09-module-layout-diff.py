#!/usr/bin/env python3
"""Compare the struct/union layouts a module was compiled against, between two
kernel variants.

Usage: 09-module-layout-diff.py <base.ko> <variant.ko> [<llvm-dwarfdump>]
Both .ko files are the SAME module source built (unstripped, -g) against two
kernel configurations. For every named struct/union with a complete definition
in the module's DWARF, compares byte size and (member name, offset, bit offset).
Any difference means module code would access kernel memory at different
offsets on the other kernel, i.e. a real ABI break (independent of CRCs).
Prints differing types and exits 1 if any differ. Reads files only.
"""
import re, subprocess, sys, os

DD = sys.argv[3] if len(sys.argv) > 3 else os.environ.get('LLVM_DWARFDUMP', 'llvm-dwarfdump')

def parse(ko):
    out = subprocess.run([DD, '--debug-info', ko], capture_output=True, text=True,
                         errors='replace').stdout.splitlines()
    recs, stack = [], []
    for line in out:
        m = re.match(r'^0x[0-9a-f]+:(\s+)(DW_TAG_\w+|NULL)', line)
        if m:
            depth = len(m.group(1)); tag = m.group(2)
            while stack and stack[-1][0] >= depth:
                stack.pop()
            parent = stack[-1][1] if stack else None
            if tag in ('DW_TAG_structure_type', 'DW_TAG_union_type'):
                rec = {'kind': tag[7:-5], 'name': None, 'size': None, 'decl': False, 'members': []}
                recs.append(rec); stack.append((depth, rec))
            elif tag == 'DW_TAG_member' and isinstance(parent, dict) and 'members' in parent:
                mem = {'name': None, 'off': None, 'bit': None}
                parent['members'].append(mem); stack.append((depth, mem))
            else:
                stack.append((depth, None))
            continue
        if not stack or stack[-1][1] is None:
            continue
        cur = stack[-1][1]
        a = re.match(r'^\s+DW_AT_(\w+)\s+\((.*)\)\s*$', line)
        if not a:
            continue
        k, v = a.groups()
        if k == 'name': cur['name'] = v.strip('"')
        elif k == 'byte_size' and 'members' in cur: cur['size'] = int(v, 0)
        elif k == 'declaration' and 'members' in cur: cur['decl'] = True
        elif k == 'data_member_location': cur['off'] = v
        elif k in ('data_bit_offset', 'bit_offset'): cur['bit'] = v
    res = {}
    for r in recs:
        if not r['name'] or r['decl'] or r['size'] is None:
            continue
        shape = (r['size'], tuple((m['name'], m['off'], m['bit']) for m in r['members']))
        res.setdefault((r['kind'], r['name']), set()).add(shape)
    return res

def main():
    a, b = parse(sys.argv[1]), parse(sys.argv[2])
    bad = []
    for key in sorted(set(a) | set(b)):
        if key not in a or key not in b:
            bad.append((key, 'present only in ' + ('base' if key in a else 'variant')))
        elif a[key] != b[key]:
            sa = sorted(a[key]); sb = sorted(b[key])
            ma = {m[0]: m[1] for s in sa for m in s[1]}; mb = {m[0]: m[1] for s in sb for m in s[1]}
            moved = [n for n in ma if n in mb and ma[n] != mb[n]][:6]
            added = [n for n in mb if n not in ma][:6]
            bad.append((key, f'size {[s[0] for s in sa]} -> {[s[0] for s in sb]} moved={moved} added={added}'))
    print(f'types_base={len(a)} types_variant={len(b)} differing={len(bad)}')
    for (kind, name), why in bad:
        print(f'  {kind} {name}: {why}')
    return 1 if bad else 0

if __name__ == '__main__':
    sys.exit(main())
