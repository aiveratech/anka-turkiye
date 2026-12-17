"""Small deny-by-default authorization policy primitives."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class AccessDecision(str, Enum):
    ALLOW = "allow"
    DENY = "deny"


@dataclass(frozen=True, slots=True)
class Principal:
    principal_id: str
    roles: frozenset[str]


@dataclass(frozen=True, slots=True)
class Resource:
    resource_id: str
    required_roles: frozenset[str]


def decide_access(principal: Principal, resource: Resource) -> AccessDecision:
    """Allow only when a non-empty required role set intersects principal roles."""
    if not principal.principal_id.strip() or not resource.resource_id.strip():
        return AccessDecision.DENY
    if not resource.required_roles:
        return AccessDecision.DENY
    return (
        AccessDecision.ALLOW
        if principal.roles.intersection(resource.required_roles)
        else AccessDecision.DENY
    )
