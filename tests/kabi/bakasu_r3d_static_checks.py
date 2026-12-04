#!/usr/bin/env python3
"""Static checks of the BakaSU r3d changes (0009, 0010) in a kernel tree. Complements
bakasu_static_checks.py (19 r3c checks, unchanged) and bakasu_r3d_harness.py (compiled tests).
They prove what the source contains, not runtime behaviour on the device.

Usage: bakasu_r3d_static_checks.py <kernel tree> [--config <out>/.config]   (exit 0 = all pass)
"""
import argparse
import re
import sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument('tree', type=Path)
ap.add_argument('--config', type=Path)
a = ap.parse_args()
K = a.tree / 'KernelSU/kernel'
src = {p: (K / p).read_text() for p in ('selinux/rules.c', 'policy/app_profile.c', 'supercall/perm.c',
                                         'supercall/dispatch.c', 'manager/throne_tracker.c')}


def body(text, signature):
    i = text.index(signature)
    depth, j = 0, text.index('{', i)
    for k in range(j, len(text)):
        depth += {'{': 1, '}': -1}.get(text[k], 0)
        if depth == 0:
            return text[j:k + 1]
    raise ValueError(signature)


def perm_of(name):
    m = re.search(r'\.name = "' + name + r'",\s*\.handler = \w+,\s*\.perm_check = (\w+)', src['supercall/dispatch.c'])
    return m.group(1) if m else None


checks = []


def check(name, cond):
    try:
        ok = bool(cond() if callable(cond) else cond)
    except (ValueError, AttributeError):
        ok = False
    checks.append((name, ok))


perm = src['supercall/perm.c']
for cmd in ('SET_DYNAMIC_MANAGER', 'REPORT_EVENT', 'GET_SULOG_FD'):
    check(f'{cmd} requires the full root grant (is_unrestricted_root)', perm_of(cmd) == 'is_unrestricted_root')
for cmd in ('SET_FEATURE', 'MANAGE_TRY_UMOUNT', 'NUKE_EXT4_SYSFS'):
    check(f'{cmd} requires the authenticated manager or full root (may_administer_ksu)', perm_of(cmd) == 'may_administer_ksu')
for cmd in ('GET_APP_PROFILE', 'SET_APP_PROFILE'):
    check(f'{cmd} stays manager-only', perm_of(cmd) == 'only_manager')
check('SET_SEPOLICY keeps may_administer_sepolicy (r3c)', perm_of('SET_SEPOLICY') == 'may_administer_sepolicy')
check('only_manager() is the authenticated manager', lambda: 'is_authenticated_manager()' in body(perm, 'bool only_manager(void)'))
check('authenticated manager excludes restricted tasks',
      lambda: (lambda b: 'ksu_task_is_restricted()' in b and 'is_manager()' in b)(body(perm, 'bool is_authenticated_manager(void)')))
check('full root checks uid, euid, suid and fsuid',
      lambda: all(f'cred->{f}' in body(perm, 'bool is_unrestricted_root(void)') for f in ('uid', 'euid', 'suid', 'fsuid')))
check('full root checks the restricted flag, the ksu domain and the full capability set',
      lambda: (lambda b: 'ksu_task_is_restricted()' in b and 'is_task_ksu_domain(cred)' in b and 'CAP_FULL_SET' in b
               and 'cap_effective' in b and 'cap_permitted' in b)(body(perm, 'bool is_unrestricted_root(void)')))
check('restricted flag is TIF_KSU_DISABLE_ESCAPE_WITH_ROOT',
      lambda: 'TIF_KSU_DISABLE_ESCAPE_WITH_ROOT' in body(perm, 'static bool ksu_task_is_restricted(void)'))
esc = body(src['policy/app_profile.c'], 'int escape_with_root_profile(void)')
check('escape marks every non-full profile as restricted',
      re.search(r'restricted = profile->uid != 0 \|\| !cap_issubset\(full, cred->cap_permitted\) \|\| !is_task_ksu_domain\(cred\);', esc))
check('restricted marking is computed before commit_creds and applied after it',
      lambda: esc.index('restricted = ') < esc.index('commit_creds(cred)') <
      esc.index('if ((profile->flags & FLAG_KSU_NO_NEW_PRIVS) || restricted)'))
check('escape still refuses a marked task', 'if (test_thread_flag(TIF_KSU_DISABLE_ESCAPE_WITH_ROOT))' in esc)
check('packages.list rename hook ignores restricted tasks',
      lambda: 'test_thread_flag(TIF_KSU_DISABLE_ESCAPE_WITH_ROOT)' in body(src['manager/throne_tracker.c'],
                                                                        'void ksu_handle_rename(struct dentry *old_dentry'))
check('permission denials are rate-limited', 'pr_warn_ratelimited("ksu ioctl: permission denied' in src['supercall/dispatch.c'])
hs = body(src['selinux/rules.c'], 'int handle_sepolicy(void __user *user_data, u64 data_len)')
check('sel_mutex_held declared before the first goto', lambda: hs.index('bool sel_mutex_held = false;') < hs.index('goto out_free'))
check('sel_mutex_held set right after ksu_lock_sel_mutex_legacy',
      re.search(r'ksu_lock_sel_mutex_legacy\(\);\s*sel_mutex_held = true;', hs))
check('out_free unlocks sel_mutex only when held',
      re.search(r'out_free:\s*vfree\(payload\);\s*#if[^\n]*\n\s*if \(sel_mutex_held\)\s*ksu_unlock_sel_mutex_legacy\(\);', hs))
check('handle_sepolicy has exactly one sel_mutex lock and one unlock site',
      hs.count('ksu_lock_sel_mutex_legacy();') == 1 and hs.count('ksu_unlock_sel_mutex_legacy();') == 1)
if a.config:
    cfg = a.config.read_text()
    check('CONFIG_KSU_TOOLKIT_SUPPORT disabled (no unauthenticated CHANGE_MANAGER_UID)',
          '# CONFIG_KSU_TOOLKIT_SUPPORT is not set' in cfg)
    check('CONFIG_KSU_MULTI_MANAGER_SUPPORT disabled', '# CONFIG_KSU_MULTI_MANAGER_SUPPORT is not set' in cfg)
for name, ok in checks:
    print(('PASS ' if ok else 'FAIL ') + name)
print(f'{sum(ok for _, ok in checks)}/{len(checks)} checks pass')
sys.exit(0 if all(ok for _, ok in checks) else 1)
