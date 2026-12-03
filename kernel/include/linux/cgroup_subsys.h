/*
 * List of cgroup subsystems.
 *
 * DO NOT ADD ANY SUBSYSTEM WITHOUT EXPLICIT ACKS FROM CGROUP MAINTAINERS.
 */

/*
 * This file *must* be included with SUBSYS() defined.
 */

#if IS_ENABLED(CONFIG_CPUSETS)
SUBSYS(cpuset)
#endif

#if IS_ENABLED(CONFIG_CGROUP_SCHED)
SUBSYS(cpu)
#endif

#if IS_ENABLED(CONFIG_CGROUP_CPUACCT)
SUBSYS(cpuacct)
#endif

#if IS_ENABLED(CONFIG_CGROUP_SCHEDTUNE)
SUBSYS(schedtune)
#endif

#if IS_ENABLED(CONFIG_BLK_CGROUP)
SUBSYS(io)
#endif

#if IS_ENABLED(CONFIG_MEMCG)
SUBSYS(memory)
#endif

#if IS_ENABLED(CONFIG_CGROUP_FREEZER)
SUBSYS(freezer)
#endif

#if IS_ENABLED(CONFIG_CGROUP_NET_CLASSID)
SUBSYS(net_cls)
#endif

#if IS_ENABLED(CONFIG_CGROUP_PERF)
SUBSYS(perf_event)
#endif

#if IS_ENABLED(CONFIG_CGROUP_NET_PRIO)
SUBSYS(net_prio)
#endif

#if IS_ENABLED(CONFIG_CGROUP_HUGETLB)
SUBSYS(hugetlb)
#endif

/*
 * The following subsystems are not supported on the default hierarchy.
 */
#if IS_ENABLED(CONFIG_CGROUP_DEBUG)
SUBSYS(debug)
#endif

/*
 * DO NOT ADD ANY SUBSYSTEM WITHOUT EXPLICIT ACKS FROM CGROUP MAINTAINERS.
 */

/*
 * a01q v0.3.0 kABI: subsystems that the stock SM-A015M kernel does not have.
 * They are listed after every other subsystem and through SUBSYS_EXT(), so the
 * stock subsystems keep their ids and the stock-sized arrays in struct css_set
 * and struct cgroup keep their layout (see cgroup-defs.h).
 */
#ifndef SUBSYS_EXT
#define SUBSYS_EXT(_x) SUBSYS(_x)
#define __A01Q_SUBSYS_EXT_DEFAULT
#endif

#if IS_ENABLED(CONFIG_CGROUP_DEVICE)
SUBSYS_EXT(devices)
#endif

#if IS_ENABLED(CONFIG_CGROUP_PIDS)
SUBSYS_EXT(pids)
#endif

#ifdef __A01Q_SUBSYS_EXT_DEFAULT
#undef SUBSYS_EXT
#undef __A01Q_SUBSYS_EXT_DEFAULT
#endif
