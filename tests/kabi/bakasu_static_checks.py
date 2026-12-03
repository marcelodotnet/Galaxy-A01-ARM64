#!/usr/bin/env python3
"""Static checks of the BakaSU hardening in a built kernel tree (r3c). Runtime behaviour still needs
the device; these checks prove what the compiled source contains.

Usage: bakasu_static_checks.py <kernel tree>   (exit 0 = all checks pass)
"""
import re, sys
from pathlib import Path

K = Path(sys.argv[1]) / 'KernelSU/kernel'
src = {p: (K / p).read_text() for p in ('selinux/rules.c', 'selinux/selinux.c', 'policy/app_profile.c',
                                         'supercall/perm.c', 'supercall/dispatch.c', 'feature/sucompat.c')}


def body(text, signature):
    i = text.index(signature)
    depth, j = 0, text.index('{', i)
    for k in range(j, len(text)):
        depth += {'{': 1, '}': -1}.get(text[k], 0)
        if depth == 0:
            return text[j:k + 1]
    raise ValueError(signature)


checks = []


def check(name, cond):
    try:
        ok = bool(cond() if callable(cond) else cond)
    except (ValueError, AttributeError):
        ok = False
    checks.append((name, ok))


rules = re.sub(r'/\*.*?\*/', '', src['selinux/rules.c'], flags=re.S)
app = src['policy/app_profile.c']
check('no ksu_permissive() call in rules.c (boot or runtime)', 'ksu_permissive(' not in rules)
check('runtime permissive request returns -EPERM', re.search(r'TYPE_STATE_PERMISSIVE\) \{.*?return -EPERM;', rules, re.S))
check('setup_groups failure aborts the cred before commit',
      lambda: re.search(r'ret = setup_groups\(profile, cred\);\s*if \(ret\)\s*goto out_abort_creds;',
                        body(app, 'int escape_with_root_profile(void)')))
check('setup_selinux failure aborts the cred before commit',
      lambda: re.search(r'ret = setup_selinux\([^;]*\);\s*if \(ret\)\s*goto out_abort_creds;',
                        body(app, 'int escape_with_root_profile(void)')))
check('commit_creds comes after both checks',
      lambda: (lambda e: e.index('commit_creds(cred)') > e.index('ret = setup_selinux('))(
          body(app, 'int escape_with_root_profile(void)')))
check('out_abort_creds calls abort_creds',
      lambda: (lambda e: 'abort_creds(cred)' in e[e.index('out_abort_creds:'):])(body(app, 'int escape_with_root_profile(void)')))
check('setup_selinux returns an error code', re.search(r'int setup_selinux\(const char \*domain, struct cred \*cred\)', src['selinux/selinux.c']))
check('escape_to_root_for_init aborts on failure', lambda: 'abort_creds(cred)' in body(app, 'void escape_to_root_for_init(void)'))
check('policy administration requires uid 0, ksu domain and CAP_MAC_ADMIN',
      lambda: (lambda p: 'current_uid()' in p and 'is_ksu_domain()' in p and 'CAP_MAC_ADMIN' in p)(
          body(src['supercall/perm.c'], 'bool may_administer_sepolicy(void)')))
check('SET_SEPOLICY uses may_administer_sepolicy',
      re.search(r'KSU_IOCTL_SET_SEPOLICY,\s*\.name = "SET_SEPOLICY",\s*\.handler = do_set_sepolicy,\s*\.perm_check = may_administer_sepolicy',
                src['supercall/dispatch.c']))
check('a failing batch command discards the new policy',
      re.search(r'ret = apply_one_sepolicy_cmd\(db, &header, args\);\s*if \(ret < 0\) \{.*?goto out_drop_new_policy;', rules, re.S))
check('runtime rules on the security class or all classes are refused', '!strcmp(args[2], "security")' in rules)
for perm_name in ('setenforce', 'load_policy', 'setbool', 'setcheckreqprot', 'setsecparam'):
    check(f'ksu domain loses security:{perm_name}', f'ksu_deny(db, KERNEL_SU_DOMAIN, ALL, "security", "{perm_name}")' in rules)
check('manual sucompat hook propagates elevation failure', re.search(r'int err = escape_with_root_profile\(\);\s*if \(err\)', src['feature/sucompat.c']))
check('legacy policydb allocations checked', rules.count('if (!oldpolicydb)') >= 2)
for name, ok in checks:
    print(('PASS ' if ok else 'FAIL ') + name)
print(f'{sum(ok for _, ok in checks)}/{len(checks)} checks pass')
sys.exit(0 if all(ok for _, ok in checks) else 1)
