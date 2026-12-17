# Constants definitions for ChoralBook

# User roles
ROLE_ADMIN = "ADMIN"
ROLE_CHOIR_MASTER = "CHOIR_MASTER"
ROLE_MEMBER = "MEMBER"

ALL_ROLES = [ROLE_ADMIN, ROLE_CHOIR_MASTER, ROLE_MEMBER]
INVITER_ROLES = frozenset((ROLE_ADMIN, ROLE_CHOIR_MASTER))

# Libellés français des rôles (Doc 7)
ROLE_LABELS = {
    ROLE_ADMIN: "Administrateur",
    ROLE_CHOIR_MASTER: "Chef de chœur",
    ROLE_MEMBER: "Membre",
}


def role_label(role):
    return ROLE_LABELS.get(role, role)


def can_invite_members(role):
    return role in INVITER_ROLES

# Song block types
BLOCK_COUPLET = "couplet"
BLOCK_REFRAIN = "refrain"

# Rétrocompatibilité alias
BLOCK_VERSE = BLOCK_COUPLET
BLOCK_CHORUS = BLOCK_REFRAIN
BLOCK_INTRO = BLOCK_COUPLET
BLOCK_BRIDGE = BLOCK_COUPLET

# Seuls 'couplet' et 'refrain' sont autorisés
ALL_BLOCKS = [BLOCK_COUPLET, BLOCK_REFRAIN]

# Program status
STATUS_PRIVATE = "PRIVATE"
STATUS_SHARED = "SHARED"
STATUS_OFFICIAL = "OFFICIAL"
STATUS_ARCHIVED = "ARCHIVED"

# Conflict status
CONFLICT_PENDING = "PENDING"
CONFLICT_SOLVED = "SOLVED"
