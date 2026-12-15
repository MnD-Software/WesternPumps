"""Explicit combined duties without granting system-administrator privileges."""
COMBINED_ROLES = {"hr_director": frozenset({"hr_officer", "hr_manager", "managing_director"})}


def expand_roles(roles):
    found = set(roles)
    return found | {role for role, duties in COMBINED_ROLES.items() if duties & found}


def role_matches(role, roles):
    return role in expand_roles(roles)
