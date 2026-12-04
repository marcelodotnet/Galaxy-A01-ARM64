#!/usr/bin/env python3
"""Compiled regression harness for the BakaSU r3d findings (a01q v0.3.0).

Usage: bakasu_r3d_harness.py <KernelSU/kernel dir> [--uapi DIR] [--json OUT]

Executable tests, not text checks: the REAL functions are cut out of the given KernelSU tree and
compiled in userspace (gcc, -fsanitize=address,undefined) against small mocks of the kernel APIs
they call. Fault injection drives every error path. Four suites:

  A  handle_sepolicy() legacy (< 5.10) path, selinux/rules.c: sel_mutex acquire/release balance,
     policy rwlock balance and order, allocations, policydb lifetime, atomic batch, error codes.
  B  supercall authorization matrix: the real supercall/perm.c predicates and the real dispatch
     table of supercall/dispatch.c, evaluated for the five roles of the r3d request and their
     variants (restricted profiles, manager impersonation after setuid, uid-0 daemons, ...).
  C  escape_with_root_profile(), policy/app_profile.c: transactional elevation (abort_creds on
     every failure), restricted-elevation marking, refusal of re-elevation.
  D  ksu_handle_rename(), manager/throne_tracker.c: manager rescan from a packages.list rename.

The mocks model the kernel calls (credentials, locks, allocators, copy_from_user, thread flags);
they do not prove behaviour on the device. Running the suite on the r3c tree shows the defects
(failing tests); on the r3d tree every test must pass. Exit status 0 only when all tests pass.
"""
import argparse
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

# ----------------------------------------------------------------------------------------------
# Source extraction (comment- and string-aware brace matching)
# ----------------------------------------------------------------------------------------------


def _skip(src, i):
    """If src[i] starts a comment/string/char literal, return the index after it; else None."""
    if src.startswith('//', i):
        j = src.find('\n', i)
        return len(src) if j < 0 else j
    if src.startswith('/*', i):
        return src.index('*/', i + 2) + 2
    if src[i] in '"\'':
        q, j = src[i], i + 1
        while src[j] != q:
            j += 2 if src[j] == '\\' else 1
        return j + 1
    return None


def extract_function(src, header_regex):
    m = re.search(header_regex, src, re.M)
    if not m:
        raise SystemExit(f'function not found: {header_regex}')
    i = src.index('{', m.end())
    depth = 0
    while True:
        k = _skip(src, i)
        if k is not None:
            i = k
            continue
        c = src[i]
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return src[m.start():i + 1]
        i += 1


def strip_includes(src):
    return '\n'.join(l for l in src.splitlines() if not l.lstrip().startswith('#include'))


def uapi_consts(path):
    out = []
    for name, val in re.findall(r'DEFINE_KSU_UAPI_CONST\(\s*__u32\s*,\s*(\w+)\s*,\s*(\w+)\s*\)', path.read_text()):
        out.append(f'enum {{ {name} = ({val}) }};')
    return '\n'.join(out)


def dispatch_table(src):
    body = src[src.index('ksu_ioctl_handlers[]'):]
    body = body[:body.index('.cmd = 0')]
    entries = []
    for blk in re.findall(r'\{(.*?)\}', body, re.S):
        name = re.search(r'\.name\s*=\s*"(\w+)"', blk)
        perm = re.search(r'\.perm_check\s*=\s*(\w+)', blk)
        sess = re.search(r'\.allow_su_session\s*=\s*true', blk)
        if name and perm:
            entries.append((name.group(1), perm.group(1), bool(sess)))
    return entries


# ----------------------------------------------------------------------------------------------
# Common C prelude
# ----------------------------------------------------------------------------------------------

PRELUDE = r'''
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32; typedef uint64_t u64;
typedef int32_t __s32; typedef uint32_t __u32; typedef uint64_t __u64;
#define __user
#define likely(x) (x)
#define unlikely(x) (x)
#define KERNEL_VERSION(a, b, c) (((a) << 16) + ((b) << 8) + (c))
#define LINUX_VERSION_CODE KERNEL_VERSION(4, 9, 227)
static int verbose;
#define pr_err(...) do { if (verbose) fprintf(stderr, __VA_ARGS__); } while (0)
#define pr_info(...) pr_err(__VA_ARGS__)
#define pr_warn(...) pr_err(__VA_ARGS__)
#define pr_warn_ratelimited(...) pr_err(__VA_ARGS__)
static int fails;
#define CHECK(name, cond) do { int ok_ = !!(cond); printf("%s|%s|%s\n", ok_ ? "PASS" : "FAIL", T, name); if (!ok_) fails++; } while (0)
'''

CAPS = r'''
typedef struct { u32 cap[2]; } kernel_cap_t;
#define CAP_LAST_CAP 37
#define CAP_FULL_SET ((kernel_cap_t){ { ~0u, (1u << ((CAP_LAST_CAP + 1) % 32)) - 1 } })
#define CAP_DAC_READ_SEARCH 2
#define CAP_SYS_MODULE 16
#define CAP_SYS_ADMIN 21
#define CAP_MAC_ADMIN 33
static inline bool cap_issubset(kernel_cap_t a, kernel_cap_t set)
{ return !(a.cap[0] & ~set.cap[0]) && !(a.cap[1] & ~set.cap[1]); }
static inline kernel_cap_t cap_drop1(kernel_cap_t c, int b) { c.cap[b / 32] &= ~(1u << (b % 32)); return c; }
static inline bool cap_has(kernel_cap_t c, int b) { return c.cap[b / 32] & (1u << (b % 32)); }
static const kernel_cap_t CAP_EMPTY = { { 0, 0 } };
#define TIF_KSU_DISABLE_ESCAPE_WITH_ROOT 63
static unsigned long long thread_flags;
static int test_thread_flag(int f) { return !!(thread_flags & (1ULL << f)); }
static void set_thread_flag(int f) { thread_flags |= 1ULL << f; }
#define ksu_get_uid_t(x) (x)
'''

# ----------------------------------------------------------------------------------------------
# Suite A: handle_sepolicy legacy path
# ----------------------------------------------------------------------------------------------

SUITE_A = r'''
#define ALL NULL
#define GFP_KERNEL 0
struct policydb { int id; int applied; int live; };
static struct policydb live_db;
static int db_live, destroy_err, avc_resets;
static int fail_vmalloc, fail_copy, fail_kcalloc, fail_dup, fail_apply_at, apply_calls;
static int sel_locked, sel_lock_n, sel_unlock_n, sel_unheld_release, sel_double_acquire;
static int rw_locked, rw_err, order_err;
static int vm_out, k_out;
static struct policydb *get_policydb(void) { return &live_db; }
static void ksu_lock_sel_mutex_legacy(void) { if (sel_locked) sel_double_acquire++; sel_locked = 1; sel_lock_n++; }
static void ksu_unlock_sel_mutex_legacy(void) { if (!sel_locked) sel_unheld_release++; sel_locked = 0; sel_unlock_n++; }
static void ksu_lock_sepolicy_legacy(void) { if (rw_locked) rw_err++; if (!sel_locked) order_err++; rw_locked = 1; }
static void ksu_unlock_sepolicy_legacy(void) { if (!rw_locked) rw_err++; rw_locked = 0; }
static void *vmalloc(size_t n) { if (fail_vmalloc) return NULL; vm_out++; return malloc(n); }
static void vfree(void *p) { if (p) { vm_out--; free(p); } }
static void *kcalloc(size_t n, size_t s, int f) { (void)f; if (fail_kcalloc) return NULL; k_out++; return calloc(n, s); }
static void kfree(void *p) { if (p) { k_out--; free(p); } }
static unsigned long copy_from_user(void *d, const void *s, size_t n) { if (fail_copy) return n; memcpy(d, s, n); return 0; }
static int getenforce(void) { return 1; }
static void reset_avc_cache(void) { avc_resets++; }
static int ksu_dup_policydb(struct policydb *old_db, struct policydb *new_db)
{
    ksu_lock_sepolicy_legacy(); ksu_unlock_sepolicy_legacy();
    if (fail_dup) return -ENOMEM;
    *new_db = *old_db; new_db->live = 1; db_live++;
    return 4096;
}
static void ksu_destroy_policydb(struct policydb *db) { if (!db->live) destroy_err++; else { db->live = 0; db_live--; } }
@@UAPI@@
@@PARSER@@
static int apply_one_sepolicy_cmd(struct policydb *db, const struct sepol_data *header, const char **args)
{
    (void)header; (void)args;
    if (apply_calls++ == fail_apply_at) return -EPERM;
    db->applied++;
    return 0;
}
@@FUNC@@

static void reset(void)
{
    live_db = (struct policydb){ .id = 1, .applied = 0, .live = 1 };
    db_live = 1; destroy_err = avc_resets = 0;
    fail_vmalloc = fail_copy = fail_kcalloc = fail_dup = 0; fail_apply_at = -1; apply_calls = 0;
    sel_locked = sel_lock_n = sel_unlock_n = sel_unheld_release = sel_double_acquire = 0;
    rw_locked = rw_err = order_err = 0; vm_out = k_out = 0;
}
static size_t put_attr(u8 *b, const char *a)
{
    struct sepol_data h = { KSU_SEPOLICY_CMD_ATTR, 0 };
    u32 len = (u32)strlen(a);
    memcpy(b, &h, sizeof(h)); memcpy(b + sizeof(h), &len, 4); memcpy(b + sizeof(h) + 4, a, len + 1);
    return sizeof(h) + 4 + len + 1;
}
static u8 buf[4096];
static size_t batch(int n) { size_t o = 0; for (int i = 0; i < n; i++) o += put_attr(buf + o, "x"); return o; }
/* invariants that must hold after every call, whatever the path */
static void common(const char *T, int expect_lock)
{
    CHECK("no release without acquisition", sel_unheld_release == 0);
    CHECK("no double acquisition", sel_double_acquire == 0);
    CHECK("mutex released exactly once per acquisition", sel_lock_n == sel_unlock_n);
    CHECK(expect_lock ? "mutex acquired once" : "mutex never acquired", sel_lock_n == expect_lock);
    CHECK("mutex not held on return", sel_locked == 0);
    CHECK("policy rwlock balanced and taken under sel_mutex", rw_locked == 0 && rw_err == 0 && order_err == 0);
    CHECK("no vmalloc/kcalloc leak", vm_out == 0 && k_out == 0);
    CHECK("exactly one live policydb (no leak, no double destroy)", db_live == 1 && destroy_err == 0);
}
static void unchanged(const char *T)
{
    CHECK("installed policy unchanged", live_db.id == 1 && live_db.applied == 0 && avc_resets == 0);
}
int main(int argc, char **argv)
{
    int r; size_t n; const char *T;
    (void)argv; verbose = argc > 1;
    T = "A01 data_len 0 (before mutex)"; reset(); r = handle_sepolicy(buf, 0);
    CHECK("returns -EINVAL", r == -EINVAL); common(T, 0); unchanged(T);
    T = "A02 batch too large (before mutex)"; reset(); r = handle_sepolicy(buf, KSU_SEPOLICY_MAX_BATCH_SIZE + 1ULL);
    CHECK("returns -E2BIG", r == -E2BIG); common(T, 0); unchanged(T);
    T = "A03 vmalloc failure (allocation, before mutex)"; reset(); fail_vmalloc = 1; r = handle_sepolicy(buf, batch(1));
    CHECK("returns -ENOMEM", r == -ENOMEM); common(T, 0); unchanged(T);
    T = "A04 copy_from_user failure (before mutex)"; reset(); fail_copy = 1; r = handle_sepolicy(buf, batch(1));
    CHECK("returns -EFAULT", r == -EFAULT); common(T, 0); unchanged(T);
    T = "A05 policydb kcalloc failure (allocation, before mutex)"; reset(); fail_kcalloc = 1; r = handle_sepolicy(buf, batch(1));
    CHECK("returns -ENOMEM", r == -ENOMEM); common(T, 0); unchanged(T);
    T = "A06 ksu_dup_policydb failure (after mutex)"; reset(); fail_dup = 1; r = handle_sepolicy(buf, batch(1));
    CHECK("returns the dup error", r == -ENOMEM); common(T, 1); unchanged(T);
    T = "A07 truncated command header (after mutex)"; reset(); n = batch(1); r = handle_sepolicy(buf, n + 3);
    CHECK("returns -EINVAL", r == -EINVAL); common(T, 1); unchanged(T);
    T = "A08 missing argument (after mutex)"; reset();
    { struct sepol_data h = { KSU_SEPOLICY_CMD_NORMAL_PERM, KSU_SEPOLICY_SUBCMD_NORMAL_PERM_ALLOW }; memcpy(buf, &h, sizeof(h)); n = sizeof(h); }
    r = handle_sepolicy(buf, n);
    CHECK("returns -EINVAL", r == -EINVAL); common(T, 1); unchanged(T);
    T = "A09 rule application fails at command 2 of 3 (batch failure)"; reset(); fail_apply_at = 1; r = handle_sepolicy(buf, batch(3));
    CHECK("returns the command error", r == -EPERM); CHECK("whole batch discarded", live_db.applied == 0);
    common(T, 1); unchanged(T);
    T = "A10 rule application fails at command 1 of 1"; reset(); fail_apply_at = 0; r = handle_sepolicy(buf, batch(1));
    CHECK("returns the command error", r == -EPERM); common(T, 1); unchanged(T);
    T = "A11 success, batch of 3"; reset(); r = handle_sepolicy(buf, batch(3));
    CHECK("returns the command count", r == 3); CHECK("new policy installed atomically", live_db.applied == 3 && live_db.live == 1);
    CHECK("AVC reset once", avc_resets == 1); common(T, 1);
    T = "A12 copy_from_user failure, then a successful call"; reset(); fail_copy = 1; r = handle_sepolicy(buf, batch(1));
    fail_copy = 0; r = handle_sepolicy(buf, batch(2));
    CHECK("second call succeeds", r == 2);
    CHECK("mutex acquire/release balanced over both calls", sel_lock_n == 1 && sel_unlock_n == 1);
    CHECK("no release without acquisition", sel_unheld_release == 0); CHECK("mutex not held on return", sel_locked == 0);
    return fails ? 1 : 0;
}
'''

# ----------------------------------------------------------------------------------------------
# Suite B: authorization matrix
# ----------------------------------------------------------------------------------------------

SUITE_B = r'''
struct cred { u32 uid, euid, suid, fsuid; kernel_cap_t cap_effective, cap_permitted; bool ksu_domain; };
static struct cred cur;
static const struct cred *current_cred(void) { return &cur; }
static u32 current_uid(void) { return cur.uid; }
static u32 current_euid(void) { return cur.euid; }
static bool is_task_ksu_domain(const struct cred *c) { return c->ksu_domain; }
static bool is_ksu_domain(void) { return cur.ksu_domain; }
static bool capable(int c) { return cap_has(cur.cap_effective, c); }
#define MANAGER_UID 10050
static bool ksu_is_manager_uid(u32 uid) { return uid % 100000 == MANAGER_UID; }
static bool is_manager(void) { return ksu_is_manager_uid(cur.uid); }
static bool ksu_is_allow_uid_for_current(u32 uid)
{
    if (uid == 0) return is_ksu_domain();
    return ksu_is_manager_uid(uid) || uid == 10124;
}
@@PERM@@
struct entry { const char *name; bool (*perm)(void); bool su_session; };
static const struct entry table[] = {
@@TABLE@@
};
struct role { const char *name; u32 uid; kernel_cap_t caps; bool ksu; bool tainted; bool su_fd; };
int main(void)
{
    kernel_cap_t full = CAP_FULL_SET;
    kernel_cap_t restricted = cap_drop1(cap_drop1(full, CAP_MAC_ADMIN), CAP_SYS_ADMIN);
    kernel_cap_t policy_only = cap_drop1(full, CAP_SYS_ADMIN);
    const struct role roles[] = {
        { "R1 ordinary app", 10123, CAP_EMPTY, false, false, false },
        { "R1b allowlisted app (before su)", 10124, CAP_EMPTY, false, false, false },
        { "R2 authenticated manager", MANAGER_UID, CAP_EMPTY, false, false, false },
        { "R3 full root (full profile, ksud from init)", 0, full, true, false, false },
        { "R4 restricted uid0 profile (no MAC_ADMIN/SYS_ADMIN)", 0, restricted, true, true, false },
        { "R4b restricted uid0 profile, full caps, other domain", 0, full, false, true, false },
        { "R4c restricted, setuid to manager uid (no caps)", MANAGER_UID, CAP_EMPTY, true, true, false },
        { "R4d restricted, setuid to manager uid (caps kept)", MANAGER_UID, restricted, true, true, false },
        { "R4e restricted uid0 with su-session fd", 0, restricted, true, true, true },
        { "R5 SELinux policy administrator (restricted + MAC_ADMIN)", 0, policy_only, true, true, false },
        { "R6 full root after DISABLE_ESCAPE_TO_ROOT", 0, full, true, true, false },
        { "R7 uid0 system daemon (full caps, not ksu domain)", 0, full, false, false, false },
    };
    for (size_t r = 0; r < sizeof(roles) / sizeof(roles[0]); r++) {
        const struct role *ro = &roles[r];
        cur = (struct cred){ ro->uid, ro->uid, ro->uid, ro->uid, ro->caps, ro->caps, ro->ksu };
        thread_flags = ro->tainted ? (1ULL << TIF_KSU_DISABLE_ESCAPE_WITH_ROOT) : 0;
        for (size_t i = 0; i < sizeof(table) / sizeof(table[0]); i++) {
            bool ok = !table[i].perm || table[i].perm() || (table[i].su_session && ro->su_fd);
            printf("M|%s|%s|%d\n", ro->name, table[i].name, ok);
        }
    }
    return 0;
}
'''

ALWAYS = {'GET_INFO', 'GET_INFO_LEGACY', 'CHECK_SAFEMODE', 'GET_FULL_VERSION'}
QUERY = {'GET_ALLOW_LIST', 'GET_DENY_LIST', 'NEW_GET_ALLOW_LIST', 'NEW_GET_DENY_LIST', 'UID_GRANTED_ROOT',
         'UID_SHOULD_UMOUNT', 'GET_MANAGER_APPID', 'GET_FEATURE', 'GET_WRAPPER_FD', 'MANAGE_MARK',
         'GET_HOOK_TYPE', 'GET_MANAGERS', 'GET_KERNEL_PATCH_IMPLEMENT'}
ROOT_SELF = {'SET_INIT_PGRP', 'DISABLE_ESCAPE_TO_ROOT'}
ADMIN_MGR = {'SET_FEATURE', 'MANAGE_TRY_UMOUNT', 'NUKE_EXT4_SYSFS'}
ADMIN_ROOT = {'SET_DYNAMIC_MANAGER', 'REPORT_EVENT', 'GET_SULOG_FD'}
PROFILE = {'GET_APP_PROFILE', 'SET_APP_PROFILE'}
SEPOL = {'SET_SEPOLICY'}
GRANT = {'GRANT_ROOT'}
# Administrative = state-changing KernelSU administration (the object of the r3d finding).
ADMINISTRATIVE = ADMIN_MGR | ADMIN_ROOT | PROFILE | SEPOL

EXPECTED = {
    'R1 ordinary app': ALWAYS,
    'R1b allowlisted app (before su)': ALWAYS | GRANT,
    'R2 authenticated manager': ALWAYS | GRANT | QUERY | ADMIN_MGR | PROFILE,
    'R3 full root (full profile, ksud from init)': ALWAYS | GRANT | QUERY | ROOT_SELF | ADMIN_MGR | ADMIN_ROOT | SEPOL,
    'R4 restricted uid0 profile (no MAC_ADMIN/SYS_ADMIN)': ALWAYS | GRANT | QUERY | ROOT_SELF,
    'R4b restricted uid0 profile, full caps, other domain': ALWAYS | QUERY | ROOT_SELF,
    'R4c restricted, setuid to manager uid (no caps)': ALWAYS | GRANT | QUERY,
    'R4d restricted, setuid to manager uid (caps kept)': ALWAYS | GRANT | QUERY,
    'R4e restricted uid0 with su-session fd': ALWAYS | GRANT | QUERY | ROOT_SELF,
    'R5 SELinux policy administrator (restricted + MAC_ADMIN)': ALWAYS | GRANT | QUERY | ROOT_SELF | SEPOL,
    'R6 full root after DISABLE_ESCAPE_TO_ROOT': ALWAYS | GRANT | QUERY | ROOT_SELF | SEPOL,
    'R7 uid0 system daemon (full caps, not ksu domain)': ALWAYS | QUERY | ROOT_SELF,
}

# ----------------------------------------------------------------------------------------------
# Suite C: escape_with_root_profile
# ----------------------------------------------------------------------------------------------

SUITE_C = r'''
#define FLAG_KSU_NO_NEW_PRIVS (1ULL << 0)
#define BUILD_BUG_ON(x) _Static_assert(!(x), "BUILD_BUG_ON")
struct user_struct { int n; };
struct cred { u32 uid, euid, suid, fsuid, gid, egid, sgid, fsgid; unsigned securebits;
              kernel_cap_t cap_effective, cap_permitted, cap_bset, cap_inheritable, cap_ambient;
              bool ksu_domain; struct user_struct *user; };
struct root_profile { __s32 uid, gid; struct { u64 effective; } capabilities; u64 flags; int namespaces;
                      char selinux_domain[64]; };
struct task_struct { int pid; };
static struct task_struct cur_task;
#define current (&cur_task)
static struct cred *cur, base;
static struct root_profile prof;
static int prepared, committed, aborted, profile_refs, fail_prepare, fail_groups, fail_selinux;
static struct cred *prepare_creds(void)
{ if (fail_prepare) return NULL; struct cred *c = malloc(sizeof(*c)); *c = *cur; prepared++; return c; }
static void commit_creds(struct cred *c) { cur = c; committed++; }
static void abort_creds(struct cred *c) { free(c); aborted++; }
static u32 current_euid(void) { return cur->euid; }
static struct root_profile *ksu_get_root_profile(u32 uid) { (void)uid; profile_refs++; return &prof; }
static void ksu_put_root_profile(struct root_profile *p) { (void)p; profile_refs--; }
static struct user_struct users[2];
static struct user_struct *alloc_uid(u32 uid) { (void)uid; return &users[0]; }
static void free_uid(struct user_struct *u) { (void)u; }
static int setup_groups(struct root_profile *p, struct cred *c) { (void)p; (void)c; return fail_groups ? -EINVAL : 0; }
static int setup_selinux(const char *d, struct cred *c)
{ if (fail_selinux) return -EINVAL; c->ksu_domain = !strcmp(d, "u:r:ksu:s0"); return 0; }
static bool is_task_ksu_domain(const struct cred *c) { return c->ksu_domain; }
static void disable_seccomp(void) {}
static void setup_mount_ns(int ns) { (void)ns; }
@@FUNC@@
static u64 caps64(kernel_cap_t c) { u64 v; memcpy(&v, &c, 8); return v; }
static void start(u32 uid, bool tainted)
{
    base = (struct cred){ uid, uid, uid, uid, uid, uid, uid, uid, 0, CAP_EMPTY, CAP_EMPTY, CAP_FULL_SET,
                          CAP_EMPTY, CAP_EMPTY, false, NULL };
    cur = &base; thread_flags = tainted ? (1ULL << TIF_KSU_DISABLE_ESCAPE_WITH_ROOT) : 0;
    prepared = committed = aborted = profile_refs = fail_prepare = fail_groups = fail_selinux = 0;
    prof = (struct root_profile){ 0, 0, { caps64(CAP_FULL_SET) }, 0, 0, "u:r:ksu:s0" };
}
static void tx(const char *T)
{
    CHECK("prepared creds committed or aborted exactly once", prepared == committed + aborted);
    CHECK("root profile reference released", profile_refs == 0);
}
static void untouched(const char *T)
{
    CHECK("credentials unchanged (nothing committed)", cur == &base && committed == 0);
}
int main(void)
{
    const char *T; int r; kernel_cap_t full = CAP_FULL_SET;
    T = "C01 full root profile"; start(10124, false); r = escape_with_root_profile();
    CHECK("returns 0", r == 0); CHECK("elevated to uid 0 in ksu domain", cur->uid == 0 && cur->euid == 0 && cur->ksu_domain);
    CHECK("full capability set", cap_issubset(full, cur->cap_effective));
    CHECK("not marked restricted", !test_thread_flag(TIF_KSU_DISABLE_ESCAPE_WITH_ROOT)); tx(T);
    T = "C02 restricted profile: uid 0 without CAP_MAC_ADMIN"; start(10124, false);
    prof.capabilities.effective = caps64(cap_drop1(full, CAP_MAC_ADMIN)); r = escape_with_root_profile();
    CHECK("returns 0 and elevates", r == 0 && cur->uid == 0);
    CHECK("no CAP_MAC_ADMIN", !cap_has(cur->cap_effective, CAP_MAC_ADMIN));
    CHECK("task marked restricted", test_thread_flag(TIF_KSU_DISABLE_ESCAPE_WITH_ROOT)); tx(T);
    T = "C03 restricted profile: full caps, other SELinux domain"; start(10124, false);
    strcpy(prof.selinux_domain, "u:r:other:s0"); r = escape_with_root_profile();
    CHECK("returns 0", r == 0); CHECK("task marked restricted", test_thread_flag(TIF_KSU_DISABLE_ESCAPE_WITH_ROOT)); tx(T);
    T = "C04 restricted profile: non-zero uid"; start(10124, false); prof.uid = 2000; r = escape_with_root_profile();
    CHECK("returns 0", r == 0); CHECK("task marked restricted", test_thread_flag(TIF_KSU_DISABLE_ESCAPE_WITH_ROOT)); tx(T);
    T = "C05 full profile with FLAG_KSU_NO_NEW_PRIVS"; start(10124, false); prof.flags = FLAG_KSU_NO_NEW_PRIVS;
    r = escape_with_root_profile();
    CHECK("returns 0", r == 0); CHECK("no-new-privs flag set", test_thread_flag(TIF_KSU_DISABLE_ESCAPE_WITH_ROOT)); tx(T);
    T = "C06 restricted task, setuid to an allowed uid, su again"; start(10124, false);
    prof.capabilities.effective = caps64(cap_drop1(full, CAP_MAC_ADMIN)); escape_with_root_profile();
    { unsigned long long fl = thread_flags; start(10124, false); thread_flags = fl; }
    r = escape_with_root_profile();
    CHECK("full root NOT obtained", !(cur->uid == 0 && cap_issubset(full, cur->cap_effective))); untouched(T); tx(T);
    T = "C07 setup_groups failure (transactional)"; start(10124, false); fail_groups = 1; r = escape_with_root_profile();
    CHECK("error propagated", r != 0); untouched(T); CHECK("no flag change", !test_thread_flag(TIF_KSU_DISABLE_ESCAPE_WITH_ROOT)); tx(T);
    T = "C08 setup_selinux failure (transactional)"; start(10124, false); fail_selinux = 1; r = escape_with_root_profile();
    CHECK("error propagated", r != 0); untouched(T); tx(T);
    T = "C09 prepare_creds failure"; start(10124, false); fail_prepare = 1; r = escape_with_root_profile();
    CHECK("returns -ENOMEM", r == -ENOMEM); untouched(T);
    T = "C10 caller already root"; start(0, false); r = escape_with_root_profile();
    untouched(T); tx(T);
    T = "C11 caller marked by DISABLE_ESCAPE_TO_ROOT"; start(10124, true); r = escape_with_root_profile();
    untouched(T); tx(T);
    return fails ? 1 : 0;
}
'''

# ----------------------------------------------------------------------------------------------
# Suite D: packages.list rename hook
# ----------------------------------------------------------------------------------------------

SUITE_D = r'''
#define TRACK_THRONE_FROM_RENAMEAT 1
#define TRACK_THRONE_FORCE_SYNCHRONOUS 2
#define IS_ERR(p) (0)
struct dentry { char d_iname[40]; };
struct task_struct { void *mm; };
static int mm_dummy; static struct task_struct cur_task = { &mm_dummy };
#define current (&cur_task)
static u32 uid_now;
static u32 current_uid(void) { return uid_now; }
static int tracked;
static void track_throne(unsigned int f) { (void)f; tracked++; }
static char *dentry_path_raw(struct dentry *d, char *buf, int len)
{ snprintf(buf, len, "/data/system/%s", d->d_iname); return buf; }
@@FUNC@@
int main(void)
{
    const char *T; struct dentry o = { "packages.list.tmp" }, n = { "packages.list" };
    T = "D01 system_server rename"; uid_now = 1000; thread_flags = 0; tracked = 0; ksu_handle_rename(&o, &n);
    CHECK("manager rescan triggered", tracked == 1);
    T = "D02 restricted task switched to uid 1000"; uid_now = 1000; thread_flags = 1ULL << TIF_KSU_DISABLE_ESCAPE_WITH_ROOT;
    tracked = 0; ksu_handle_rename(&o, &n);
    CHECK("no manager rescan", tracked == 0);
    T = "D03 other uid"; uid_now = 0; thread_flags = 0; tracked = 0; ksu_handle_rename(&o, &n);
    CHECK("no manager rescan", tracked == 0);
    return fails ? 1 : 0;
}
'''


def build_run(tmp, name, code, results, *, parse_matrix=False):
    c = tmp / f'{name}.c'
    exe = tmp / name
    c.write_text(code)
    cc = ['gcc', '-std=gnu11', '-O0', '-g', '-w', '-fsanitize=address,undefined', '-fno-sanitize-recover=all',
          '-o', str(exe), str(c)]
    p = subprocess.run(cc, capture_output=True, text=True)
    if p.returncode:
        results.append(('FAIL', name, 'compile', p.stderr.strip()[:2000]))
        return None
    env = dict(os.environ, ASAN_OPTIONS='detect_leaks=0', UBSAN_OPTIONS='print_stacktrace=1')
    p = subprocess.run([str(exe)], capture_output=True, text=True, env=env)
    if 'runtime error' in p.stderr or 'AddressSanitizer' in p.stderr:
        results.append(('FAIL', name, 'sanitizer', p.stderr.strip()[:2000]))
    if parse_matrix:
        return p.stdout
    for line in p.stdout.splitlines():
        st, test, check = line.split('|', 2)
        results.append((st, name, test, check))
    return p.stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('kernel_dir', type=pathlib.Path)
    ap.add_argument('--uapi', type=pathlib.Path)
    ap.add_argument('--json', type=pathlib.Path)
    a = ap.parse_args()
    k = a.kernel_dir
    uapi = a.uapi or (k.parent / 'uapi')
    rules = (k / 'selinux/rules.c').read_text()
    perm = (k / 'supercall/perm.c').read_text()
    dispatch = (k / 'supercall/dispatch.c').read_text()
    app_profile = (k / 'policy/app_profile.c').read_text()
    throne = (k / 'manager/throne_tracker.c').read_text()
    results = []
    matrix = {}
    with tempfile.TemporaryDirectory(prefix='bakasu-r3d-') as td:
        tmp = pathlib.Path(td)
        # A
        parser = rules[rules.index('#define KSU_SEPOLICY_MAX_BATCH_SIZE'):rules.index('static int apply_one_sepolicy_cmd')]
        func = extract_function(rules, r'^int handle_sepolicy\(void __user \*user_data, u64 data_len\)')
        code = (PRELUDE + SUITE_A).replace('@@UAPI@@', uapi_consts(uapi / 'selinux.h')) \
            .replace('@@PARSER@@', parser).replace('@@FUNC@@', func)
        build_run(tmp, 'suite_a_sepolicy_mutex', code, results)
        # B
        table = dispatch_table(dispatch)
        tbl = ',\n'.join(f'    {{ "{n}", {p}, {str(s).lower()} }}' for n, p, s in table)
        code = (PRELUDE + CAPS + SUITE_B).replace('@@PERM@@', strip_includes(perm)).replace('@@TABLE@@', tbl)
        out = build_run(tmp, 'suite_b_authorization', code, results, parse_matrix=True) or ''
        names = [n for n, _, _ in table]
        for line in out.splitlines():
            _, role, cmd, ok = line.split('|')
            matrix.setdefault(role, {})[cmd] = ok == '1'
        for role, exp in EXPECTED.items():
            got = matrix.get(role)
            if got is None:
                results.append(('FAIL', 'suite_b_authorization', role, 'role not evaluated'))
                continue
            for cmd in names:
                want = cmd in exp
                st = 'PASS' if got[cmd] == want else 'FAIL'
                if st == 'FAIL' or cmd in ADMINISTRATIVE:
                    results.append((st, 'suite_b_authorization', f'{role}: {cmd}',
                                    f'{"allowed" if want else "denied"} expected, '
                                    f'{"allowed" if got[cmd] else "denied"} observed'))
        # C
        func = extract_function(app_profile, r'^int escape_with_root_profile\(void\)')
        code = (PRELUDE + CAPS + SUITE_C).replace('@@FUNC@@', func)
        build_run(tmp, 'suite_c_elevation', code, results)
        # D
        func = extract_function(throne, r'^void ksu_handle_rename\(struct dentry \*old_dentry, struct dentry \*new_dentry\)')
        code = (PRELUDE + CAPS + SUITE_D).replace('@@FUNC@@', func)
        build_run(tmp, 'suite_d_rename_hook', code, results)
    npass = sum(1 for r in results if r[0] == 'PASS')
    for st, suite, test, check in results:
        print(f'{st}  [{suite}] {test} :: {check}')
    print(f'\n{npass}/{len(results)} checks pass')
    if a.json:
        a.json.write_text(json.dumps({'kernel_dir': str(k), 'pass': npass, 'total': len(results),
                                      'results': results, 'matrix': matrix}, indent=1))
    return 0 if results and npass == len(results) else 1


if __name__ == '__main__':
    sys.exit(main())
