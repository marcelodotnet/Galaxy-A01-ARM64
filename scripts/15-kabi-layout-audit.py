#!/usr/bin/env python3
"""kABI layout audit between two vmlinux builds (DWARF), for the a01q v0.3.0 r3 kernel.

Usage: 15-kabi-layout-audit.py <stock-equivalent vmlinux> <candidate vmlinux> [--json out.json] [--src tree]

With --src, a differing type that is defined in NO header under include/ or arch/arm64/include/
(e.g. the scheduler's private kernel/sched/sched.h types changed by CFS_BANDWIDTH) is reported as
a private layout change: no module can be compiled against it, so modules only hold pointers.

For every named struct/union with a complete definition in the stock-equivalent kernel, the
candidate must have the SAME layout: byte size, and every member (name, byte offset, bit offset).
The only exception is the short list of structures that r3 extends ON PURPOSE by appending
members after the last stock member (APPEND_ONLY): for those, every stock member must keep its
name and offset, the stock members must come first, and the size may only grow. Any other
difference fails the audit. This is the evidence that the members hidden from genksyms in
patches/candidate-r3/0005 do not hide an incompatibility: the layouts genksyms describes are
prefix-identical to stock. Reads files only; exits 1 on any failure.
"""
import json, os, re, subprocess, sys

DD = os.environ.get('LLVM_DWARFDUMP', 'llvm-dwarfdump')
APPEND_ONLY = {'task_struct', 'user_struct', 'net', 'css_set', 'cgroup_root'}
RE_TAG = re.compile(r'^0x[0-9a-f]+:(\s+)(DW_TAG_\w+|NULL)')
RE_ATTR = re.compile(r'^\s+(DW_AT_\w+)\s+\((.*)\)\s*$')


def layouts(vmlinux):
    """{name: set(layout)} with layout = (kind, size, ((member, off, bit), ...))"""
    proc = subprocess.Popen([DD, '--debug-info', vmlinux], stdout=subprocess.PIPE, text=True, errors='replace',
                            bufsize=1 << 20)
    res, stack = {}, []

    def close(rec):
        if rec['name'] and not rec['decl'] and rec['size'] is not None:
            lay = (rec['kind'], rec['size'], tuple((m['name'], m['off'], m['bit']) for m in rec['members']))
            res.setdefault(rec['name'], set()).add(lay)

    for line in proc.stdout:
        m = RE_TAG.match(line)
        if m:
            depth, tag = len(m.group(1)), m.group(2)
            while stack and stack[-1][0] >= depth:
                _, obj = stack.pop()
                if isinstance(obj, dict) and 'members' in obj:
                    close(obj)
            parent = stack[-1][1] if stack else None
            if tag in ('DW_TAG_structure_type', 'DW_TAG_union_type'):
                rec = {'kind': tag[7:-5], 'name': None, 'size': None, 'decl': False, 'members': []}
                stack.append((depth, rec))
            elif tag == 'DW_TAG_member' and isinstance(parent, dict) and 'members' in parent:
                mem = {'name': None, 'off': None, 'bit': None}
                parent['members'].append(mem)
                stack.append((depth, mem))
            else:
                stack.append((depth, None))
            continue
        if not stack or stack[-1][1] is None:
            continue
        a = RE_ATTR.match(line)
        if not a:
            continue
        cur, key, val = stack[-1][1], a.group(1), a.group(2)
        if key == 'DW_AT_name':
            cur['name'] = val.strip('"')
        elif key == 'DW_AT_byte_size' and 'members' in cur:
            cur['size'] = int(val, 0)
        elif key == 'DW_AT_declaration':
            cur['decl'] = True
        elif key == 'DW_AT_data_member_location':
            cur['off'] = int(val, 0) if re.fullmatch(r'0x[0-9a-f]+|\d+', val) else val
        elif key in ('DW_AT_data_bit_offset', 'DW_AT_bit_offset'):
            cur['bit'] = int(val, 0)
    while stack:
        _, obj = stack.pop()
        if isinstance(obj, dict) and 'members' in obj:
            close(obj)
    proc.wait()
    return res


def main():
    ref_path, new_path = sys.argv[1], sys.argv[2]
    ref, new = layouts(ref_path), layouts(new_path)
    fails, appended, identical, missing = [], {}, 0, []
    for name, rlays in sorted(ref.items()):
        nlays = new.get(name)
        if nlays is None:
            missing.append(name)  # type no longer used by the candidate's code: nothing to compare
            continue
        if rlays == nlays:
            identical += 1
            continue
        if name in APPEND_ONLY and len(rlays) == 1 and len(nlays) == 1:
            (rk, rs, rm), (nk, ns, nm) = next(iter(rlays)), next(iter(nlays))
            if rk == nk and ns >= rs and nm[:len(rm)] == rm:
                appended[name] = {'stock_size': rs, 'candidate_size': ns,
                                  'appended': [m[0] for m in nm[len(rm):]]}
                continue
        fails.append({'type': name, 'stock': sorted(map(str, rlays))[:2], 'candidate': sorted(map(str, nlays))[:2]})
    result = dict(stock=ref_path, candidate=new_path, types_in_stock=len(ref), identical=identical,
                  append_only_ok=appended, not_present_in_candidate=sorted(missing), failures=fails)
    # A layout change is invisible to modules only if the type is defined in no header a module can
    # include (include/, arch/arm64/include/): modules then only hold pointers to it.
    if '--src' in sys.argv:
        src = sys.argv[sys.argv.index('--src') + 1]
        private, public = [], []
        for f in fails:
            pat = rf'^(struct|union) {re.escape(f["type"])} \{{'
            hits = subprocess.run(['grep', '-rlE', pat, f'{src}/include', f'{src}/arch/arm64/include'],
                                  capture_output=True, text=True).stdout.split()
            defs = subprocess.run(['grep', '-rlE', '--include=*.h', '--include=*.c', pat, src],
                                  capture_output=True, text=True).stdout.split()
            (public if hits else private).append({'type': f['type'], 'public_headers': hits,
                                                  'defined_in': [d[len(src) + 1:] for d in defs]})
        result['private_layout_changes'] = private
        result['public_layout_failures'] = public
        fails = public
    if '--json' in sys.argv:
        with open(sys.argv[sys.argv.index('--json') + 1], 'w') as f:
            json.dump(result, f, indent=2)
    print(json.dumps({k: (v if k != 'not_present_in_candidate' else len(v)) for k, v in result.items()
                      if k != 'failures'}, indent=2))
    print('failures:', len(fails), [f['type'] for f in fails][:60])
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
