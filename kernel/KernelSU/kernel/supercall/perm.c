#include <linux/types.h>

#include "supercall/internal.h"
#include "manager/manager_identity.h"
#include "policy/allowlist.h"

#include "compat/kernel_compat.h"
#include "selinux/selinux.h"
#include <linux/capability.h>

bool only_manager(void)
{
    return is_manager();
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
