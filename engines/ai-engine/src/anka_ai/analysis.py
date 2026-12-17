"""Deterministic evidence assessment; no model inference is performed here."""

from __future__ import annotations

from collections.abc import Iterable

from .models import Evidence, Finding, FindingStatus


def assess_evidence(
    statement: str,
    evidence: Iterable[Evidence],
    *,
    conflicting: bool = False,
) -> Finding:
    """Build an evidence status without inventing a numeric confidence score.

    Evidence is considered usable only when marked verified or partial.
    This is a conservative bookkeeping primitive, not a truth-verification
    algorithm and not a substitute for domain review.
    """
    items = tuple(evidence)
    if not isinstance(statement, str) or not statement.strip():
        raise ValueError("statement must be a non-empty string")

    usable = tuple(item for item in items if item.quality in {"verified", "partial"})
    limitations: list[str] = []

    if any(item.quality == "unverified" for item in items):
        limitations.append("Some evidence is unverified.")
    if any(item.quality == "stale" for item in items):
        limitations.append("Some evidence is marked stale.")
    if not usable:
        limitations.append("No verified or partial evidence is available.")
        status = FindingStatus.INSUFFICIENT_EVIDENCE
    elif conflicting:
        limitations.append("Evidence has been flagged as conflicting; human review is required.")
        status = FindingStatus.CONFLICTING_EVIDENCE
    else:
        status = FindingStatus.SUPPORTED

    return Finding(
        statement=statement,
        status=status,
        evidence_ids=tuple(item.evidence_id for item in usable),
        confidence=None,
        limitations=tuple(limitations),
    )
