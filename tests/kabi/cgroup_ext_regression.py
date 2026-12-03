#!/usr/bin/env python3
"""Regression test for the a01q kABI cgroup extension (r3b defect found by Codex, fixed in r3c).

Usage: cgroup_ext_regression.py <kernel tree> [--expect-fail]

Builds a small userspace C program from the REAL source of the given tree:
  * `struct css_set` and the kABI accessors, copied from include/linux/cgroup-defs.h;
  * the css_set conversion used by css_task_iter_advance_css_set(), copied from kernel/cgroup.c.
For every subsystem id (6 stock + 2 extension) it takes the e_cset_node slot of a css_set through
cset_e_cset_node() and converts it back with the iterator's expression; the result must be the same
css_set. On r3b the iterator used container_of(..., e_cset_node[id]) and returns a wrong pointer for
the extension ids; on r3c it uses cset_from_e_cset_node(). Exit 0 on pass (or, with --expect-fail,
when the defect is reproduced), 1 otherwise. Needs gcc; reads the tree only.
"""
import re, subprocess, sys, tempfile
from pathlib import Path

STUBS = r'''
#include <stdio.h>
#include <stdlib.h>
#include <stddef.h>
#include <stdbool.h>
#define __rcu
#define container_of(ptr, type, member) ((type *)((char *)(ptr) - offsetof(type, member)))
#define ALIGN(x, a) (((x) + (a) - 1) & ~((unsigned long)(a) - 1))
struct list_head { struct list_head *next, *prev; };
struct hlist_node { struct hlist_node *next, **pprev; };
struct rcu_head { void *next; void (*func)(struct rcu_head *); };
typedef struct { int counter; } atomic_t;
struct cgroup { int level; int ancestor_ids[]; };
struct cgroup_subsys_state { int dummy; };
/* this unit: 6 stock subsystems (cpuset, cpu, cpuacct, schedtune, memory, freezer) + devices, pids */
enum { CGROUP_SUBSYS_ABI_COUNT = 6, CGROUP_SUBSYS_COUNT = 8 };
#define CGROUP_SUBSYS_EXT_COUNT (CGROUP_SUBSYS_COUNT - CGROUP_SUBSYS_ABI_COUNT)
'''


def extract(tree):
    defs = (tree / 'include/linux/cgroup-defs.h').read_text()
    i = defs.index('struct css_set {')
    cset = defs[i:defs.index('\n};\n', i) + 4]
    acc = []
    for name in ('cset_e_cset_node', 'cset_from_e_cset_node'):
        m = re.search(r'static inline [^\n]*\b' + name + r'\(.*?\n\}\n', defs, re.S)
        if m:
            acc.append(m.group(0))
    m = re.search(r'struct cgroup_ext \{.*?\n\};\n', defs, re.S)
    acc.append(m.group(0))
    m = re.search(r'#define CGROUP_ALLOC_SIZE\(level\).*?\n(?:.*\\\n)*.*\n', defs)
    acc.append(m.group(0))
    m = re.search(r'static inline struct cgroup_ext \*cgroup_ext\(.*?\n\}\n', defs, re.S)
    acc.append(m.group(0).replace('&container_of(cgrp, struct cgroup_root, cgrp)->cgrp_ext', '(struct cgroup_ext *)0'))
    src = (tree / 'kernel/cgroup.c').read_text()
    f = src.index('static void css_task_iter_advance_css_set(')
    m = re.search(r'if \(it->ss\) \{\s*cset = (.*?);\s*\}', src[f:f + 2000], re.S)
    conv = ' '.join(m.group(1).split()).replace('it->ss->id', '(SSID)').replace('(l,', '(NODE,').replace('(l ,', '(NODE,')
    return cset, acc, conv


def main():
    tree = Path(sys.argv[1])
    expect_fail = '--expect-fail' in sys.argv
    cset, acc, conv = extract(tree)
    if not acc:
        sys.exit('accessors not found in the tree')
    prog = STUBS + cset + '\n'.join(acc) + rf'''
#define ITER_CONVERT(NODE, SSID) ({conv})
int main(void) {{
    int bad = 0;
    for (int ssid = 0; ssid < CGROUP_SUBSYS_COUNT; ssid++) {{
        struct css_set *cs = calloc(1, sizeof(*cs));
        struct list_head *node = cset_e_cset_node(cs, ssid);
        struct css_set *got = ITER_CONVERT(node, ssid);
        long delta = (long)((char *)got - (char *)cs);
        printf("ssid %d (%s): node at +%ld, iterator css_set %s (delta %ld bytes)\n", ssid,
               ssid < CGROUP_SUBSYS_ABI_COUNT ? "stock" : "extension", (long)((char *)node - (char *)cs),
               got == cs ? "OK" : "WRONG", delta);
        bad += got != cs;
        free(cs);
    }}
    printf("%s\n", bad ? "DEFECT PRESENT" : "ALL IDS CORRECT");
    /* non-root cgroups: the extension must lie inside CGROUP_ALLOC_SIZE(level) and be aligned */
    int oob = 0;
    for (int level = 1; level <= 64; level++) {{
        size_t size = CGROUP_ALLOC_SIZE(level);
        struct cgroup *cg = calloc(1, size);
        cg->level = level;
        struct cgroup_ext *e = cgroup_ext(cg);
        char *end = (char *)e + sizeof(*e);
        if ((char *)e < (char *)&cg->ancestor_ids[level + 1] || end > (char *)cg + size ||
            ((unsigned long)e % __alignof__(struct cgroup_ext)))
            oob++, printf("level %d: extension outside allocation or misaligned\n", level);
        free(cg);
    }}
    printf("allocation bounds for levels 1-64: %s\n", oob ? "FAIL" : "OK");
    if (oob) return 3;
    return bad ? 2 : 0;
}}
'''
    with tempfile.TemporaryDirectory() as t:
        c, exe = Path(t, 't.c'), Path(t, 't')
        c.write_text(prog)
        cc = subprocess.run(['gcc', '-std=gnu11', '-O1', '-Wall', '-Wno-unused-function', '-o', str(exe), str(c)],
                            capture_output=True, text=True)
        if cc.returncode:
            print(cc.stderr[-3000:])
            sys.exit('compile failed')
        r = subprocess.run([str(exe)], capture_output=True, text=True)
    print(f'tree: {tree}\niterator expression: {conv}')
    print(r.stdout, end='')
    defect = r.returncode == 2
    sys.exit(0 if defect == expect_fail else 1)


if __name__ == '__main__':
    main()
