#include <linux/types.h>

#include "supercall/internal.h"
#include "manager/manager_identity.h"
#include "policy/allowlist.h"

#include "compat/kernel_compat.h"
#include "selinux/selinux.h"
#include "policy/app_profile.h"
#include <linux/capability.h>
#include <linux/cred.h>
#include <linux/sched.h>
#include <linux/thread_info.h>

/*
 * a01q v0.3.0 r3d: KernelSU administration is separate from the plain root grant.
 *
 * A task carrying TIF_KSU_DISABLE_ESCAPE_WITH_ROOT descends from a restricted elevation
 * (escape_with_root_profile() sets it for every profile other than the full root profile) or
 * gave up elevation itself (DISABLE_ESCAPE_TO_ROOT). The flag is inherited by children and
 * survives setuid() and execve(), so such a task can neither act as the manager after switching
 * to the manager uid nor as a KernelSU administrator.
 */
static bool ksu_task_is_restricted(void)
{
    return test_thread_flag(TIF_KSU_DISABLE_ESCAPE_WITH_ROOT);
}

/*
 * The manager: an appid registered by the throne tracker after the APK signature check
 * (is_manager()), used by a task that is not a restricted elevated task.
 */
bool is_authenticated_manager(void)
{
    if (ksu_task_is_restricted())
        return false;
    return is_manager();
}

/*
 * The full root grant: uid, euid, suid and fsuid 0, the ksu domain, the full capability set
 * (effective and permitted) and no restricted ancestry. A restricted App Profile with uid 0
 * fails at least one of these conditions.
 */
bool is_unrestricted_root(void)
{
    const struct cred *cred = current_cred();
    kernel_cap_t full = CAP_FULL_SET;

    if (ksu_get_uid_t(cred->uid) != 0 || ksu_get_uid_t(cred->euid) != 0 || ksu_get_uid_t(cred->suid) != 0 ||
        ksu_get_uid_t(cred->fsuid) != 0)
        return false;
    if (ksu_task_is_restricted())
        return false;
    if (!is_task_ksu_domain(cred))
        return false;
    return cap_issubset(full, cred->cap_effective) && cap_issubset(full, cred->cap_permitted);
}

/* State-changing KernelSU administration: the authenticated manager or the full root grant. */
bool may_administer_ksu(void)
{
    return is_authenticated_manager() || is_unrestricted_root();
}

bool only_manager(void)
{
    return is_authenticated_manager();
}

bool only_root(void)
{
    return ksu_get_uid_t(current_uid()) == 0;
}

/*
 * a01q v0.3.0 r3c: administering the SELinux policy (SET_SEPOLICY) needs uid 0 AND the unrestricted
 * root domain (ksu) AND CAP_MAC_ADMIN. A restricted App Profile (other domain or capabilities
 * dropped), an ordinary app and the manager app itself are refused.
 */
bool may_administer_sepolicy(void)
{
    if (ksu_get_uid_t(current_uid()) != 0 || ksu_get_uid_t(current_euid()) != 0)
        return false;
    if (!is_ksu_domain())
        return false;
    return capable(CAP_MAC_ADMIN);
}

bool manager_or_root(void)
{
    return ksu_get_uid_t(current_uid()) == 0 || is_manager();
}

bool always_allow(void)
{
    return true;
}

bool allowed_for_su(void)
{
    bool is_allowed = is_manager() || ksu_is_allow_uid_for_current(ksu_get_uid_t(current_uid()));

    return is_allowed;
}
